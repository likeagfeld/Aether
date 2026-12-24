/* menu/host-tests/test_relaunch.c -- the error screen's exit A (menu/launcher/relaunch.c) over fake Satiator ops.
 * Hardware 2026-11-24 (NiGHTS, CWX read -43): exit A sat on "re-launching VibeMenu..." for a long time, then showed
 * "LAUNCH FAILED at step 2 / Cannot enter game folder / rc -20". s_mode(s_api)'s result was ignored and libsatiator
 * caches the mode, so step 1 "passed" without a handshake and s_chdir was the first real command: it timed out.
 * The rule: leave CD mode (s_mode(s_api), retried), stop the emulation, chdir "/", then launch -- every result
 * checked -- and on any failure a console reset (SYSRES), whose Satiator menu then autoboots autoboot.iso.
 * BSD-3-Clause. */
#include "th.h"
#include "../launcher/relaunch.c"

#define SAT_ETIMEDOUT (-20)

static char trace[256];
static int mode_rc[8], n_mode, emu_rc, chdir_rc, run_rc, sysres_rc, has_iso, has_alt;
static const char *ran_image;

static void add(const char *s) { strncat(trace, s, sizeof trace - strlen(trace) - 1); }
static void f_cd_stop(void) { add("S"); }
static int f_mode(void) { add("M"); return mode_rc[n_mode < 8 ? n_mode++ : 7]; }
static int f_emu(void) { add("E"); return emu_rc; }
static int f_chdir(void) { add("C"); return chdir_rc; }
/* has_iso: /autoboot.iso; has_alt: /aether/Aether.iso (Aether launched from another menu, menuimg.h) */
static int f_exists(const char *p)
{
    return (has_iso && !strcmp(p, "/autoboot.iso")) || (has_alt && !strcmp(p, "/aether/Aether.iso"));
}
/* the launch's boot hand-off (jhboot.c boot_disc, just before om_boot_handover): run_ret is what om_run_launch passes,
 * (h->flags & OM_LSEQ_RETURN) != 0 -- set by ret_run for the return's launch, 0 for every other launch -- and the mode
 * the return read first (om_ret_resd): the Reset button put back as it was, RESDISA only when it was off */
static int run_ret, resdisa_rc, n_resdisa, said_resdisa;
static uint8_t resdisa_cmd;
static int f_cmd_b(uint8_t cmd) { add("D"); resdisa_cmd = cmd; n_resdisa++; return resdisa_rc; }
static void f_bsay(const char *w, int rc) { (void)w; if (rc && rc == resdisa_rc) said_resdisa++; }
static int f_run(const char *image)
{
    add("L");
    ran_image = image;
    (void)om_ret_boot_resdisa(run_ret, om_ret_resd(), f_cmd_b, f_bsay);
    return run_rc;
}
static int f_sysres(void) { add("R"); return sysres_rc; }
static void f_say(const char *w, int rc) { (void)w; (void)rc; }

static const om_relaunch_ops ops = { f_cd_stop, f_mode, f_emu, f_chdir, f_exists, f_run, f_sysres, f_say };

/* the in-game reset's return (om_return): no Satiator command of its own -- the stub left API mode, the emulation
 * stopped and "/" untouched -- SNDOFF, the CD stopped (HWF-56: play stopped before the API switch the launch makes;
 * R11 #20 2026-12-11), then the menu disc's launch, SYSRES only if that fails */
static int sndoff_rc;
static int f_sndoff(void) { add("O"); return sndoff_rc; }
/* 2026-12-11 (shaking screen after a 704-wide game's return): the game left the SMPC clock in 352 mode and the BIOS boot
 * of autoboot.iso resets SYS_GETSYSCK to 0, so slInitSystem skips SYS_CHGSYSCK. The return changes the clock to 320
 * FIRST -- the change resets VDP1/VDP2/SCU/SCSP (ST-169-R1 p.31) -- then draws its text screen; nothing is said before */
static int clock_rc, screen_up, say_before_screen, said_clock_rc;
/* R11 #20 2026-12-12 (proposal C): the Reset button raises no NMI on a return (RESDISA, the SMPC's power-on default), so a
 * hang showed nothing. RESENAB right after the screen and again just before the menu disc's launch; a failure is said and
 * the return goes on */
static int resenab_rc, said_resenab_rc;
static int f_resenab(void) { add("N"); return resenab_rc; }
/* review 2026-12-13 (restore, don't force): the Reset button's mode read FIRST (om_smpc_resd: 0 on, 1 off, < 0 not
 * read), before the clock change (SYS_CHGSYSCK's US entry 0x060006B0 issues RESENAB, universal-cheat-engine.md:152)
 * and before C's RESENAB; Reset was on before C on Mednafen (HWF-72 "RESET WAS ON") */
static int resd_rc, said_resd_rc;
static int f_resd(void) { add("Q"); return resd_rc; }
static int f_clock(void) { add("K"); return clock_rc; }
static void f_screen(void) { add("T"); screen_up = 1; }
static void f_rsay(const char *w, int rc)
{
    (void)w;
    if (!screen_up) say_before_screen++;
    if (rc && rc == clock_rc) said_clock_rc++;
    if (rc && rc == resenab_rc) said_resenab_rc++;
    if (rc && rc == resd_rc) said_resd_rc++;
}
static const om_return_ops rops = { f_clock, f_screen, f_sndoff, f_cd_stop, f_exists, f_run, f_sysres, f_rsay, f_resenab,
                                    f_resd };

static void reset(void)
{
    trace[0] = 0;
    clock_rc = screen_up = say_before_screen = said_clock_rc = 0;
    resenab_rc = said_resenab_rc = 0;
    resd_rc = said_resd_rc = 0;                    /* Reset on (HWF-72) */
    memset(mode_rc, 0, sizeof mode_rc);
    n_mode = emu_rc = chdir_rc = 0;
    run_ret = resdisa_rc = n_resdisa = said_resdisa = 0;
    resdisa_cmd = 0;
    run_rc = -1;                                   /* om_run_launch returns only on failure */
    sysres_rc = -99;                               /* SYSRES returns only on failure */
    has_iso = 1;
    has_alt = 0;
    ran_image = NULL;
}

/* the return's boot (om_ret_boot, lseq.c's ops): the warm entry comes back only when it failed */
static int f_warm(void) { add("W"); return -95; }
static int f_bios(void) { add("B"); return -7; }
static const om_ret_boot_ops bops = { f_warm, f_cd_stop, f_bios };

int main(void)
{
    int rc;

    reset();
    rc = om_ret_boot(&bops);
    CHECK_STR(trace, "WSB");                       /* the failed read's play stopped before the BIOS boot */
    CHECK_INT(rc, -7);                             /* the last boot's failure is the one shown */

    /* the user's case: API mode "succeeds" (cached), chdir times out -> a console reset, not the menu launch */
    reset();
    chdir_rc = SAT_ETIMEDOUT;
    rc = om_relaunch(&ops);
    CHECK_STR(trace, "SMECR");
    CHECK_INT(rc, -99);

    /* s_mode(s_api) fails twice, then answers: retried, then the rest */
    reset();
    mode_rc[0] = -1; mode_rc[1] = -1; mode_rc[2] = 0;
    run_rc = -5;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMMMECLR");                  /* the menu launch failed too: reset */

    /* every attempt fails: reset, no SD command after the mode switch */
    reset();
    mode_rc[0] = mode_rc[1] = mode_rc[2] = mode_rc[3] = -1;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMMMR");

    /* a timeout is not retried: each costs SAT_HIRQ_WAIT_CAP polls, ~28 s per wait on the console (HWF-54) */
    reset();
    mode_rc[0] = SAT_ETIMEDOUT;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMR");

    /* s_emulate("") fails: reset */
    reset();
    emu_rc = SAT_ETIMEDOUT;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMER");

    /* hardware 2026-11-25: FW163 answers s_emulate("") with -6 (FR_INVALID_NAME) and the emulation still ends -- go on to
     * "/" and the menu disc, as the IGR stub does; it used to reset with "EMULATION STOP FAILED rc -6" */
    reset();
    emu_rc = -6;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMECLR");
    CHECK_STR(ran_image, "autoboot.iso");

    /* all fine: the menu disc in "/" (the .iso if present, else the .cue); its launch returns only on failure */
    reset();
    om_relaunch(&ops);
    CHECK_STR(trace, "SMECLR");
    CHECK_STR(ran_image, "autoboot.iso");
    reset();
    has_iso = 0;
    om_relaunch(&ops);
    CHECK_STR(ran_image, "autoboot.cue");

    /* hardware 2026-12-17 (Kai at /autoboot.iso, Aether at /aether/Aether.iso): exit A and the return went to Kai. Aether's
     * own image first wherever /autoboot.iso is another menu's; neither: the .cue, then the reset, as before */
    reset();
    has_alt = 1;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMECLR");
    CHECK_STR(ran_image, "aether/Aether.iso");
    reset();
    has_alt = 1; has_iso = 0;
    om_relaunch(&ops);
    CHECK_STR(ran_image, "aether/Aether.iso");
    reset();
    has_alt = 0; has_iso = 0;
    om_relaunch(&ops);
    CHECK_STR(trace, "SMECLR");
    CHECK_STR(ran_image, "autoboot.cue");
    reset();
    run_ret = 1;
    has_alt = 1;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");
    CHECK_STR(ran_image, "aether/Aether.iso");
    CHECK_INT(rc, -99);
    reset();
    run_ret = 1;
    has_alt = 1; has_iso = 0;
    om_return(&rops);
    CHECK_STR(ran_image, "aether/Aether.iso");
    reset();
    run_ret = 1;
    has_iso = 0;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");
    CHECK_STR(ran_image, "autoboot.cue");
    CHECK_INT(rc, -99);

    {   /* lmain.c rl_run: the image's folder and file for the launch */
        char d[16];
        CHECK_STR(om_rl_split("aether/Aether.iso", d, sizeof d), "Aether.iso");
        CHECK_STR(d, "/aether");
        CHECK_STR(om_rl_split("autoboot.iso", d, sizeof d), "autoboot.iso");
        CHECK_STR(d, "/");
        CHECK_STR(om_rl_split("autoboot.cue", d, sizeof d), "autoboot.cue");
        CHECK_STR(d, "/");
        CHECK_STR(om_rl_split("aether/Aether.iso", d, 8), "Aether.iso");             /* "/aether" + NUL: just fits */
        CHECK_STR(d, "/aether");
        CHECK_STR(om_rl_split("aether/Aether.iso", d, 7), "aether/Aether.iso");      /* too long: whole, in "/" */
        CHECK_STR(d, "/");
    }

    /* the return: the clock to 320 mode, the text screen, SNDOFF, the menu disc (iso, else cue), SYSRES only when its
     * launch came back (a failure) */
    reset();
    run_ret = 1;
    sndoff_rc = 0;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");                 /* the mode read, RESENAB twice; Reset was on: left on */
    CHECK_INT(n_resdisa, 0);
    CHECK_INT(said_resdisa, 0);
    CHECK_INT(say_before_screen, 0);
    CHECK_STR(ran_image, "autoboot.iso");
    CHECK_INT(rc, -99);
    reset();
    run_ret = 1;
    has_iso = 0;
    sndoff_rc = -63;                               /* the SMPC busy: said, and the launch goes on */
    om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");
    CHECK_INT(say_before_screen, 0);
    CHECK_STR(ran_image, "autoboot.cue");
    /* the clock not changed (the BIOS slots refused): said once the screen is up, and the return goes on */
    reset();
    run_ret = 1;
    clock_rc = OM_RET_CLK_E_VEC;
    om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");
    CHECK_INT(say_before_screen, 0);
    CHECK_INT(said_clock_rc, 1);
    /* the SMPC busy at RESENAB (OM_SMPC_E_BUSY): said both times, and the return goes on to the launch */
    reset();
    sndoff_rc = 0;
    run_ret = 1;
    resenab_rc = -63;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");
    CHECK_INT(said_resenab_rc, 2);
    CHECK_INT(say_before_screen, 0);
    CHECK_INT(rc, -99);
    /* Reset was off before the return: RESDISA once (0x1A) at the boot hand-off, nothing said */
    reset();
    run_ret = 1;
    resd_rc = 1;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLDR");
    CHECK_INT(n_resdisa, 1);
    CHECK_INT(resdisa_cmd, 0x1A);
    CHECK_INT(said_resdisa, 0);
    CHECK_INT(rc, -99);
    /* the mode not read (the SMPC busy): Reset left on (C's state), nothing said about the read, no RESDISA */
    reset();
    run_ret = 1;
    resd_rc = -77;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLR");
    CHECK_INT(n_resdisa, 0);
    CHECK_INT(said_resd_rc, 0);
    CHECK_INT(said_resdisa, 0);
    CHECK_INT(rc, -99);
    /* RESDISA refused (the SMPC busy, OM_SMPC_E_BUSY): said once, and the boot goes on (the launch's own result) */
    reset();
    run_ret = 1;
    resd_rc = 1;
    resdisa_rc = -63;
    rc = om_return(&rops);
    CHECK_STR(trace, "QKTNOSNLDR");
    CHECK_INT(n_resdisa, 1);
    CHECK_INT(said_resdisa, 1);
    CHECK_INT(rc, -99);
    CHECK_INT(om_ret_boot_resdisa(1, 1, f_cmd_b, f_bsay), -63);
    /* exit A after a failed launch is not a return from a game: no clock change, no RESENAB, no RESDISA there */
    reset();
    om_relaunch(&ops);
    CHECK(strchr(trace, 'K') == NULL);
    CHECK(strchr(trace, 'N') == NULL);
    CHECK(strchr(trace, 'D') == NULL);
    CHECK(strchr(trace, 'Q') == NULL);
    CHECK_INT(n_resdisa, 0);
    /* a normal launch (not a return): no SMPC command at the hand-off whatever the mode, nothing said, 0 */
    reset();
    resdisa_rc = -63;
    CHECK_INT(om_ret_boot_resdisa(0, 1, f_cmd_b, f_bsay), 0);
    CHECK_INT(om_ret_boot_resdisa(0, 0, f_cmd_b, f_bsay), 0);
    CHECK_INT(om_ret_boot_resdisa(0, -63, f_cmd_b, f_bsay), 0);
    CHECK_INT(n_resdisa, 0);
    CHECK_INT(said_resdisa, 0);
    /* the return's hand-off: RESDISA only when the mode read was off (1); on (0) or unread (< 0): nothing */
    reset();
    CHECK_INT(om_ret_boot_resdisa(1, 0, f_cmd_b, f_bsay), 0);
    CHECK_INT(om_ret_boot_resdisa(1, -63, f_cmd_b, f_bsay), 0);
    CHECK_INT(n_resdisa, 0);
    CHECK_INT(om_ret_boot_resdisa(1, 1, f_cmd_b, f_bsay), 0);
    CHECK_INT(n_resdisa, 1);
    CHECK_INT(resdisa_cmd, 0x1A);
    CHECK_INT(said_resdisa, 0);

    /* the BIOS slots SYS_CHGSYSCK goes through (SEGA_SYS.H: *0x06000320; the US ROM's entry at 0xCB0 calls *0x06000328,
     * the clock routine, then *0x0600032C, the SCU set-up the boot path installs): called only when they look like the
     * BIOS's own -- the entry in the BIOS's Work RAM area, the other two in the boot ROM (a zero there jumps to 0) */
    CHECK_INT(om_ret_clk_ok(0x060006B0u, 0x000004C8u, 0x00001800u), 1);  /* the US BIOS (mpr-17933), after its boot */
    CHECK_INT(om_ret_clk_ok(0x060006B0u, 0x000004C8u, 0), 0);            /* the warm re-init's 0: not yet set */
    CHECK_INT(om_ret_clk_ok(0x060006B0u, 0, 0x00001800u), 0);
    CHECK_INT(om_ret_clk_ok(0, 0x000004C8u, 0x00001800u), 0);
    CHECK_INT(om_ret_clk_ok(0x06004000u, 0x000004C8u, 0x00001800u), 0);  /* the game's code, not the BIOS's */
    CHECK_INT(om_ret_clk_ok(0x060006B0u, 0x06010000u, 0x00001800u), 0);
    CHECK_INT(om_ret_clk_ok(0x060006B0u, 0x000004C8u, 0x00080000u), 0);  /* past the 512 KB boot ROM */
    CHECK_INT(om_ret_clk_ok(0x060006B1u, 0x000004C8u, 0x00001800u), 0);  /* odd: not an SH-2 code address */

    /* the stub's marker: taken once, the area from it; the menu's hand-off block ("OMSATHND") left alone */
    {
        uint32_t m[2] = { OM_IGR_RET_MAGIC, 4 };
        uint8_t area = 0xEE;
        CHECK_INT(om_ret_take(m, &area), 1);
        CHECK_INT(area, 4);
        CHECK_INT(m[0], 0);
        CHECK_INT(om_ret_take(m, &area), 0);       /* taken: an exception's re-entry is a plain start */
        m[0] = 0x4F4D5341u; m[1] = 0x54484E44u;
        CHECK_INT(om_ret_take(m, &area), 0);
        CHECK_INT(m[0], 0x4F4D5341u);
        m[0] = OM_IGR_RET_MAGIC; m[1] = 0x1234;    /* not an area code: refused, still cleared */
        CHECK_INT(om_ret_take(m, &area), 0);
        CHECK_INT(m[0], 0);
    }
    /* a cheat trip (chkai.c om_chk_guard): the guard at its home and the master word its saved word again */
    CHECK_INT(om_ret_trip(OM_RET_GUARD0, 0x2F16ABCDu, 0x2F16), 1);
    CHECK_INT(om_ret_trip(OM_RET_GUARD0, 0x2F16ABCDu, 0xC301), 0);   /* cheats armed and intact */
    CHECK_INT(om_ret_trip(0x2F060009u, 0x2F16ABCDu, 0x2F16), 0);     /* half a guard: the game's own words */
    CHECK_INT(om_ret_trip(0, 0, 0), 0);                              /* no guard (cheats off, CWX) */

    printf("test_relaunch: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
