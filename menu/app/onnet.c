/* menu/app/onnet.c -- ONLINE.BIN's entry: the menu's calls into it (onabi.h), its keys and its frame. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "sgl.h"
#include "audio.h"
#include "fatal.h"
#include "hang.h"
#include "onabi.h"
#include "status.h"
#include "vdp2theme.h"

extern char __on_img_len[], __on_bss_start[], __on_bss_end[];
static int n_init(void);
static uint32_t n_tick(uint32_t frame);
static uint32_t n_press(uint16_t press, uint16_t rep);
static void n_draw(const om_style *style, uint16_t vis, uint32_t frame, uint32_t fps);
static const char *n_badge(void);
static void n_prelaunch(void);
static void n_shutdown(void);
static uint32_t n_launch(uint8_t kind);

__attribute__((section(".onhdr"), used)) const om_on_hdr om_on_header = {
    OM_ON_MAGIC, OM_ON_VERSION, (uint32_t)__on_img_len, (uint32_t)__on_bss_start, (uint32_t)__on_bss_end,
    n_init, n_tick, n_press, n_draw, n_badge, n_prelaunch, n_shutdown, n_launch };

om_onui g_on_ui;
om_odlobby g_on_lobby;
uint8_t g_n_online, g_launch_due;

/* --- the client's frame clock (nlc.h): V-blanks, so a request's wait ends --- */
uint32_t g_frames, g_fps = 60;
void tick(void) { g_frames = om_v2_vblanks(); }
void tick_quiet(void)
{
    tick();
    OM_HANG_BEAT();
}
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

/* --- what the menu is told after each call --- */
static uint32_t flags(void)
{
    const char *wait;
    int no_box = g_on_ui.dl == OM_DL_NONE, picking = g_on_ui.sc == OM_SC_CHANGE_GAME && g_pick_ready && no_box;
    int library = g_on_ui.sc == OM_SC_LIBRARY || picking, on = g_on_ui.sess.st != OM_SS_OFF;
    uint32_t f = 0;
    if (!library || !no_box) f |= OM_ON_F_SCREEN;
    if (!library) f |= OM_ON_F_BODY;
    if (g_on_ui.sc == OM_SC_CONNECT) f |= OM_ON_F_ISTL;
    if (picking) f |= OM_ON_F_PICK | OM_ON_F_ROOM;
    if (picking && g_pick_changed) f |= OM_ON_F_RESORT;
    if (on) f |= OM_ON_F_ON;
    if (g_launch_due == 1) f |= OM_ON_F_GO;
    if (on && library && no_box) f |= OM_ON_F_CHIP;
    if (on && link_coming_back(&wait)) f |= OM_ON_F_HOLD;
    return f;
}

static void hook_exit(void)
{
    link_exit();
    om_audio_handoff();
}

static uint32_t hooked(uint32_t f)
{   /* the way out is hooked only while Online is on: never into an overlay a launch overwrote */
    om_exit_set_silence(f & OM_ON_F_ON ? hook_exit : om_audio_handoff);
    return f;
}

/* --- the calls --- */
#ifdef __sh__
extern uint8_t __on_bss2_start[], __on_bss2_end[];
#define second_bss_clear() memset(__on_bss2_start, 0, (uint32_t)(__on_bss2_end - __on_bss2_start))
#else
#define second_bss_clear() ((void)0)
#endif

static int n_init(void)
{
    second_bss_clear();
    om_onui_init(&g_on_ui, "");                         /* the name: the helper's stored one, or the name step */
    card_ask_begin();                                   /* one ask: the settings and the games' count */
    prefs_load();
    om_online_keep.up = 0;                              /* a failed launch left a call up: the next connect joins it */
    link_init();
    card_ask_end();
    hooked(0);
    tick();
    return 0;
}

static void invite_show(void)
{   /* while the library shows: its toast, or everywhere the box (Online settings' "Invites pop up") */
    static uint8_t s_shown;
    char toast[OM_INVITE_TOAST];
    int fresh = g_on_ui.badge > s_shown;
    s_shown = g_on_ui.badge;
    om_onui_invite_due(&g_on_ui);
    if (!fresh || g_on_ui.sc != OM_SC_LIBRARY || g_on_ui.dl != OM_DL_NONE) return;
    if (g_on_ui.pop_all) {
        g_on_ui.dl = OM_DL_INVITE;
        g_on_ui.dl_sel = 0;
        g_on_ui.dl_title = "Invite";
        g_on_ui.dl_line = g_on_ui.inv;
    } else {
        om_onui_invite_toast(&g_on_ui, toast, sizeof toast);
        om_status_soft(toast);
    }
}

static uint32_t n_tick(uint32_t frame)
{
    uint32_t f;
    (void)frame;
    tick();
    link_tick();
    link_pad();
    prefs_due();
    invite_show();
    f = flags();
    g_pick_changed = 0;
    return hooked(f);
}

static void n_draw(const om_style *style, uint16_t vis, uint32_t frame, uint32_t fps)
{
    om_ondraw_fps(fps);
    terms_tick();
    om_ondraw_hl(&g_on_ui, &g_on_lobby);
    om_ondraw(&g_on_ui, &g_on_lobby, style, vis, frame);
}

static const char *n_badge(void)
{
    static char s_text[16];                             /* "255 INVITE", "ONLINE . 255" */
    const char *wait;
    if (link_coming_back(&wait)) return wait;
    if (g_on_ui.sess.st == OM_SS_OFF) return "OFF";
    if (g_on_ui.badge) {
        strcpy(om_od_num(s_text, g_on_ui.badge), " INVITE");
        return s_text;
    }
    if (g_on_ui.sess.st != OM_SS_ONLINE) return "CONNECTING";
    strcpy(s_text, "ONLINE \xC2\xB7 ");
    om_od_num(s_text + strlen(s_text), g_n_online);
    return s_text;
}

static void n_prelaunch(void)
{   /* called through n_launch; the header's entry stays for an older menu */
    om_online_keep.up = link_prelaunch(&om_online_keep.game);
}

static uint32_t n_launch(uint8_t kind)
{
    if (g_launch_due == 1) {
        g_launch_due = 2;
        kind = OM_LK_ROOM;
    } else
        kind = link_kind(kind, om_online_keep.idx);
    if (!om_onui_launch(&g_on_ui, kind)) return flags();           /* the question shows */
    n_prelaunch();
    hooked(0);                                          /* the overlay is the launch's to overwrite now */
    return flags() | OM_ON_F_LAUNCH;
}

static void n_shutdown(void)
{
    char me[OM_NAME_MAX + 1];
    uint8_t at_start, pop_all, modem, dte;
    strcpy(me, g_on_ui.me);
    link_shutdown();
    prefs_due();                                        /* hung up: a change still waiting is written first */
    at_start = g_on_ui.at_start;
    pop_all = g_on_ui.pop_all;
    modem = g_on_ui.modem;
    dte = g_on_ini.dte;
    om_onui_init(&g_on_ui, me);
    prefs_load();
    if (g_on_ini_tries) {                               /* one the card did not take stays ours, and due */
        g_on_ui.at_start = at_start;
        g_on_ui.pop_all = pop_all;
        g_on_ui.modem = modem;
        g_on_ini.dte = dte;
    }
    hooked(0);
}

/* --- a press --- */
static uint16_t keys_of(uint16_t press, uint16_t rep)
{   /* SGL's bits as onui.h's */
    static const struct { uint16_t pad, key; } k_keys[] = {
        { PER_DGT_TA, OM_PK_A }, { PER_DGT_TB, OM_PK_B }, { PER_DGT_TC, OM_PK_C }, { PER_DGT_TX, OM_PK_X },
        { PER_DGT_TY, OM_PK_Y }, { PER_DGT_TZ, OM_PK_Z }, { PER_DGT_TR, OM_PK_R }, { PER_DGT_ST, OM_PK_ST },
        { PER_DGT_KU, OM_PK_UP }, { PER_DGT_KD, OM_PK_DOWN }, { PER_DGT_KL, OM_PK_LEFT }, { PER_DGT_KR, OM_PK_RIGHT } };
    uint16_t keys = 0;
    uint8_t i;
    for (i = 0; i < sizeof k_keys / sizeof k_keys[0]; i++)
        if (press & k_keys[i].pad) keys |= k_keys[i].key;
    if (press & rep & (PER_DGT_KU | PER_DGT_KD)) keys |= OM_PK_REP;
    return keys;
}

static void go_online(uint16_t press)
{   /* at boot: Go online at start, DEBUG.INI, or back from a room's game */
    int back = (press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK;
    if (g_on_ui.sess.st != OM_SS_OFF || !(g_on_ui.at_start || om_online_keep.debug || back)) return;
    if (back) link_back();
    g_on_ui.sc = OM_SC_LIBRARY;
    g_on_ui.sel = 0;
    om_onui_press(&g_on_ui, OM_PK_A);                   /* "Go online?" */
    om_onui_press(&g_on_ui, OM_PK_A);                   /* yes */
    link_pressed();
}

static uint32_t cursor_move(uint16_t keys)
{   /* OM_ON_F_MOVE or 0 */
    uint8_t rows, players, was = g_on_ui.sel;
    if (g_on_ui.sc == OM_SC_NAME)
        return (keys & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)) ? OM_ON_F_MOVE : 0;
    if (g_on_ui.dl != OM_DL_NONE || g_on_ui.sc == OM_SC_LIBRARY) return 0;
    rows = om_ondraw_rows(&g_on_ui, &g_on_lobby);
    players = om_ondraw_lobby_players(&g_on_lobby);
    if (g_on_ui.sc == OM_SC_ROOM) g_on_ui.sel = om_onui_room_nav(&g_on_ui, keys);
    else g_on_ui.sel = om_onui_step(g_on_ui.sel, rows, keys);
    if (g_on_ui.sc == OM_SC_LOBBY) {                    /* Right and Left: between the players and the rooms */
        if ((keys & OM_PK_RIGHT) && g_on_ui.sel < players && players + 1u < rows) g_on_ui.sel = players;
        if ((keys & OM_PK_LEFT) && g_on_ui.sel >= players) g_on_ui.sel = 0;
    }
    om_ondraw_hl(&g_on_ui, &g_on_lobby);
    return g_on_ui.sel != was ? OM_ON_F_MOVE : 0;
}

static uint8_t room_settings(void)
{
    const om_room *room = &g_on_ui.room;
    return (uint8_t)(room->priv | room->dmode << 1 | (room->ping_max / 50u) << 4);
}

static uint32_t screen_press(uint16_t keys)
{   /* what the screens do with it; Online settings' choices are kept. OM_ON_F_MOVE: a room's setting changed */
    uint8_t at_start = g_on_ui.at_start, pop_all = g_on_ui.pop_all, modem = g_on_ui.modem, room = room_settings();
    om_onui_press(&g_on_ui, keys);
    if (modem != g_on_ui.modem) g_modem_slowed = 0;           /* the player's new choice is tried */
    if (at_start != g_on_ui.at_start || pop_all != g_on_ui.pop_all || modem != g_on_ui.modem) g_on_ini_tries = 2;
    return room != room_settings() ? OM_ON_F_MOVE : 0;
}

static uint32_t n_press(uint16_t press, uint16_t rep)
{
    uint16_t keys;
    uint32_t result = 0;
    if (press && !(press & OM_ON_KEY_AUTO)) link_touched();
    if ((press & OM_ON_KEY_HOST) == OM_ON_KEY_HOST) {
        result = host(om_online_keep.idx);
        return hooked(flags()) | result;
    }
    if (press & OM_ON_KEY_PICK) {
        result = hooked(flags());                       /* as the list still shows: before the pick */
        return result | picked();
    }
    if (press & OM_ON_KEY_AUTO) {
        go_online(press);
        return hooked(flags());
    }
    keys = keys_of(press, rep);
    if (press & OM_ON_KEY_ROW) {                        /* the library's Online row */
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        keys = OM_PK_A | (keys & OM_PK_REP);
    } else
        result = cursor_move(keys);
    result |= screen_press(keys);
    game_list();
    link_pressed();
    prefs_due();
    if (keys & OM_PK_B) result = OM_ON_F_BACK;
    else if (keys & (OM_PK_A | OM_PK_ST)) result = OM_ON_F_OK;
    if (g_on_ui.classic) {                              /* the library's Classic Online folder, once */
        g_on_ui.classic = 0;
        result |= OM_ON_F_CLASSIC;
    }
    return hooked(flags()) | result;
}
