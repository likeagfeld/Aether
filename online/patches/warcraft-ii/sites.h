/* sites.h - every word the hook puts into the retail game in RAM: 1.BIN's before it runs (hook_boot), 2.BIN's right
 * after 1.BIN's own 2.BIN load closes the file (wc2_bin2_close). No retail file on the disc is written. Each entry is
 * (address, retail word, new word); a word that is not the retail one stops the boot (boot.c). The sites are
 * LikeAGFeld's (his classic build RC2's list, each pool word's sole loaders named in game/port.c and NOTES.md), plus
 * the two that keep 2.BIN's load below the hook's home and put 2.BIN's words in. oldnet.ram_sites reads the tables. */
#ifndef WC2_SITES_H
#define WC2_SITES_H

struct wc2_site {
    u32 addr, orig, val;
};
#define TS(a, o, v) { (a), (o), (u32)(v) }

/* game/port.c, game/wc2_net.c and boot.c entries */
u32 wc2_intro_hook(), wc2_title_hook(), wc2_attract_hook(), wc2_setup_players_hook(), wc2_frame_hook(),
    wc2_load_anim_hook(), wc2_fatal_thunk(), wc2_pkt_init_hook(), wc2_timeout_hook(), wc2_end_game_hook(),
    wc2_cd_service_pump(), wc2_view_hook(), wc2_vbl_wait_pump(), wc2_gfs_exec_pump(), wc2_dialog_hook(),
    wc2_activate_dlg_hook(), wc2_gather_hook(), wc2_hash_hook(), wc2_fe_send_hook(), wc2_fe_recv_hook(),
    wc2_sync_start_hook(), wc2_tgtmask_hook(), wc2_placemask_hook(), wc2_build_hook(), wc2_ui_deselect_hook(),
    wc2_ui_deselect_all_hook(), wc2_pause28_hook(), wc2_in_hook(), wc2_kbd_keydown(), wc2_bup_hook(),
    wc2_menu_frame_hook(), wc2_cs_menu(), wc2_dlg_menu(), wc2_stats_frame_hook(), wc2_stats_input_hook(),
    wc2_bin2_open(), wc2_bin2_close();
extern const u32 wc2_net_vtable[], wc2_execdmp_word[];

/* @table wc2_sites_1bin 1.BIN 0x06004000 */
static const struct wc2_site wc2_sites_1bin[] = {
    TS(0x06005050, 0x00212014, wc2_intro_hook),          /* main dispatcher mode 8 -> the intro: bring-up at boot */
    TS(0x0603A650, 0x0020A3A8, wc2_title_hook),          /* title_menus -> main menu: online Custom Scenario */
    TS(0x0603A600, 0x06013684, wc2_attract_hook),        /* title_menus -> attract start: online 0 */
    TS(0x06044770, 0x060FE5F0, wc2_net_vtable),          /* net_init case 1: the game's provider table */
    TS(0x06015D38, 0x060090E0, wc2_setup_players_hook),  /* new_game -> netgame_setup_players */
    TS(0x060063CC, 0x06040418, wc2_frame_hook),          /* meta_game_loop's per-iteration call */
    TS(0x06042080, 0x0604AC88, wc2_load_anim_hook),      /* the in-game read wrappers' Loading animator */
    TS(0x0604211C, 0x0604AC88, wc2_load_anim_hook),
    TS(0x06042308, 0x0604AC88, wc2_load_anim_hook),
    TS(0x06046170, 0x06004094, wc2_fatal_thunk),         /* app_fatal's display call -> the halter */
    TS(0x0604AA48, 0x0600026C, wc2_execdmp_word),        /* V-Blank-IN's SYS_EXECDMP word */
    TS(0x06006924, 0x060241C4, wc2_pkt_init_hook),       /* run_game -> packet_init */
    TS(0x060241D0, 0x060240F0, wc2_timeout_hook),        /* packet_init -> gTimeoutHdlr */
    TS(0x06004AEC, 0x06008F80, wc2_end_game_hook),       /* GAME_NEW -> netgame_end_game */
    TS(0x06004CA4, 0x060472B8, wc2_cd_service_pump),     /* main_victory's fade cd_service */
    TS(0x0603A64C, 0x060086AC, wc2_view_hook),           /* title_menus MP branch: Rematch / Quit */
    TS(0x0604B084, 0x060046D0, wc2_vbl_wait_pump),       /* Loading finish: one-VBL wait */
    TS(0x0604B0B0, 0x060472B8, wc2_cd_service_pump),     /* Loading finish: fade cd_service */
    TS(0x0604AEDC, 0x060472B8, wc2_cd_service_pump),     /* Loading start: fade cd_service */
    TS(0x06055E58, 0x0605613C, wc2_gfs_exec_pump),       /* GFS_Fread's wait loop -> the server step (a call target) */
    TS(0x06015FC8, 0x0601670C, wc2_dialog_hook),         /* new_game: dialog-handler slot */
    TS(0x06016948, 0x00210624, wc2_activate_dlg_hook),   /* default_dialog_handler -> activate_dialog */
    TS(0x06045BDC, 0x060457EC, wc2_gather_hook),         /* get_all_player_msgs -> check_sync_values */
    TS(0x06024270, 0x060276D4, wc2_hash_hook),           /* packet_dispatch -> dpacket_check_sync */
    TS(0x06027794, 0x0600795C, wc2_fe_send_hook),        /* need_sync -> netsend_msg(0xFE) */
    TS(0x06024828, 0x06027798, wc2_fe_recv_hook),        /* case 0xFE -> dpacket_got_sync_start */
    TS(0x06027784, 0x06027444, wc2_sync_start_hook),     /* dpacket_check_sync -> start_syncing */
    TS(0x060096FC, 0x0604BD90, wc2_tgtmask_hook),        /* eval_target's shift helper (a call target) */
    TS(0x060121A4, 0x0604BD00, wc2_placemask_hook),      /* mtx_query_place's shift helper (a call target) */
    TS(0x06023A40, 0x060D57A8, 0x060EAD05),              /* do_unit_move: gbActivePlayer, not gbLocalPlayer */
    TS(0x060D2264, 0x0600B5F0, wc2_build_hook),          /* unit-action table slot 37: Hold ignored online */
    TS(0x0602BD1C, 0x0602DF60, wc2_ui_deselect_hook),    /* the pad right-click handler's deselects */
    TS(0x0602C008, 0x0602DF60, wc2_ui_deselect_hook),
    TS(0x0602C224, 0x0602E02C, wc2_ui_deselect_all_hook),
    TS(0x0600644C, 0x060478BC, wc2_pause28_hook),        /* meta_game_loop: a pulled pad pauses one side */
    TS(0x06048334, 0x06048338, wc2_in_hook),             /* the port parser: mouse, 3D pad, keyboard */
    TS(0x06048524, 0x06048338, wc2_in_hook),
    TS(0x06016D9C, 0x060161C8, wc2_kbd_keydown),         /* game_reset_handlers: the key-down hook */
    TS(0x0604B27C, 0x06041EBC, wc2_bin2_open),           /* 2.BIN's loader: fopen; its count capped */
    TS(0x0604B298, 0x06041EA0, wc2_bin2_close),          /* 2.BIN's loader: fclose; then 2.BIN's words */
};
/* @end */

/* @table wc2_sites_2bin 2.BIN 0x00200000 */
static const struct wc2_site wc2_sites_2bin[] = {
    TS(0x00210ED0, 0x06049294, wc2_bup_hook),            /* the menu runner's BUP_Stat: online 0 */
    TS(0x002110C8, 0x06013684, wc2_attract_hook),        /* the menu runner's attract start: online 0 */
    TS(0x0021109C, 0x06004670, wc2_menu_frame_hook),     /* the menu runner's frame wait: the lobby pump */
    TS(0x0020A0EC, 0x00210D68, wc2_cs_menu),             /* Custom Scenario's menu-runner calls */
    TS(0x0020A380, 0x00210D68, wc2_dlg_menu),            /* Custom Settings' menu-runner call */
    TS(0x002117D8, 0x060472B8, wc2_cd_service_pump),     /* the victory picture's fade cd_service */
    TS(0x002056A8, 0x00211590, wc2_stats_frame_hook),    /* the stats screen's per-frame routine */
    TS(0x00210868, 0x00210624, wc2_activate_dlg_hook),   /* activate_dialog's wrapper */
    TS(0x00210E90, 0x00210624, wc2_activate_dlg_hook),   /* the menu runner's activate_dialog */
    TS(0x00205D18, 0x06048448, wc2_stats_input_hook),    /* the stats loop's input step: the 20 s close */
};
/* @end */

#define WC2_NSITES(t) (sizeof(t) / sizeof((t)[0]))

#endif
