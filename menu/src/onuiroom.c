/* menu/src/onuiroom.c -- our room's screen: its places, what can be done with one, the host's settings and the
 * cursor. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

static uint8_t seats_of(const om_room *room) { return room->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : room->g.seats; }

uint8_t om_onui_room_rows(const om_onui *ui)
{
    uint8_t i, n = seats_of(&ui->room);
    for (i = 0; i < ui->room.n; i++) n += ui->room.m[i].role != OM_RM_PLAYER;
    return n;
}

int om_onui_room_at(const om_onui *ui, uint8_t row, uint8_t *seat)
{
    const om_room *room = &ui->room;
    uint8_t i, seats = seats_of(room);
    *seat = 0xFFu;
    if (row < seats) {
        *seat = row;
        for (i = 0; i < room->n; i++)
            if (room->m[i].role == OM_RM_PLAYER && ((room->m[i].seats >> row) & 1u)) return i;
        return -1;
    }
    return om_onui_room_nth(room, (uint8_t)(row - seats));
}

#define IN_A_SEAT 0xFFFFFFFFu

/* the places after the seats: the wait line by its order (queue: the helper's sequence), those watching, the invited */
static uint32_t wait_order(const om_member *member, int index)
{
    if (member->role == OM_RM_PLAYER) return IN_A_SEAT;
    if (member->role == OM_RM_INVITED) return 0x20000u + (uint32_t)index;
    return member->queue ? member->queue : 0x10000u + (uint32_t)index;
}

int om_onui_room_place(const om_room *room, int i)
{
    int j, k = 0;
    uint32_t order;
    if (i < 0 || (order = wait_order(&room->m[i], i)) == IN_A_SEAT) return -1;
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
    ui->rm_game = 0;
    onui_go_to(ui, OM_SC_CHANGE_GAME, 0);
    if (ui->room.n > 1) onui_ask_link(ui, OM_LA_GAMES, 0, 0);     /* the latest ROOM's, the invited counted */
}

static void move_to_place(om_onui *ui)
{   /* "Move to a seat": this seat, if it is open */
    uint8_t seat, who = (uint8_t)(ui->mv - 1u);
    int member = om_onui_room_at(ui, ui->sel, &seat);
    ui->mv = 0;
    if (member >= 0 || seat == 0xFFu) return;
    if (om_room_move_seat(&ui->room, ui->me, ui->room.m[who].name, seat + 1u) == OM_RR_OK)
        onui_ask_link(ui, OM_LA_MOVE, seat, who);
}

static uint8_t find_actions(const om_onui *ui, const om_member *member, uint8_t seat, uint8_t *actions)
{   /* member NULL: an open place */
    int is_player = member && member->role == OM_RM_PLAYER;
    uint8_t n = 0;
    if (!member) { if (seat != 0xFFu) actions[n++] = OM_RA_TAKE; }
    else if (!strcmp(member->name, ui->me))
        actions[n++] = is_player ? OM_RA_WATCH : member->queue ? OM_RA_UNWAIT : OM_RA_WAIT;
    else {
        if (ui->is_host && is_player) { actions[n++] = OM_RA_MOVE; actions[n++] = OM_RA_BENCH; }
        if (ui->is_host) actions[n++] = OM_RA_KICK;
        actions[n++] = OM_RA_CARD;
    }
    return n;
}

static void choose_place(om_onui *ui)
{   /* one thing to do is done at once, the bar's A says it */
    uint8_t seat, actions[4], n;
    int i = om_onui_room_at(ui, ui->sel, &seat);
    const om_member *member = i >= 0 ? &ui->room.m[i] : 0;
    if (!(n = find_actions(ui, member, seat, actions))) return;
    memcpy(ui->acts, actions, n);
    ui->n_acts = n;
    ui->act_m = (int8_t)i;
    ui->act_seat = seat;
    if (n == 1) { onui_do_action(ui, actions[0]); return; }
    if (member) strcpy(ui->act_name, member->name);
    onui_open_dialog(ui, OM_DL_ROOM_ACT, member ? ui->act_name : "Open seat", "");
    ui->dl_sel = 0;
}

void onui_follow_member(om_onui *ui)
{   /* the actions and "Move to a seat" stay with their player, and end when that one has left */
    if (ui->act_m < 0) return;
    ui->act_m = (int8_t)om_room_find(&ui->room, ui->act_name);
    if (ui->act_m < 0 && (ui->mv || ui->dl == OM_DL_ROOM_ACT)) onui_notice(ui, "That player has left");
    if (ui->mv) ui->mv = (uint8_t)(ui->act_m + 1);
}

static void change_waiting(om_onui *ui, int wait)
{   /* into the line or out of it: the cursor follows us */
    int i = om_room_find(&ui->room, ui->me);
    if ((wait ? om_room_wait : om_room_unwait)(&ui->room, ui->me) != OM_RR_OK) return;
    onui_ask_link(ui, wait ? OM_LA_WAIT : OM_LA_UNWAIT, 0, 0);
    ui->sel = (uint8_t)(seats_of(&ui->room) + om_onui_room_place(&ui->room, i));
}

#define NO_PEER 0xFFu                   /* sbc.h: a row whose player the link has no number of */

static void open_member_card(om_onui *ui, const om_member *member)
{
    memset(&ui->hl, 0, sizeof ui->hl);
    ui->hl.kind = OM_HL_PEER;
    ui->hl.flags = OM_HLP_ROOM;
    ui->hl.id = member->peer ? member->peer : NO_PEER;
    strcpy(ui->hl.name, member->name);
    onui_open_card(ui, OM_SC_ROOM);
}

void onui_do_action(om_onui *ui, uint8_t action)
{
    const char *who = ui->act_m >= 0 ? ui->room.m[ui->act_m].name : "";
    uint8_t member = (uint8_t)ui->act_m;
    switch (action) {
    case OM_RA_TAKE:                                    /* the model's seats from 1, the helper's from 0 */
        if (om_room_take_seat(&ui->room, ui->me, ui->act_seat + 1u) == OM_RR_OK)
            onui_ask_link(ui, OM_LA_SEAT, ui->act_seat, 0);
        break;
    case OM_RA_WATCH:
        if (om_room_watch(&ui->room, ui->me) == OM_RR_OK) onui_ask_link(ui, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
        break;
    case OM_RA_WAIT: change_waiting(ui, 1); break;
    case OM_RA_UNWAIT: change_waiting(ui, 0); break;
    case OM_RA_MOVE: ui->mv = (uint8_t)(member + 1u); break;
    case OM_RA_BENCH:
        if (om_room_to_watching(&ui->room, ui->me, who) == OM_RR_OK)
            onui_ask_link(ui, OM_LA_MOVE, OM_LA_SEAT_NONE, member);
        break;
    case OM_RA_KICK: onui_ask_link(ui, OM_LA_KICK, 0, member); break;   /* only the helper's ROOM removes: m[] stays */
    case OM_RA_CARD: open_member_card(ui, &ui->room.m[ui->act_m]); break;
    default: break;
    }
}

uint16_t om_onui_ping_step(unsigned i)
{
    static const uint16_t limits[OM_PING_STEPS] = { 0, 150, 200, 300 };
    return limits[i % OM_PING_STEPS];
}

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

static uint8_t nav_from_settings(uint8_t row, uint16_t keys)
{
    if (row == OM_RROW_PRIV) return (keys & OM_PK_DOWN) ? OM_RROW_DELAY : row;
    if (row == OM_RROW_DELAY) return (keys & OM_PK_UP) ? OM_RROW_PRIV : (keys & OM_PK_DOWN) ? OM_RROW_PING : row;
    return (keys & OM_PK_UP) ? OM_RROW_DELAY : (keys & OM_PK_DOWN) ? 0 : row;
}

static uint8_t nav_from_seat(const om_onui *ui, uint8_t row, uint8_t seats, uint16_t keys)
{
    uint8_t columns = seats > 5 ? 2 : 1, is_right = row & 1u;
    if (keys & OM_PK_UP) return row >= columns ? (uint8_t)(row - columns) : ui->is_host ? OM_RROW_PING : row;
    if (keys & OM_PK_DOWN) return row + columns < seats ? (uint8_t)(row + columns) : OM_RROW_WAIT;
    if ((keys & OM_PK_LEFT) && columns == 2 && is_right) return (uint8_t)(row - 1);
    if ((keys & OM_PK_RIGHT) && columns == 2 && !is_right && row + 1u < seats) return (uint8_t)(row + 1);
    return (keys & OM_PK_RIGHT) ? OM_RROW_WAIT : row;
}

uint8_t om_onui_room_nav(const om_onui *ui, uint16_t keys)
{
    uint8_t seats = seats_of(&ui->room), rows = om_onui_room_rows(ui), row = ui->sel;
    uint8_t last_seat = seats ? (uint8_t)(seats - 1) : 0;
    if (row >= OM_RROW_PRIV) return ui->is_host ? nav_from_settings(row, keys) : 0;
    if (row == OM_RROW_WAIT) {
        if ((keys & OM_PK_UP) && ui->is_host) return OM_RROW_PING;
        if ((keys & OM_PK_DOWN) && rows > seats) return seats;
        return (keys & OM_PK_LEFT) ? last_seat : row;
    }
    if (row < seats) return nav_from_seat(ui, row, seats, keys);
    if ((keys & OM_PK_UP) && row == seats) return OM_RROW_WAIT;
    if (keys & (OM_PK_UP | OM_PK_LEFT)) return row > seats && row < rows ? (uint8_t)(row - 1) : last_seat;
    if ((keys & (OM_PK_DOWN | OM_PK_RIGHT)) && row + 1u < rows) return (uint8_t)(row + 1);
    return row;
}

static void press_wait_button(om_onui *ui)
{   /* the cursor stays on it */
    const char *label = om_onui_wait_label(ui);
    if (label) onui_do_action(ui, *label == 'W' ? OM_RA_WATCH : *label == 'J' ? OM_RA_WAIT : OM_RA_UNWAIT);
    ui->sel = OM_RROW_WAIT;
}

void onui_start_game(om_onui *ui)
{
    om_room_start(&ui->room, ui->me);
    onui_ask_link(ui, OM_LA_START, 0, 0);
}

static void press_host_keys(om_onui *ui, uint16_t keys)
{
    int away;
    if (keys & OM_PK_Y) {                               /* Change game, and Pick game */
        ui->act_seat = ui->sel;
        open_games(ui);
    } else if (keys & OM_PK_X) onui_go_to(ui, OM_SC_PLAYERS, 0);
    else if (!(keys & OM_PK_ST)) return;
    else if (ui->nogame) onui_notice(ui, "Pick a game first");
    else if (om_room_coming(&ui->room, &away)) onui_open_dialog(ui, OM_DL_NOT_BACK, "", "");
    else onui_start_game(ui);
}

void onui_press_room(om_onui *ui, uint16_t keys)
{
    int moving = ui->mv != 0;                           /* "Move to a seat": A takes the place, B gives up */
    if ((keys & OM_PK_B) && moving) ui->mv = 0;
    else if (!moving && ui->is_host && ui->sel >= OM_RROW_PRIV && (keys & (OM_PK_A | OM_PK_LEFT | OM_PK_RIGHT)))
        change_setting(ui, keys);
    else if (!moving && ui->sel == OM_RROW_WAIT && (keys & OM_PK_A)) press_wait_button(ui);
    else if (keys & OM_PK_B) onui_open_dialog(ui, OM_DL_LEAVE_ROOM, "Leave the room?", "");
    else if (keys & OM_PK_A) { if (moving) move_to_place(ui); else choose_place(ui); }
    else if (keys & OM_PK_Z) {                          /* the room list, ours kept: B or Z comes back */
        ui->mv = 0;
        onui_go_to(ui, OM_SC_LOBBY, 0);
    } else if (ui->is_host) press_host_keys(ui, keys);
}
