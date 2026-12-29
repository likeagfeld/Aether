/* menu/src/onui.c -- Aether Online's screens (onui.h): going online, a room of ours, and what the link tells
 * outside its events. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

const om_ongame *g_onui_card;
uint8_t g_onui_n_card;

void om_onui_set_card(const om_ongame *games, uint8_t n) { g_onui_card = games; g_onui_n_card = n; }

const om_ongame *om_onui_card(uint8_t *n) { *n = g_onui_n_card; return g_onui_card; }

static const om_game_rules k_two_seats = { 2, 2, 1 };              /* a room's until the helper tells its own */
static const om_game_rules k_all_seats = { OM_SEATS_MAX, 2, 1 };   /* the helper's seats */

void om_onui_init(om_onui *ui, const char *name)
{
    memset(ui, 0, sizeof *ui);
    om_sess_init(&ui->sess);
    onui_copy_name(ui->me, name);
    ui->sc = OM_SC_LIBRARY;
    ui->pop_all = 1;
}

void onui_copy_name(char *out, const char *s)
{
    uint8_t i = 0;
    while (s[i] && i < OM_NAME_MAX) { out[i] = s[i]; i++; }
    out[i] = 0;
}

void onui_ask_link(om_onui *ui, uint8_t kind, uint8_t a, uint32_t b)
{
    ui->act.kind = kind;
    ui->act.a = a;
    ui->act.b = b;
}

void onui_go_to(om_onui *ui, uint8_t screen, uint8_t row)
{
    ui->sc = screen;
    ui->sel = row;
    ui->mv = 0;
}

void onui_to_library(om_onui *ui) { onui_go_to(ui, OM_SC_LIBRARY, 0); }

void onui_go_offline(om_onui *ui)
{
    om_sess_disconnect(&ui->sess);
    ui->badge = 0;                                      /* an invite is the call's: the next one tells it again */
    ui->is_host = 0;
    ui->host = 0;
    onui_to_library(ui);
}

static void enter_room(om_onui *ui, int host)
{
    ui->is_host = (uint8_t)host;
    ui->sess.in_room = 1;
    onui_go_to(ui, OM_SC_ROOM, 0);
}

void onui_enter_as_guest(om_onui *ui, const char *name, int watch)
{
    om_room_init(&ui->room, name, g_onui_n_card ? &g_onui_card[0].g : &k_two_seats, 0);
    om_room_join(&ui->room, ui->me, watch);
    enter_room(ui, 0);
}

/* a new room of ours, public, at once: game is a card row, or OM_ONUI_NOGAME (the host picks one in the room) */
static void make_room(om_onui *ui, uint8_t game)
{
    ui->game = game;
    ui->nogame = game >= g_onui_n_card;
    om_room_init(&ui->room, ui->me, ui->nogame ? &k_all_seats : &g_onui_card[game].g, 0);
    enter_room(ui, 1);
    if (ui->inv_after) om_room_invite(&ui->room, ui->me, ui->sent);
    onui_ask_link(ui, OM_LA_CREATE, 0, game);
}

void onui_start_call(om_onui *ui)
{
    om_sess_connect(&ui->sess);
    onui_ask_link(ui, OM_LA_CONNECT, 0, 0);
    ui->check_step = OM_STEP_MODEM;
    ui->sc = OM_SC_CONNECT;
}

void onui_make_held_room(om_onui *ui)
{
    ui->host = 0;
    make_room(ui, ui->host_game);
}

void onui_hold_new_room(om_onui *ui)
{
    ui->host = 1;
    ui->host_game = OM_ONUI_NOGAME;
    if (!ui->sync) onui_make_held_room(ui);
}

void onui_leave_room(om_onui *ui, int send)
{
    om_room_leave(&ui->room, ui->me);
    if (send) onui_ask_link(ui, OM_LA_LEAVE, 0, 0);
    ui->sess.in_room = 0;
    ui->is_host = 0;
    onui_go_to(ui, OM_SC_LOBBY, 0);
}

static void leave_room_screens(om_onui *ui)
{
    if (ui->sc == OM_SC_ROOM || ui->sc == OM_SC_PLAYERS || ui->sc == OM_SC_PLAYER || ui->sc == OM_SC_CHANGE_GAME)
        onui_go_to(ui, OM_SC_LOBBY, 0);
}

void onui_drop_room(om_onui *ui)
{
    ui->sess.in_room = 0;
    ui->is_host = 0;
    leave_room_screens(ui);
}

void om_onui_host(om_onui *ui, uint8_t game)
{
    ui->host = 1;
    ui->host_game = game;
    ui->inv_after = 0;
    if (ui->sess.st == OM_SS_OFF) onui_start_call(ui);
    else if (ui->sess.st != OM_SS_ONLINE || ui->sync) return;   /* made once the helper's room is known */
    else if (ui->sess.in_room)
        onui_open_dialog(ui, OM_DL_HOST_LEAVE, ui->is_host ? "Leave your room?" : "Leave the room?", "");
    else onui_make_held_room(ui);
}

void om_onui_no_card(om_onui *ui)
{
    if (ui->sc != OM_SC_CHANGE_GAME) return;
    onui_go_to(ui, OM_SC_ROOM, ui->act_seat);
    onui_notice(ui, OM_ONUI_NO_CARD);
}

void om_onui_news(om_onui *ui, const char *news, uint16_t frames)
{
    ui->news = news;
    ui->news_n = news && *news ? frames : 0;
}

static void returned_without_room(om_onui *ui)
{   /* a redial: into a room the helper held for us, or into none */
    if (ui->sess.in_room) { onui_open_dialog(ui, OM_DL_REJOIN, "", ""); return; }
    leave_room_screens(ui);
    if (ui->host && ui->sess.st == OM_SS_ONLINE) onui_make_held_room(ui);
}

void om_onui_returned(om_onui *ui, int back, const char *news)
{
    ui->sync = 0;
    if (ui->dl != OM_DL_NONE || back) ui->host = 0;     /* a held New room is dropped, never made later */
    if (ui->dl != OM_DL_NONE) return;
    if (!back) { returned_without_room(ui); return; }
    if (ui->sess.in_room && ui->sc == OM_SC_LOBBY) onui_go_to(ui, OM_SC_ROOM, 0);
    if (back != OM_RET_BACK || !news || !*news) return;
    strncpy(ui->note, news, sizeof ui->note - 1);       /* the box's own: the room's news goes on changing */
    onui_notice(ui, ui->note);
}

void om_onui_count(om_onui *ui, uint8_t seconds)
{
    ui->count = seconds;
    /* over whatever is open, on the room: never a launch unseen */
    if (seconds && ui->dl != OM_DL_COUNT && ui->sess.in_room) {
        if (ui->sc != OM_SC_ROOM) onui_go_to(ui, OM_SC_ROOM, 0);
        ui->mv = 0;
        onui_open_dialog(ui, OM_DL_COUNT, "", "");
    }
    if (!seconds && ui->dl == OM_DL_COUNT) ui->dl = OM_DL_NONE;
}

int om_onui_launch(om_onui *ui, uint8_t kind)
{
    if (!om_sess_needs_disconnect(&ui->sess, kind)) return 1;
    onui_open_dialog(ui, OM_DL_DISCONNECT_TO_PLAY, "Disconnect to play this?", "");
    return 0;
}

void om_onui_remove_q(om_onui *ui, const char *who, uint32_t game)
{
    if (ui->sc != OM_SC_CHANGE_GAME || ui->dl != OM_DL_NONE || !ui->is_host || !ui->sess.in_room) return;
    if (!who || !*who || strlen(who) > OM_NAME_MAX || !game) return;
    strcpy(ui->rm, who);
    ui->rm_game = game;
    onui_go_to(ui, OM_SC_ROOM, ui->act_seat);
    onui_open_dialog(ui, OM_DL_REMOVE, "", "");         /* its words: ondialog.c, of rm and the game's title */
}
