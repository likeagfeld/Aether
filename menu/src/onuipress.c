/* menu/src/onuipress.c -- a key press on each of Aether Online's screens. BSD-3-Clause. */
#include <string.h>
#include "onterms.h"
#include "onuiparts.h"

static const char k_leave_first[] = "Leave your room first";   /* the lobby seen from inside our room: look only */

uint8_t om_onui_step(uint8_t sel, uint8_t n, uint16_t keys)
{
    if (!n) return 0;
    if (keys & OM_PK_UP) return sel ? (uint8_t)(sel - 1u) : (keys & OM_PK_REP) ? 0 : (uint8_t)(n - 1u);
    if (keys & OM_PK_DOWN) return sel + 1u < n ? (uint8_t)(sel + 1u) : (keys & OM_PK_REP) ? sel : 0;
    return sel;
}

/* A or X on a room (the Rooms list): in at once as a guest or a watcher; the room's own state follows (OM_LE_ROOM) */
void onui_join_room(om_onui *ui, int watch)
{
    static const om_game_rules dflt = { 2, 2, 1 };
    if (ui->hl.flags & OM_HLF_PRIVATE) { onui_open_dialog(ui, OM_DL_CANT_JOIN, "That room is by invite only", ""); return; }
    om_room_init(&ui->room, ui->hl.name, g_onui_n_card ? &g_onui_card[0].g : &dflt, 0);
    om_room_join(&ui->room, ui->me, watch);
    onui_enter_room(ui, 0);
    onui_ask_link(ui, OM_LA_JOIN, ui->hl.id, (uint32_t)watch);
}

uint8_t om_onui_card_rows(const om_onui *ui, uint8_t rows[3])
{   /* F2.b2: in a room, "Ask to join" first; F2.b1: "Invite to my room" while we are in one */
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

static void send_invite(om_onui *ui, const om_onhl *player)
{
    om_room_invite(&ui->room, ui->me, player->name);
    strcpy(ui->sent, player->name);
    onui_ask_link(ui, OM_LA_INVITE, 0, player->id);
}

void om_onui_press(om_onui *ui, uint16_t keys)
{
    const char *term;
    if (ui->dl != OM_DL_NONE) {
        uint8_t was = ui->dl;
        onui_press_dialog(ui, keys);
        if (was == OM_DL_CANT_JOIN && ui->dl == OM_DL_NONE && ui->badge && ui->sc != OM_SC_LIBRARY)
            onui_open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);     /* an invite that came while the notice was up */
        return;
    }
    if ((keys & OM_PK_R) && (term = om_onui_term(ui)) != 0) {   /* R: the highlighted item's term (G.1, G.2) */
        onui_open_dialog(ui, OM_DL_HELP, term, om_term_line(term));
        return;
    }
    if ((keys & OM_PK_A) && (ui->sc == OM_SC_LOBBY || ui->sc == OM_SC_PLAYERS) && ui->hl.kind == OM_HL_PEER &&
        !strcmp(ui->hl.name, ui->me)) return; /* our own row (ongluerooms.c om_glue_peer's first): nothing */
    switch (ui->sc) {
    case OM_SC_LIBRARY:
        if (ui->sel != 0 || !(keys & OM_PK_A)) return;
        if (ui->sess.st == OM_SS_OFF) onui_open_dialog(ui, OM_DL_GO_ONLINE, "Go online?", "");
        else if (ui->badge) onui_open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);
        else { ui->sc = OM_SC_LOBBY; ui->sel = 0; }
        return;
    case OM_SC_CONNECT:
        if (keys & OM_PK_B) { onui_go_offline(ui); onui_ask_link(ui, OM_LA_DISCONNECT, 0, 0); }
        else if ((keys & OM_PK_A) && ui->sess.st == OM_SS_OFF) onui_start_call(ui);   /* a step failed: Try again */
        return;
    case OM_SC_NAME:
        onui_press_name(ui, keys);
        return;
    case OM_SC_LOBBY:
        if (ui->sess.in_room && (keys & (OM_PK_B | OM_PK_Z))) onui_go_to(ui, OM_SC_ROOM, 0);   /* browsing from our room */
        else if (ui->sess.in_room && (keys & OM_PK_A) && (ui->hl.kind == OM_HL_ROOM || ui->hl.kind == OM_HL_CREATE)) {
            if (ui->hl.kind == OM_HL_ROOM && (ui->hl.flags & OM_HLF_MINE)) onui_go_to(ui, OM_SC_ROOM, 0);
            else onui_open_dialog(ui, OM_DL_CANT_JOIN, k_leave_first, "");
        }
        else if (keys & OM_PK_B) onui_to_library(ui);
        else if (keys & OM_PK_C) onui_open_dialog(ui, OM_DL_DISCONNECT, "Disconnect?", "");
        else if (keys & OM_PK_X) onui_go_to(ui, OM_SC_PLAYERS, 0);
        else if (keys & OM_PK_ST) onui_go_to(ui, OM_SC_SETTINGS, 0);           /* Online settings (F1.b6) */
        else if (!(keys & OM_PK_A)) return;
        else if (ui->hl.kind == OM_HL_PEER) onui_open_card(ui, OM_SC_LOBBY);
        else if (ui->hl.kind == OM_HL_CLASSIC) { onui_to_library(ui); ui->classic = 1; }   /* the library's Classic Online
                                                            * folder (onnet.c OM_ON_F_CLASSIC;
                                                                      the Classic list is gone) */
        else if (ui->hl.kind == OM_HL_ROOM) onui_open_dialog(ui, OM_DL_JOINQ, "", "");   /* Play, Watch or Cancel */
        else { ui->inv_after = 0; onui_hold_new_room(ui); }                     /* New room: open, its game picked inside */
        return;
    case OM_SC_PLAYERS:
        if (keys & OM_PK_B) onui_go_to(ui, ui->sess.in_room ? OM_SC_ROOM : OM_SC_LOBBY, 0);
        else if ((keys & OM_PK_A) && ui->hl.kind == OM_HL_PEER) {
            if (ui->sess.in_room && ui->is_host) send_invite(ui, &ui->hl);    /* Invite (the host's) */
            else onui_open_card(ui, OM_SC_PLAYERS);
        }
        return;
    case OM_SC_PLAYER: {
        uint8_t rows[3], n_rows = om_onui_card_rows(ui, rows);
        if (keys & OM_PK_B) onui_go_to(ui, ui->back, 0);
        else if (!(keys & OM_PK_A) || ui->sel >= n_rows) return;
        else if (rows[ui->sel] == OM_PR_NEW && ui->sess.in_room && ui->back != OM_SC_ROOM)
            onui_open_dialog(ui, OM_DL_CANT_JOIN, k_leave_first, "");
        else if (rows[ui->sel] == OM_PR_NEW) {                         /* the room, then the invite */
            ui->inv_after = (uint8_t)(ui->card.id + 1u);
            strcpy(ui->sent, ui->card.name);
            onui_hold_new_room(ui);
        } else if (rows[ui->sel] == OM_PR_ASK) {                       /* their room: joined */
            om_room_init(&ui->room, ui->card.name, g_onui_n_card ? &g_onui_card[0].g : &k_onui_two_seats, 0);
            om_room_join(&ui->room, ui->me, 0);
            onui_enter_room(ui, 0);
            onui_ask_link(ui, OM_LA_ASKJOIN, 0, ui->card.id);
        }
        else { send_invite(ui, &ui->card); onui_go_to(ui, OM_SC_ROOM, 0); }
        return;
    }
    case OM_SC_SETTINGS:
        if (keys & OM_PK_B) onui_go_to(ui, OM_SC_LOBBY, 0);
        else if (!(keys & OM_PK_A)) return;
        else if (ui->sel == 0) ui->at_start ^= ui->at_start != OM_AT_ALWAYS;
        else if (ui->sel == 1 && om_sess_can_rename(&ui->sess)) onui_name_open(ui, ui->me);   /* F1.b7: from the name */
        else if (ui->sel == 2) ui->pop_all ^= 1;
        else if (ui->sel == 3) ui->modem = ui->modem == 0 ? 8 : ui->modem == 8 ? 4 : 0;   /* Auto, 14400, 28800 */
        else if (ui->sel == 4) onui_open_dialog(ui, OM_DL_CONNTEST, "Connection test", "");
        else if (ui->sel == 5) onui_go_to(ui, OM_SC_TERMS, 0);
        else if (ui->sel == 6) onui_open_dialog(ui, OM_DL_DISCONNECT, "Disconnect?", "");
        return;
    case OM_SC_TERMS:
        if (keys & OM_PK_B) onui_go_to(ui, OM_SC_SETTINGS, 5);
        return;
    case OM_SC_ROOM:
        onui_press_room(ui, keys);
        return;
    case OM_SC_CHANGE_GAME: /* A: the link's row sel (onpicker.c), the room's own (0) none */
        if ((keys & OM_PK_A) && ui->sel && ui->sel < ui->n_games) onui_ask_link(ui, OM_LA_SETGAME, 0, ui->sel);
        if (keys & (OM_PK_A | OM_PK_B)) onui_go_to(ui, OM_SC_ROOM, ui->act_seat);
        return;
    default:
        return;
    }
}
