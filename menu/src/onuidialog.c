/* menu/src/onuidialog.c -- Aether Online's dialogs: opened, and a key press on them. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

static uint8_t opens_on_second(uint8_t kind)
{   /* on the button that changes nothing */
    return kind == OM_DL_LEAVE_ROOM || kind == OM_DL_HOST_LEAVE || kind == OM_DL_DISCONNECT || kind == OM_DL_REMOVE ||
           kind == OM_DL_NOT_BACK;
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

void onui_notice(om_onui *ui, const char *text) { onui_open_dialog(ui, OM_DL_CANT_JOIN, text, ""); }

static void leave_our_room(om_onui *ui)
{
    onui_leave_room(ui, 1);
    ui->host = 0;
}

static void press_countdown(om_onui *ui, uint16_t keys)
{   /* B: the host cancels the start, a guest leaves the room */
    if (!(keys & OM_PK_B)) return;
    if (ui->is_host) {
        om_onui_count(ui, 0);
        onui_ask_link(ui, OM_LA_CANCEL, 0, 0);
    } else {
        ui->dl = OM_DL_NONE;
        leave_our_room(ui);
    }
}

/* Up / Down in a dialog that is a list. 1: a row was taken, the dialog is closed */
int onui_press_list(om_onui *ui, uint8_t n_rows, uint16_t keys)
{
    if (keys & (OM_PK_UP | OM_PK_DOWN)) ui->dl_sel = om_onui_step(ui->dl_sel, n_rows, keys);
    else if (keys & (OM_PK_A | OM_PK_B)) {
        ui->dl = OM_DL_NONE;
        return (keys & OM_PK_A) != 0;
    }
    return 0;
}

static void first_button(om_onui *ui, uint8_t kind)
{
    switch (kind) {
    case OM_DL_GO_ONLINE:
    case OM_DL_RECONNECT_FAILED: onui_start_call(ui); break;
    case OM_DL_DISCONNECT:
    case OM_DL_DISCONNECT_TO_PLAY:
        onui_go_offline(ui);
        onui_ask_link(ui, OM_LA_DISCONNECT, 0, 0);
        break;
    case OM_DL_INVITE:
        if (ui->badge) ui->badge--;
        onui_enter_as_guest(ui, ui->inv, 0);
        onui_ask_link(ui, OM_LA_ANSWER, ui->inv_id, 1);
        break;
    case OM_DL_REJOIN:                                  /* the room, and no new one */
        ui->host = 0;
        onui_go_to(ui, OM_SC_ROOM, 0);
        break;
    case OM_DL_LEAVE_ROOM: leave_our_room(ui); break;
    case OM_DL_NOT_BACK: onui_start_game(ui); break;
    case OM_DL_REMOVE: onui_ask_link(ui, OM_LA_SETGAME, 1, ui->rm_game); break;   /* the link: rm out, then the game */
    case OM_DL_UPDATE: ui->upd_key = 1; break;
    case OM_DL_HOST_LEAVE:                              /* the helper's CREATE leaves the old room */
        onui_leave_room(ui, 0);
        onui_make_held_room(ui);
        break;
    default: break;
    }
}

static void second_button(om_onui *ui, uint8_t kind)
{
    switch (kind) {
    case OM_DL_INVITE:
        if (ui->badge) ui->badge--;
        onui_ask_link(ui, OM_LA_ANSWER, ui->inv_id, 0);
        break;
    case OM_DL_UPDATE: ui->upd_key = 2; break;
    case OM_DL_LEAVE_ROOM:
    case OM_DL_HOST_LEAVE: ui->host = 0; break;         /* Stay: no new room either */
    case OM_DL_REJOIN:                                  /* Leave it: then the room held for it, if any */
        onui_leave_room(ui, !ui->host);
        if (ui->host) onui_make_held_room(ui);
        break;
    default: break;
    }
}

static void press_buttons(om_onui *ui, uint8_t kind, uint16_t keys)
{   /* A: the button the cursor is on; B: the second */
    int two = has_two_buttons(kind);
    if (two && (keys & (OM_PK_LEFT | OM_PK_RIGHT))) { ui->dl_sel = (keys & OM_PK_RIGHT) ? 1 : 0; return; }
    if (!(keys & (OM_PK_A | OM_PK_B))) return;
    ui->dl = OM_DL_NONE;
    if ((keys & OM_PK_B) || (two && ui->dl_sel)) second_button(ui, kind);
    else first_button(ui, kind);
}

void onui_press_dialog(om_onui *ui, uint16_t keys)
{
    uint8_t kind = ui->dl;
    switch (kind) {
    case OM_DL_COUNT: press_countdown(ui, keys); break;
    case OM_DL_HELP: if (keys & (OM_PK_R | OM_PK_B)) ui->dl = OM_DL_NONE; break;
    case OM_DL_JOINQ: if (onui_press_list(ui, 3, keys) && ui->dl_sel != OM_JOIN_CANCEL) onui_join_room(ui, ui->dl_sel); break;
    case OM_DL_ROOM_ACT: if (onui_press_list(ui, ui->n_acts, keys)) onui_do_action(ui, ui->acts[ui->dl_sel]); break;
    case OM_DL_CHOICES: onui_press_choices(ui, keys); break;
    case OM_DL_UPDATING: break;
    default: press_buttons(ui, kind, keys); break;
    }
}
