/* menu/src/onuievent.c -- what the link tells Aether Online's screens (OM_LE_*). BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

static void join_words(char out[48], const char *a, const char *b, const char *c)
{   /* cut at its end */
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
    } else if (step == OM_STEP_LOBBY || step == OM_STEP_NAME) {
        om_sess_connected(&ui->sess);
        onui_go_to(ui, OM_SC_LOBBY, 0);
        if (ui->host && !ui->sync) onui_make_held_room(ui);
    } else ui->check_step = (uint8_t)(step + 1);
}

static void connect_step_failed(om_onui *ui, uint8_t step)
{
    uint8_t was = ui->sess.st;
    if (was != OM_SS_CONNECTING && was != OM_SS_RECONNECTING) return;
    om_sess_failed(&ui->sess);
    if (was == OM_SS_CONNECTING) ui->check_step = step;
    else if (ui->sess.st == OM_SS_OFF) {
        onui_go_offline(ui);
        onui_open_dialog(ui, OM_DL_RECONNECT_FAILED, "", "");
    }
}

void om_onui_invite_due(om_onui *ui)
{
    if (ui->badge && ui->sc != OM_SC_LIBRARY && ui->dl == OM_DL_NONE && ui->sess.st == OM_SS_ONLINE && !ui->sync)
        onui_open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);
}

static void invited(om_onui *ui, uint8_t id, const char *room)
{   /* behind an open box it waits: om_onui_invite_due */
    onui_copy_name(ui->inv, room);
    ui->inv_id = id;
    ui->badge++;
    om_onui_invite_due(ui);
}

static void invite_sent(om_onui *ui, int only_asked)
{
    join_words(ui->note, only_asked ? "Asked " : "Invited ", ui->sent,
               only_asked ? " to play: no rooms on their menu" : "");
    onui_notice(ui, ui->note);
}

#define FIRST_REASON 6u                 /* the helper's refusals from this number on (sbc.h SB_E_*) */
#define E_DISC       28u

static const char *reason_of(uint8_t code)
{   /* NULL: no words for it */
    static const char *const reasons[] = {
        "That player isn't linked", 0, "That room is full", 0, 0, 0, 0, 0, 0, "Only the host can do that",
        "That room is gone", "That room is by invite only", "That room is playing a game", "Pick a game first",
        "Not enough players have the game", "That seat is taken", "The game is starting",
        "Not everyone here has the game" };
    if (code == E_DISC) return OM_ONUI_DISC;
    if (code < FIRST_REASON || code >= FIRST_REASON + sizeof reasons / sizeof reasons[0]) return 0;
    return reasons[code - FIRST_REASON];
}

static void refused(om_onui *ui, uint8_t code)
{
    const char *reason = reason_of(code);
    if (code == OM_ONUI_E_OLD_HELPER) onui_open_dialog(ui, OM_DL_CANT_JOIN, OM_ONUI_OLD_HELPER, OM_ONUI_OLD_HELPER_2);
    else onui_notice(ui, reason ? reason : "Not possible right now");
}

static void left_room(om_onui *ui, uint8_t code)
{   /* a refused JOIN, removed, the room closed */
    const char *reason = reason_of(code);
    if (!ui->sess.in_room) return;
    onui_drop_room(ui);
    onui_notice(ui, reason ? reason : "You're no longer in the room");
}

void om_onui_event(om_onui *ui, const om_lev *event)
{
    switch (event->kind) {
    case OM_LE_STEP_OK: connect_step_done(ui, event->step); break;
    case OM_LE_STEP_FAIL: connect_step_failed(ui, event->step); break;
    case OM_LE_NAME_TAKEN: onui_open_dialog(ui, OM_DL_NAME_TAKEN, "That name is taken", ""); break;
    case OM_LE_INVITE: invited(ui, event->step, event->room); break;
    case OM_LE_LINK_LOST: om_sess_link_lost(&ui->sess); break;
    case OM_LE_INVITED: invite_sent(ui, event->step); break;
    case OM_LE_GAMES:                   /* step: the helper's playable rows; none read: the card's list stays */
        if (ui->sc == OM_SC_CHANGE_GAME && event->step) ui->n_games = event->step;
        break;
    case OM_LE_ROOM: onui_follow_member(ui); break;
    case OM_LE_LEFT: left_room(ui, event->step); break;
    case OM_LE_REFUSED: refused(ui, event->step); break;
    case OM_LE_RECONNECTED: om_sess_connected(&ui->sess); break;
    case OM_LE_START:                   /* step 1: the room's game is not on this card (onlink.c) */
        if (event->step) onui_notice(ui, "You don't have this room's game");
        break;
    default: break;
    }
}
