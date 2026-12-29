/* menu/src/onuievent.c -- what the link tells Aether Online's screens (OM_LE_*). BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

static void join_words(char *out, const char *a, const char *b, const char *c)
{   /* into a 48-byte note: a, b, c, cut at its end */
    char *end = out + 47;
    const char *parts[3] = { a, b, c };
    int i;
    for (i = 0; i < 3; i++)
        while (*parts[i] && out < end) *out++ = *parts[i]++;
    *out = 0;
}

static void connect_step_done(om_onui *ui, uint8_t step)
{
    if (ui->sess.st != OM_SS_CONNECTING) return;
    if (step == OM_STEP_LOBBY && !ui->me[0]) {
        ui->check_step = OM_STEP_NAME;
        onui_name_open(ui, "");
        return;
    }
    if (step == OM_STEP_LOBBY || step == OM_STEP_NAME) {
        om_sess_connected(&ui->sess);
        ui->sc = OM_SC_LOBBY;
        ui->sel = 0;
        if (ui->host && !ui->sync) onui_make_held_room(ui);
        return;
    }
    ui->check_step = (uint8_t)(step + 1);
}

void om_onui_event(om_onui *ui, const om_lev *event)
{
    switch (event->kind) {
    case OM_LE_STEP_OK:
        connect_step_done(ui, event->step);
        break;
    case OM_LE_STEP_FAIL:
        if (ui->sess.st == OM_SS_CONNECTING) { om_sess_failed(&ui->sess); ui->check_step = event->step; }
        else if (ui->sess.st == OM_SS_RECONNECTING) {
            om_sess_failed(&ui->sess);
            if (ui->sess.st == OM_SS_OFF) { onui_go_offline(ui); onui_open_dialog(ui, OM_DL_RECONNECT_FAILED, "", ""); }
        }
        break;
    case OM_LE_NAME_TAKEN:
        onui_open_dialog(ui, OM_DL_NAME_TAKEN, "That name is taken", "");
        break;
    case OM_LE_INVITE:
        onui_copy_name(ui->inv, event->room);
        ui->badge++;
        if (ui->sc != OM_SC_LIBRARY && ui->dl != OM_DL_CANT_JOIN) onui_open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);
                                                            /* over a notice (the room's news): opened once it is
                                                             * closed (om_onui_press) */
        break;
    case OM_LE_LINK_LOST:
        om_sess_link_lost(&ui->sess);
        break;
    case OM_LE_INVITED:
        join_words(ui->note, event->step ? "Asked " : "Invited ", ui->sent, event->step
                   ? " to play: no rooms on their menu" : "");
        onui_open_dialog(ui, OM_DL_CANT_JOIN, ui->note, "");
        break;
    case OM_LE_GAMES:                                      /* the helper's playable list (step: rows; 0 none read:
                                                            * the card's list stays) */
        if (ui->sc == OM_SC_CHANGE_GAME && event->step) ui->n_games = event->step;
        break;
    case OM_LE_LEFT:                                       /* a refused JOIN, removed, the room closed */
        if (!ui->sess.in_room) break;
        ui->sess.in_room = 0;
        ui->is_host = 0;
        if (ui->sc == OM_SC_ROOM || ui->sc == OM_SC_PLAYERS || ui->sc == OM_SC_PLAYER || ui->sc == OM_SC_CHANGE_GAME)
            onui_go_to(ui, OM_SC_LOBBY, 0);
        /* fall through */
    case OM_LE_REFUSED: {                                  /* the helper's reason, never silence */
        static const char *const reasons[] = {
            "That player isn't linked", 0, "That room is full", 0, 0, 0, 0, 0, 0, "Only the host can do that",
            "That room is gone", "That room is by invite only", "That room is playing a game", "Pick a game first",
            "Not enough players have the game", "That seat is taken", "The game is starting",
            "Not everyone here has the game" };
        uint8_t code = event->step;
        if (code == OM_ONUI_E_OLD_HELPER && event->kind == OM_LE_REFUSED) {
            onui_open_dialog(ui, OM_DL_CANT_JOIN, OM_ONUI_OLD_HELPER, OM_ONUI_OLD_HELPER_2);
            break;
        }
        onui_open_dialog(ui, OM_DL_CANT_JOIN,
                    code >= 6 && code <= 23 && reasons[code - 6] ? reasons[code - 6] : code == 28 ? OM_ONUI_DISC :
                    event->kind == OM_LE_LEFT ? "You're no longer in the room" : "Not possible right now", "");
        break;
    }
    case OM_LE_RECONNECTED:
        om_sess_connected(&ui->sess);
        break;
    case OM_LE_START:                                      /* step 1: the room's game is not on this card (onlink.c) */
        if (event->step) onui_open_dialog(ui, OM_DL_CANT_JOIN, "You don't have this room's game", "");
        break;
    default:
        break;
    }
}
