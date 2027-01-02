/* switchboard: the disc's online front end. Calls the helper (sbc.h) and shows the online panel (panel/);
 * without a helper, the disc's own calls agree role/seed/names with the peer switchboard. Then it leaves the
 * machine state the game expects and enters the game. Every screen is the panel's, as Aether's status card (aether/screen.c, VDP1). */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include <saturn_io/at.h>
#include <saturn_io/net.h>

#include "aether/cover.h"
#include "aether/screen.h"
#define FRONT_NAME "Aether Online"
#define IGR_FRONT 1
#define FRONT_JOINING "Joining Aether Online..."
#include "nlc.h"
#include "p2bus.h"
#include "p2file.h"
#include "panel.h"
#include "sbc.h"
#include "sbdte.h"
#include "smpcpad.h"
#include "launch.h"
#include "cart.h"
#include "cdread.h"
#include "aether/cover.h"
#include "bupraw.h"
#include "saves.h"
#include "satret.h"
#include "igrkeep.h"
#include "patches/common/igrdiag.h"
#include "look.h"
#include "padline.h"
#include "dirhold.h"
#include "verline.h"

#define REG8(a)  (*(volatile uint8_t*)(a))
#define REG16(a) (*(volatile uint16_t*)(a))
#define VDP2_REG(off) REG16(0x25F80000u + (off))
#define TVSTAT        VDP2_REG(0x04)

/* ---- payload appended by mkdisc.py (big-endian, layout shared with it) ---- */

typedef struct {
    char     magic[4];          /* "FDP2"; "FDP3": the mailbox address follows fld_size; "FDP4": then the save;
                                   "FDP5": then the save's default (bupraw_share) */
    uint32_t game_id;           /* the disc description's, for the relay record */
    uint32_t match_id;          /* this disc's identity in SIOF and HELLO */
    uint16_t dir_fid;
    uint8_t  track;
    uint8_t  n_direct;
    char     title[32];
    char     dial[24];
    char     wait[24];
    char     direct[4][24];
    char     name[12];
    uint32_t lib_size, ip_size, fld_size;
} fd_payload_t;

/* mkdisc.py --own-boot: the payload carries no copies (ip_size = 0; lib_size = 0 too, or the blocks', p2file.h) and its
 * last block, fld_size long, names the files on this disc instead; a size 0 is no file (no library; our launcher). */
typedef struct {
    char     magic[4];          /* "AOF1" */
    uint32_t ip_lba, ip_size, lib_lba, lib_size, launcher_lba, launcher_size;
} fd_files_t;

extern const uint8_t __payload[];
typedef char fd_body_at_168[offsetof(fd_payload_t, direct[3]) == 168 && offsetof(fd_payload_t, n_direct) == 15 ? 1 : -1];
static const fd_payload_t* P;
static launch_file_t g_lib, g_ip, g_launcher;
static uint32_t g_mailbox = LOCAL_SEED;
static uint32_t g_session_seed;
/* FDP4: a lockstep session shares the host's save of this name (the hook reads it at g_save_addr) */
static char     g_save_name[12];
static uint32_t g_save_addr;
static uint16_t g_save_max;
static uint8_t  g_save[BUPRAW_DIR + 0x3000];      /* Virtua Fighter 2's is 0x2CA8 (helper SAVE_MAX) */
static int      g_save_len;
static bool     g_save_own;
static const uint8_t* g_save_def;
static int      g_save_deflen;

static uint32_t align4(uint32_t v) { return (v + 3u) & ~3u; }

#define SB_IMAGE_BASE 0x06006000u   /* switchboard.ld: where the loader puts the image */
static uint32_t g_disc[2];          /* sbc_hello_disc's ids of the image as loaded; 0: no payload */

/* Reads only: main() runs it before anything writes .data, so the RAM still equals the file. */
static void disc_ids(void)
{
    const fd_payload_t* p = (const fd_payload_t*)__payload;
    const uint8_t* x = __payload + sizeof(fd_payload_t);
    uint32_t extra = memcmp(p->magic, "FDP5", 4) == 0 ? 24 + align4((uint32_t)(x[22] << 8 | x[23])) :
                     memcmp(p->magic, "FDP4", 4) == 0 ? 24 : memcmp(p->magic, "FDP3", 4) == 0 ? 4 :
                     memcmp(p->magic, "FDP2", 4) == 0 ? 0 : 1;
    if (extra == 1) return;
    const uint8_t* end = __payload + sizeof(fd_payload_t) + extra +
                         align4(p->lib_size) + align4(p->ip_size) + align4(p->fld_size);
    g_disc[0] = sbc_disc_id(__payload, (uint32_t)(end - __payload));
    g_disc[1] = sbc_disc_id((const uint8_t*)SB_IMAGE_BASE, (uint32_t)(end - (const uint8_t*)SB_IMAGE_BASE));
}

static bool payload_ok(void)
{
    P = (const fd_payload_t*)__payload;
    const uint8_t* end = __payload + sizeof(fd_payload_t);
    if (memcmp(P->magic, "FDP3", 4) == 0 || memcmp(P->magic, "FDP4", 4) == 0 || memcmp(P->magic, "FDP5", 4) == 0) {
        g_mailbox = (uint32_t)end[0] << 24 | (uint32_t)end[1] << 16 | (uint32_t)end[2] << 8 | end[3];
        end += 4;
        if (P->magic[3] != '3') {
            memcpy(g_save_name, end, 11);
            g_save_addr = (uint32_t)end[12] << 24 | (uint32_t)end[13] << 16 | (uint32_t)end[14] << 8 | end[15];
            g_save_max = (uint16_t)(end[16] << 8 | end[17]);
            if (g_save_max > sizeof(g_save) - BUPRAW_DIR) return false;
            if (P->magic[3] == '5') {
                g_save_deflen = end[18] << 8 | end[19];
                g_save_def = end + 20;
                end += align4((uint32_t)g_save_deflen);
            }
            end += 20;
        }
    } else if (memcmp(P->magic, "FDP2", 4) != 0) {
        return false;
    }
    const uint8_t* ip = end + align4(P->lib_size);
    const uint8_t* fld = ip + align4(P->ip_size);
    const fd_files_t* f = (const fd_files_t*)fld;
#ifdef SB_P2LINK
    bool named = !P->ip_size && P->fld_size == sizeof(fd_files_t) && memcmp(f->magic, "AOF1", 4) == 0;
    p2file_here((const uint32_t*)end, named ? P->lib_size : 0, P->match_id);
    if (named) {
#else
    if (!P->lib_size && !P->ip_size && P->fld_size == sizeof(fd_files_t) && memcmp(f->magic, "AOF1", 4) == 0) {
#endif
        g_lib = (launch_file_t){ 0, f->lib_lba, f->lib_size };
        g_ip = (launch_file_t){ 0, f->ip_lba, f->ip_size };
        g_launcher = (launch_file_t){ 0, f->launcher_lba, f->launcher_size };
        return g_ip.size >= 0x200 && (!g_lib.size || g_lib.size >= REC_SIZE);
    }
    g_lib = (launch_file_t){ end, 0, P->lib_size };
    g_ip = (launch_file_t){ ip, 0, P->ip_size };
    g_launcher = (launch_file_t){ fld, 0, P->fld_size };
    return P->lib_size >= REC_SIZE && P->ip_size >= 0x200 && P->fld_size > 0;
}

/* ---- text ---- */

#define COLS PANEL_CAPTION_MAX

typedef struct { char b[COLS]; int n; } line_t;

static void ls(line_t* l, const char* s) { while (*s && l->n < COLS) l->b[l->n++] = *s++; }
static void lsn(line_t* l, const char* s, int max) { while (max-- && *s && l->n < COLS) l->b[l->n++] = *s++; }
static void lc(line_t* l, char c) { if (l->n < COLS) l->b[l->n++] = c; }
static void lx(line_t* l, uint32_t v, int digits)
{
    while (digits--) lc(l, "0123456789ABCDEF"[(v >> (digits * 4)) & 0xF]);
}
/* Copies at most max - 1 characters of l into out. */
static void lout(const line_t* l, char* out, int max)
{
    int n = l->n < max - 1 ? l->n : max - 1;
    memcpy(out, l->b, (size_t)n);
    out[n] = '\0';
}

/* ---- frame clock ---- */

uint32_t g_frames, g_fps = 60;
static bool g_last_vb;

static uint16_t pad_read(void);
static bool     g_pad_tick;               /* tick() collects presses for pn_presses() */
static uint16_t g_pad_prev = 0xFFFF, g_pad_edges;
static bool     g_pad_combo;              /* A+B+C+Start held: back to the Satiator menu */

static uint16_t pad_take(void) { pad_ids_read(); return pad_collect(); }

static void pad_edges(uint16_t now)
{
    g_pad_edges |= (uint16_t)(now & ~g_pad_prev);
    g_pad_prev = now;
    dir_seen(now);
    if (pad_combo(now, g_frames)) g_pad_combo = true;
}

void tick(void)
{
    bool vb = (TVSTAT & 0x0008) != 0;
    if (vb && !g_last_vb) {
        g_frames++;
        screen_vblank();
        if (g_pad_tick) pad_edges(pad_read());   /* INTBACK early in VBLANK */
    }
    g_last_vb = vb;
}

/* Never waits on the SMPC: the INTBACK is started at the edge and collected on a later call. */
void tick_quiet(void)
{
    bool vb = (TVSTAT & 0x0008) != 0;
    if (vb && !g_last_vb) {
        g_frames++;
        screen_vblank();
        if (g_pad_tick && !g_pad_busy && !(REG8(SMPC_SF) & 1)) pad_begin();
    }
    g_last_vb = vb;
    if (g_pad_busy && !(REG8(SMPC_SF) & 1)) pad_edges(pad_take());
}

bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

static uint32_t cover_clock(void) { tick_quiet(); return g_frames; }

static void wait_frames(uint32_t n)
{
    uint32_t end = g_frames + n;
    while (before(end)) tick();
}

/* Either port's digital or 3D pad; the bench's virtual pad may sit on port 2. */
static uint16_t pad_read(void)
{
    if (!smpc_idle()) return 0;
    if (g_pad_busy) pad_edges(pad_take());
    pad_begin();
    if (!smpc_idle()) { g_pad_busy = false; return 0; }
    return pad_take();
}

/* ---- the screen: the shared online panel, drawn as the lobby disc draws it ---- */

#ifndef LOBBY_VERSION
#define LOBBY_VERSION "dev"
#endif

/* This disc's title as players see it (mkdisc.py --title). */
static const char* my_title(void)
{
    static char t[25];
    line_t l = { .n = 0 };
    lsn(&l, P->title, 24);
    lout(&l, t, sizeof(t));
    return t;
}

static panel_t      PN;
static char         g_pn_footer[40];
static char         g_ver_full[SB_VER_FULL], g_ver_mid[SB_VER_MID];
static const char* const g_pn_footers[] = { g_ver_full, g_ver_mid, g_pn_footer, 0 };
static const char*  g_offline[2 + 4];
static char         g_offline_text[4][PANEL_ROW_W + 1];

static const char* pn_title(void* u, uint32_t id) { (void)u; return id == P->match_id ? my_title() : 0; }

static panel_host_t g_pn_host = { 0, pn_title, 0, 0, " None in the online folder", g_pn_footer, 0, 0, 1, 2,
                                   "Back to the Satiator menu", g_offline, 0, 0, g_pn_footers };

static void pn_show(void) { panel_draw(&PN, &screen_ops); }

/* Aether Online Lite (#20): no Aether guard to go back to, and no MiSTer helper to load another disc (the return path). */
static bool no_guard(void) { return igr_why == IGR_WHY_NO_GUARD; }
static bool lite(void) { return sb_lite_return(igr_why, sbc_helper_caps); }
/* Aether's screens (look.h): this disc's rooms, its cover and Aether's connect steps, guard or not */
static bool aether_look(void) { return sb_aether_look(sbc_helper_caps); }
#define ELL "\x80"
#define CALLING "Calling your DreamPi or PC" ELL
static const char* words(const char* sb, const char* aether) { return aether_look() ? aether : sb; }

static int g_pad_rule;                    /* sb_pad_rule() of this disc */
static void pad_line(void) { panel_pad_line(&PN, sb_pad_line(g_pad_rule, g_pad_id, g_pad_ids)); }

/* The progress box, drawn now: the steps that follow block. */
static void say(const char* caption)
{
    if (g_pad_rule && !g_pad_tick) (void)pad_read();        /* until panel_ui nothing else reads the pads */
    pad_line();
    if (PN.screen == PANEL_S_BUSY && !PN.dirty && !strcmp(PN.caption, caption)) return;     /* it is up */
    panel_busy(&PN, caption);
    pn_show();
}

static int pn_repeat(int* held)
{
    int v = (*held)++;
    if (!v) return 1;
    v -= 30;
    if (v < 0) return 0;
    return (v > 0x20 && !(v & 1)) || !(v & 3);
}

static uint16_t pad_held(void) { return g_pad_prev == 0xFFFF ? 0 : g_pad_prev; }

/* Presses latched by tick_quiet, with the Satiator menu's d-pad repeat. */
static unsigned pn_presses(void)
{
    static const uint16_t dirs[4] = { PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT };
    static const unsigned to[4] = { PANEL_UP, PANEL_DOWN, PANEL_LEFT, PANEL_RIGHT };
    static int held[4];
    uint16_t now = pad_held(), once = (uint16_t)(g_pad_edges & ~dir_page(panel_page(&PN), now));
    unsigned out = 0;
    g_pad_edges = 0;
    if ((now & PAD_ABCS) == PAD_ABCS) once &= (uint16_t)~PAD_ABCS;     /* the menu combo, not presses */
    for (int i = 0; i < 4; i++) {
        if (once & dirs[i]) { held[i] = 1; out |= to[i]; }
        else if (now & ~g_dir_wait & dirs[i]) { if (pn_repeat(&held[i])) out |= to[i]; }
        else held[i] = 0;
    }
    if (once & PAD_A) out |= PANEL_A;
    if (once & PAD_B) out |= PANEL_B;
    if (once & PAD_C) out |= PANEL_C;
    if (once & PAD_START) out |= PANEL_START;
    if (once & PAD_X) out |= PANEL_X;
    if (once & PAD_Y) out |= PANEL_Y;
    if (once & (PAD_Z | PAD_L | PAD_R)) out |= 0x100;    /* a touch for the idle timer only */
    if (g_pad_combo) out |= PANEL_QUIT;
    g_pad_combo = false;
    return out;
}

static int pn_input(unsigned in)
{
    int ev = panel_input(&PN, in);
    (void)dir_page(panel_page(&PN), (uint16_t)(pad_held() & ~g_pad_edges));
    return ev;
}

static void pn_caption(char out[PANEL_CAPTION_MAX], const char* a, uint32_t game, const char* b, const char* c)
{
    line_t l = { .n = 0 };
    ls(&l, a); ls(&l, panel_title(&PN, game)); if (b) ls(&l, b); if (c) ls(&l, c);
    lout(&l, out, PANEL_CAPTION_MAX);
}

/* "#10*0*0*22#" reads as 10.0.0.22; anything else as dialled. */
static void lnumber(line_t* l, const char* n)
{
    int len = (int)strnlen(n, 23), stars = 0;
    bool ip = len > 2 && n[0] == '#' && n[len - 1] == '#';
    for (int i = 1; ip && i < len - 1; i++) {
        if (n[i] == '*') stars++;
        else if (n[i] < '0' || n[i] > '9') ip = false;
    }
    if (!ip || stars != 3) { lsn(l, n, 23); return; }
    for (int i = 1; i < len - 1; i++) lc(l, n[i] == '*' ? '.' : n[i]);
}

/* The disc's own calls, offered while the helper is not on the line: join, wait, then each address. */
static void offline_rows(void)
{
    int n = 0;
    g_offline[n++] = "Join a waiting player";
    g_offline[n++] = "Wait for a player";
    for (int i = 0; i < P->n_direct && i < 4; i++) {
        line_t l = { .n = 0 };
        ls(&l, "Call ");
        lnumber(&l, P->direct[i]);
        lout(&l, g_offline_text[i], sizeof(g_offline_text[i]));
        g_offline[n++] = g_offline_text[i];
    }
    g_pn_host.n_offline_rows = (uint8_t)n;
}

/* ---- peer agreement: role, seed, names (both peers run this) ---- */

#define MSG_LEN 30
#define ROLE_UNDECIDED 2    /* re-attached to a held call: the larger seed becomes master */

typedef struct {
    uint8_t  state;              /* 0 hello, 1 seen you, 2 seen you at >= 1 */
    uint8_t  master;
    uint8_t  flags;              /* always 0 here; an older disc may send 0x01 */
    uint32_t game_id, seed;
    char     name[13];
} peer_msg_t;

static void put32(uint8_t* p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}
static uint32_t get32(const uint8_t* p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}
static uint16_t sum16(const uint8_t* p, int n)
{
    uint16_t s = 0x5A5A;
    while (n--) s = (uint16_t)((s << 1 | s >> 15) + *p++);
    return s;
}

static void msg_send(const peer_msg_t* m)
{
    uint8_t b[MSG_LEN];
    memset(b, 0, sizeof(b));
    memcpy(b, "SIOF", 4);
    b[4] = m->state;
    b[5] = m->master;
    b[6] = m->flags;
    put32(b + 8, m->game_id);
    put32(b + 12, m->seed);
    memcpy(b + 16, m->name, 12);
    uint16_t s = sum16(b, MSG_LEN - 2);
    b[28] = (uint8_t)(s >> 8);
    b[29] = (uint8_t)s;
    saturn_io_write_raw(b, MSG_LEN);
}

static uint8_t g_win[MSG_LEN];
static int     g_win_n;
static bool    g_saw_ppp;

/* Feeds one byte; returns true when the last MSG_LEN bytes are a valid message. */
static bool msg_feed(uint8_t v, peer_msg_t* out)
{
    if (g_win_n == MSG_LEN) memmove(g_win, g_win + 1, MSG_LEN - 1);
    else g_win_n++;
    g_win[g_win_n - 1] = v;
    if (g_win_n >= 4 && g_win[g_win_n - 4] == 0x7E && g_win[g_win_n - 3] == 0xFF &&
        g_win[g_win_n - 2] == 0x7D && g_win[g_win_n - 1] == 0x23)
        g_saw_ppp = true;    /* a peer on another front end opening its PPP exchange */
    if (g_win_n < MSG_LEN || memcmp(g_win, "SIOF", 4) != 0) return false;
    uint16_t s = (uint16_t)((g_win[28] << 8) | g_win[29]);
    if (s != sum16(g_win, MSG_LEN - 2)) return false;
    out->state = g_win[4];
    out->master = g_win[5];
    out->flags = g_win[6];
    out->game_id = get32(g_win + 8);
    out->seed = get32(g_win + 12);
    memcpy(out->name, g_win + 16, 12);
    out->name[12] = '\0';
    g_win_n = 0;
    return true;
}

typedef enum { AGREE_OK, AGREE_TIMEOUT, AGREE_OLD_PEER, AGREE_SAME_ROLE, AGREE_OTHER_GAME,
               AGREE_NO_CALL, AGREE_CALL_ENDED } agree_t;

static const char* agree_name(agree_t a)
{
    return a == AGREE_OLD_PEER ? "they run the old front end" : a == AGREE_SAME_ROLE ? "same role" :
           a == AGREE_OTHER_GAME ? "another game" : a == AGREE_CALL_ENDED ? "the call ended" : "no answer";
}

static char g_me[13];        /* our name: sent to the peer and put in the record */

static uint32_t make_seed(void)
{
    uint32_t s = (g_frames * 2654435761u) ^ ((uint32_t)VDP2_REG(0x0A) << 16) ^ VDP2_REG(0x08);
    for (const char* p = g_me; *p; p++) s = s * 31u + (uint8_t)*p;
    return s ? s : 1;
}

/* decide: role unknown (held call); both sides pass ROLE_UNDECIDED and compare seeds. */
static agree_t agree(bool* master, bool decide, uint32_t* seed, char peer_name[13])
{
    peer_msg_t me = { .state = 0, .master = decide ? ROLE_UNDECIDED : (*master ? 1 : 0), .flags = 0,
                      .game_id = P->match_id, .seed = *seed };
    peer_msg_t in;
    uint8_t buf[32];
    uint32_t deadline = g_frames + 25u * g_fps, next_tx = g_frames, linger_end = 0, frame = g_frames;
    bool done = false, had_dcd = false;
    int nc = 0;

    memcpy(me.name, g_me, 12);
    g_win_n = 0;
    g_saw_ppp = false;
    for (;;) {
        tick_quiet();
        int n = saturn_io_read_raw(buf, sizeof(buf));
        for (int i = 0; i < n; i++) {
            nc = buf[i] == (uint8_t)"NO CARRIER"[nc] ? nc + 1 : buf[i] == 'N';
            if (nc == 10) return AGREE_CALL_ENDED;
            if (!msg_feed(buf[i], &in)) continue;
            if (in.game_id != P->match_id) return AGREE_OTHER_GAME;
            if (decide) {
                if (in.master != ROLE_UNDECIDED) return AGREE_SAME_ROLE;
                if (in.seed == me.seed) {
                    me.seed = me.seed * 1103515245u + 12345u + g_frames;
                    me.state = 0;
                    continue;
                }
                *master = me.seed > in.seed;
                *seed = *master ? me.seed : in.seed;
            } else {
                if (in.master == me.master) return AGREE_SAME_ROLE;
                if (in.master) *seed = in.seed;
            }
            memcpy(peer_name, in.name, 13);
            uint8_t want = (uint8_t)(in.state >= 1 ? 2 : 1);
            if (want > me.state) {
                me.state = want;
                msg_send(&me);
                next_tx = g_frames + g_fps / 2;
            } else if (done && in.state < 2) {
                msg_send(&me);   /* peer has not finished: answer, never initiate */
            }
        }
        /* The daemon sends CONNECT before it reaches the peer; a failed call then drops DCD. */
        if (frame != g_frames) {
            frame = g_frames;
            int dcd = saturn_io_modem_dcd();
            if (dcd == 1) had_dcd = true;
            else if (dcd == 0 && had_dcd) return AGREE_CALL_ENDED;
        }
        if (!done && me.state == 2) {
            done = true;
            linger_end = g_frames + 2u * g_fps;
        }
        if (done) {
            if (!before(linger_end)) return AGREE_OK;
            continue;
        }
        if (!before(next_tx)) {
            msg_send(&me);
            next_tx = g_frames + g_fps / 2;
        }
        if (!before(deadline)) return g_saw_ppp ? AGREE_OLD_PEER : AGREE_TIMEOUT;
    }
}

/* ---- launch ---- */

static void on_frame(const uint8_t* p, uint16_t len, void* user) { (void)p; (void)len; (void)user; }

static char g_init[SATURN_IO_AT_CMD_MAX], g_redial[SATURN_IO_AT_CMD_MAX];

static void cat3(char* out, const char* a, const char* b, const char* c)
{
    out[0] = '\0';
    strncat(out, a, SATURN_IO_AT_CMD_MAX - 1);
    strncat(out, b, SATURN_IO_AT_CMD_MAX - 1 - strlen(out));
    strncat(out, c, SATURN_IO_AT_CMD_MAX - 1 - strlen(out));
}

static char g_result[COLS + 1];   /* why the last call or start did not happen, for the message box */

static void set_result(const char* a, const char* b)
{
    line_t l = { .n = 0 };
    ls(&l, a); if (b) ls(&l, b);
    lout(&l, g_result, sizeof(g_result));
}

static cd_said_t g_loader_said;          /* loader.c's reads, for a lockstep launch's lines */

/* Returns only if the handover failed. */
static void launch(bool master, const char* number, uint32_t seed, const char* peer_name, bool online,
                   bool keep_call, bool lockstep)
{
    cd_unlatch();                           /* two fields before launch.c looks at the drive */
    wait_frames(2);
    if (master) {
        cat3(g_init, SATURN_IO_AT_DIAL_INIT, "", "");
        cat3(g_redial, SATURN_IO_AT_DIAL_PREFIX, number, "");
    } else {
        cat3(g_init, SATURN_IO_AT_WAIT_INIT, "DT", number);
    }

    static char local_name[13], remote_name[13];
    memcpy(local_name, g_me, 12);
    memcpy(remote_name, peer_name, 12);
    launch_t lp = {
        .lib = g_lib, .ip = g_ip, .launcher = g_launcher,
        .game_id = P->game_id, .seed = seed,
        .dir_fid = P->dir_fid, .track = P->track,
        .master = master,
        .local_name = local_name, .remote_name = remote_name,
        .redial_cmd = master ? g_redial : 0,
        .init_cmd = g_init,
        .keep_call = keep_call,
        .lockstep = lockstep,
        .mailbox = g_mailbox,
        .session_seed = g_session_seed,
        .save_addr = g_save_addr,
        .save = g_save,
        .save_len = g_save_len,
        .save_own = g_save_own,
        .loader_said = g_loader_said.magic == CD_SAID ? &g_loader_said : 0,
        .cover_said = &cover_said,
        .gone = screen_off,                 /* the card stands until the game's IP has the console */
    };
    (void)cover_clean(cover_clock, g_fps);      /* nothing to do unless the cover's own clean-up failed */
    if (online && saturn_io_handover() != SATURN_IO_OK) { set_result("The handover failed", 0); return; }
    (void)smpc_idle();
    if (g_pad_busy) (void)pad_collect();     /* sends the INTBACK break if one is owed */
    if (online && lite()) (void)igr_lite_mark();
    launch_game(&lp);
}

/* ---- the disc's own calls, without a helper: dial or wait, agree, launch ---- */

static void own_call(bool master, const char* number, const char* caption)
{
    saturn_io_config_t cfg = SATURN_IO_DEFAULTS;
    char peer_name[13] = "PEER", cap[PANEL_CAPTION_MAX];

    say(caption);
    cfg.profile = SATURN_IO_PROFILE_XBAND;
    cfg.on_frame = on_frame;
    cfg.mode = master ? SATURN_IO_MODE_DIAL : SATURN_IO_MODE_ANSWER;
    cfg.dial_number = number;
    cfg.dial_timeout_secs = master ? 40 : 150;
    cfg.advanced.use_irq = false;
    cfg.advanced.fixed_baud_divisor = LINK_MODEM;   /* the game's own library takes this call over, at its own speed */
    (void)p2bus_choose();
    if (saturn_io_init(&cfg) != SATURN_IO_OK) { set_result("The modem did not start", 0); return; }
    saturn_io_status_t st = saturn_io_connect();
    if (st != SATURN_IO_OK) {
        set_result("No call: ", saturn_io_status_name(st));
        saturn_io_shutdown();
        return;
    }
    say("Connected. Agreeing...");
    uint32_t seed = make_seed();
    agree_t a = agree(&master, false, &seed, peer_name);
    if (a == AGREE_OK) {
        pn_caption(cap, "Starting ", P->match_id, " with ", peer_name);
        say(cap);
        launch(master, number, seed, peer_name, true, false, false);
    } else {
        set_result("No agreement: ", agree_name(a));
    }
    saturn_io_disconnect();
    saturn_io_shutdown();
}

/* ---- the call to the helper (sbc.h) ---- */

static bool        g_open;            /* library initialised */
static bool        g_helper;          /* a call to the helper is up and answered HELLO */
static const char* g_why = "No helper answered on " SB_HELPER_CODE;   /* the panel's status while not on the call */
/* Set when a helper dial found a line that never answered, or a call left up was not the helper's: a helper may be
 * there, its line still taken by the call a reset dropped (a DreamPi notices that only ~20 s later). */
static bool        g_helper_expected;
static dte_t       g_dte = { .div = LINK_MODEM, .src = LINK_DEFAULT };
static bool        g_named;           /* g_me is the helper's name, not the payload's default */

#ifdef SB_P2LINK
static const char* g_note;            /* more than the status holds, for a page of its own; pages show it once */
static int adapter_ok(void) { return p2file_how() == P2FILE_GOOD; }
#endif

static bool link_open(void)
{
    if (g_open) return true;
    saturn_io_config_t cfg = SATURN_IO_DEFAULTS;
    while (p2bus_waits()) tick_quiet();
    cfg.profile = SATURN_IO_PROFILE_XBAND;
    cfg.on_frame = on_frame;
    cfg.mode = SATURN_IO_MODE_ANSWER;
    cfg.advanced.use_irq = false;
    cfg.advanced.fixed_baud_divisor = dte_held(&g_dte);
    if (saturn_io_init(&cfg) != SATURN_IO_OK) return false;
    if (saturn_io_open() != SATURN_IO_OK) { saturn_io_release(); return false; }
    g_open = true;
    return true;
}

static void link_close(void);
#include "p2dial.h"

#ifdef SB_P2LINK
static bool link_open_late(void)
{
    if (g_open) return true;
    (void)p2bus_choose();
    return link_open() || (p2dial_late() && link_open());
}
#else
#define link_open_late link_open
#endif

static void link_close(void)
{
    if (g_open) saturn_io_release();
    g_open = false;
    p2bus_end();
}

static const char* own_game(int i, uint32_t* id) { (void)i; *id = P->match_id; return my_title(); }

static uint32_t hello_caps(void)
{
    return sb_hello_caps(no_guard(), g_save_addr != 0) | (cart_ram4() ? SB_CAP_RAM4 : 0);
}

static bool hello_here(char name[13])
{
    return sbc_hello_disc(hello_caps(), 4, P->match_id, my_title(), g_disc[0] ? g_disc : 0, name);
}

/* What we join is known from WELCOME on, never before: a start of this disc (a room's or a partner's), or the lobby. */
static void say_joining(void)
{
    if (aether_look()) say(sbc_pending_game == P->match_id ? "Joining the game" ELL : "Joining the lobby" ELL);
}

static bool helper_hello(void)
{
    char name[13];
    if (!hello_here(name))
        return false;
    {
        char line[IGR_DIAG_MAX];
        saturn_io_write_raw((const uint8_t*)line, igr_diag_keep_line(line, IGR_FRONT));
    }
    say_joining();
    memcpy(g_me, name, sizeof(name));
    g_named = true;
    (void)sbc_my_game(P->match_id, my_title());
    if (lite() && (sbc_helper_caps & SB_CAP_MENU)) (void)sbc_my_games(1, 1, own_game);  /* Lite: this disc is the library */
    if (g_save_addr && (sbc_helper_caps & SB_CAP_SAVE)) {
        int n = bupraw_find(bupraw_internal, g_save_name, g_save, BUPRAW_DIR + g_save_max);
        n = bupraw_share(g_save, n, BUPRAW_DIR + g_save_max, g_save_def, g_save_deflen);   /* a broken one: the default */
        (void)saves_send(g_save, n);
    }
    g_helper = true;
    return true;
}

static void helper_hang_up(void)
{
    nlc_escape();
    (void)nlc_cmd("ATH0", 0, 0);
    uint32_t end = g_frames + 3u * g_fps;
    while (before(end) && saturn_io_modem_dcd() == 1) { tick_quiet(); nlc_drain(); }
}

static uint32_t g_dial_fields;
static bool g_dial_vb;

static uint32_t dial_clock(void* u)
{
    (void)u;
    bool vb = (TVSTAT & 0x0008) != 0;
    if (vb && !g_dial_vb) { g_dial_fields++; screen_vblank(); p2dial_field(); }
    g_dial_vb = vb;
    return p2dial_ms(g_dial_fields * 1000u / g_fps);
}

static bool dial_open(uint8_t div)
{
    saturn_io_config_t cfg = SATURN_IO_DEFAULTS;
    link_close();
    cfg.profile = SATURN_IO_PROFILE_XBAND;
    cfg.on_frame = on_frame;
    cfg.mode = SATURN_IO_MODE_DIAL;
    cfg.dial_number = SB_HELPER_CODE;
    cfg.dial_timeout_secs = 30;
    cfg.advanced.use_irq = false;
    cfg.advanced.fixed_baud_divisor = div;
    cfg.advanced.clock_ms = dial_clock;
    (void)p2bus_choose();
    while (p2bus_asks()) tick_quiet();
    if (saturn_io_init(&cfg) != SATURN_IO_OK) return false;
    g_open = true;
    /* open first: connect() alone would power-cycle the modem through the SMPC */
    if (saturn_io_open() != SATURN_IO_OK) { link_close(); return false; }
    return true;
}

#ifdef SB_P2LINK
static bool dial_open_late(uint8_t div) { return dial_open(div) || (p2dial_late() && dial_open(div)); }
#else
#define dial_open_late dial_open
#endif

#ifdef SB_P2LINK
static bool upd_open(void) { return p2bus_choose() && link_open(); }
#include "p2upd.h"
#include "aether/updbox.h"

static bool g_upd_quit;
static unsigned upd_pressed(void)
{
    unsigned in = pn_presses();
    if (in & PANEL_QUIT) { g_upd_quit = true; in |= PANEL_B; }
    return in;
}

/* Is there an update for what we are connected with? Asked before a call, never with one up. */
static void offer_update(void)
{
    bool pads = g_pad_tick;
    g_pad_tick = true;
    upd_box(&screen_ops, upd_pressed);
    g_pad_tick = pads;
    g_pad_edges = 0;
    if (g_upd_quit) g_pad_combo = true;         /* A+B+C+Start in the box: back once the call is over with */
    g_upd_quit = false;
    PN.dirty = 1;
}
#else
#define offer_update() ((void)0)
#endif

static bool helper_boot(void);

/* Dial the helper's code; false leaves no call up and the library released. */
static bool helper_dial(void)
{
    say(words("Calling the helper...", CALLING));
    if (!dte_dial(&g_dte, dial_open_late)) return false;
    uint32_t t0 = dial_clock(0);
    p2dial_begin();
    saturn_io_status_t st = saturn_io_connect();
#ifdef SB_P2LINK
    if (p2dial_end(st == SATURN_IO_OK)) {
        bool on = helper_boot();
        p2dial_again(false);
        return on;
    }
#endif
    if (st != SATURN_IO_OK) {
        /* the modem's own wait for carrier (S7) ran out: nothing answered. A quick refusal is a "no". */
        if (dial_clock(0) - t0 >= 10000u) g_helper_expected = true;
        link_close();
        return false;
    }
    bool on = helper_hello();
    dte_dialled(&g_dte, on);
    if (on) return true;
    dte_drop(&g_dte, helper_hang_up);
    link_close();
    return false;
}

static int rejoin(void)
{
    if (helper_hello()) { dte_report(&g_dte); return 1; }
    return sbc_error == SB_E_CALL_ENDED ? -1 : 0;
}

#ifdef SB_P2LINK
/* An adapter this disc has no (good) block for, or one with older firmware, and no NetLink that answers either: the player reads what to do, and nobody is called.
 * Never while a call may be up. */
static bool old_disc(void)
{
    bool at = false;
    if (!p2bus_unused() && !p2bus_older()) return false;
    if (g_open) (void)nlc_modem_reset(&at);
    if (at) return false;
    link_close();
    if (p2bus_older()) {
        g_why = "Update your WiFi adapter";
    } else if (p2file_how() == P2FILE_BAD) {
        g_why = "Damaged disc: make it again";
        g_note = "The WiFi adapter part of this disc is damaged. Make it again in the Aether Card Manager.";
    } else {
        g_why = "Update your disc for the adapter";
        g_note = "This disc has no WiFi adapter part yet. Update it in the Aether Card Manager.";
    }
    return true;
}
#else
#define old_disc() false
#endif

/* Re-attach to a helper call left up, or dial one. A call left up that is not the helper's is ended first. */
static bool helper_boot(void)
{
    if (!link_open_late()) { (void)old_disc(); return false; }
    if (saturn_io_modem_dcd() == 1) {
        say(words("Rejoining the helper...", CALLING));
        if (dte_reattach(&g_dte, rejoin)) return true;
        if (saturn_io_modem_dcd() == 1) {
            dte_drop(&g_dte, helper_hang_up);
            if (old_disc()) return false;
            link_close();
            g_helper_expected = true;
            return false;
        }
    }
    if (old_disc()) return false;
    offer_update();
    return helper_dial();
}

static void helper_leave(void)
{
    if (!g_helper) return;
    g_helper = false;
    sbc_bye(0);
    helper_hang_up();
    link_close();
}

/* A helper with the lobby, or none: an older one without it gets a BYE and the disc's own calls. */
static bool helper_call(void)
{
    link_close();
    g_why = words("No helper answered on " SB_HELPER_CODE, "Your DreamPi or PC didn't answer");
    if (!helper_boot()) return false;
    if ((sbc_helper_caps & (SB_CAP_LOBBY | SB_CAP_PEERS)) == (SB_CAP_LOBBY | SB_CAP_PEERS)) return true;
    helper_leave();
    g_why = words("This helper has no lobby", "Couldn't join the lobby");
    return false;
}

/* The helper's line may still hold the call a reset dropped: call again until it answers, B stops. */
static bool helper_call_again(int tries)
{
    for (int i = 0; i < tries && g_helper_expected; i++) {
        say(words("Calling again... (B: stop)", "Calling your DreamPi or PC again" ELL " (B: stop)"));
        g_pad_edges = 0;
        wait_frames(3u * g_fps);
        if (g_pad_edges & PAD_B) break;
        g_helper_expected = false;
        if (helper_call()) return true;
    }
    g_pad_edges = 0;
    return false;
}

/* Back to the Satiator menu; returns only if there is none, false: no Satiator answered. The helper ends the call on
 * BYE, so the menu's own call finds the line free; on SB_BYE_KEEP it keeps it for the menu's re-attach. */
static bool to_satiator(void)
{
    if (g_helper && (sbc_helper_caps & SB_CAP_KEEP_LINE)) {
        g_helper = false;
        sbc_bye(SB_BYE_KEEP);
    } else if (g_helper) helper_leave();
    else if (g_open && saturn_io_modem_dcd() == 1) helper_hang_up();
    link_close();
    /* A+B+C+Start held through the reset boots the BIOS CD player: wait for its release, at most 8 s. */
    for (uint32_t end = g_frames + 8u * g_fps; before(end) && (pad_read() & PAD_ABCS) == PAD_ABCS;) wait_frames(1);
    int r = satiator_return();
    return r != -1 && r != -3;
}

enum { START_OVER, START_AGAIN, START_LOST };    /* helper_start's: it ended; the helper offers it again; no more */
#define SAVE_OFFERS 3
static uint32_t g_lost_of;                  /* the session whose save did not come ... */
static uint8_t  g_lost;                     /* ... in this many offers of its START */

static uint32_t session_of(const sb_start_t* s) { return s->seed2 ? s->seed2 : s->seed; }
/* No SAVE? for such a START: each one keeps the helper waiting for us 20 s more. */
static bool start_lost(const sb_start_t* s) { return g_lost >= SAVE_OFFERS && g_lost_of == session_of(s); }

/* The session's shared save, before GO: START_OVER, go on; else it did not arrive and the start is not taken. */
static int start_save(const sb_start_t* s)
{
    g_save_len = 0;
    g_save_own = false;
    if (s->game != P->match_id || s->master != SB_LOCKSTEP || !g_save_addr) return START_OVER;
    if (g_lost_of != session_of(s)) g_lost = 0;
    g_lost_of = session_of(s);
    if (sbc_helper_caps & SB_CAP_SAVE) {
        int n = saves_take(bupraw_internal, g_save_name, g_save, BUPRAW_DIR + g_save_max, &g_save_own);
        if (n != SAVES_FAILED) { g_save_len = n; return START_OVER; }
    }
    if (++g_lost < SAVE_OFFERS) return START_AGAIN;
    set_result("The save didn't arrive. Try again.", 0);
    return START_LOST;
}

/* Both players chose this game: GO, then the agreement end to end over the relay, then the game.
 * Returns only if it did not start: START_OVER with the helper called again, else before GO with the call still up. */
static int helper_start(const sb_start_t* s)
{
    const char* why = 0;
    int save = start_save(s);
    if (save != START_OVER) return save;
    if (s->game != P->match_id) why = "another game";
    else if (!sbc_go(s->idx, s->game)) why = sbc_error == SB_E_NO_MATCH ? "it was cancelled" : "no answer";
    else if (s->master == SB_LOCKSTEP) {
        /* the game feeds every console the helper's pads itself: no peer to agree with, the seed holds the seats */
        if (saturn_io_get_state() != SATURN_IO_STATE_CONNECTED) saturn_io_online();
        g_session_seed = s->seed2;
        launch(false, SB_HELPER_CODE, s->seed, s->name, true, true, true);
        why = "the handover failed";
    } else {
        if (saturn_io_get_state() != SATURN_IO_STATE_CONNECTED) saturn_io_online();
        bool master = s->master != 0;
        uint32_t seed = s->seed;
        char name[13];
        memcpy(name, s->name, sizeof(name));
        agree_t a = agree(&master, false, &seed, name);
        /* the game's own redial (carrier loss) must reach the helper, never the matchmaker */
        if (a == AGREE_OK) launch(master, SB_HELPER_CODE, seed, name, true, true, false);
        why = a == AGREE_OK ? "the handover failed" : agree_name(a);
    }
    set_result("Could not start: ", why);
    g_helper = false;
    (void)helper_call();
    return START_OVER;
}

/* ---- the panel's loop: on the helper's call, or offering the disc's own calls ---- */

static void pn_online(void)
{
    g_pn_host.only_game = g_helper && aether_look() ? P->match_id : 0;
    if (g_helper) panel_set_online(&PN, 1, 0, g_me);
    else panel_set_online(&PN, 0, g_why, g_named ? g_me : 0);
}

/* A START for this disc: helper_start returns only if the game did not start. True: the helper offers it again. */
static bool pn_start(const sb_start_t* s)
{
    char cap[PANEL_CAPTION_MAX];
    line_t l = { .n = 0 };                  /* the card shows the game above: the step and who with */
    ls(&l, "Starting with "); ls(&l, s->name[0] ? s->name : "PLAYER");
    lout(&l, cap, PANEL_CAPTION_MAX);
    say(cap);
    int r = helper_start(s);
    if (r == START_LOST && PN.start_only) {     /* this disc goes back to the menu: no box to read */
        say(g_result);
        wait_frames(4u * g_fps);
    }
    panel_busy(&PN, 0);
    pn_online();
    if (r != START_AGAIN && !PN.start_only) panel_message(&PN, "Online", g_result);
    return r == START_AGAIN;
}

/* The start this disc was booted for is over (r: panel_poll's), or the call is; one offered again is not. */
static bool start_only_over(int r, bool again) { return PN.start_only && ((r == 2 && !again) || !g_helper); }

/* Returns only if the Satiator menu did not load; the panel says why and calls the helper again. */
static void pn_to_satiator(void)
{
    say("Back to the Satiator menu...");
    bool sat = to_satiator();
    panel_busy(&PN, 0);
    pn_online();
    panel_message(&PN, "Online", sat ? "The Satiator menu did not load." : "No Satiator answered.");
}

/* The room is done with this disc (LOAD of SB_PICK_LOBBY, or its start ended): the helper hears LOADING, as for a
 * disc it loads, then the Satiator menu. */
static void pn_back_to_menu(void)
{
    panel_start_only(&PN, 0);
    if (g_helper) (void)sbc_loading(SB_PICK_LOBBY, false);
    pn_to_satiator();
}

/* One of the disc's own calls (offline_rows); returns only if no game started. */
static void pn_own_call(int pick)
{
    if (!g_me[0]) { memcpy(g_me, P->name, 12); g_me[12] = '\0'; }
    link_close();
    g_result[0] = '\0';
    char cap[PANEL_CAPTION_MAX];
    line_t l = { .n = 0 };
    if (pick >= 2) { ls(&l, "Calling "); lnumber(&l, P->direct[pick - 2]); ls(&l, "..."); }
    lout(&l, cap, sizeof(cap));
    if (pick == 0) own_call(true, P->dial, "Joining a waiting player...");
    else if (pick == 1) own_call(false, P->wait, "Waiting for a player...");
    else own_call(true, P->direct[pick - 2], cap);
    panel_busy(&PN, 0);
    pn_online();
    if (g_result[0]) panel_message(&PN, "Online", g_result);
}

/* The cover's screens are up: the lobby or a room in Aether's look, never a room start's wait line. */
static bool cover_shown(void)
{
    return aether_look() && !PN.start_only && (PN.screen == PANEL_S_LOBBY || PN.screen == PANEL_S_ROOM);
}

static void __attribute__((noreturn)) panel_ui(void)
{
    uint32_t next_poll = g_frames, retry_at = 0, loading_until = 0, pending_until = 0;
    int misses = 0, backoff = 0;
    bool cover_tried = false;
    char pending_name[13];

    panel_busy(&PN, 0);
    pn_online();
    if (g_helper && sbc_pending_game == P->match_id && (sbc_helper_caps & SB_CAP_ROOMS)) {
        PN.opening = 2;                         /* a room's start: its screen says who is still loading */
    } else if (g_helper && sbc_pending_game == P->match_id) {     /* both picked this game: straight to the start */
        char cap[PANEL_CAPTION_MAX];
        memcpy(pending_name, sbc_pending_name, sizeof(pending_name));
        pn_caption(cap, "Starting ", P->match_id, " with ", pending_name);
        panel_busy(&PN, cap);
        pending_until = g_frames + 90u * g_fps;
    } else if (g_helper && !g_me[0]) {
        panel_rename(&PN);
    }
#ifdef SB_P2LINK
    if (g_note) panel_message(&PN, "WiFi adapter", g_note);
    g_note = 0;
#endif
    for (;;) {
        uint32_t f = g_frames;
        while (f == g_frames) tick_quiet();
        unsigned in = pn_presses();
        if (pending_until) {
            if (in & PANEL_B) {
                (void)sbc_unready();
                pending_until = 0;
                panel_busy(&PN, 0);
            } else if (!before(pending_until)) {
                char msg[40];
                line_t l = { .n = 0 };
                ls(&l, pending_name); ls(&l, " did not arrive.");
                lout(&l, msg, sizeof(msg));
                pending_until = 0;
                panel_busy(&PN, 0);
                panel_message(&PN, "Online", msg);
            }
            in = 0;
        }
        if ((in & PANEL_QUIT) && !PN.start_only) {     /* a room's start leaves through the panel first */
            pending_until = 0;
            pn_to_satiator();
            backoff = 0;
            retry_at = g_frames;
            continue;
        }
        if (!g_helper && (in & PANEL_START) && PN.screen == PANEL_S_LOBBY) {    /* launch test: the game, no call */
            char cap[PANEL_CAPTION_MAX];
            if (!g_me[0]) { memcpy(g_me, P->name, 12); g_me[12] = '\0'; }
            pn_caption(cap, "Starting ", P->match_id, " (no call)", 0);
            say(cap);
            launch(true, P->dial, 1, "NO CALL", false, false, false);
        }
        int ev = pn_input(in);
        if (ev == PANEL_EV_NAMED && g_helper) {
            if (sbc_set_name(panel_name(&PN))) { memcpy(g_me, panel_name(&PN), sizeof(g_me)); pn_online(); }
            else panel_message(&PN, "Online", "The helper did not take that name.");
        }
        if (ev == PANEL_EV_CALL) { backoff = 0; retry_at = g_frames; }
        if (ev == PANEL_EV_OFFLINE) pn_own_call(PN.offline_pick);
        if (ev == PANEL_EV_EXIT) {
            pn_to_satiator();
            backoff = 0;
            retry_at = g_frames;
        }
        if (ev == PANEL_EV_POLL) next_poll = g_frames;
        if (ev == PANEL_EV_RETURN) {
            pn_back_to_menu();
            backoff = 0;
            retry_at = g_frames;
        }
        if (!g_helper && retry_at && !before(retry_at)) {
            say(words("Connecting...", CALLING));
            (void)helper_call();
            panel_busy(&PN, 0);
            pn_online();
            retry_at = g_helper || backoff >= 3 ? 0 : g_frames + (5u << backoff++) * g_fps;
            next_poll = g_frames;
        }
        bool polled = false;
        if (g_helper && !before(next_poll)) {
            int r = panel_poll(&PN);
            polled = r != 0;
            next_poll = g_frames + g_fps / 2u;
            if (r == 0) {
                if (sbc_error == SB_E_CALL_ENDED || saturn_io_modem_dcd() != 1 || ++misses >= 4) {
                    g_helper = false;
                    link_close();
                    g_why = "The call to the helper ended";
                    pn_online();
                    backoff = 0;
                    retry_at = g_frames + 5u * g_fps;
                }
            } else {
                misses = 0;
            }
            bool again = false;
            if (r == 2 && PN.start.game == P->match_id) {
                pending_until = 0;
                again = start_lost(&PN.start) || pn_start(&PN.start);
            } else if (r == 2) (void)sbc_unready();
            /* we left a game, or the start this disc was booted for did not happen: back to the Satiator menu */
            if ((r == 3 && PN.load.game == SB_PICK_LOBBY) || start_only_over(r, again)) {
                pn_back_to_menu();
                backoff = 0;
                retry_at = g_frames;
            }
        }
        if (panel_loading(&PN) && !loading_until) loading_until = g_frames + 20u * g_fps;
        if (!panel_loading(&PN)) loading_until = 0;
        else if (!before(loading_until)) {    /* the helper's load_core resets this console; it did not */
            panel_busy(&PN, 0);
            panel_message(&PN, "Online", "The disc did not load. Put it in.");
        }
        pad_line();
        if (PN.dirty) pn_show();
        if ((polled || !g_helper) && !cover_tried && !pending_until && cover_shown()) {
            cover_tried = true;             /* once: its screen is up and no helper reply is due (a poll just ended) */
            screen_cover(cover_clock, g_fps);
            if (cover_left()) {                       /* named in the footer; launch() tries once more */
                line_t l = { .n = 0 };
                ls(&l, "v" LOBBY_VERSION " CD-"); lx(&l, (uint32_t)-cover_left(), 1);
                lout(&l, g_pn_footer, 37);
            }
            next_poll = g_frames;
            pn_show();
        }
    }
}

/* said: loader.c's record in low RAM; another loader passes something else. */
int main(uint32_t said)
{
    disc_ids();
    (void)igr_keep();                       /* Aether's stub, before a launch copies the game's IP over it */
    if (said >= 0x00280000u && said < 0x00290000u && !(said & 3u) && ((const cd_said_t*)said)->magic == CD_SAID)
        g_loader_said = *(const cd_said_t*)said;
    g_fps = (TVSTAT & 0x0001) ? 50 : 60;
    {
        line_t l = { .n = 0 };
        ls(&l, "v" LOBBY_VERSION);
        lout(&l, g_pn_footer, 37);
    }
    {
        char body[7];
        (void)sb_body_id(__payload, body);      /* reads the payload, as disc_ids does: before any write to .data */
        sb_version_lines(body, LOBBY_VERSION, g_ver_full, g_ver_mid);
        screen_version(g_ver_full, g_ver_mid);
    }
    bool ok = payload_ok();                 /* finds the title */
#ifdef SB_P2LINK
    p2bus_need = adapter_ok;                /* an adapter without the disc's own file for it is not used */
#endif
    screen_live(my_title());                /* the card fades and pulses from the frame clock */
    screen_init();
    if (no_guard()) g_pn_host.exit_row = 0; /* no menu to go back to */
    panel_init(&PN, &g_pn_host);
    if (!ok) {
        panel_message(&PN, FRONT_NAME, "No payload: run mkdisc.py");
        pn_show();
        for (;;) tick_quiet();
    }
    offline_rows();
    g_pad_rule = sb_pad_rule(my_title());
    say(words(FRONT_JOINING, "Looking for the modem" ELL));
    bool on = helper_call();
    g_pad_tick = true;
    if (!on && g_helper_expected) (void)helper_call_again(4);
    panel_ui();
}
