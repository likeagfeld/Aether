/* menu/launcher/lgfx.c -- the eye's film under the launcher's screens, see lgfx.h; lgparts.h says which file has what.
 * BSD-3-Clause. */
#include "lgparts.h"
#include "lgap.h"
#include "satiator.h"

#define VDP1VRAM16 ((volatile uint16_t *)0x25C00000u)
#define SCU_REG(o) ((volatile uint32_t *)(0x25FE0000u + (o)))
#define SCU_D0W    SCU_REG(0x04)
#define SCU_D0AD   SCU_REG(0x0C)
#define SCU_D0EN   SCU_REG(0x10)
#define SCU_D0MD   SCU_REG(0x14)

om_lg_sty om_lg_c;
volatile uint8_t om_lg_on, om_lg_used, om_lg_disp;
struct film g_film;
uint32_t g_cover_w, g_cover_h;

/* a frame is decoded, its rows go to the hidden bitmap by DMA, and a V-blank shows it */
enum { NEXT_FRAME, DECODING, DECODED, DMA_RUNNING, READY };
static struct {
    om_lbg_dec decoder;
    int phase, shown;                                   /* shown: the bitmap on screen, 0 = B0 */
    int busy;                                           /* in the pump: the wait hook never re-enters it */
    int32_t credit;                                     /* the reads' share of the time (lgread.h om_lgr_credit) */
    uint32_t since_flip, since_vblank;                  /* us; since a pump last saw a V-blank under way */
} s;

/* --- time and V-blank --------------------------------------------------------------------------------------------- */
static uint16_t s_frc_last;
static uint32_t clock_step(void)
{
    uint16_t t = frc();
    uint32_t us = ticks_us((uint16_t)(t - s_frc_last));
    s.since_flip += us;
    s_frc_last = t;
    return us;
}
/* a budget in counter ticks: the decode loop then compares counters, with no division a batch */
static uint16_t us_ticks(uint32_t us)
{
    uint32_t t = us * 3359u / (frc_divider() * 125u);
    return (uint16_t)(t > 0xFFFFu ? 0xFFFFu : t);
}
static int in_vblank(void) { return (TVSTAT & 0x0008) != 0; }
static void wait_vblank(void)
{   /* the next one's start, 18 ms at most */
    uint16_t t0 = frc();
    int seen_out = !in_vblank();
    while (ticks_us((uint16_t)(frc() - t0)) < 18000u) {
        if (!in_vblank()) seen_out = 1;
        else if (seen_out) return;
    }
}

/* --- DMA and the bitmaps ------------------------------------------------------------------------------------------ */
void dma_start(uint32_t table, uint32_t add)
{
    *SCU_D0EN = 0;
    *SCU_D0W = phys(table);
    *SCU_D0AD = add;
    *SCU_D0MD = 0x01000007u;
    *SCU_D0EN = 0x101u;
}
void dma_wait(void)
{   /* 0.5 s at most */
    uint16_t t0 = frc();
    uint32_t us = 0;
    while (dma_busy() && us < 500000u) {
        uint16_t t = frc();
        us += ticks_us((uint16_t)(t - t0));
        t0 = t;
    }
}
static void send_frame(uint32_t bitmap)
{
    uint32_t y, *t = (uint32_t *)OM_CT(OM_LG_TBL), to = phys(VRAM + bitmap);
    for (y = 0; y < H; y++, t += 3) {
        t[0] = W;
        t[1] = to + y * ROW;
        t[2] = phys(OM_LG_PIX + y * W);
    }
    t[-1] |= 0x80000000u;                               /* the table's end */
    dma_start(OM_LG_TBL, 0x101u);
}
static void show_bitmap(int b)
{   /* NBG1's map offset, in 0x20000 units; in a V-blank */
    REG(0x03C) = (uint16_t)((b ? 3u : 2u) << 4);
    s.shown = b;
    om_lg_disp = (uint8_t)b;
}

/* --- the player --------------------------------------------------------------------------------------------------- */
/* each step: 1 when the frame is a phase further */
static int begin_frame(void)
{
    uint32_t next = om_lbg_next(&g_film.play, &g_film.file), off, len;
    if (!file_has(next + 1u)) {
        if (file_is_copy() && fetch_start(next + 1u) < 0) g_film.ok = 0;
        return 0;
    }
    om_lbg_entry_of(&g_film.file, next, &off, &len);
    g_film.ok = om_lbg_dec_begin(&s.decoder, &g_film.play, &g_film.file, FILE8 + off, len, 0) == OM_OK;
    if (g_film.ok) s.phase = DECODING;
    return g_film.ok;
}

static int decode(int mode, uint32_t period, volatile uint16_t *stop, uint16_t bit, int *did)
{
    uint32_t budget = om_lgr_dec_budget(mode, s.since_flip, period);
    uint16_t t0, limit;
    int rc;
    if (!budget) return 0;
    t0 = frc();
    limit = us_ticks(budget);
    do rc = om_lbg_dec_run(&s.decoder, &g_film.play, &g_film.file, OM_LGR_BATCH);
    while (rc == 1 && (uint16_t)(frc() - t0) < limit && !(stop && (*stop & bit)));
    *did = 1;
    if (rc < 0) g_film.ok = 0;
    if (rc) return 0;
    s.phase = DECODED;
    return 1;
}

static int begin_dma(void)
{
    fetch_poll();
    if (fetch_running()) return 0;
    send_frame(s.shown ? BMP_B0 : BMP_B1);
    s.phase = DMA_RUNNING;
    return 1;
}

/* The flip comes first, then a fetch: a B-bus access (TVSTAT) waits while a DMA holds the bus (TechBulletins.txt SCU
 * No. 12), so a fetch started before could hold the flip past its V-blank. */
static int show_frame(int mode, uint32_t period)
{
    int when = om_lgr_flip_in(mode, s.since_flip, period, in_vblank(), om_lgr_vb_left(s.since_vblank));
    if (when == OM_LGR_LATER) {
        if (file_is_copy()) fetch_next();
        return 0;
    }
    if (when == OM_LGR_WAIT) wait_vblank();
    show_bitmap(!s.shown);
    s.since_flip = 0;
    s.phase = NEXT_FRAME;
    return 1;
}

/* as far as it goes now; 1: it decoded */
static int play(int mode, volatile uint16_t *stop, uint16_t bit)
{
    uint32_t period = g_film.file.fps == 60u ? 16000u : 32000u;
    int did = 0;
    /* read from the card, or no hook in the card's waits: every chance must do a whole pump's work */
    if (mode == OM_LGR_CHANCE && (!file_is_copy() || !s_wait_fn)) mode = OM_LGR_PUMP;
    fetch_poll();
    for (;;) {
        if (s.phase == NEXT_FRAME && !begin_frame()) return did;
        if (s.phase == DECODING && !decode(mode, period, stop, bit, &did)) return did;
        if (s.phase == DECODED && !begin_dma()) return did;
        if (s.phase == DMA_RUNNING) {
            if (dma_busy()) return did;
            s.phase = READY;
        }
        if (!show_frame(mode, period)) return did;
    }
}

/* the reads may take their share of the time, until enough frames are in */
static void read_ahead(void)
{
    while (s.credit > 0 && file_frames_ahead() < OM_LGR_AHEAD) {
        uint16_t t0 = frc();
        int rc = file_read_some();
        s.credit -= (int32_t)ticks_us((uint16_t)(frc() - t0));
        if (rc <= 0) { file_close(); return; }
    }
}

enum { NO_READ, ONE_READ, READ_AHEAD };
static int pump(int mode, int reads, volatile uint16_t *stop, uint16_t bit)
{
    uint32_t elapsed;
    int did = 0;
    if (!om_lg_on || s.busy) return 0;
    s.busy = 1;
    elapsed = clock_step();
    s.since_vblank = in_vblank() ? 0u : s.since_vblank + elapsed;
    if (g_film.ok) did = play(mode, stop, bit);         /* first: a pump that lands in the V-blank flips in it */
    if (file_is_copy()) {
        if (g_film.ok) fetch_next();
    } else {
        s.credit = om_lgr_credit(s.credit, elapsed);
        if (g_film.ok && file_reading()) {
            if (reads == READ_AHEAD) read_ahead();
            else if (reads == ONE_READ && file_read_some() <= 0) file_close();
        }
    }
    s.busy = 0;
    return did;
}
void om_lg_pump(int may_read) { (void)pump(OM_LGR_PUMP, may_read ? ONE_READ : NO_READ, 0, 0); }
void om_lg_pace(void) { (void)pump(OM_LGR_CHANCE, READ_AHEAD, 0, 0); }
int om_lg_busy(volatile uint16_t *stop, uint16_t bit) { return g_film.ok ? pump(OM_LGR_HOOK, NO_READ, stop, bit) : 0; }
int om_lg_preloaded(void) { return om_lg_on && file_is_copy() && g_film.ok; }
const char *om_lg_src(void) { return !om_lg_on || !g_film.ok ? "-" : file_is_copy() ? "R" : "C"; }

void om_lg_wait(uint32_t vblanks)
{
    while (vblanks--) {
        om_lgap();
        om_lg_pump(1);
    }
}

void om_lg_quiet(void) { file_close(); }

void om_lg_stop(void)
{
    if (!om_lg_on) return;
    g_film.ok = 0;                                      /* first: a wait hook in s_close starts nothing */
    file_close();
    dma_wait();
    fetch_poll();
    om_lg_on = 0;
}

/* --- start -------------------------------------------------------------------------------------------------------- */
static void vdp2_setup(void)
{   /* in a V-blank: NBG1 the eye (B0 shown), NBG0 the RGB overlay (cleared before), nothing else */
    REG(0x00E) = 0x1300;                                         /* RAMCTL: CRAM as SGL left it, banks partitioned */
    REG(0x010) = 0x4444; REG(0x012) = 0xEEEE;                    /* A0: NBG0 bitmap x4 (32,768 colors), CPU */
    REG(0x014) = 0x4444; REG(0x016) = 0xEEEE;                    /* A1: the same */
    REG(0x018) = 0x55EE; REG(0x01A) = 0xEEEE;                    /* B0: NBG1 bitmap x2 (256 colors), CPU */
    REG(0x01C) = 0x55EE; REG(0x01E) = 0xEEEE;                    /* B1: the same */
    REG(0x028) = 0x1232;                                         /* CHCTLA: NBG0 RGB bitmap 512x256, NBG1 256 colors */
    REG(0x02C) = 0x0100;                                         /* BMPNA: NBG1 palette 1 (CRAM 256-511) */
    REG(0x03C) = 0x0020;                                         /* MPOFN: NBG0 at 0, NBG1 at B0 */
    REG(0x070) = 0; REG(0x072) = 0; REG(0x074) = 0; REG(0x076) = 0;
    REG(0x078) = 1; REG(0x07A) = 0; REG(0x07C) = 1; REG(0x07E) = 0;
    REG(0x080) = 0; REG(0x082) = 0; REG(0x084) = 0; REG(0x086) = 0;
    REG(0x088) = 1; REG(0x08A) = 0; REG(0x08C) = 1; REG(0x08E) = 0;
    REG(0x098) = 0;                                              /* ZMCTL */
    REG(0x09A) = 0;                                              /* SCRCTL */
    REG(0x0D0) = 0; REG(0x0D2) = 0;                              /* windows off */
    REG(0x0E0) = 0;                                              /* SPCTL */
    REG(0x0E4) = 0;                                              /* CRAOFA */
    REG(0x0EC) = 0;                                              /* CCCTL: no color calculation */
    REG(0x0F0) = 0; REG(0x0F2) = 0; REG(0x0F4) = 0; REG(0x0F6) = 0;   /* sprites (the menu's VDP1) hidden */
    REG(0x0F8) = 0x0607;                                         /* PRINA: NBG0 7, NBG1 6 */
    REG(0x0FA) = 0;                                              /* NBG2, NBG3 off */
    REG(0x110) = 0;                                              /* no color offset (no fade) */
    REG(0x020) = 0x0203;                                         /* BGON: NBG0 and NBG1, its dot 0 opaque */
    REG(0x000) = 0x8000;                                         /* TVMD: on, 320 x 224 */
}

/* the theme's from the hand-off, the others as the loading screen derives them */
static void take_colours(const om_handoff *h)
{
    om_lg_c.txt = h && h->sty[0] ? h->sty[0] | 0x8000u : OM_LG_RGB(0xE8EEF8);
    om_lg_c.acc2 = h && h->sty[1] ? h->sty[1] | 0x8000u : OM_LG_RGB(0x78C8FF);
    om_lg_c.acc = h && h->sty[2] ? h->sty[2] | 0x8000u : OM_LG_RGB(0x409CFF);
    om_lg_c.dim = om_lg_mix(OM_LG_NIGHT, om_lg_c.txt, 160);
    om_lg_c.faint = om_lg_mix(OM_LG_NIGHT, om_lg_c.txt, 110);
    om_lg_c.err = OM_LG_RGB(0xFFA08C);
    om_lg_c.gold = OM_LG_RGB(0xFFD65A);
    om_lg_c.ok = OM_LG_RGB(0x5FE39A);
}

/* the menu's cover, before the launch resets VDP1 */
static void take_cover(const om_handoff *h)
{
    uint16_t *to = (uint16_t *)OM_CT(OM_LG_COVER);
    uint32_t i, dots;
    g_cover_w = g_cover_h = 0;
    if (!h || !h->art || !h->art_w || !h->art_h || h->art_w > 160u || h->art_h > 200u) return;
    dots = (uint32_t)h->art_w * h->art_h;
    if (dots > 25600u || h->art + 2u * dots > 0x80000u) return;  /* omlayout.h OM_HERO_PIXELS: what fits here */
    for (i = 0; i < dots; i++) to[i] = VDP1VRAM16[h->art / 2u + i];
    g_cover_w = h->art_w;
    g_cover_h = h->art_h;
}

static int start_at_keyframe(void) { return om_lbg_start(&g_film.play, &g_film.file, PIX8) == OM_OK; }

/* the film and its first frame in PIX8; g_film.ok */
static void open_film(const om_handoff *h, int adopt)
{
    if (h && (h->flags & OM_HO_TEST_NO_SATIATOR)) {
        g_film.ok = file_open_test() == 0 && start_at_keyframe();
    } else if (file_open_copy() == 0) {
        g_film.ok = 1;
        if (!(adopt && file_adopt()) && (fetch_now(0) < 0 || !start_at_keyframe())) g_film.ok = 0;
    } else if (file_open_card() == 0) {
        g_film.ok = 1;
        if (adopt && file_adopt()) g_film.ok = file_read_after_adopted() == 0;
        else g_film.ok = file_read_keyframe() == 0 && start_at_keyframe();
        if (!g_film.ok) file_close();
    }
}

static void first_picture(void)
{
    uint32_t i;
    for (i = 0; g_film.ok && i < 256; i++) CRAM16[256 + i] = om_lbg_color(&g_film.file, i);
    if (g_film.ok) return;
    for (i = 0; i < W * H / 4; i++) ((uint32_t *)OM_CT(OM_LG_PIX))[i] = 0;
    CRAM16[256] = 0x1880;
}

int om_lg_start(const om_handoff *h, int adopt)
{
    uint32_t i;
    memset(&s, 0, sizeof s);
    memset(&g_film, 0, sizeof g_film);
    file_reset();
    take_colours(h);
    take_cover(h);
    open_film(h, adopt);
    first_picture();
    /* the frame into B0 (hidden while the menu's stays up, or nothing shows yet), the overlay cleared, then on */
    dma_wait();
    send_frame(BMP_B0);
    dma_wait();
    for (i = 0; i < 0x40000u / 4u; i++) ((volatile uint32_t *)VRAM)[i] = 0;
    wait_vblank();
    vdp2_setup();
    s.shown = 0;
    om_lg_disp = 0;
    s.phase = NEXT_FRAME;
    s_frc_last = frc();
    s.credit = OM_LGR_CREDIT_MAX;
    s.since_vblank = 0xFFFFFFu;
    om_lg_on = om_lg_used = 1;
    return 0;
}
