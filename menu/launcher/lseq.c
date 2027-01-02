/* menu/launcher/lseq.c -- a launch, step by step, see lseq.h; lseqparts.h says which file has what. BSD-3-Clause. */
#include "lseqparts.h"
#include "sega_sys.h"
#include "bramtest.h"
#include "cdblk.h"
#include "cdparse.h"
#include "cwxboot.h"
#include "igr.h"
#include "igrdiag.h"
#include "jhboot.h"
#include "lcheat.h"
#include "ldesc.h"
#include "lorb.h"
#include "lorbpage.h"
#include "lvec.h"
#include "msgfmt.h"
#include "omlayout.h"
#include "relaunch.h"
#include "satiator.h"
#include "settings.h"
#include "smpcpad.h"
#include "sshoff.h"
_Static_assert(!((OM_LSEQ_RETURN | OM_LSEQ_TRIP) & OM_HO_KNOWN_FLAGS),
               "a menu's block must never carry the return flags");

#define SWAP_FRAMES 600                                 /* each half of the disc-swap wait: 10 s */
#define FRT_TIER    (*(volatile uint8_t *)0xFFFFFE10u)  /* SH7604_Hardware.txt:12775 */
#define CD_SPINS    200000u                             /* a stop that a dead read may never answer */

static om_chk_plan s_cheats;
/* the disc image's descriptor (ldesc.h; out<cur>.desc for a set) and its folder, re-entered after the swap */
static char s_desc[12] = "out.desc";
static char s_dir[256];

/* --- the machine as a disc's boot expects it ---------------------------------------------------------------------- */
static void set_sr_mask(uint32_t level)
{
    uint32_t sr;
    __asm__ volatile ("stc sr,%0" : "=r"(sr));
    sr = (sr & ~0xF0u) | ((level & 0xFu) << 4);                   /* I3-I0 = bits 7-4 */
    __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
}

void om_restore_vdp1(void)
{
    volatile uint16_t *dst = (volatile uint16_t *)OM_CT(OM_VDP1_VRAM);
    volatile uint16_t *src = (volatile uint16_t *)OM_CT(OM_LW_SNAPSHOT);
    uint32_t i;
    for (i = 0; i < OM_VDP1_BYTES / 2; i++)
        dst[i] = src[i];
}

void om_reset_interrupts(void)                                    /* caller has VBR at its entry value */
{
    uint32_t i;
    for (i = 0; i < 0x80; i++)
        SYS_SETSINT(i, 0);                                        /* upstream bios_set_sh2_interrupt(0..7F) */
    for (i = 0x40; i < 0x60; i++)
        if (i != 0x4E && i != 0x4F)                               /* ST-162-R1 p.13: not 4EH/4FH */
            SYS_SETUINT(i, 0);                                    /* upstream bios_set_scu_interrupt(40..5F) */
    SYS_CHGSCUIM(0, 0);
    SYS_CHGSCUIM(0xFFFFFFFFu, 0xFFFFFFFFu);
    FRT_TIER = 0x01;      /* init.c:35 "stop the FRT" (TIER = 0); bit 0 must be written 1 (SH7604_Hardware.txt:12925) */
}

void om_boot_handover(void)
{
    om_vec_to_entry();
    set_sr_mask(7);
}

/* before anything else, whoever jumped here: the menu (which also tries, launchj.c) or the error screen's exit A */
static void slave_off(void)
{
    char line[41];
    int rc = om_smpc_sshoff();
#ifdef OM_L1_HARNESS
    l1_slave_result(rc);
#endif
    if (!rc) return;
    om_msg_rc(line, sizeof line, "SLAVE CPU NOT STOPPED", "", rc);
    om_txt_puts(0, 3, line, 2);
}

static void stop_cd_stream(void)
{
    om_cd_spin_cap(CD_SPINS);
    (void)om_cd_stream_stop();
    om_cd_spin_cap(0);
}

/* --- the loading screen goes on ----------------------------------------------------------------------------------- */
/* a disc image's file name without folder and extension */
static void title_of(const char *image, char *out, uint32_t cap)
{
    const char *slash = strrchr(image, '/'), *dot;
    uint32_t n;
    if (slash) image = slash + 1;
    dot = strrchr(image, '.');
    n = dot && dot != image ? (uint32_t)(dot - image) : (uint32_t)strlen(image);
    if (n >= cap) n = cap - 1;
    memcpy(out, image, n);
    out[n] = 0;
}

static void screens_on(const om_handoff *h, int cwx)
{
    static char title[64];
    if (!om_lui_ok) return;
    title_of(h->image, title, sizeof title);
    om_lg_start(h, 1);
    om_ls_page("NOW LOADING", title, 0);
    om_ls_meta(0, cwx ? "Loader: CWX" : "Loader: JHL", om_lg_c.dim);
    om_ls_status("Keep the power on", om_lg_c.dim);
    if (om_lg_on) om_lg_mono(304, 208, om_lg_src(), om_lg_c.faint, 0);
    pace_hooks(om_lg_on);
    say_step(1, "s_mode(s_api)");
}

/* Before step 9 zeroes or loads over High Work RAM. A CWX launch leaves its failure page's logo and faces in VRAM
 * (lorb.h) while .lui is still here. */
static void screens_stop(int cwx)
{
    pace_hooks(0);
    om_rt_stop();
    if (!om_lg_on) return;
    if (cwx && om_lui_ok && om_orbp_stash(om_orbp_bg(OM_ORB_COMPACT)) == 0) om_orb_armed = 1;
    om_lg_stop();
}

/* --- steps 0 to 3: what the card is still needed for -------------------------------------------------------------- */
/* an older menu's request that no longer runs here */
static const char *moved_away(uint32_t flags)
{
    if (flags & OM_HO_SAVEMGR) return "Manage saves runs in the menu now";
    if (flags & OM_HO_TIDY) return "Tidy saves is not in this version";
    if (flags & OM_HO_IMPORT) return "Import runs in Manage saves now";
    if (flags & OM_HO_CHEATS) return "Cheats run in the menu now";
    return 0;
}

/* the press that was held when step 1 appeared: up to 3 fields, as a read may find no window */
static int z_held(void)
{
    int t;
    for (t = 0; t < 3; t++) {
        uint16_t pad = om_smpc_pad();
        if (om_smpc_pad_ok()) return (pad & OM_PAD_Z) != 0;
    }
    return 0;
}

static int write_descriptor(const om_handoff *h, om_lerr *e)
{
    static char line[41] = "DISC 0 OF THE SET DID NOT LOAD: NO SWAP";
    int alone, rc = om_ldesc_write(h, s_desc, s_dir, &alone);
    const char *why = cdparse_error_string ? cdparse_error_string : "Unknown error";
    if (rc) return launch_fail(e, 3, rc, "Disc load failed!", why);
    if (alone) {
        line[5] = (char)('0' + alone);
        say_notice(line, 0, 15);
    }
    return 0;
}

/* the in-game reset step 9 will arm, noted on the card while it can still be written (igrdiag.h) */
static void record_reset(const om_handoff *h)
{
    static char line[48];
    om_igrd_record(h, s_desc, s_cheats.status == OM_CHS_ARMED, gap_beat, line, sizeof line);
    if (om_lg_on) om_ls_line(3, line, om_lg_c.dim);
    else if (!g_quiet) om_txt_puts(0, 24, line, 0);
}

static int prepare(const om_handoff *h, int cwx, om_lerr *e)
{
    int rc;
    say_step(1, "s_mode(s_api)");
    if (z_held()) {
        om_text_screen();
        om_bram_selftest(0);
    }
    if ((rc = s_mode(s_api)) != 0) return launch_fail(e, 1, rc, "Satiator API mode failed", "");
    if (om_rt_on) om_rt_find_home();
    screens_on(h, cwx);
    say_step(2, "s_chdir");
    if ((rc = s_chdir(aligned_path(h->dir))) < 0) return launch_fail(e, 2, rc, "Cannot enter game folder", h->dir);
    say_step(3, "image2desc");
    if ((rc = write_descriptor(h, e)) != 0) return rc;
    if ((rc = swap_saves(h, s_dir[0] ? s_dir : h->dir, e)) != 0) return rc;
    if (om_lui_ok) om_lch_load(h, &s_cheats, 20, 13);              /* never stops the launch */
    record_reset(h);
    return 0;
}

/* --- steps 4 to 8: from the menu's machine to the disc in the drive ----------------------------------------------- */
static void reset_machine(const om_handoff *h, int no_card)
{
    satiator_cart_header_t *cart;
    say_step(4, "reset interrupts, cart hook");
    om_vec_to_entry();                                             /* SYS_SETSINT writes VBR + 4n */
    om_reset_interrupts();
    if (!no_card) {
        cart = s_find_cartridge();                                 /* main.c:169-171, API mode, before s_emulate */
        if (cart && cart->header_version >= 1) cart->install_soft_reset_hook();
    }
    om_vec_install();                                              /* back on the launcher's table */
    pace_hooks(0);                                                 /* the pacer reads: no more from here */
    if (om_lg_on) om_lg_quiet();                                   /* no SD read once the disc is being emulated */
    say_step(5, "restore VDP1 snapshot");
    if (h->flags & OM_LSEQ_RETURN)
        *(volatile uint16_t *)OM_CT(OM_VDP1_VRAM) = 0x8000u;      /* the snapshot is a game's now: an empty list */
    else
        om_restore_vdp1();
}

static int wait_for_disc(int present)
{
    int t, p;
    for (t = 0; ; t++) {
        p = om_cd_present();                                      /* < 0 (no periodic status yet) = keep waiting */
        if (p >= 0 && p == present) return 0;
        if (t > SWAP_FRAMES) return OM_CD_E_WAIT;
        om_txt_wait_vblank();
        if (om_lg_on) om_lg_pump(0);
    }
}

static int emulate_failed(om_lerr *e, int step, int rc, const char *what, const char *detail)
{
    s_emulate(aligned_path(""));
    return launch_fail(e, step, rc, what, detail);
}

static int insert_disc(const om_handoff *h, int cwx, om_lerr *e)
{
    int rc;
    say_step(6, "s_emulate");
    if ((rc = s_emulate(aligned_path(s_desc))) < 0) return emulate_failed(e, 6, rc, "s_emulate failed", "");
    say_step(7, "waiting for disc swap");
    if (wait_for_disc(0)) return emulate_failed(e, 7, OM_CD_E_WAIT, "Disc never left", "timeout 10 s");
    if (wait_for_disc(1)) return emulate_failed(e, 7, OM_CD_E_WAIT, "Disc never arrived", "timeout 10 s");
    if (h->flags & OM_LSEQ_TRIP) (void)s_chdir(aligned_path(OM_LSEQ_TRIP_DIR));    /* the menu's trip probe reads it */
    screens_stop(cwx);
    say_step(8, "s_mode(s_cdrom)");
    if ((rc = s_mode(s_cdrom)) == 0) return 0;
    s_mode(s_api);
    return emulate_failed(e, 8, rc, "CD mode switch failed", "");
}

/* --- step 9: the boot, which returns only when it failed ---------------------------------------------------------- */
/* the return to Aether: the warm entry, else the BIOS boot (relaunch.h om_ret_boot) */
static struct { const char *region; om_boot_trace *trace; int igr, changed; } s_return;

int om_warm_rc;
static void say_reset_button(const char *what, int rc) { (void)rc; say_notice(what, 0, 15); }

/* igr 0: the in-game reset is armed by the IP's security code, which this entry skips; SYS_EXECDMP's guard finds no
 * stub and resets the console */
static int return_warm(void)
{
    int rc;
    (void)om_ret_boot_resdisa(1, om_ret_resd(), om_smpc_cmd_b, say_reset_button);
    om_cwx_warm = 1;
    om_cd_watch(1);
    rc = om_cwx_boot(s_return.trace, 0, 0);
    s_return.changed = om_cd_changed();
    if (!om_warm_rc) om_warm_rc = rc;
    om_cd_watch(0);
    om_cwx_warm = 0;
    if (OM_IGR_STAGE_COLOURS) say_notice(om_cwx_boot_strerror(rc), "the BIOS boot instead", 15);
    return rc;
}
static int disc_back(void) { return s_return.changed && wait_for_disc(1) == 0; }
static int return_by_bios(void)
{
    int rc;
    om_txt_display(0);
    rc = om_boot_disc(s_return.region, s_return.trace, s_return.igr, 0, 1);
    set_sr_mask(15);
    om_vec_install();
    return rc;
}

/* *cwx: whose trace and words tell of a failure */
static int boot(const om_handoff *h, const char *region, int igr, int *cwx)
{
    static const om_ret_boot_ops ops = { return_warm, stop_cd_stream, disc_back, return_by_bios };
    om_boot_trace trace;
    om_chk_plan *cheats = s_cheats.status == OM_CHS_ARMED ? &s_cheats : 0;
    int is_return = (h->flags & OM_LSEQ_RETURN) != 0;
    if (!*cwx) return om_boot_disc(region, &trace, igr, cheats, is_return);
    if (!is_return) return om_cwx_boot(&trace, igr, cheats);
    *cwx = 0;                                                      /* the BIOS boot is tried last */
    s_return.region = region;
    s_return.trace = &trace;
    s_return.igr = igr;
    return om_ret_boot(&ops);
}

int om_run_launch(const om_handoff *h, om_lerr *e)
{
    const char *region = om_region_string(h->area_code), *moved = moved_away(h->flags);
    uint8_t area = h->area_code;
    int rc, no_card = (h->flags & OM_HO_TEST_NO_SATIATOR) != 0, igr = h->igr != 0, cwx = h->loader == OM_LDR_CWX;
#ifdef OM_L1_HARNESS
    int l1_fail9 = no_card && (h->flags & OM_HO_TEST_FAIL9);
#endif
    memset(e, 0, sizeof *e);
    g_quiet = !OM_IGR_STAGE_COLOURS && (h->flags & OM_LSEQ_RETURN) != 0;
    om_orb_armed = 0;
#ifdef OM_L1_HARNESS
    om_l1g_pre();
#endif
    slave_off();
    if (moved) return launch_fail(e, 0, OM_E_FIELD, moved, "copy Aether's files again");
    if (!region) return launch_fail(e, 0, area, "Unknown SMPC area code", "see HWF-15");
#ifdef OM_L1_HARNESS
    if (h->flags & OM_HO_TEST_BRAM) {
        say_step(1, "BRAM self-test (L1)");
        om_bram_selftest(1);
    }
    if (no_card && l1_film_in_memory()) {
        screens_on(h, cwx);
        l1_show_swap();
    }
    if (no_card) l1_plan_cheats(cwx, &s_cheats);
#endif
    if (!no_card && (rc = prepare(h, cwx, e)) != 0) return rc;
    reset_machine(h, no_card);
    if (!no_card && (rc = insert_disc(h, cwx, e)) != 0) return rc;
#ifdef OM_L1_HARNESS
    om_l1g_halt();
#endif
    screens_stop(cwx);
    om_lui_ok = 0;                                                 /* .lui is gone from here on (lgfx.h) */
    say_step(9, cwx ? "boot (CWX)" : "boot (JHL)");
    om_igr_set_area(area);                                         /* the in-game reset's return (igr.h) */
    if (!om_lg_used && !g_quiet)                                   /* else the eye's last frame stays up */
        om_txt_puts(0, 13, igr ? "IN GAME RESET: ON" : "IN GAME RESET: OFF", igr ? 1 : 0);
    if (!cwx) om_txt_display(0);
#ifdef OM_L1_HARNESS
    if (l1_fail9) rc = l1_fail_step9(&e->trace);
    else
#endif
    rc = boot(h, region, igr, &cwx);
    set_sr_mask(15);                                               /* back to the launcher's state (all masked) */
    om_vec_install();
    om_txt_display(1);
    if (!no_card) {
        stop_cd_stream();                                          /* before the API switch (relaunch.c) */
        s_mode(s_api);
        s_emulate(aligned_path(""));
    }
#ifdef OM_L1_HARNESS
    if (!l1_fail9)
#endif
    e->trace = cwx ? om_cwx_last() : om_boot_last();
    return launch_fail(e, 9, rc, "Boot failed!", cwx ? om_cwx_boot_strerror(rc) : om_boot_strerror(rc));
}
