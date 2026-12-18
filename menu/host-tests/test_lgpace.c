/* menu/host-tests/test_lgpace.c -- the launch's SEGA-eye pacing during the save swap (hardware report,
 * FW163: "slow or doesn't even start until the game has started loading a bit, then slowly starts and then jumps to
 * full speed right at the last half second as the game actually loads"; a measured swap of 953 ms, ~29 ms a path
 * command on the user's card).
 *
 * The loading screen's eye (lgfx.c om_lg_pump) moves only when the launch offers it a chance, and reads LOADBG.BIN (the
 * launch adopts the menu's last frame and reads on from the next entry: nothing is buffered) only at those chances.
 * This test runs the REAL save swap (pgsrun.c, pgsbak.c, sdwrite.c, savegen.c) over fake_satiator.c on a card shaped
 * like test_pgscost's (the user's), and the REAL LOADBG.BIN reads (lgread.c) from the same fake card, on a model clock:
 * a path command (an open, a named stat, an opendir, a mkdir, a rename, an unlink, a chdir) PATH_US, any other command
 * 1 ms, a read or a write its bytes at 296 KB/s, a backup-library call 3 ms, a write gap to the next V-blank. A chance
 * is the launcher's hooks as lseq.c wires them: om_yield (yield.h), env.gap (gap_beat), env.prog (swap_prog) and
 * env.say (pgs_say). The eye's pump is modelled on lgfx.c: its read-ahead and flip decisions are lgread.c's own.
 * Gates: at most one path command between two chances, no stretch between chances over two V-blanks but a single
 * path command; the eye moves at the rate its share of the card reads (lgread.h OM_LGR_SHARE), never held longer than
 * its largest frame takes to read; the swap at most 1 / (1 - share) as long; and the card the same after the
 * sequence with the hook and without it. The old wiring (no yield hook, one 2 KB read only between files, one phase a
 * pump) is measured alongside: its path commands back to back are the hardware report's cause. BSD-3-Clause. */
#pragma GCC diagnostic ignored "-Wformat-truncation"
#include <dirent.h>
#include <stdlib.h>
#include <sys/stat.h>
#include "th.h"
#include "om_fmt.h"
#include "satiator.h"
#include "bupfile.h"
#include "loadbg.h"
#include "lgread.h"
#include "pgsrun.h"
#include "pgsbak.h"
#include "yield.h"

extern int fake_mkdir_calls, fake_reads, fake_nopath, fake_r1_on, fake_addonly;
extern int fake_c_open, fake_c_stat, fake_c_dirent, fake_c_opendir, fake_c_write, fake_c_rename, fake_c_unlink,
    fake_c_close, fake_c_chdir;
extern long fake_rbytes, fake_wbytes;
extern int fake_bram_calls;
int s_chdir(const char *f);
void fake_reboot(void);
void fake_bram_reset(void);
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date);
void fake_bram_del(const char *name);

#define PATH_US   29000u        /* hardware: the swap's ROOT/REL timing on the user's card */
#define CMD_US    1000u
#define BPS       296000u       /* the diag page's read rate, FW163 */
#define BRAM_US   3000u
#define VBLANK_US 16683u
#define DEC_US    3000u         /* the eye's decode of one frame (lgfx.c DEC_US caps a pump's share at 4 ms) */
#define CHUNK     2048u

static char root[] = "/tmp/omsat_lgpace_XXXXXX";
static char s_card[64];                                     /* this sequence's card: a fresh folder in root */
static uint32_t arena32[OM_PGS_ARENA / 4 + 4];
static om_pgs_env env;
static uint32_t s_nonce;
static uint32_t nonce(void) { return 0xC0570000u + ++s_nonce; }

/* --- the model clock: every command since the last look, at its cost --------------------------------------------- */
static uint64_t s_t;
static long s_last[16];
static int s_paths_since;
static long cnt(int k)
{
    switch (k) {
    case 0: return fake_c_open + fake_c_stat + fake_c_opendir + fake_mkdir_calls + fake_c_rename + fake_c_unlink
                   + fake_c_chdir;
    case 1: return fake_c_dirent + fake_c_close + fake_c_write;
    case 2: return fake_rbytes + fake_wbytes;
    default: return fake_bram_calls;
    }
}
static int s_pre_on;                                        /* the eye plays from the menu's copy (W_PRE) */
static uint64_t s_hook_over, s_over_us;                     /* the hook's overrun past one answer, and in all */
static void hook_window(uint64_t a, uint64_t end);
static void tick(void)
{
    long d[4];
    int k;
    for (k = 0; k < 4; k++) { d[k] = cnt(k) - s_last[k]; s_last[k] = cnt(k); }
    s_t += (uint64_t)d[2] * 1000000u / BPS + (uint64_t)d[3] * BRAM_US;
    /* a path command or another command: the CPU waits in exec_cmd's HIRQ loops, one command after another; with the
     * preload the wait hook (satiator.h s_wait_fn) works there, and an answer that comes mid-slice costs the rest
     * of that batch (s_hook_over). Reads and writes count as the CPU's own time (their data moves through the CPU) */
    for (k = 0; k < d[0] + d[1]; k++) {
        uint64_t w = k < d[0] ? PATH_US : CMD_US;
        s_hook_over = 0;
        if (s_pre_on) hook_window(s_t, s_t + w);
        s_t += w + s_hook_over;
        s_over_us += s_hook_over;
    }
    s_paths_since += (int)d[0];
}
static void to_vblank(void) { s_t = (s_t / VBLANK_US + 1u) * VBLANK_US; }   /* om_lgap: the next V-blank's start */
static int in_vblank(uint64_t t) { return (t % VBLANK_US) < 39u * VBLANK_US / 263u; }   /* a period starts with its V-blank */

/* --- the eye (lgfx.c om_lg_pump, modelled) ------------------------------------------------------------------------- */
static uint8_t *s_file;
static struct {
    om_lgr c;
    om_lbg g;
    uint32_t frame, frames;
    int ph, old;
    uint64_t us0, dma_t, flip_t, max_flip, at;
    int32_t credit;
} eye;
static uint64_t s_eye_us, s_wait_us, s_dec_us, s_cdec_us;   /* s_cdec_us: decoding outside the card's waits */
static int s_rd_wr, s_lbg_reads;                          /* s_lbg_reads: LOADBG.BIN SD reads in the swap */
static int s_trace;
static const char *s_stage = "start";
enum { PH_IDLE, PH_DMA, PH_READY };
static uint32_t next_of(uint32_t f) { return f + 1u >= eye.g.n ? 0u : f + 1u; }   /* om_lbg_next */

static void eye_start(uint32_t adopt)
{
    static uint32_t nm[16];
    uint32_t head, off, len;
    int n;
    memset(&eye.c, 0, sizeof eye.c);
    eye.c.file = s_file;
    strcpy((char *)nm, "/aether/LOADBG.BIN");
    CHECK((eye.c.fd = s_open((const char *)nm, FA_READ | FA_OPEN_EXISTING)) >= 0);
    CHECK((n = s_read(eye.c.fd, s_file, (int)CHUNK)) >= 64);
    eye.c.rp = (uint32_t)n;
    {
        s_stat_t st[4];
        CHECK(s_stat((const char *)nm, st, (int)sizeof st - 4) >= 0);
        eye.c.size = st[0].size;
    }
    head = om_lbg_head_bytes(s_file, (uint32_t)n);
    while (eye.c.rp < head) CHECK(om_lgr_read(&eye.c, head, CHUNK) > 0);
    CHECK(om_lbg_open(&eye.g, s_file, eye.c.rp, eye.c.size) == OM_OK);
    eye.frame = adopt;                                       /* lgfx.c adopt(): the menu's last frame is up */
    om_lbg_entry_of(&eye.g, next_of(adopt), &off, &len);
    CHECK_INT(om_lgr_from(&eye.c, off), 0);
    if (!eye.old) om_lbg_entry_of(&eye.g, 0, &eye.c.w0, &len);   /* lgfx.c: the wrap skips the keyframe */
    eye.ph = PH_IDLE;
    eye.frames = 0;
    eye.max_flip = 0;
    tick();
    eye.flip_t = eye.us0 = eye.at = s_t;
    eye.credit = OM_LGR_CREDIT_MAX;
}
static int next_in(void)
{
    uint32_t off, len;
    om_lbg_entry_of(&eye.g, next_of(eye.frame), &off, &len);
    return om_lgr_has(&eye.c, om_lbg_head_bytes(s_file, eye.c.size), off, len);
}
static void eye_read(int may_read)
{
    int rc;
    eye.credit = om_lgr_credit(eye.credit, (uint32_t)(s_t - eye.at));
    eye.at = s_t;
    if (eye.c.fd < 0 || !may_read) return;
    if (eye.old) {                                           /* before: one 2 KB read a pump, none while decoding */
        if ((rc = om_lgr_some(&eye.c, CHUNK)) <= 0) { s_close(eye.c.fd); eye.c.fd = -1; }
        tick();
        eye.at = s_t;
        return;
    }
    while (eye.credit > 0 && om_lgr_ahead(&eye.c, &eye.g, eye.frame, OM_LGR_AHEAD) < OM_LGR_AHEAD) {
        uint64_t t0 = s_t;
        if (om_yield_wr) s_rd_wr++;                          /* a LOADBG read while a file is open for write */
        s_lbg_reads++;
        rc = om_lgr_some(&eye.c, CHUNK);
        tick();
        eye.credit -= (int32_t)(s_t - t0);
        s_eye_us += s_t - t0;
        eye.at = s_t;
        if (rc <= 0) { s_close(eye.c.fd); eye.c.fd = -1; break; }
    }
}
static void flip_at(uint64_t t)
{
    if (t - eye.flip_t > eye.max_flip) {
        eye.max_flip = t - eye.flip_t;
        if (s_trace) printf("      frame gap %llu ms at %s (t %llu ms, %u in RAM ahead)\n", (unsigned long long)(eye.max_flip / 1000u),
                            s_stage, (unsigned long long)(t / 1000u), om_lgr_ahead(&eye.c, &eye.g, eye.frame, 64));
    }
    eye.flip_t = t;
    eye.frame = next_of(eye.frame);
    eye.frames++;
    eye.ph = PH_IDLE;
}
static void flip(void) { flip_at(s_t); }

/* --- the eye from the menu's copy (0.2: loadbg.h om_lbp; lgfx.c with s.pre) --------------------------------------
 * No SD command: the HWRAM part is in place, every other entry comes from sound RAM by SCU DMA level 0 (the frame's DMA
 * shares the level), the next one first, then the rest in play order. Its decode runs in the card's waits (HOOK) in
 * slices that stop at the answer; a chance (CHANCE) decodes only a frame already late (lgread.h OM_LGR_CHANCE_LATE_US). The budgets and flips are lgread.c's. */
#define HW_PART     167180u     /* the menu's HWRAM part of this file: loading.c s_pre.hw = (262,068 B of om_scan_work
                                 * - the 71,680 B frame - STAGE 16,384 - 8 - 4,096 - 2,712 - 8) & ~3 (ledger: 167,180) */
#define SR_BPS      2000000u    /* model assumption (unverified on hardware): SCU DMA sound RAM -> HWRAM, 2 MB/s */
#define POLL_GAP_US 300u        /* model assumption (unverified): 256 HIRQ polls (satiator.h SAT_WAIT_POLLS) at <= 1.2 us */
#define BATCH_US    20u         /* model assumption (unverified): OM_LGR_BATCH (16) ops of a decode */
enum { PH_DEC = PH_READY + 1 };
static struct { uint8_t have[520]; int fetching; uint32_t fe_e, dec_left; uint64_t fe_t, fe_us, vb_at; } pre;
static void pre_dma_poll(uint64_t t)
{
    if (pre.fetching && t >= pre.fe_t) { pre.have[pre.fe_e] = 1; pre.fetching = 0; }
}
static int dma_free(uint64_t t)
{
    pre_dma_poll(t);
    return !pre.fetching && !(eye.ph == PH_DMA && t < eye.dma_t);
}
static void fetch_start(uint32_t e, uint64_t t)
{
    uint32_t off = om_be32(eye.g.index + 12u * e), len = om_be32(eye.g.index + 12u * e + 4u), k, b = 0;
    om_lbp_piece pc[2];
    uint32_t np = om_lbp_pieces(HW_PART, off, len, pc);
    if (!(np >= 1u && np <= 2u)) printf("np %u e %u off %u len %u\n", np, e, off, len);
    CHECK(np >= 1u && np <= 2u);
    for (k = 0; k < np; k++) b += pc[k].n;
    pre.fetching = 1;
    pre.fe_e = e;
    pre.fe_t = t + (uint64_t)b * 1000000u / SR_BPS;
    pre.fe_us += (uint64_t)b * 1000000u / SR_BPS;
}
static void prefetch(uint64_t t)
{   /* the DMA idle: the next entry not yet in, in play order from the frame after the next */
    uint32_t k, f = eye.frame;
    if (!dma_free(t)) return;
    for (k = 0; k < eye.g.n; k++) {
        f = next_of(f);
        if (!pre.have[f + 1u]) { fetch_start(f + 1u, t); return; }
    }
}
static void pre_play(int mode, uint64_t *t, uint64_t end)
{
    uint32_t period = eye.g.fps == 60u ? 16000u : 32000u;
    for (;;) switch (eye.ph) {
    case PH_IDLE: {
        uint32_t e = next_of(eye.frame) + 1u;
        pre_dma_poll(*t);
        if (!pre.have[e]) {
            if (dma_free(*t)) fetch_start(e, *t);
            return;
        }
        eye.ph = PH_DEC;
        pre.dec_left = DEC_US;
    }   /* fall through */
    case PH_DEC: {
        uint32_t b = om_lgr_dec_budget(mode, (uint32_t)(*t - eye.flip_t), period), used;
        if (pre.dec_left) {
            if (!b) return;
            used = pre.dec_left < b ? pre.dec_left : b;
            if (mode == OM_LGR_HOOK && *t + used > end) {        /* the card answered: stop at the batch's end */
                uint64_t u = (end - *t) / BATCH_US * BATCH_US + BATCH_US;   /* worst case: a whole batch past */
                used = (uint32_t)(u < used ? u : used);
                s_hook_over = *t + used > end ? *t + used - end : 0;
                *t += used; pre.dec_left -= used; s_dec_us += used;
                return;
            }
            *t += used; pre.dec_left -= used; s_dec_us += used;
            if (mode != OM_LGR_HOOK) s_cdec_us += used;
            if (pre.dec_left) return;
        }
        if (!dma_free(*t)) return;                           /* a fetch on the level: the frame's DMA next call */
        eye.dma_t = *t + 1000u;
        eye.ph = PH_DMA;
    }   /* fall through */
    case PH_DMA:
        if (*t < eye.dma_t) return;
        eye.ph = PH_READY;
        /* fall through */
    default:
        prefetch(*t);
        if (in_vblank(*t)) pre.vb_at = *t;                   /* lgfx.c pump: the last V-blank a pump saw */
        switch (om_lgr_flip_in(mode, (uint32_t)(*t - eye.flip_t), period, in_vblank(*t),
                               om_lgr_vb_left(pre.vb_at ? (uint32_t)(*t - pre.vb_at) : 0xFFFFFFFFu))) {
        case OM_LGR_LATER: return;
        case OM_LGR_WAIT: { uint64_t w = *t; *t = (*t / VBLANK_US + 1u) * VBLANK_US; s_wait_us += *t - w; } break;
        default: break;
        }
        flip_at(*t);
        break;
    }
}
static void hook_window(uint64_t a, uint64_t end)
{   /* exec_cmd's waits: the hook every 1,024 polls, until the answer */
    uint64_t t = a + POLL_GAP_US;
    if (!s_pre_on || !eye.g.n) return;
    while (t < end && !s_hook_over) {
        pre_play(OM_LGR_HOOK, &t, end);
        t += POLL_GAP_US;
    }
}
static void pre_start(uint32_t adopt)
{   /* lgfx.c om_lg_start with a valid om_lbp: the whole file in RAM, the HWRAM part in place */
    uint32_t e;
    memset(&pre, 0, sizeof pre);
    for (e = 0; e <= eye.g.n; e++) {
        uint32_t off = om_be32(eye.g.index + 12u * e), len = om_be32(eye.g.index + 12u * e + 4u);
        pre.have[e] = off + len <= HW_PART;
    }
    eye.frame = adopt;
    eye.ph = PH_IDLE;
    eye.frames = 0;
    eye.max_flip = 0;
    tick();
    eye.flip_t = eye.us0 = eye.at = s_t;
}
static void play(void);
static void eye_pump(int may_read)
{
    uint32_t period = eye.g.fps == 60u ? 16000u : 32000u;
    tick();
    if (s_pre_on) { (void)period; pre_play(OM_LGR_CHANCE, &s_t, ~0ull); return; }   /* lgfx.c with s.pre: no read */
    if (eye.old) {                                           /* lgfx.c before: a read, then one phase a call */
        eye_read(may_read);
        switch (eye.ph) {
        case PH_IDLE:
            if (!next_in()) return;
            s_t += DEC_US;
            eye.dma_t = s_t + 1000u;
            eye.ph = PH_DMA;
            return;
        case PH_DMA:
            if (s_t >= eye.dma_t) eye.ph = PH_READY;
            return;
        default:
            if (s_t - eye.flip_t < period) return;
            if (!in_vblank(s_t)) {
                if (s_t - eye.flip_t < period + 40000u) return;
                to_vblank();
            }
            flip();
            return;
        }
    }
    play();                                                  /* lgfx.c pump: the phases first, then the reads */
    eye_read(may_read);
}
static void play(void)
{
    uint32_t period = eye.g.fps == 60u ? 16000u : 32000u;
    for (;;) switch (eye.ph) {
    case PH_IDLE:
        if (!next_in()) return;
        s_t += DEC_US;
        s_dec_us += DEC_US;
        eye.dma_t = s_t + 1000u;
        eye.ph = PH_DMA;
        /* fall through */
    case PH_DMA:
        if (s_t < eye.dma_t) return;
        eye.ph = PH_READY;
        /* fall through */
    default:
        switch (om_lgr_flip((uint32_t)(s_t - eye.flip_t), period, in_vblank(s_t))) {
        case OM_LGR_LATER: return;
        case OM_LGR_WAIT: { uint64_t w = s_t; to_vblank(); s_wait_us += s_t - w; } break;
        default: break;
        }
        flip();
        break;                                               /* on to the next frame's decode */
    }
}

/* --- the chances, as lseq.c wires them ----------------------------------------------------------------------------- */
static uint64_t s_c_last, s_c_max;
static int s_p_max, s_chances, s_newer, s_none;   /* s_none: no eye at all (the pre-eye baseline) */
static char s_c_at[24];
static long s_tr_last[4];
static void chance(int may_read)
{
    tick();
    if (s_trace && (s_t - s_c_last > PATH_US + 2u * VBLANK_US || s_paths_since > 1)) {
        int k;
        printf("      gap %5llu ms at %-12s", (unsigned long long)((s_t - s_c_last) / 1000u), s_stage);
        for (k = 0; k < 4; k++) printf(" %ld", cnt(k) - s_tr_last[k]);
        printf("  (paths, cmds, bytes, bram)\n");
    }
    if (s_t - s_c_last > s_c_max) { s_c_max = s_t - s_c_last; snprintf(s_c_at, sizeof s_c_at, "%s", s_stage); }
    if (s_paths_since > s_p_max) s_p_max = s_paths_since;
    if (!s_none) eye_pump(may_read);
    tick();
    { int k; for (k = 0; k < 4; k++) s_tr_last[k] = cnt(k); }
    s_paths_since = 0;
    s_c_last = s_t;
    s_chances++;
}
static int s_wr_bad;
static void wr_check(void) { if (om_yield_wr > 1u) s_wr_bad++; }   /* one write open at a time, balanced */
/* om_yield: the launcher's pacer (lseq.c): no read while a file is open for write (yield.h om_yield_wr) */
static void y_hook(void) { wr_check(); chance(!om_yield_wr); }
static void gap_hook(void)
{   /* gap_beat: the pump, then om_lgap's rest to the next V-blank -- with the preload, the eye works in that rest too
     * (lseq.c gap_rest: slices that stop as the V-blank begins) */
    chance(s_newer && !om_yield_wr);
    if (s_pre_on) {
        uint64_t vb = (s_t / VBLANK_US + 1u) * VBLANK_US;
        s_hook_over = 0;
        hook_window(s_t - POLL_GAP_US, vb);
        s_t = vb + s_hook_over;
        s_over_us += s_hook_over;
        return;
    }
    to_vblank();
}
static void say_hook(const char *s) { (void)s; chance(s_newer && !om_yield_wr); }
static void prog_hook(const om_pgs_prog *p)
{
    s_stage = p->stage;
    chance(s_newer ? !om_yield_wr : !p->file_total || p->file_done >= p->file_total);
}

/* --- the card (test_pgscost.c's: the user's) ----------------------------------------------------------------------- */
static uint8_t *content(uint32_t size, uint32_t seed)
{
    static uint8_t b[4][40000];
    static int k;
    uint8_t *o = b[k++ & 3];
    uint32_t i;
    for (i = 0; i < size; i++) o[i] = (uint8_t)((i * 31u + seed * 7u) ^ (i >> 5));
    return o;
}
static void mkdirs_abs(char *p)
{
    char *s;
    for (s = p + strlen(s_card) + 1; *s; s++)
        if (*s == '/') { *s = 0; mkdir(p, 0755); *s = '/'; }
    mkdir(p, 0755);
}
static void sd_bup(const char *dir, const char *name, uint32_t size, uint32_t seed, uint32_t date)
{
    char p[700];
    uint8_t h[OM_BUP_HDR];
    om_bup_dir d;
    FILE *f;
    memset(&d, 0, sizeof d);
    strncpy(d.name, name, 11);
    memcpy(d.comment, "TEST", 5);
    d.language = 1;
    d.date = date;
    d.datasize = size;
    om_bup_encode_hdr(&d, h);
    snprintf(p, sizeof p, "%s/aether/SAVES/%s", s_card, dir);
    mkdirs_abs(p);
    snprintf(p, sizeof p, "%s/aether/SAVES/%s/%s.BUP", s_card, dir, name);
    f = fopen(p, "wb");
    fwrite(h, 1, sizeof h, f);
    fwrite(content(size, seed), 1, size, f);
    fclose(f);
}
#define NGEN 24
static void gen_name(char out[12], int i) { snprintf(out, 12, "GAME%03d_SAV", i); }
static uint32_t gen_size(int i) { return 150u + (uint32_t)i * 60u; }
static void card(const uint8_t *lbg, uint32_t lbg_n, int w)
{
    char cmd[400], nm[12], line[4096];
    int i, n;
    FILE *f;
    snprintf(s_card, sizeof s_card, "%s/%d", root, w);
    mkdir(s_card, 0755);
    setenv("FAKE_SD_ROOT", s_card, 1);
    snprintf(cmd, sizeof cmd, "%s/aether/SAVES", s_card);
    mkdirs_abs(cmd);
    snprintf(cmd, sizeof cmd, "%s/Some Game (USA)", s_card);
    mkdirs_abs(cmd);
    snprintf(cmd, sizeof cmd, "%s/aether/LAUNCHER.BIN", s_card);
    if ((f = fopen(cmd, "wb"))) { fputs("OMSATLNC", f); fclose(f); }
    snprintf(cmd, sizeof cmd, "%s/aether/LOADBG.BIN", s_card);
    if ((f = fopen(cmd, "wb"))) { fwrite(lbg, 1, lbg_n, f); fclose(f); }
    fake_reboot();
    fake_bram_reset();
    for (i = 0; i < NGEN; i++) {
        gen_name(nm, i);
        fake_bram_put(nm, content(gen_size(i), (uint32_t)i), gen_size(i), 1000u + (uint32_t)i);
    }
    fake_bram_put("NIGHTS_DATA", content(1200, 500), 1200, 2000);
    n = snprintf(line, sizeof line, "\nI");
    for (i = 0; i < NGEN; i++) {
        uint32_t seed = i % 6 != 5 ? (uint32_t)i : 300u + (uint32_t)i, date = i % 6 != 5 ? 1000u + (uint32_t)i : 900u;
        char nn[12];
        gen_name(nm, i);
        sd_bup("_GENERAL", nm, gen_size(i), seed, date);
        memset(nn, 0, 12);
        memcpy(nn, nm, 11);
        n += snprintf(line + n, sizeof line - (size_t)n, " %08X",
                      om_pgs_rec_id(nn, date, gen_size(i), om_crc32(0, content(gen_size(i), seed), gen_size(i))));
    }
    snprintf(line + n, sizeof line - (size_t)n, "\n");
    snprintf(cmd, sizeof cmd, "%s/aether/SAVES/GENLIST.TXT", s_card);
    if ((f = fopen(cmd, "wb"))) { fputs(line, f); fclose(f); }
    sd_bup("MK-81020[U]", "NIGHTS_DATA", 1200, 400, 1500);
    sd_bup("GS-9031[U]", "GHEROES_001", 1000, 600, 1600);
    sd_bup("GS-9031[U]", "GHEROES_CFG", 300, 601, 1601);
    for (i = 0; i < 100; i++) {
        char d[32];
        snprintf(d, sizeof d, "T-%05dG[J]", 10000 + i);
        sd_bup(d, "OTHER__SAVE", 500, 700u + (uint32_t)i, 1700);
    }
}

/* the card as text: every file under aether/SAVES, then the cksum of each but ACTIVE.TXT and the backups (they hold
 * the session nonce) -- the eye's hook must not change what the swap writes */
static char *card_text(void)
{
    char cmd[600], *buf = (char *)malloc(1 << 20);
    FILE *f;
    size_t n;
    snprintf(cmd, sizeof cmd, "cd %s/aether/SAVES && find . -type f | LC_ALL=C sort && find . -type f ! -name ACTIVE.TXT"
             " ! -name '*.BKP' | LC_ALL=C sort | xargs -d '\n' cksum", s_card);
    f = popen(cmd, "r");
    n = f ? fread(buf, 1, (1 << 20) - 1, f) : 0;
    if (f) pclose(f);
    buf[n] = 0;
    return buf;
}

typedef struct { uint64_t ms, us, chance_max, flip_max, over_us, fe_us, cdec_us, wait_us; int paths_max, chances, frames, lbg_reads; char at[24]; } run_t;
enum { W_OLD, W_SHARE, W_NONE, W_PRE, W_N };
#define W_LAUNCH W_PRE                                      /* the wiring the launcher uses (its om_lbp valid) */
static const char *const k_wname[W_N] = { "old", "fixed", "none", "pre" };
static int s_nopre;                                         /* LGPACE_NOPRE: the mutation, no preload (SD as before) */
static run_t swap(const char *what, uint8_t saves, const char *gid, int wiring, uint32_t adopt)
{
    static uint32_t game[16];
    om_pgs_result r;
    run_t o;
    uint64_t t0;
    int rc;
    strcpy((char *)game, "/Some Game (USA)");
    s_chdir((const char *)game);                             /* lseq.c step 2 */
    int newer = wiring != W_OLD;
    s_newer = newer;
    s_none = wiring == W_NONE;
    eye.old = !newer;
    om_yield_fn = newer && !s_none ? y_hook : 0;              /* lseq.c screens_on (the fix) */
    eye_start(adopt);
    if (wiring == W_PRE && !s_nopre) {                       /* no LOADBG.BIN on the card at all: the menu's copy */
        s_close(eye.c.fd);
        eye.c.fd = -1;
        pre_start(adopt);
        s_pre_on = 1;
    }
    tick();
    s_paths_since = 0;
    to_vblank();                                             /* every wiring starts its swap at the same V-blank phase */
    eye.flip_t = s_t;
    s_eye_us = s_wait_us = s_dec_us = s_cdec_us = 0;
    s_lbg_reads = 0;
    s_over_us = 0;
    t0 = s_c_last = s_t;
    { int k; for (k = 0; k < 4; k++) s_tr_last[k] = cnt(k); }
    s_c_max = 0; s_p_max = 0; s_chances = 0; s_stage = "start"; s_c_at[0] = 0;
    rc = om_pgs_run(&env, saves, 0, gid, &r);
    CHECK_INT(om_yield_wr, 0);                               /* every write's open matched by its close */
    chance(1);                                               /* lseq.c: the next step's pump */
    om_yield_fn = 0;
    s_pre_on = 0;
    CHECK_INT(rc, 0);
    s_chdir((const char *)game);
    if (eye.c.fd >= 0) { s_close(eye.c.fd); eye.c.fd = -1; }
    o.us = s_t - t0;
    o.ms = o.us / 1000u;
    o.lbg_reads = s_lbg_reads;
    o.over_us = s_over_us;
    o.fe_us = pre.fe_us;
    o.cdec_us = s_cdec_us;
    o.wait_us = s_wait_us;
    o.chance_max = s_c_max;
    o.flip_max = eye.max_flip;
    o.paths_max = s_p_max;
    o.chances = s_chances;
    o.frames = (int)eye.frames;
    snprintf(o.at, sizeof o.at, "%s", s_c_at);
    printf("  %-5s %-40s swap %5llu ms  chances %4d  longest gap %4llu ms (%s), %d path cmds  eye: %3d frames, "
           "longest frame %4llu ms (reads %llu, decodes %llu, waits %llu ms)\n", k_wname[wiring], what, (unsigned long long)o.ms, o.chances,
           (unsigned long long)(o.chance_max / 1000u), o.at, o.paths_max, o.frames,
           (unsigned long long)(o.flip_max / 1000u), (unsigned long long)(s_eye_us / 1000u),
           (unsigned long long)(s_dec_us / 1000u), (unsigned long long)(s_wait_us / 1000u));
    return o;
}

int main(void)
{
    static const char *const what[3] = { "NiGHTS, first launch (general set out)", "NiGHTS again, nothing changed",
                                          "Guardian Heroes (NiGHTS archived)" };
    static const char *const gid[3] = { "MK-81020@U", "MK-81020@U", "GS-9031@U" };
    uint32_t n;
    uint8_t *lbg = th_load("../app/assets/LOADBG.BIN", &n);
    run_t a[W_N][3];
    char *txt[W_N];
    int k, w;
    uint32_t big = 0;                                        /* the loop's largest entry (frame 0's, ~25 KB) */
    if (!mkdtemp(root)) { printf("FAIL mkdtemp\n"); return 1; }
    setenv("FAKE_SD_ROOT", root, 1);
    if (posix_memalign((void **)&s_file, 16, n + 8u) || !s_file) return 2;
    om_pgs_arena_split(&env, (uint8_t *)arena32);
    env.gap = gap_hook;
    env.prog = prog_hook;
    env.say = say_hook;
    env.nonce = nonce;
    env.backup = 1;                                          /* lseq.c: the always-on BRAM backup */
    env.date = "";
    env.rel = 1;                                             /* lseq.c: names from /aether */
    fake_nopath = 1;
    s_trace = getenv("LGPACE_TRACE") != NULL;
    fake_r1_on = 1;
    fake_addonly = 1;
    printf("test_lgpace: the save swap on a card like the user's, %u ms a path command (model clock)\n", PATH_US / 1000u);
    s_nopre = getenv("LGPACE_NOPRE") != NULL;
    for (w = 0; w < W_N; w++) {                              /* the same sequence: old, fixed, no eye, preloaded */
        card(lbg, n, w);
        s_nonce = 0;
        for (k = 0; k < 3; k++) {
            if (k == 2) {                                    /* NiGHTS saved: GH's swap archives it */
                fake_bram_del("NIGHTS_DATA");
                fake_bram_put("NIGHTS_DATA", content(1200, 501), 1200, 2100);
            }
            a[w][k] = swap(what[k], 1, gid[k], w, 10u + 7u * (uint32_t)k);
        }
        txt[w] = card_text();
    }
    CHECK(strlen(txt[0]) > 1000u);
    CHECK_INT(s_wr_bad, 0);
    CHECK_INT(s_rd_wr, 0);                                  /* never a read between a write's open and close */
    for (w = 1; w < W_N; w++)
        CHECK(!strcmp(txt[0], txt[w]));                      /* the same card after each: the hook only draws and reads */
    for (k = 1; k <= (int)eye.g.n; k++) {
        const uint8_t *x = lbg + om_be32(lbg + 0x10) + 12u * (uint32_t)k;
        if (om_be32(x + 4) > big) big = om_be32(x + 4);
    }
    for (k = 0; k < 3; k++) {
        const run_t *o = &a[0][k], *f = &a[1][k];
        CHECK(o->paths_max > 1);                             /* the old wiring: path commands back to back (the cause) */
        CHECK(f->paths_max <= 1);                            /* fixed: never two path commands between two chances */
        CHECK(f->chance_max <= PATH_US + 2u * VBLANK_US);    /* nor a stretch over 2 V-blanks but one command */
        CHECK(f->frames > o->frames);                        /* the eye moves during the swap */
        /* the eye's share of the card (lgread.h): ~SHARE x 296 KB/s of ~8 KB frames, less the frames read ahead, and
         * never stuck: no frame held over ten periods. The swap takes at most 1 / (1 - share) as long (+5%) */
        CHECK((uint64_t)(f->frames + (int)OM_LGR_AHEAD) * 10240u * 100u * 10u >= f->ms * OM_LGR_SHARE * 296u * 8u);
        CHECK(f->flip_max <= 6u * 32000u + (uint64_t)big * 1000000u * 100u / (BPS * OM_LGR_SHARE));
        CHECK(f->ms * (100u - OM_LGR_SHARE) <= o->ms * 105u);
    }
    /* 0.2, the full-speed eye (user: the animation's own 30 fps, and no added swap time). The launch's wiring, over each
     * modelled swap: at least 28 eye frames a second, the swap no longer than with no eye at all (the pre-eye
     * baseline, W_NONE: NiGHTS again was 689 ms), and no LOADBG.BIN read from the card while it runs */
    for (k = 0; k < 3; k++) {
        const run_t *l = &a[W_LAUNCH][k], *b = &a[W_NONE][k];
        printf("  gate  %-40s %s: %d frames in %llu ms = %.1f fps (>= 28), swap %llu us vs %llu us with no eye, "
               "%d LOADBG reads\n", what[k], k_wname[W_LAUNCH], l->frames, (unsigned long long)l->ms,
               l->ms ? l->frames * 1000.0 / (double)l->ms : 0.0, (unsigned long long)l->us, (unsigned long long)b->us,
               l->lbg_reads);
        printf("        the hook's overrun past the card's answers: %llu us; decoding outside the waits %llu us, V-blank "
               "waits %llu us; DMA from sound RAM %llu us (model)\n", (unsigned long long)l->over_us,
               (unsigned long long)l->cdec_us, (unsigned long long)l->wait_us, (unsigned long long)l->fe_us);
        /* user, 2026-11-28: no hold of the eye either (a first launch held it 183 ms where the CPU never waits on the
         * card) -- a chance decodes a frame already late and waits for a V-blank that is near or once it is very late
         * (lgread.h), at some swap time. The floor: the swap's own CPU stretches leave up to 59 ms between two chances
         * (CHECK_FITS), so a hold under ~60 ms needs a chance inside them (pgsrun.c). Measured trade-off on NiGHTS'
         * first launch (very-late wait after 20 / 40 / 60 ms): hold 67 / 83 / 100 ms for 4 / 2 / 1 V-blanks of swap.
         * Gates: hold <= 70 ms, the swap at most 70 ms longer than with no eye (cost printed per case) */
        printf("        longest hold %llu us (<= 70,000); swap cost %lld us against no eye (<= 70,000)\n",
               (unsigned long long)l->flip_max, (long long)l->us - (long long)b->us);
        CHECK((uint64_t)l->frames * 1000u >= 28u * l->ms);
        CHECK(l->flip_max <= 70000u);
        CHECK(l->us <= b->us + 70000u);
        CHECK_INT(l->lbg_reads, 0);
    }
    return th_done("test_lgpace");
}
