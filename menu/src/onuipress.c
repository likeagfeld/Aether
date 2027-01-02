/* menu/src/onuipress.c -- a key press on each of Aether Online's screens. BSD-3-Clause. */
#include <string.h>
#include "onterms.h"
#include "onuiparts.h"

static const char k_leave_first[] = "Leave your room first";
static const char k_no_shared[] = "You have no game in common";

uint8_t om_onui_step(uint8_t sel, uint8_t n, uint16_t keys)
{
    if (!n) return 0;
    if (keys & OM_PK_UP) return sel ? (uint8_t)(sel - 1u) : (keys & OM_PK_REP) ? 0 : (uint8_t)(n - 1u);
    if (keys & OM_PK_DOWN) return sel + 1u < n ? (uint8_t)(sel + 1u) : (keys & OM_PK_REP) ? sel : 0;
    return sel;
}

void onui_join_room(om_onui *ui, int watch)
{
    if (ui->hl.flags & OM_HLF_PRIVATE) { onui_notice(ui, "That room is by invite only"); return; }
    onui_enter_as_guest(ui, ui->hl.name, watch);
    onui_ask_link(ui, OM_LA_JOIN, ui->hl.id, (uint32_t)watch);
}

uint8_t om_onui_card_rows(const om_onui *ui, uint8_t rows[3])
{   /* a player in a room: "Ask to join" first; "Invite to my room" while we have one */
    uint8_t n = 0;
    if (ui->card.flags == OM_HLP_ROOM && !ui->sess.in_room) rows[n++] = OM_PR_ASK;
    rows[n++] = OM_PR_NEW;
    if (ui->sess.in_room && ui->is_host && ui->back != OM_SC_ROOM) rows[n++] = OM_PR_MINE;
    return n;
}

void onui_open_card(om_onui *ui, uint8_t back)
{
    ui->card = ui->hl;
    ui->back = back;
    onui_go_to(ui, OM_SC_PLAYER, (uint8_t)(ui->sess.in_room && (ui->is_host || back == OM_SC_ROOM) ? 1 : 0));
}

int om_onui_card_blocked(const om_onui *ui, uint8_t row) { return ui->card.no_shared && row != OM_PR_ASK; }

static int send_invite(om_onui *ui, const om_onhl *player)
{   /* 0: not sent */
    if (player->no_shared) { onui_notice(ui, k_no_shared); return 0; }
    om_room_invite(&ui->room, ui->me, player->name);
    strcpy(ui->sent, player->name);
    onui_ask_link(ui, OM_LA_INVITE, 0, player->id);
    return 1;
}

static void press_library(om_onui *ui, uint16_t keys)
{
    if (ui->sel != 0 || !(keys & OM_PK_A)) return;
    if (ui->sess.st == OM_SS_OFF) onui_open_dialog(ui, OM_DL_GO_ONLINE, "Go online?", "");
    else if (ui->badge) onui_open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);
    else onui_go_to(ui, OM_SC_LOBBY, 0);
}

static void press_connect(om_onui *ui, uint16_t keys)
{
    if (keys & OM_PK_B) {
        onui_go_offline(ui);
        onui_ask_link(ui, OM_LA_DISCONNECT, 0, 0);
    } else if (ui->sess.st != OM_SS_OFF) return;
    else if (keys & OM_PK_A) onui_start_call(ui);       /* a step failed: Try again */
    else if ((keys & OM_PK_X) && om_call_via() == OM_VIA_BOTH) {
        om_call_goes_over(OM_VIA_PICKED);
        onui_start_call(ui);
    }
}

static void open_highlighted(om_onui *ui)
{
    uint8_t kind = ui->hl.kind;
    if (kind == OM_HL_PEER) onui_open_card(ui, OM_SC_LOBBY);
    else if (kind == OM_HL_ROOM) onui_open_dialog(ui, OM_DL_JOINQ, "", "");
    else if (kind == OM_HL_CLASSIC) {
        onui_to_library(ui);
        ui->classic = 1;                                /* its Classic Online folder (onnet.c OM_ON_F_CLASSIC) */
    } else {
        ui->inv_after = 0;
        onui_hold_new_room(ui);
    }
}

static int press_lobby_from_room(om_onui *ui, uint16_t keys)
{   /* 1: done; the lobby seen from our room opens no other room */
    int on_room = ui->hl.kind == OM_HL_ROOM, is_ours = on_room && (ui->hl.flags & OM_HLF_MINE);
    if ((keys & (OM_PK_B | OM_PK_Z)) || ((keys & OM_PK_A) && is_ours)) onui_go_to(ui, OM_SC_ROOM, 0);
    else if ((keys & OM_PK_A) && (on_room || ui->hl.kind == OM_HL_CREATE)) onui_notice(ui, k_leave_first);
    else return 0;
    return 1;
}

static void press_lobby(om_onui *ui, uint16_t keys)
{
    if (ui->sess.in_room && press_lobby_from_room(ui, keys)) return;
    if (keys & OM_PK_B) onui_to_library(ui);
    else if (keys & OM_PK_C) onui_open_dialog(ui, OM_DL_DISCONNECT, "Disconnect?", "");
    else if (keys & OM_PK_X) onui_go_to(ui, OM_SC_PLAYERS, 0);
    else if (keys & OM_PK_ST) onui_go_to(ui, OM_SC_SETTINGS, 0);
    else if (keys & OM_PK_A) open_highlighted(ui);
}

static void press_players(om_onui *ui, uint16_t keys)
{
    if (keys & OM_PK_B) onui_go_to(ui, ui->sess.in_room ? OM_SC_ROOM : OM_SC_LOBBY, 0);
    else if (!(keys & OM_PK_A) || ui->hl.kind != OM_HL_PEER) return;
    else if (ui->sess.in_room && ui->is_host) send_invite(ui, &ui->hl);
    else onui_open_card(ui, OM_SC_PLAYERS);
}

static void press_player_card(om_onui *ui, uint16_t keys)
{
    uint8_t rows[3], n_rows = om_onui_card_rows(ui, rows);
    if (keys & OM_PK_B) { onui_go_to(ui, ui->back, 0); return; }
    if (!(keys & OM_PK_A) || ui->sel >= n_rows) return;
    if (om_onui_card_blocked(ui, rows[ui->sel])) { onui_notice(ui, k_no_shared); return; }
    switch (rows[ui->sel]) {
    case OM_PR_NEW:                                     /* the room, then the invite */
        if (ui->sess.in_room && ui->back != OM_SC_ROOM) { onui_notice(ui, k_leave_first); return; }
        ui->inv_after = (uint8_t)(ui->card.id + 1u);
        strcpy(ui->sent, ui->card.name);
        onui_hold_new_room(ui);
        break;
    case OM_PR_ASK:
        onui_enter_as_guest(ui, ui->card.name, 0);
        onui_ask_link(ui, OM_LA_ASKJOIN, 0, ui->card.id);
        break;
    default:
        if (send_invite(ui, &ui->card)) onui_go_to(ui, OM_SC_ROOM, 0);
        break;
    }
}

static void press_settings(om_onui *ui, uint16_t keys)
{
    enum { AT_START, NAME, INVITES, MODEM_SPEED, CONNECTION_TEST, TERMS, DISCONNECT };
    if (keys & OM_PK_B) { onui_go_to(ui, OM_SC_LOBBY, 0); return; }
    if (!(keys & OM_PK_A)) return;
    switch (ui->sel) {
    case AT_START: ui->at_start ^= ui->at_start != OM_AT_ALWAYS; break;
    case NAME: if (om_sess_can_rename(&ui->sess)) onui_name_open(ui, ui->me); break;
    case INVITES: ui->pop_all ^= 1; break;
    case MODEM_SPEED: ui->modem = ui->modem == 0 ? 8 : ui->modem == 8 ? 4 : 0; break;   /* Auto, 14400, 28800 */
    case CONNECTION_TEST: onui_open_dialog(ui, OM_DL_CONNTEST, "Connection test", ""); break;
    case TERMS: onui_go_to(ui, OM_SC_TERMS, 0); break;
    case DISCONNECT: onui_open_dialog(ui, OM_DL_DISCONNECT, "Disconnect?", ""); break;
    default: break;
    }
}

static void press_change_game(om_onui *ui, uint16_t keys)
{
    if ((keys & OM_PK_A) && ui->rm_game) onui_ask_link(ui, OM_LA_SETGAME, 0, ui->rm_game);
    if (keys & (OM_PK_A | OM_PK_B)) onui_go_to(ui, OM_SC_ROOM, ui->act_seat);
}

static void press_screen(om_onui *ui, uint16_t keys)
{
    switch (ui->sc) {
    case OM_SC_LIBRARY: press_library(ui, keys); break;
    case OM_SC_CONNECT: press_connect(ui, keys); break;
    case OM_SC_NAME: onui_press_name(ui, keys); break;
    case OM_SC_LOBBY: press_lobby(ui, keys); break;
    case OM_SC_PLAYERS: press_players(ui, keys); break;
    case OM_SC_PLAYER: press_player_card(ui, keys); break;
    case OM_SC_SETTINGS: press_settings(ui, keys); break;
    case OM_SC_TERMS: if (keys & OM_PK_B) onui_go_to(ui, OM_SC_SETTINGS, 5); break;
    case OM_SC_ROOM: onui_press_room(ui, keys); break;
    case OM_SC_CHANGE_GAME: press_change_game(ui, keys); break;
    default: break;
    }
}

static int is_our_row(const om_onui *ui)
{
    return (ui->sc == OM_SC_LOBBY || ui->sc == OM_SC_PLAYERS) && ui->hl.kind == OM_HL_PEER &&
           !strcmp(ui->hl.name, ui->me);
}

void om_onui_press(om_onui *ui, uint16_t keys)
{
    const char *term;
    if (ui->dl != OM_DL_NONE) {
        uint8_t was = ui->dl;
        onui_press_dialog(ui, keys);
        if (was == OM_DL_CANT_JOIN && ui->dl == OM_DL_NONE && ui->badge && ui->sc != OM_SC_LIBRARY)
            onui_open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);   /* an invite that came while the notice was up */
    } else if ((keys & OM_PK_R) && (term = om_onui_term(ui)) != 0)
        onui_open_dialog(ui, OM_DL_HELP, term, om_term_line(term));
    else if (!(keys & OM_PK_A) || !is_our_row(ui))
        press_screen(ui, keys);
}
