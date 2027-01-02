/* menu/launcher/lmain.c -- LAUNCHER.BIN main. BSD-3-Clause. */
#include <string.h>
#include "sega_sys.h"
#include "jhboot.h"
#include "handoff.h"
#include "lseq.h"
#include "lvec.h"
#include "msgfmt.h"
#include "omlayout.h"
#include "padgest.h"
#include "relaunch.h"
#include "satiator.h"
#include "cdblk.h"
#include "lgap.h"
#include "settings.h"
#include "smpcpad.h"
#include "smpcwait.h"
#include "vdp2txt.h"
#include "lgfx.h"
#include "lscreen.h"
#include "lseqparts.h"
#include "lorb.h"
#include "igr.h"
#include "igrdiag.h"
#include "chkai.h"

void om_hop_to_official(void);

static uint8_t s_area = 4;            /* exit A's region when the hand-off block was rejected (USA/CANADA) */

static void hex(char *o, uint32_t v, int digits)
{
    while (digits--)
        *o++ = "0123456789ABCDEF"[(v >> (4 * digits)) & 15u];
}

static void txt_row(int row, const char *l) { om_txt_puts(0, row, l, 0); }
static void show_boot_trace(const om_boot_trace *t, void (*put)(int row, const char *l))
{
    char l[41];
    int i;
    for (i = 0; i < 32; i++) {                                  /* row 20: the 32 header bytes as text */
        uint8_t c = t->head[i];
        l[i] = (char)(c >= 0x20 && c < 0x7F ? c : '.');
    }
    l[32] = 0;
    put(20, l);
    for (i = 0; i < 16; i++) hex(l + 2 * i, t->head[i], 2);    /* row 21: the first 16 as hex */
    l[32] = 0;
    put(21, l);
    memset(l, ' ', 40);                                         /* row 22: init rcs, auth rc/status, read, put */
    for (i = 0; i < 4; i++) hex(l + 3 * i, (uint32_t)t->init_rc[i], 2);
    hex(l + 12, (uint32_t)t->auth_rc, 2);  hex(l + 15, t->auth_status, 4);
    hex(l + 20, (uint32_t)t->read_rc, 4);  hex(l + 25, (uint32_t)t->put_rc, 4);
    l[40] = 0;
    put(22, l);
    memset(l, ' ', 40);                                         /* row 23: BIOS rc, loops, HIRQ before/after, CD status */
    hex(l, (uint32_t)t->boot_rc, 8); hex(l + 9, (uint32_t)t->loops, 4);
    hex(l + 14, t->hirq_in, 4); hex(l + 19, t->hirq, 4); hex(l + 24, t->peri, 4);
    l[28] = 0;
    put(23, l);
    if (t->boot_rc == OM_CD_E_SECTORS && !t->cdc) {
        /* row 26 (CWX, a read timed out): "N <most sectors seen> S <Get CD Status rc> <status> <FAD>" -- status
         * low nibble 0 BUSY, 1 PAUSE, 2 STANDBY, 3 PLAY, 4 SEEK, 6 OPEN, 7 NODISC (SEGA_CDC.H CdcStatus) */
        memset(l, ' ', 40);
        l[0] = 'N'; hex(l + 2, (uint32_t)t->rd_max, 4);
        l[7] = 'S'; hex(l + 9, (uint32_t)t->rd_cur_rc, 2); hex(l + 12, t->rd_status, 2); hex(l + 15, (uint32_t)t->rd_fad, 6);
        l[21] = 0;
        put(26, l);
        return;
    }
    if (!t->cdc)
        return;
    for (i = 0; i < 2; i++) {
        const uint16_t *r = i ? t->cd_post : t->cd_pre;
        int k;
        memset(l, ' ', 40);
        l[0] = i ? 'E' : 'C';
        if (i) hex(l + 2, t->ehst_max, 6);
        l[9] = i ? 'A' : 'B';
        for (k = 0; k < 5; k++) hex(l + 11 + 5 * k, r[k], 4);
        l[35] = 0;
        if (!i) {                                               /* the code, in decimal, from column 2 */
            int32_t v = t->cdc < 0 ? -t->cdc : t->cdc, n = 0;
            char d[8];
            do { d[n++] = (char)('0' + v % 10); v /= 10; } while (v && n < 6);
            k = 2;
            if (t->cdc < 0) l[k++] = '-';
            while (n) l[k++] = d[--n];
        }
        put(26 + i, l);
    }
}

/* the error page on the loading screen's look while its screens are up (any step before 9); else the text screen,
 * with the step-9 boot trace */
static void step_rc(char *o, const om_lerr *e)
{   /* "Step 9  ·  rc -43" */
    int n = e->step, rc = e->rc;
    memcpy(o, "Step ", 5); o += 5;
    if (n >= 10) *o++ = (char)('0' + n / 10 % 10);
    *o++ = (char)('0' + (n < 0 ? 0 : n % 10));
    strcpy(o, "  \xC2\xB7  rc ");
    o += strlen(o);
    if (rc < 0) { *o++ = '-'; rc = -rc; }
    {
        char d[12];
        int k = 0;
        do { d[k++] = (char)('0' + rc % 10); rc /= 10; } while (rc);
        while (k) *o++ = d[--k];
        *o = 0;
    }
}
static void show_error_lg(const om_lerr *e)
{
    char l[48];
    om_ls_page("LAUNCH FAILED", e->what ? e->what : "", 0);
    om_ls_meta(0, e->detail ? e->detail : "", om_lg_c.dim);
    step_rc(l, e);
    om_ls_meta(1, l, om_lg_c.dim);
    om_ls_line(0, "A: re-launch Aether", om_lg_c.txt);
    om_ls_line(1, "B or C: reset the console", om_lg_c.txt);
    om_ls_line(2, e->hint[0], om_lg_c.err);
    om_ls_line(3, e->hint[1], om_lg_c.err);
}

/* A CWX launch that failed at or after step 9 (High Work RAM, .lui with it, is gone): the orbiting logo
 * over the eye's last frame, from the VRAM stash (lorb.h), the message, then every trace row in the 8x8 font */
static uint8_t s_orb;
static void orb_row(int row, const char *l) { om_orb_mono(16, 130 + 9 * (row < 26 ? row - 20 : row - 22), l, om_lg_c.dim); }
static void show_error_orb(const om_lerr *e)
{
    char l[48];
    s_orb = 1;
    om_orb_scene(OM_ORB_COMPACT, om_orb_stash_bg());
    om_orb_text(om_orb_face(OM_ORB_LABEL), 16, 303, 80, "LAUNCH FAILED", om_lg_c.err, OM_ORB_CENTER | OM_ORB_TRACK);
    om_orb_text(om_orb_face(OM_ORB_ITEM), 16, 303, 97, e->what ? e->what : "", om_lg_c.txt, OM_ORB_CENTER);
    om_orb_text(om_orb_face(OM_ORB_SMALL), 16, 303, 110, e->detail ? e->detail : "", om_lg_c.dim, OM_ORB_CENTER);
    step_rc(l, e);
    om_orb_text(om_orb_face(OM_ORB_SMALL), 16, 303, 122, l, om_lg_c.dim, OM_ORB_CENTER);
    show_boot_trace(e->trace ? e->trace : om_boot_last(), orb_row);
    om_orb_text(om_orb_face(OM_ORB_SMALL), 16, 303, 198, "A: re-launch Aether  \xC2\xB7  B or C: reset the console",
                om_lg_c.txt, OM_ORB_CENTER);
}

static void text_screen(void)
{
    om_text_screen();
    s_orb = 0;
}

static void say(const char *s, int pal)
{   /* the error screen's message line: row 26, or the screens' status line */
    if (s_orb) {
        om_orb_text(om_orb_face(OM_ORB_SMALL), 16, 303, 212, s, pal == 2 ? om_lg_c.err : om_lg_c.txt,
                    OM_ORB_CENTER | OM_ORB_SOLID);
        return;
    }
    if (om_lg_on && om_lui_ok) {
        om_ls_status(s, pal == 2 ? om_lg_c.err : om_lg_c.txt);
        return;
    }
    if (om_rt_on) {
        om_rt_notice(s, "");
        return;
    }
    text_screen();
    om_txt_puts(0, 26, "                                        ", 0);
    om_txt_puts(0, 26, s, pal);
}

static void show_error(const om_lerr *e)
{
    int y;
    if (om_lg_on && om_lui_ok && e->step < 9) {
        show_error_lg(e);
        return;
    }
    if (e->step >= 9 && om_orb_armed && om_lg_used && om_orb_stash_ok()) {   /* a CWX launch's stash, intact */
        show_error_orb(e);
        return;
    }
    text_screen();
    for (y = 16; y < 28; y++)
        om_txt_puts(0, y, "                                        ", 0);
    om_txt_puts(0, 16, "LAUNCH FAILED at step", 2);
    om_txt_putn(22, 16, e->step, 2);
    om_txt_puts(0, 17, e->what ? e->what : "", 2);
    om_txt_puts(0, 18, e->detail ? e->detail : "", 0);
    om_txt_puts(0, 19, "rc", 0);
    om_txt_putn(3, 19, e->rc, 0);
    if (e->step == 9)
        show_boot_trace(e->trace ? e->trace : om_boot_last(), txt_row);
    if (e->hint[0]) {
        om_txt_puts(0, 21, e->hint[0], 1);
        om_txt_puts(0, 22, e->hint[1], 1);
    }
    om_txt_puts(0, 24, "A: re-launch Aether", 1);
    om_txt_puts(0, 25, "B or C: reset console", 1);
}

static int file_exists(const char *path)
{
    static uint32_t name[76], st[76];
    int i;
    for (i = 0; path[i] && i < 255; i++) ((char *)name)[i] = path[i];
    ((char *)name)[i] = 0;
    return s_stat((const char *)name, (s_stat_t *)st, (int)sizeof st - 4) >= 0;
}

/* exit A's ops (relaunch.h) */
static om_lerr *s_rl_err;
static void rl_cd_stop(void) { om_cd_spin_cap(200000u); om_cd_stream_stop(); om_cd_spin_cap(0); }
static int rl_mode(void) { return s_mode(s_api); }
static const char s_empty[4] __attribute__((aligned(4))) = "", s_root[4] __attribute__((aligned(4))) = "/";
static int rl_emu_off(void) { return s_emulate(s_empty); }    /* 4-aligned, as buffer_xfer wants */
static int rl_chdir(void) { return s_chdir(s_root); }
#ifndef OM_RET_WARM
#define OM_RET_WARM 1
#endif
static om_handoff s_menu;                                     /* the menu disc's block: exit A's way back */
static uint32_t s_rl_flags;                                   /* OM_LSEQ_RETURN / _TRIP after an in-game reset */
static char s_ret_from[16];                                   /* the console's clock as the return began */
static void note_failure(int rc)
{   /* before the console reset: what ran out (igrdiag.h). A card that did not answer is not asked again: 28 s */
    static char line[64], now[16];
    if (rc == SAT_ETIMEDOUT || s_diag.tmo) return;
    om_smpc_rtc(now);
    om_igrd_note(line, om_igrd_failed(line, sizeof line, s_rl_err->step, rc, om_warm_rc, s_ret_from, now), om_lgap);
}
static int rl_run(const char *image)
{
    static char dir[16];
    om_launch_opts o;
    int rc;
    memset(&o, 0, sizeof o);
    /* OM_RET_WARM: the return enters the menu disc past its licence screen (lseq.c, which falls back to the BIOS boot) */
    o.loader = (OM_RET_WARM && (s_rl_flags & OM_LSEQ_RETURN)) ? OM_LDR_CWX : OM_LDR_JHL;
    o.igr = 1;
    image = om_rl_split(image, dir, sizeof dir);
    om_handoff_fill2(&s_menu, dir, image, s_area, s_rl_flags, &o);
    rc = om_run_launch(&s_menu, s_rl_err);                      /* returns only on failure */
    if (s_rl_flags & OM_LSEQ_RETURN) note_failure(rc);
    return rc;
}
static void rl_say(const char *what, int rc)
{
    char line[41];
    int f;
    if (!rc && !OM_IGR_STAGE_COLOURS && (s_rl_flags & OM_LSEQ_RETURN)) return;         /* the return's screen stays quiet unless something failed */
    om_msg_rc(line, sizeof line, what, "", rc);
    say(rc ? line : what, rc ? 2 : 0);
    if (rc)
        for (f = 0; f < 90; f++) om_lgap();                   /* ~1.5 s to read it before the reset */
}

void om_fail_screen(const om_lerr *first)
{
    static om_lerr e;
    uint16_t prev = 0xFFFFu;          /* a button already held when the screen appears is not a press */
    int shown = 0, why;
    char line[41];
    om_cgest cg;
    e = *first;
    show_error(&e);
    om_cgest_init(&cg, 0xFFFFu);      /* C: alone, on release (padgest.h); held at entry is not a press */
    for (;;) {
        uint16_t p, newly;
        p = om_smpc_pad();          /* waits for the INTBACK window: one read per field (smpcwait.h) */
        if (om_lg_on && om_lui_ok) om_lg_pump(1);
        if (s_orb) om_orb_tick();
        if (om_smpc_pad_fallback(&why)) {                         /* say why A/B may not answer */
            om_msg_rc(line, sizeof line, "PAD: NO DATA", "", why);
            say(line, 2);
            shown = 1;
        } else if (shown) {
            say("", 0);
            shown = 0;
        }
        newly = (uint16_t)(p & ~prev);
        prev = p;
        if (om_smpc_pad_ok() && om_cgest_step(&cg, p, OM_PAD_C)) {  /* real reads only: also SYSRES's window */
            int rrc;
            say("resetting the console...", 0);
            rrc = om_smpc_sysres();                               /* the SCSP was silenced at the hand-off */
            om_msg_rc(line, sizeof line, "RESET CONSOLE FAILED", "", rrc);
            say(line, 2);                             /* stays: `shown` is the PAD line's own flag */
            continue;
        }
        if (newly & OM_PAD_A) {                                   /* relaunch.c: checked, bounded, else SYSRES */
            static const om_relaunch_ops ops = { rl_cd_stop, rl_mode, rl_emu_off, rl_chdir, file_exists, rl_run,
                                                 om_smpc_sysres, rl_say };
            int rrc;
            s_rl_err = &e;
            text_screen();                                        /* the relaunch's own steps start from text */
            rrc = om_relaunch(&ops);                              /* returns only if SYSRES failed */
            show_error(&e);
            om_msg_rc(line, sizeof line, "RESET CONSOLE FAILED", "", rrc);
            say(line, 2);
        }
        if (newly & OM_PAD_B) {                                   /* the hop to the official menu fails on FW163 */
            int rrc;
            say("resetting the console...", 0);
            rrc = om_smpc_sysres();
            om_msg_rc(line, sizeof line, "RESET CONSOLE FAILED", "", rrc);
            say(line, 2);
        }
    }
}

/* the in-game reset's return (igrstub.c, no SYSRES: the NetLink call stays up): Aether launched as exit A does */
static int ret_sndoff(void) { (void)om_smpc_pad(); return om_smpc_cmd_b(0x07); }   /* SNDOFF, in the INTBACK window */
static int ret_sysres(void) { (void)om_smpc_pad(); return om_smpc_sysres(); }
/* RESENAB (the power-on default is RESDISA, SMPC_Manual.txt:1354-1375), in the INTBACK window: Reset then reaches the
 * error screen. Undone just before the BIOS hand-off if Reset was off (relaunch.h om_ret_boot_resdisa) */
static int ret_resenab(void) { (void)om_smpc_pad(); return om_smpc_cmd_b(OM_SMPC_RESENAB); }
/* A 704/352-mode game leaves the SMPC clock at 28 MHz and the BIOS boot zeroes SYS_GETSYSCK, so slInitSystem leaves
 * it and the 320 mode shakes. Changed only through the boot ROM (ST-169-R1 p.31: never CKCHG320 directly) */
static uint16_t ret_tvstat(void *ctx) { (void)ctx; return *(volatile uint16_t *)0x25F80004u; }   /* TVSTAT */
static int ret_clock(void)
{
    if (!om_ret_clk_ok(*(volatile uint32_t *)0x06000320u, *(volatile uint32_t *)0x06000328u,
                       *(volatile uint32_t *)0x0600032Cu))
        return OM_RET_CLK_E_VEC;
    (void)om_intback_wait(ret_tvstat, 0);                     /* 300 us after V-BLANK-IN (ST-169-R1 p.28); the ROM
                                                                 routine only polls SF */
    /* resets VDP1/VDP2/SCU/SCSP and the slave SH-2, keeps Work RAM and the CD block; the stub left SR masked */
    SYS_CHGSYSCK(0);                                          /* 320 mode: >= 100 ms */
    om_vec_install();
    *(volatile uint32_t *)0x25FE00A0u = 0xBFFFu;              /* SCU IMS: every source masked, as the stub left it */
    *(volatile uint32_t *)0x25FE00A4u = 0;                    /* IST: none pending */
    return 0;
}
static void ret_screen(void)
{
    om_lui_ok = 0;                                            /* no loading screen to go on with */
    if (OM_IGR_STAGE_COLOURS) {
        om_txt_init();
        om_txt_puts(0, 0, OM_RET_WARM ? "RETURN, DIAGNOSTIC KIT: WARM ENTRY" : "RETURN, DIAGNOSTIC KIT: BIOS BOOT", 1);
    } else {
        om_rt_start();                                        /* its line comes with the card (prepare, lseq.c) */
    }
    om_smpc_pad_init();                                       /* calibrated on the 320-mode clock */
    om_smpc_rtc(s_ret_from);
}
static void __attribute__((noreturn)) ret_run(uint8_t area, om_lerr *e)
{
    static const om_return_ops ops = { ret_clock, ret_screen, ret_sndoff, rl_cd_stop, file_exists, rl_run, ret_sysres,
                                       rl_say, ret_resenab, om_smpc_resd };
    const volatile uint32_t *g = (const volatile uint32_t *)OM_CHK_GUARD_HOME;   /* read before step 4's SYS_SETSINT */
    s_area = area;
    s_rl_flags = OM_LSEQ_RETURN;
    if (g[0] == OM_RET_GUARD0 && om_ret_trip(g[0], g[0x3C / 4], *(const volatile uint16_t *)g[0x48 / 4]))
        s_rl_flags |= OM_LSEQ_TRIP;
    s_rl_err = e;
    (void)om_return(&ops);                                    /* returns only if SYSRES failed: the error screen */
    om_fail_screen(e);
}

void lmain(void)
{
    const om_handoff *h = (const om_handoff *)OM_CT(OM_LW_HANDOFF);
    om_lerr e = { 0, 0, 0, 0, 0 };
    uint8_t area;
    int rc;
    int ret = om_ret_take((volatile uint32_t *)OM_CT(OM_IGR_RET_MARK), &area);
    om_vec_install();
    if (ret)
        ret_run(area, &e);
    if (om_handoff_check(h) || (h->flags & (OM_HO_TEST_NO_SATIATOR | OM_HO_TEST_ERRSCREEN)))
        om_txt_init();
    om_smpc_pad_init();                                            /* display on: calibrate polls/line */
    om_txt_puts(0, 0, "Aether LAUNCHER", 0);
    if ((rc = om_handoff_check(h)) != 0) {
        e.rc = rc; e.what = "Hand-off block rejected"; e.detail = "menu and launcher disagree";
        if (rc == OM_E_VERSION) {                                 /* a stale menu image or LAUNCHER.BIN */
            e.what = "LAUNCHER.BIN AND MENU VERSIONS DIFFER";
            e.detail = "COPY BOTH (MENU IMAGE + LAUNCHER.BIN)";
        }
    } else {
        s_area = h->area_code;
        om_txt_puts(0, 1, h->dir, 1);
        om_txt_puts(0, 2, h->image, 1);
        if (h->flags & OM_HO_TEST_ERRSCREEN) {
            e.what = "TEST: error screen (L1 harness)"; e.detail = h->image;
        } else
            om_run_launch(h, &e);
    }
    om_fail_screen(&e);
}
