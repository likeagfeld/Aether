/* menu/app/onnet.c -- ONLINE.BIN's entry: the menu's calls into it (onabi.h), its keys and its frame. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "sgl.h"
#include "audio.h"
#include "fatal.h"
#include "hang.h"
#include "nlc.h"
#include "onabi.h"
#include "ondraw.h"
#include "onglue.h"
#include "status.h"
#include "vdp2theme.h"

/* menu/app/onnet.c -- ONLINE.BIN's entry. BSD-3-Clause. */

extern char __on_img_len[], __on_bss_start[], __on_bss_end[];

static int n_init(void);
static uint32_t n_tick(uint32_t frame);
static uint32_t n_press(uint16_t press, uint16_t rep);
static void n_draw(const om_style *s, uint16_t vis, uint32_t frame, uint32_t fps);
static const char *n_badge(void);
static void n_prelaunch(void);
static void n_shutdown(void);
static uint32_t n_launch(uint8_t kind);

__attribute__((section(".onhdr"), used)) const om_on_hdr om_on_header = {
    OM_ON_MAGIC, OM_ON_VERSION, (uint32_t)__on_img_len, (uint32_t)__on_bss_start, (uint32_t)__on_bss_end,
    n_init, n_tick, n_press, n_draw, n_badge, n_prelaunch, n_shutdown, n_launch };

/* the client's frame clock (nlc.h: switchboard's main.c owns it there): V-blanks, so a request's wait ends */
uint32_t g_frames, g_fps = 60;

void tick(void) { g_frames = om_v2_vblanks(); }

void tick_quiet(void)
{
    g_frames = om_v2_vblanks();
    OM_HANG_BEAT();
}

bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
om_onui g_on_ui;
om_odlobby g_on_lobby;
uint8_t g_n_online, g_launch_due;
static char s_badge_text[16];                           /* "255 INVITE", "ONLINE . 255": 14 B at most */
static uint8_t s_invites_seen;                          /* invites already announced in the library (its toast) */


/* an invite while the library shows: its toast (the Online row's badge says it too) */
static void announce(void)
{
    char t[OM_INVITE_TOAST];
    if (g_on_ui.badge > s_invites_seen && g_on_ui.sc == OM_SC_LIBRARY && g_on_ui.dl == OM_DL_NONE && g_on_ui.pop_all) {
        g_on_ui.dl = OM_DL_INVITE;                             /* Online settings' "Invites pop up": everywhere */
        g_on_ui.dl_sel = 0;
        g_on_ui.dl_title = "Invite";
        g_on_ui.dl_line = g_on_ui.inv;
    } else if (g_on_ui.badge > s_invites_seen && g_on_ui.sc == OM_SC_LIBRARY && g_on_ui.dl == OM_DL_NONE) {
        om_onui_invite_toast(&g_on_ui, t, sizeof t);
        om_status_soft(t);
    }
    s_invites_seen = g_on_ui.badge;
}

static uint32_t flags(void)
{
    int room = g_on_ui.sc == OM_SC_CHANGE_GAME && g_pick_ready && g_on_ui.dl == OM_DL_NONE,
        lib = g_on_ui.sc == OM_SC_LIBRARY || room;
    return (!lib || g_on_ui.dl != OM_DL_NONE ? OM_ON_F_SCREEN : 0) | (!lib ? OM_ON_F_BODY : 0) |
           (g_on_ui.sc == OM_SC_CONNECT ? OM_ON_F_ISTL : 0) | (room ? OM_ON_F_PICK | OM_ON_F_ROOM : 0) |
           (room && g_pick_changed ? OM_ON_F_RESORT : 0) |
           (g_on_ui.sess.st != OM_SS_OFF ? OM_ON_F_ON : 0) | (g_launch_due == 1 ? OM_ON_F_GO : 0) |
           (g_on_ui.sess.st != OM_SS_OFF && lib && g_on_ui.dl == OM_DL_NONE ? OM_ON_F_CHIP : 0);
}

/* The hook points here only while Online is on, so never into an overlay a launch overwrote (a launch runs
 * offline, or through n_launch, which gives the hook back first) */
static void n_exit(void)
{
    link_exit();
    om_audio_handoff();
}

uint32_t exit_hook(uint32_t f)
{
    om_exit_set_silence(f & OM_ON_F_ON ? n_exit : om_audio_handoff);
    return f;
}

static int n_init(void)
{
    om_onui_init(&g_on_ui, "");                 /* the name: the helper's stored one, or the name step */
    card_ask_begin();                              /* entering Online: one ask, the settings and the games' count */
    prefs_load();
    om_online_keep.up = 0;                  /* a failed or canceled launch's call stays: the next connect joins it */
    link_init();
    card_ask_end();
    exit_hook(0);                           /* read again (a launch came back): main.c's hook */
    g_frames = om_v2_vblanks();
    return 0;
}

static uint32_t n_tick(uint32_t frame)
{
    uint32_t f;
    (void)frame;
    g_frames = om_v2_vblanks();
    link_tick();
    link_pad();
    prefs_due();
    announce();
    f = flags();
    g_pick_changed = 0;
    return exit_hook(f);
}
static const struct { uint16_t pad, pk; } k_keys[] = {
    { PER_DGT_TA, OM_PK_A }, { PER_DGT_TB, OM_PK_B }, { PER_DGT_TC, OM_PK_C }, { PER_DGT_TX, OM_PK_X },
    { PER_DGT_TY, OM_PK_Y }, { PER_DGT_TZ, OM_PK_Z }, { PER_DGT_TR, OM_PK_R }, { PER_DGT_ST, OM_PK_ST },
    { PER_DGT_KU, OM_PK_UP }, { PER_DGT_KD, OM_PK_DOWN }, { PER_DGT_KL, OM_PK_LEFT }, { PER_DGT_KR, OM_PK_RIGHT } };

static uint32_t n_press(uint16_t press, uint16_t rep)
{
    uint16_t pk = 0;
    uint8_t st0 = g_on_ui.sess.st, i;
    uint32_t sfx = 0;
    if (press && !(press & OM_ON_KEY_AUTO)) link_touched();   /* a person pressed something: not idle (POLL) */
    if ((press & OM_ON_KEY_HOST) == OM_ON_KEY_HOST) { sfx = host(om_online_keep.idx); return exit_hook(flags()) | sfx; }
    if (press & OM_ON_KEY_PICK) return exit_hook(flags()) | picked();   /* A on a game in the library's picker */
    if ((press & OM_ON_KEY_AUTO) && (g_on_ui.at_start || om_online_keep.debug ||
                                     (press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK)
        && g_on_ui.sess.st == OM_SS_OFF) { /* at boot: Go online at start (or DEBUG.INI), or back from a
                                                            * room's game */
        if ((press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK) link_back();
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        om_onui_press(&g_on_ui, OM_PK_A);                      /* "Go online?" */
        om_onui_press(&g_on_ui, OM_PK_A);                      /* yes */
        link_pressed(st0);
        return exit_hook(flags());
    }
    if (press & OM_ON_KEY_AUTO) return exit_hook(flags());
    if (press & OM_ON_KEY_ROW) {            /* the library's Online row */
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        pk = OM_PK_A;
    } else
        for (i = 0; i < sizeof k_keys / sizeof k_keys[0]; i++)
            if (press & k_keys[i].pad) pk |= k_keys[i].pk;
    if (press & rep & (PER_DGT_KU | PER_DGT_KD)) pk |= OM_PK_REP;
    if (!(press & OM_ON_KEY_ROW) && g_on_ui.dl == OM_DL_NONE && g_on_ui.sc != OM_SC_NAME &&
        g_on_ui.sc != OM_SC_LIBRARY) {
        uint8_t n = om_ondraw_rows(&g_on_ui, &g_on_lobby), p0 = om_ondraw_lobby_players(&g_on_lobby), s0 = g_on_ui.sel;
        if (g_on_ui.sc == OM_SC_ROOM) g_on_ui.sel = om_onui_room_nav(&g_on_ui, pk); /* its seats, places and settings */
        else {
            g_on_ui.sel = om_onui_step(g_on_ui.sel, n, pk);         /* the screen's rows (ondraw.c) */
        }
        /* players */
        if (g_on_ui.sc == OM_SC_LOBBY && (pk & OM_PK_RIGHT) && g_on_ui.sel < p0 && p0 + 1u < n) g_on_ui.sel = p0;
        if (g_on_ui.sc == OM_SC_LOBBY && (pk & OM_PK_LEFT) && g_on_ui.sel >= p0) g_on_ui.sel = 0; /* rooms */
        if (g_on_ui.sel != s0) sfx = OM_ON_F_MOVE;
        om_ondraw_hl(&g_on_ui, &g_on_lobby);                           /* what A, X or R acts on */
    } else if (g_on_ui.sc == OM_SC_NAME && (pk & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)))
        sfx = OM_ON_F_MOVE;
    {   /* Online settings' choices kept in /aether/ONLINE.INI (onlinerow.c reads at_start at boot) */
        uint8_t at = g_on_ui.at_start, pop = g_on_ui.pop_all, md = g_on_ui.modem,
            rs = (uint8_t)(g_on_ui.room.priv | g_on_ui.room.dmode << 1 | (g_on_ui.room.ping_max / 50u) << 4);
        om_onui_press(&g_on_ui, pk);
        if (md != g_on_ui.modem) g_slowed = 0;                   /* the player's new choice is tried */
        /* (prefs_due: two tries) */
        if (at != g_on_ui.at_start || pop != g_on_ui.pop_all || md != g_on_ui.modem) g_on_ini_tries = 2;
        /* a room setting's Left / Right */
        if (rs != (uint8_t)(g_on_ui.room.priv | g_on_ui.room.dmode << 1 | (g_on_ui.room.ping_max / 50u) << 4))
            sfx = OM_ON_F_MOVE;
    }
    game_list();
    link_pressed(st0);
    prefs_due();
    if (pk & OM_PK_B) sfx = OM_ON_F_BACK;
    else if (pk & (OM_PK_A | OM_PK_ST)) sfx = OM_ON_F_OK;
    /* the library's Classic Online folder, once */
    if (g_on_ui.classic) { g_on_ui.classic = 0; sfx |= OM_ON_F_CLASSIC; }
    return exit_hook(flags()) | sfx;
}

static void n_draw(const om_style *st, uint16_t vis, uint32_t frame, uint32_t fps)
{
    om_ondraw_fps(fps);
    terms_tick();                                          /* the lines last frame's draw asked for */
    if (g_on_ui.dl == OM_DL_NONE) om_ondraw_hl(&g_on_ui, &g_on_lobby);   /* the hint bar's (A Invite ORIN) */
    om_ondraw(&g_on_ui, &g_on_lobby, st, vis, frame);
}

static const char *n_badge(void)
{
    if (g_on_ui.sess.st == OM_SS_OFF) return "OFF";
    if (g_on_ui.badge) { strcpy(om_od_num(s_badge_text, g_on_ui.badge), " INVITE"); return s_badge_text; }
    if (g_on_ui.sess.st != OM_SS_ONLINE) return "CONNECTING";
    strcpy(s_badge_text, "ONLINE \xC2\xB7 ");
    om_od_num(s_badge_text + strlen(s_badge_text), g_n_online);
    return s_badge_text;
}

/* (the menu calls it through launch; the header's prelaunch stays for an older menu's sake: ABI 4 checks it) */
static void n_prelaunch(void)
{   /* the call across the launch (onabi.h om_on_keep): a failed or canceled one reads this overlay again */
    om_online_keep.up = link_prelaunch(&om_online_keep.game);
}

static uint32_t n_launch(uint8_t kind)
{
    if (g_launch_due == 1) { g_launch_due = 2; kind = OM_LK_ROOM; }
    else kind = link_kind(kind, om_online_keep.idx);       /* a switchboard disc from the library: the call kept too */
    if (!om_onui_launch(&g_on_ui, kind)) return flags();       /* the question shows */
    n_prelaunch();                                         /* LOADING, the UART quiet, the call kept */
    exit_hook(0);                                          /* the overlay is the launch's to overwrite now */
    return flags() | OM_ON_F_LAUNCH;
}

static void n_shutdown(void)
{
    char me[OM_NAME_MAX + 1];
    strcpy(me, g_on_ui.me);
    link_shutdown();
    prefs_due();                                           /* hung up: a change still waiting is written first */
    {   /* ... and one the card did not take stays ours, and due */
        uint8_t a = g_on_ui.at_start, p = g_on_ui.pop_all, m = g_on_ui.modem, d = g_on_ini.dte;
        om_onui_init(&g_on_ui, me);
        prefs_load();
        if (g_on_ini_tries) { g_on_ui.at_start = a; g_on_ui.pop_all = p; g_on_ui.modem = m; g_on_ini.dte = d; }
    }
    exit_hook(0);
}
