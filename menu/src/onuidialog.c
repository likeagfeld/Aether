/* menu/src/onuidialog.c -- Aether Online's dialogs: opened, and a key press on them. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

static uint8_t opens_on_second(uint8_t kind)
{   /* on the button that changes nothing */
    return kind == OM_DL_LEAVE_ROOM || kind == OM_DL_HOST_LEAVE || kind == OM_DL_DISCONNECT || kind == OM_DL_REMOVE;
}

static int has_two_buttons(uint8_t kind)
{
    return kind != OM_DL_NAME_TAKEN && kind != OM_DL_CANT_JOIN && kind != OM_DL_HELP && kind != OM_DL_ROOM_ACT &&
           kind != OM_DL_CONNTEST && kind != OM_DL_COUNT && kind != OM_DL_JOINQ;
}

void onui_open_dialog(om_onui *ui, uint8_t kind, const char *title, const char *line)
{
    ui->dl = kind;
    ui->dl_sel = opens_on_second(kind);
    ui->dl_title = title;
    ui->dl_line = line;
}

static void join_inviter(om_onui *ui)
{
    static const om_game_rules dflt = { 2, 2, 1 };   /* replaced by the room's own state (OM_LE_ROOM) */
    om_room_init(&ui->room, ui->inv, g_onui_n_card ? &g_onui_card[0].g : &dflt, 0);
    om_room_join(&ui->room, ui->me, 0);
    if (ui->badge) ui->badge--;
    onui_enter_room(ui, 0);
}

void onui_press_dialog(om_onui *ui, uint16_t keys)
{
    uint8_t kind = ui->dl;
    if (kind == OM_DL_COUNT) { /* the start: B, the host's cancels it; a guest's leaves the
                                                            * room, as Leave the room's A */
        if ((keys & OM_PK_B) && ui->is_host) { om_onui_count(ui, 0); onui_ask_link(ui, OM_LA_CANCEL, 0, 0); }
        else if (keys & OM_PK_B) { ui->dl = OM_DL_LEAVE_ROOM; ui->dl_sel = 0; onui_press_dialog(ui, OM_PK_A); }
        return;
    }
    if (kind == OM_DL_HELP) {
        if (keys & (OM_PK_R | OM_PK_B)) ui->dl = OM_DL_NONE;
        return;
    }
    if (kind == OM_DL_JOINQ) {                               /* A on a room: Play, Watch or Cancel */
        if (keys & (OM_PK_UP | OM_PK_DOWN)) ui->dl_sel = om_onui_step(ui->dl_sel, 3, keys);
        else if (keys & (OM_PK_A | OM_PK_B)) {
            ui->dl = OM_DL_NONE;
            if ((keys & OM_PK_A) && ui->dl_sel < 2) onui_join_room(ui, ui->dl_sel);
        }
        return;
    }
    if (kind == OM_DL_ROOM_ACT) {                            /* a room place's actions: Up / Down, A takes one */
        if (keys & (OM_PK_UP | OM_PK_DOWN)) ui->dl_sel = om_onui_step(ui->dl_sel, ui->n_acts, keys);
        else if (keys & (OM_PK_A | OM_PK_B)) {
            ui->dl = OM_DL_NONE;
            if (keys & OM_PK_A) onui_do_action(ui, ui->acts[ui->dl_sel]);
        }
        return;
    }
    if ((keys & (OM_PK_LEFT | OM_PK_RIGHT)) && has_two_buttons(kind)) { ui->dl_sel = (keys & OM_PK_RIGHT) ? 1 : 0;
                                                                      return; }
    if ((keys & OM_PK_A) && ui->dl_sel && has_two_buttons(kind)) keys = OM_PK_B;   /* A on the second button: as B */
    if (keys & OM_PK_B) {
        if (kind == OM_DL_INVITE) {                         /* Decline */
            if (ui->badge) ui->badge--;
            onui_ask_link(ui, OM_LA_ANSWER, 0, 0);
        }
        ui->dl = OM_DL_NONE;
        if (kind == OM_DL_LEAVE_ROOM || kind == OM_DL_HOST_LEAVE) ui->host = 0;   /* Stay: no new room either */
        if (kind == OM_DL_REJOIN) {                         /* Leave it: then the room held for it, if any */
            onui_leave_room(ui, !ui->host);
            if (ui->host) onui_make_held_room(ui);
        }
        return;
    }
    if (!(keys & OM_PK_A)) return;
    ui->dl = OM_DL_NONE;
    switch (kind) {
    case OM_DL_GO_ONLINE:
    case OM_DL_RECONNECT_FAILED:                           /* Try again (B: Stay offline, already offline) */
        onui_start_call(ui);
        break;
    case OM_DL_DISCONNECT:
    case OM_DL_DISCONNECT_TO_PLAY:
        onui_go_offline(ui);
        onui_ask_link(ui, OM_LA_DISCONNECT, 0, 0);
        break;
    case OM_DL_INVITE:
        join_inviter(ui);
        onui_ask_link(ui, OM_LA_ANSWER, 0, 1);
        break;
    case OM_DL_REJOIN:                                     /* Rejoin: the room, and no new one */
        ui->host = 0;
        onui_go_to(ui, OM_SC_ROOM, 0);
        break;
    case OM_DL_LEAVE_ROOM:
        onui_leave_room(ui, 1);
        ui->host = 0;
        break;
    case OM_DL_REMOVE:                                     /* Remove: rm out of the room, then the game (the link) */
        onui_ask_link(ui, OM_LA_SETGAME, 1, ui->rm_game);
        break;
    case OM_DL_HOST_LEAVE:                                 /* the helper's CREATE leaves the old room */
        onui_leave_room(ui, 0);
        onui_make_held_room(ui);
        break;
    default:
        break;
    }
}
