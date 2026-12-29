/* menu/src/onuiroom.c -- our room's screen: its places, what can be done with one, the host's settings and the cursor. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

/* a room's places: its game's seats (P1..), then the members not in a seat, in the room's order */
uint8_t om_onui_room_rows(const om_onui *ui)
{
    uint8_t i, n = ui->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : ui->room.g.seats;
    for (i = 0; i < ui->room.n; i++) n += ui->room.m[i].role != OM_RM_PLAYER;
    return n;
}

int om_onui_room_at(const om_onui *ui, uint8_t row, uint8_t *seat)
{
    const om_room *room = &ui->room;
    uint8_t i, seats = room->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : room->g.seats;
    *seat = 0xFFu;
    if (row < seats) {
        *seat = row;
        for (i = 0; i < room->n; i++)
            if (room->m[i].role == OM_RM_PLAYER && ((room->m[i].seats >> row) & 1u)) return i;
        return -1;
    }
    return om_onui_room_nth(room, (uint8_t)(row - seats));
}

/* the places after the seats: the wait line by its order (queue: the helper's sequence), those watching, the invited */
static uint32_t wait_order(const om_member *member, int index)
{
    return member->role == OM_RM_PLAYER ? 0xFFFFFFFFu : member->role == OM_RM_INVITED ? 0x20000u + (uint32_t)index :
           member->queue ? member->queue : 0x10000u + (uint32_t)index;
}

int om_onui_room_place(const om_room *room, int i)
{
    int j, k = 0;
    uint32_t order;
    if (i < 0 || (order = wait_order(&room->m[i], i)) == 0xFFFFFFFFu) return -1;
    for (j = 0; j < room->n; j++) k += wait_order(&room->m[j], j) < order;
    return k;
}

int om_onui_room_nth(const om_room *room, uint8_t k)
{
    int i;
    for (i = 0; i < room->n; i++)
        if (om_onui_room_place(room, i) == k) return i;
    return -1;
}

static void open_games(om_onui *ui)
{
    ui->n_games = 0;
    onui_go_to(ui, OM_SC_CHANGE_GAME, 0);
    if (ui->room.n > 1) onui_ask_link(ui, OM_LA_GAMES, 0, 0);     /* the latest ROOM's, the invited counted */
}

static void choose_place(om_onui *ui)
{
    uint8_t seat, n = 0;
    int member_i = om_onui_room_at(ui, ui->sel, &seat), is_me;
    const om_member *member = member_i >= 0 ? &ui->room.m[member_i] : 0;
    if (ui->mv) {                                           /* "Move to a seat": this seat, if it is open */
        uint8_t who = (uint8_t)(ui->mv - 1u);
        ui->mv = 0;
        if (member_i < 0 && seat != 0xFFu && om_room_move_seat(&ui->room, ui->me, ui->room.m[who].name,
                                                               seat + 1u) == OM_RR_OK)
            onui_ask_link(ui, OM_LA_MOVE, seat, who);
        return;
    }
    is_me = member && !strcmp(member->name, ui->me);
    if (!member) { if (seat != 0xFFu) ui->acts[n++] = OM_RA_TAKE; }
    else if (is_me && member->role == OM_RM_PLAYER) ui->acts[n++] = OM_RA_WATCH;
    else if (is_me) ui->acts[n++] = member->queue ? OM_RA_UNWAIT : OM_RA_WAIT;
    else {
        if (ui->is_host && member->role == OM_RM_PLAYER) { ui->acts[n++] = OM_RA_MOVE; ui->acts[n++] = OM_RA_BENCH; }
        if (ui->is_host) ui->acts[n++] = OM_RA_KICK;
        ui->acts[n++] = OM_RA_CARD;
    }
    if (!n) return;
    ui->n_acts = n;
    ui->act_m = (int8_t)member_i;
    ui->act_seat = seat;
    if (n == 1) { onui_do_action(ui, ui->acts[0]); return; }      /* one thing to do (the bar's A says it): done at once */
    onui_open_dialog(ui, OM_DL_ROOM_ACT, member ? member->name : "Open seat", "");
    ui->dl_sel = 0;
}

void onui_do_action(om_onui *ui, uint8_t action)
{
    const char *who = ui->act_m >= 0 ? ui->room.m[ui->act_m].name : "";   /* m[] as the popup opened */
    uint8_t member = (uint8_t)ui->act_m;
    switch (action) {
    case OM_RA_TAKE:
        if (om_room_take_seat(&ui->room, ui->me, ui->act_seat + 1u) == OM_RR_OK)   /* the model's seats from 1 */
            onui_ask_link(ui, OM_LA_SEAT, ui->act_seat, 0);                              /* the helper's from 0 */
        break;
    case OM_RA_WATCH:
        if (om_room_watch(&ui->room, ui->me) == OM_RR_OK) onui_ask_link(ui, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
        break;
    case OM_RA_WAIT: case OM_RA_UNWAIT: {                  /* into the line or out of it: the cursor follows us */
        int i = om_room_find(&ui->room, ui->me);
        if ((action == OM_RA_WAIT ? om_room_wait : om_room_unwait)(&ui->room, ui->me) != OM_RR_OK) break;
        onui_ask_link(ui, action == OM_RA_WAIT ? OM_LA_WAIT : OM_LA_UNWAIT, 0, 0);
        ui->sel = (uint8_t)((ui->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : ui->room.g.seats) +
                           om_onui_room_place(&ui->room, i));
        break;
    }
    case OM_RA_MOVE: ui->mv = (uint8_t)(member + 1u); break;
    case OM_RA_BENCH:
        if (om_room_to_watching(&ui->room, ui->me, who) == OM_RR_OK) onui_ask_link(ui, OM_LA_MOVE, OM_LA_SEAT_NONE, member);
        break;
    case OM_RA_KICK: onui_ask_link(ui, OM_LA_KICK, 0, member); break;   /* the helper's room update removes them (no local
                                                            * removal first: it would shift m[] under the request) */
    case OM_RA_CARD:
        memset(&ui->hl, 0, sizeof ui->hl);
        ui->hl.kind = OM_HL_PEER;
        ui->hl.flags = OM_HLP_ROOM;
        strcpy(ui->hl.name, who);
        onui_open_card(ui, OM_SC_ROOM);
        break;
    default: break;
    }
}

uint16_t om_onui_ping_step(unsigned i) { static const uint16_t limits[OM_PING_STEPS] = { 0, 150, 200, 300 };
                                         return limits[i % OM_PING_STEPS]; }

/* the host's settings rows: shown at once; the helper's ROOM then carries them */
static void change_setting(om_onui *ui, uint16_t keys)
{
    if (ui->sel == OM_RROW_PRIV) {
        ui->room.priv ^= 1u;
        onui_ask_link(ui, OM_LA_PRIVATE, ui->room.priv, 0);
    } else if (ui->sel == OM_RROW_PING) {
        unsigned i = 0;
        while (i + 1u < OM_PING_STEPS && om_onui_ping_step(i) != ui->room.ping_max) i++;
        ui->room.ping_max = om_onui_ping_step((i + ((keys & OM_PK_LEFT) ? OM_PING_STEPS - 1u : 1u)) % OM_PING_STEPS);
        onui_ask_link(ui, OM_LA_PINGS, (uint8_t)(ui->room.ping_max / 10u), 0);
    } else {
        ui->room.dmode = (uint8_t)((ui->room.dmode + ((keys & OM_PK_LEFT) ? OM_DM_COUNT - 1u : 1u)) % OM_DM_COUNT);
        onui_ask_link(ui, OM_LA_DELAY, ui->room.dmode, 0);
    }
}

uint8_t om_onui_room_nav(const om_onui *ui, uint16_t keys)
{
    uint8_t seats = ui->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : ui->room.g.seats, columns = seats > 5 ? 2 : 1,
        row = ui->sel,
            rows = om_onui_room_rows(ui), last_seat = seats ? (uint8_t)(seats - 1) : 0;
    if (row >= OM_RROW_PRIV && !ui->is_host) return 0;
    if (row == OM_RROW_PRIV) return (keys & OM_PK_DOWN) ? OM_RROW_DELAY : row;
    if (row == OM_RROW_DELAY) return (keys & OM_PK_UP) ? OM_RROW_PRIV : (keys & OM_PK_DOWN) ? OM_RROW_PING : row;
    if (row == OM_RROW_PING) return (keys & OM_PK_UP) ? OM_RROW_DELAY : (keys & OM_PK_DOWN) ? 0 : row;
    if (row == OM_RROW_WAIT)
        return (keys & OM_PK_UP) && ui->is_host ? OM_RROW_PING : (keys & OM_PK_DOWN) && rows > seats ? seats :
                                  (keys & OM_PK_LEFT) ? last_seat : row;
    if (row < seats) {
        if (keys & OM_PK_UP) return row >= columns ? (uint8_t)(row - columns) : ui->is_host ? OM_RROW_PING : row;
        if (keys & OM_PK_DOWN) return row + columns < seats ? (uint8_t)(row + columns) : OM_RROW_WAIT;
        if ((keys & OM_PK_LEFT) && columns == 2 && (row & 1u)) return (uint8_t)(row - 1);
        if ((keys & OM_PK_RIGHT) && columns == 2 && !(row & 1u) && row + 1u < seats) return (uint8_t)(row + 1);
        return (keys & OM_PK_RIGHT) ? OM_RROW_WAIT : row;
    }
    if ((keys & OM_PK_UP) && row == seats) return OM_RROW_WAIT;
    if (keys & (OM_PK_UP | OM_PK_LEFT)) return row > seats && row < rows ? (uint8_t)(row - 1) : last_seat;
    if ((keys & (OM_PK_DOWN | OM_PK_RIGHT)) && row + 1u < rows) return (uint8_t)(row + 1);
    return row;
}

void onui_press_room(om_onui *ui, uint16_t keys)
{
    if ((keys & OM_PK_B) && ui->mv) { ui->mv = 0; return; }   /* the move canceled */
    if (ui->is_host && !ui->mv && ui->sel >= OM_RROW_PRIV && (keys & (OM_PK_A | OM_PK_LEFT | OM_PK_RIGHT))) {
        change_setting(ui, keys);
        return;
    }
    /* the waiting area's button: the cursor stays on it */
    if (ui->sel == OM_RROW_WAIT && !ui->mv && (keys & OM_PK_A)) {
        const char *label = om_onui_wait_label(ui);
        if (label) onui_do_action(ui, *label == 'W' ? OM_RA_WATCH : *label == 'J' ? OM_RA_WAIT : OM_RA_UNWAIT);
        ui->sel = OM_RROW_WAIT;
        return;
    }
    if (keys & OM_PK_B) { onui_open_dialog(ui, OM_DL_LEAVE_ROOM, "Leave the room?", ""); return; }
    if (keys & OM_PK_A) { choose_place(ui); return; }
    /* the room list, ours kept: B or Z comes back */
    if (keys & OM_PK_Z) { ui->mv = 0; onui_go_to(ui, OM_SC_LOBBY, 0); return; }
    if (!ui->is_host) return;
    if (keys & OM_PK_Y) { ui->act_seat = ui->sel; open_games(ui); }   /* Change game (and Pick game) */
    else if (keys & OM_PK_X) { ui->sc = OM_SC_PLAYERS; ui->sel = 0; }
    else if ((keys & OM_PK_ST) && ui->nogame) onui_open_dialog(ui, OM_DL_CANT_JOIN, "Pick a game first", "");
    else if (keys & OM_PK_ST) { om_room_start(&ui->room, ui->me); onui_ask_link(ui, OM_LA_START, 0, 0); }
}
