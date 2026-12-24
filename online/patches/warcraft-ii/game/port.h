/*
 * port.h -- WarCraft II: The Dark Saga (USA) the network port: layout constants,
 * hook addresses and port halter codes.
 *
 * Task 1 measured the layout (NOTES.md "Layout"); Task 3 adds the session
 * hooks (games/warcraft2.yaml patches, NOTES.md "Task 3"). Game addresses are
 * from docs/wc2/saturn-map.md, each pool literal's sole loader re-derived in
 * Task 3 (NOTES.md "Hooks").
 *
 * xbp passes -I for glue/ and every source directory and links _XB_LIB_BASE
 * from lib.base, so plain includes work here.
 */
#ifndef WC2_PORT_H
#define WC2_PORT_H

#include "lockstep.h"
#include "halter.h"

/* ---- images ---- */
#define WC2_EXE_LOAD     0x06004000UL  /* /1.BIN load = IP 1st-read address (IP +0xF0) */
#define WC2_EXE_ENTRY    0x06004000UL  /* first instruction: mov.l @(...),r15 -> SP 0x060653C0 */
#define WC2_OVL_LOAD     0x00200000UL  /* /2.BIN, read by 1.BIN's loader 0x0604B124 (r11 = 0x00200000) */

/* ---- LWRAM home (findings-06 §4: canary-clean over 2 scenarios) ---- */
#define WC2_HOME_LO      0x002D0100UL
#define WC2_HOME_HI      0x002FF000UL  /* exclusive */
#define WC2_GUARD_LEN    0x100         /* canary below the lib (XB_PORT.guard) */
#define WC2_GLUE_BASE    0x002D2600UL  /* = games/warcraft2.yaml glue.base (test-pinned) */
#define WC2_XOS_HDR_LEN  0x80u         /* stub-restored the front end header at lib.base (xbp/stub.py) */

/* ---- build identity (HELLO barrier: equal on both consoles) ---- */
#ifndef WC2_BUILD_ID
#define WC2_BUILD_ID     0x5743320AUL  /* 'WC2' 10: wc2-kbd2 -- the keyboard in any port / tap, keyboard or
                                          mouse with no pad; the disc bytes differ from the final RC disc
                                          0x57433209 (handed to the user: Track 1 e2b9083f), which must halt at
                                          HELLO against this one, as must the round-2 RC 0x57433208 */
#endif

/* ---- Task 3 hooks: original targets of the redirected pool literals ---- */
#define WC2_A_SETUP_PLAYERS 0x060090E0UL  /* netgame_setup_players; pool 0x06015D38 (new_game) */
#define WC2_A_FRAME_FN      0x06040418UL  /* meta_game_loop per-iteration call; pool 0x060063CC */
#define WC2_A_VBLCNT        0x06064380UL  /* the VBL counter clock() reads (saturn-map §2.1) */
#define WC2_A_LOAD_ANIM     0x0604AC88UL  /* Loading animator; pools 0x06042080/0x0604211C/0x06042308 */

/* ---- Task 4b hooks (static, Task 4b session; NOTES.md "Task 4b hooks") ---- */
#define WC2_A_INTRO         0x00212014UL  /* mode-8 intro; pool 0x06005050 (dispatcher 0x06005006) */
#define WC2_A_MAIN_MENU     0x0020A3A8UL  /* main menu; pool 0x0603A650 (title_menus 0x0603A578) */
#define WC2_A_CUSTOM        0x00209E60UL  /* Custom Scenario screen (r4, r5) */
#define WC2_A_ATTRACT       0x06013684UL  /* attract start; pools 0x0603A600 / 0x002110C8 */
#define WC2_A_BUP_STAT      0x06049294UL  /* BUP_Stat; pool 0x00210ED0 (menu runner 0x00210E3C) */
#define WC2_A_FRAME_WAIT    0x06004670UL  /* frame wait; pool 0x0021109C (menu runner 0x00210FAC) */
#define WC2_A_MENU_RUNNER   0x00210D68UL  /* menu runner (id, mode, callback); pools 0x0020A0EC, 0x0020A380 */
#define WC2_A_MENU_SEL      0x00216E64UL  /* menu runner's selected id (its return value) */
#define WC2_A_MAINMENU_FLAG 0x00212AC8UL  /* the main menu's entry store (= 0) */
#define WC2_A_DESIRED_RACE  0x002CFA78UL  /* gbDesiredRace (u8), Custom Settings race */
#define WC2_A_READBACK      0x00209D4CUL  /* settings readback: globals -> widget indices 0x00213C08 */
#define WC2_A_DEMO_MODE     0x060C9751UL  /* gbDemoMode (u8); D13 predicate (= WC2SU_A_DEMO) */
#define WC2_A_CUSTOM_GAME   0x060D57ADUL  /* gbCustomGame (u8); D13 predicate (= WC2SU_A_CUSTOM) */

/* ---- Task 5b hooks (the rest: wc2_guard.h WC2G_A_*) ---- */
#define WC2_A_CD_SERVICE    0x060472B8UL  /* cd_service; pools 0x06004CA4 (H-FADEF), 0x002117D8 (H-PICF) */
#define WC2_A_STATS_FRAME   0x00211590UL  /* stats per-frame; pool 0x002056A8 (H-STATSF) */
#define WC2_A_VIEW_RTS      0x060086ACUL  /* do_view_games (rts); pool 0x0603A64C (H-VIEW) */
#define WC2_A_VBL_WAIT      0x060046D0UL  /* one-VBL wait; pool 0x0604B084 (H-LDFIN, Loading finish) */
#define WC2_A_GFS_EXEC      0x0605613CUL  /* GFS server step; pool 0x06055E58 (Task 5c, H-GFS: GFS_Fread's
                                             wait loop 0x06055DC0, sole loader 0x06055DF4) */
#define WC2_A_SHAR          0x0604BD90UL  /* SHC arithmetic shift right r4 >> r5 (clobbers r0, r5); pool
                                             0x060096FC (Task 7c, H-TGTMASK: eval_target's fog test, sole
                                             loader 0x0600960C) */
#define WC2_A_SHLL          0x0604BD00UL  /* SHC shift left r4 << r5 (clobbers r0, r5); pool 0x060121A4
                                             (Task 7c R2, H-PLACEMASK: mtx_query_place's fog bit, sole
                                             loader 0x06012092) */
#define WC2_A_DISPATCH_BUILD 0x0600B5F0UL /* bldg_dispatch_build(pUnit); unit-action table slot 37 at
                                             0x060D2264 (RC I-1, H-BUILD: table 0x060D21D0, sole reader
                                             0x0603DC8A; the reader of bldPaused +126 is 0x0600B632) */
#define WC2_A_PAUSE28_CALL  0x060478BCUL  /* meta_game_loop's call after dialog 28's direct gbPauseGame = 1
                                             (pool 0x0600644C, sole loader 0x06006342; RC r2 H-PAUSE28) */
#define WC2_A_MAP_FILE      0x060D5480UL  /* gwMapHdrFileNo (u16), the ALIGN barrier hash */

/* Port halter codes, XB_PORT_CODE(0x5700..0x57FF) (PORT_HALTER.md). Spelled
 * out so tests/test_glue_lib.py's registry gate can see every one. */
#define WC2_CODE(n)      XB_PORT_CODE(0x5700u | ((n) & 0xFFu))
#define WC2_E_NET        0xD6015710UL  /* NET_DRIVER fault, DETAIL = WC2_NF_* */
#define WC2_E_UNHOOKED   0xD6015711UL  /* a glue H4/H9 original was called: none is hooked */
#define WC2_E_SETUP      0xD6015712UL  /* session end-state apply refused or failed */
#define WC2_E_HANDSHAKE  0xD6015713UL  /* setup handshake (Task 4b), DETAIL = WC2SU_E_* (wc2_setup.h) */
#define WC2_E_FATAL      0xD6015714UL  /* Task 5b: the game's app_fatal, DETAIL = call site 1..65 / 0xFF */
#define WC2_E_GUARD      0xD6015715UL  /* Task 5b: never-hang guard, DETAIL = WC2G_GD_* (wc2_guard.h) */
#define WC2_E_DESYNC     0xD6015725UL  /* Task 7b: the two games diverged, DETAIL = KKSSDDWW (wc2_desync.h
                                          wc2ds_detail; = WC2DS_E_DESYNC, "FD25-class") */
#define WC2_E_REMATCH    0xD6015716UL  /* Task 6b: Rematch/Quit choice exchange, DETAIL = WC2RM_E_* (wc2_rematch.h) */

/* WC2_E_SETUP DETAIL */
#define WC2_SD_PLAN      1u   /* wc2_session_plan refused the options */
#define WC2_SD_NETINIT   2u   /* netgame_init(1) returned failure */
#define WC2_SD_MP        3u   /* gbMultiPlayer != 1 after netgame_init(1) */
#define WC2_SD_MAP       4u   /* unused since Task 4b (was: the DIAL map != this build's forced map) */
#define WC2_SD_NOTCUSTOM 5u   /* online, netgame_setup_players reached for a demo / save / non-custom game (D13) */
#define WC2_SD_PHASE     6u   /* online, netgame_setup_players reached without the setup handshake */

extern const struct xb_player_map wc2_players[];

#endif
