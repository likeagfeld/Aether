/* menu/src/onui.c -- see onui.h. BSD-3-Clause. */
#include "onui.h"
#include "onterms.h"
#include <string.h>

static const om_ongame *s_card;
static uint8_t s_n_card;

void om_onui_set_card(const om_ongame *games, uint8_t n) { s_card = games; s_n_card = n; }
const om_ongame *om_onui_card(uint8_t *n) { *n = s_n_card; return s_card; }

static void copy_name(char *out, const char *s)
{
    uint8_t i = 0;
    while (s[i] && i < OM_NAME_MAX) { out[i] = s[i]; i++; }
    out[i] = 0;
}

void om_onui_init(om_onui *ui, const char *name)
{
    memset(ui, 0, sizeof *ui);
    om_sess_init(&ui->sess);
    copy_name(ui->me, name);
    ui->sc = OM_SC_LIBRARY;
    ui->pop_all = 1;
}

static void ask_link(om_onui *ui, uint8_t kind, uint8_t a, uint32_t b)
{
    ui->act.kind = kind;
    ui->act.a = a;
    ui->act.b = b;
}

static uint8_t opens_on_second(uint8_t kind)
{   /* on the button that changes nothing */
    return kind == OM_DL_LEAVE_ROOM || kind == OM_DL_HOST_LEAVE || kind == OM_DL_DISCONNECT || kind == OM_DL_REMOVE;
}
static int has_two_buttons(uint8_t kind)
{
    return kind != OM_DL_NAME_TAKEN && kind != OM_DL_CANT_JOIN && kind != OM_DL_HELP && kind != OM_DL_ROOM_ACT &&
           kind != OM_DL_CONNTEST && kind != OM_DL_COUNT && kind != OM_DL_JOINQ;
}

static void open_dialog(om_onui *ui, uint8_t kind, const char *title, const char *line)
{
    ui->dl = kind;
    ui->dl_sel = opens_on_second(kind);
    ui->dl_title = title;
    ui->dl_line = line;
}

static void to_library(om_onui *ui)
{
    ui->sc = OM_SC_LIBRARY;
    ui->sel = 0;
}

static void go_offline(om_onui *ui)
{
    om_sess_disconnect(&ui->sess);
    ui->is_host = 0;
    ui->host = 0;
    to_library(ui);
}

static void enter_room(om_onui *ui, int host)
{
    ui->is_host = (uint8_t)host;
    ui->sess.in_room = 1;
    ui->sc = OM_SC_ROOM;
    ui->sel = 0;
}

static const om_game_rules k_two_seats = { 2, 2, 1 }, k_all_seats = { OM_SEATS_MAX, 2, 1 };   /* the helper's seats */
/* a new room of ours, public, at once: game is a card row, or OM_ONUI_NOGAME (the host picks one in the room) */
static void make_room(om_onui *ui, uint8_t game)
{
    ui->game = game;
    ui->nogame = game >= s_n_card;
    om_room_init(&ui->room, ui->me, ui->nogame ? &k_all_seats : &s_card[game].g, 0);
    enter_room(ui, 1);
    if (ui->inv_after) om_room_invite(&ui->room, ui->me, ui->sent);
    ask_link(ui, OM_LA_CREATE, 0, game);
}

static void join_words(char *out, const char *a, const char *b, const char *c)
{   /* into a 48-byte note: a, b, c, cut at its end */
    char *end = out + 47;
    const char *parts[3] = { a, b, c };
    int i;
    for (i = 0; i < 3; i++)
        while (*parts[i] && out < end) *out++ = *parts[i]++;
    *out = 0;
}

static void join_inviter(om_onui *ui)
{
    static const om_game_rules dflt = { 2, 2, 1 };   /* replaced by the room's own state (OM_LE_ROOM) */
    om_room_init(&ui->room, ui->inv, s_n_card ? &s_card[0].g : &dflt, 0);
    om_room_join(&ui->room, ui->me, 0);
    if (ui->badge) ui->badge--;
    enter_room(ui, 0);
}

static void go_to(om_onui *ui, uint8_t screen, uint8_t row)
{
    ui->sc = screen;
    ui->sel = row;
}

/* A or X on a room (the Rooms list): in at once as a guest or a watcher; the room's own state follows (OM_LE_ROOM) */
static void join_room(om_onui *ui, int watch)
{
    static const om_game_rules dflt = { 2, 2, 1 };
    if (ui->hl.flags & OM_HLF_PRIVATE) { open_dialog(ui, OM_DL_CANT_JOIN, "That room is by invite only", ""); return; }
    om_room_init(&ui->room, ui->hl.name, s_n_card ? &s_card[0].g : &dflt, 0);
    om_room_join(&ui->room, ui->me, watch);
    enter_room(ui, 0);
    ask_link(ui, OM_LA_JOIN, ui->hl.id, (uint32_t)watch);
}

uint8_t om_onui_card_rows(const om_onui *ui, uint8_t rows[3])
{   /* F2.b2: in a room, "Ask to join" first; F2.b1: "Invite to my room" while we are in one */
    uint8_t n = 0;
    if (ui->card.flags == OM_HLP_ROOM && !ui->sess.in_room) rows[n++] = OM_PR_ASK;
    rows[n++] = OM_PR_NEW;
    if (ui->sess.in_room && ui->is_host && ui->back != OM_SC_ROOM) rows[n++] = OM_PR_MINE;
    return n;
}

static void open_card(om_onui *ui, uint8_t back)
{
    ui->card = ui->hl;
    ui->back = back;
    go_to(ui, OM_SC_PLAYER, (uint8_t)(ui->sess.in_room && (ui->is_host || back == OM_SC_ROOM) ? 1 : 0));
}

static void send_invite(om_onui *ui, const om_onhl *player)
{
    om_room_invite(&ui->room, ui->me, player->name);
    strcpy(ui->sent, player->name);
    ask_link(ui, OM_LA_INVITE, 0, player->id);
}

static const char *const k_delay_modes[OM_DM_COUNT][2] = { { "Adaptive", "Adaptive delay" }, { "Fixed", "Fixed delay" },
                                                     { "At breaks", "Delay at breaks" },
                                                     { "Per player", "Per player delay" } };
const char *om_onui_dmode_name(uint8_t dmode) { return k_delay_modes[dmode < OM_DM_COUNT ? dmode : 0][0]; }
const char *om_onui_dmode_term(uint8_t dmode) { return k_delay_modes[dmode < OM_DM_COUNT ? dmode : 0][1]; }

void om_onui_invite_toast(const om_onui *ui, char *out, unsigned cap)
{
    static const char tail[] = " invites you \xC2\xB7 Aether Online";
    unsigned n = 0, i;
    if (!cap) return;
    for (i = 0; ui->inv[i] && i < OM_NAME_MAX && n + 1 < cap; i++) out[n++] = ui->inv[i];
    for (i = 0; tail[i] && n + 1 < cap; i++) out[n++] = tail[i];
    out[n] = 0;
}

const char *om_onui_term(const om_onui *ui)
{
    int i;
    switch (ui->sc) {
    case OM_SC_ROOM:
        if (ui->sel == OM_RROW_WAIT) return "Watching";
        if (ui->is_host && ui->sel == OM_RROW_PRIV) return "Private";
        if (ui->is_host && ui->sel == OM_RROW_DELAY) return om_onui_dmode_term(ui->room.dmode);
        if (ui->is_host) return "Host";
        i = om_room_find(&ui->room, ui->me);
        return i >= 0 && ui->room.m[i].role == OM_RM_WATCHER ? "Watching" :
               i >= 0 && ui->room.m[i].st == OM_ST_READY ? "Ready" : "Seat";
    case OM_SC_LOBBY:
        return ui->hl.kind == OM_HL_PEER ? "Lobby" : ui->hl.kind == OM_HL_CLASSIC ? "Classic games" :
               ui->hl.kind == OM_HL_ROOM && (ui->hl.flags & OM_HLF_PRIVATE) ? "Private" : "Room";
    case OM_SC_PLAYERS: return "Lobby";
    case OM_SC_PLAYER: return "Ping";
    default: return 0;
    }
}

static void start_call(om_onui *ui)
{
    om_sess_connect(&ui->sess);
    ask_link(ui, OM_LA_CONNECT, 0, 0);
    ui->check_step = OM_STEP_MODEM;
    ui->sc = OM_SC_CONNECT;
}

static void make_held_room(om_onui *ui)
{
    ui->host = 0;
    make_room(ui, ui->host_game);
}

static void hold_new_room(om_onui *ui)
{
    ui->host = 1;
    ui->host_game = OM_ONUI_NOGAME;
    if (!ui->sync) make_held_room(ui);
}

void om_onui_host(om_onui *ui, uint8_t game)
{
    ui->host = 1;
    ui->host_game = game;
    ui->inv_after = 0;
    if (ui->sess.st == OM_SS_OFF) start_call(ui);
    else if (ui->sess.st != OM_SS_ONLINE || ui->sync) return;   /* once the helper's room is known (om_onui_returned) */
    else if (ui->sess.in_room)
        open_dialog(ui, OM_DL_HOST_LEAVE, ui->is_host ? "Leave your room?" : "Leave the room?", "");
    else make_held_room(ui);
}

const char om_onui_keys[] = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ_";
static const uint8_t k_row_starts[5] = { 0, 10, 20, 30, OM_KEY_LT };   /* each key row's first key */

static void name_open(om_onui *ui, const char *name)
{   /* from name, the cursor after it, on A */
    copy_name(ui->edit, name);
    ui->cur = (uint8_t)strlen(ui->edit);
    ui->key = 10;
    ui->sc = OM_SC_NAME;
    ui->sel = 0;
}

static void name_cancel(om_onui *ui)
{   /* renaming: back to Online settings; the first time: the call hung up */
    if (ui->sess.st == OM_SS_ONLINE) go_to(ui, OM_SC_SETTINGS, 1);
    else { go_offline(ui); ask_link(ui, OM_LA_DISCONNECT, 0, 0); }
}

static void key_move(om_onui *ui, uint16_t keys)
{   /* the D-pad over the rows (no wrap); < > under 1 2, Delete under 3-6, Done under 7-0 */
    uint8_t row = 0, column, row_len;
    while (row < 4 && ui->key >= k_row_starts[row + 1]) row++;
    column = (uint8_t)(ui->key - k_row_starts[row]);
    row_len = (uint8_t)((row < 4 ? k_row_starts[row + 1] : OM_KEY_N) - k_row_starts[row]);
    if (row == 4) column = (uint8_t)(column < 2 ? column : column == 2 ? 2 : 6);   /* as a column of the rows above */
    if ((keys & OM_PK_LEFT) && ui->key > k_row_starts[row]) ui->key--;
    else if ((keys & OM_PK_RIGHT) && ui->key + 1u < k_row_starts[row] + row_len) ui->key++;
    else if ((keys & OM_PK_UP) && row) {
        row--;
        row_len = (uint8_t)(k_row_starts[row + 1] - k_row_starts[row]);
        ui->key = (uint8_t)(k_row_starts[row] + (column < row_len ? column : row_len - 1u));
    } else if ((keys & OM_PK_DOWN) && row < 4)
        ui->key = (uint8_t)(row < 3 ? k_row_starts[row + 1] + (column < (row < 2 ? 10 : 7) ? column : 6)
                            : OM_KEY_LT + (column < 2 ? column : column < 6 ? 2 : 3));
}

static void press_name(om_onui *ui, uint16_t keys)
{
    uint8_t len = (uint8_t)strlen(ui->edit), key = ui->key;
    if (keys & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)) { key_move(ui, keys); return; }
    if (keys & OM_PK_X) { name_cancel(ui); return; }         /* X, not C: C is often confirm */
    if ((keys & OM_PK_B) && !len) { name_cancel(ui); return; }
    if (keys & OM_PK_B) key = OM_KEY_DEL;                      /* the letter before the cursor */
    else if (keys & OM_PK_ST) key = OM_KEY_DONE;
    else if (!(keys & OM_PK_A)) return;
    if (key < OM_KEY_LT) {                                   /* a letter at the cursor */
        if (len >= OM_NAME_MAX) return;
        memmove(ui->edit + ui->cur + 1, ui->edit + ui->cur, (size_t)(len - ui->cur + 1u));
        ui->edit[ui->cur++] = om_onui_keys[key];
    } else if (key == OM_KEY_LT) { if (ui->cur) ui->cur--; }
    else if (key == OM_KEY_GT) { if (ui->cur < len) ui->cur++; }
    else if (key == OM_KEY_DEL) {
        if (!ui->cur) return;
        memmove(ui->edit + ui->cur - 1, ui->edit + ui->cur, (size_t)(len - ui->cur + 1u));
        ui->cur--;
    } else if (om_name_valid(ui->edit)) {                   /* Done (dimmed while the name is not valid) */
        strcpy(ui->me, ui->edit);
        ask_link(ui, OM_LA_NAME, 0, 0);
        if (ui->sess.st == OM_SS_ONLINE) go_to(ui, OM_SC_SETTINGS, 1);   /* F1.b7: a new name, from Online settings */
    }
}

static void do_action(om_onui *ui, uint8_t ra);
static const char k_leave_first[] = "Leave your room first";   /* the lobby seen from inside our room: look only */

static void open_games(om_onui *ui)
{
    ui->n_games = 0;
    go_to(ui, OM_SC_CHANGE_GAME, 0);
    if (ui->room.n > 1) ask_link(ui, OM_LA_GAMES, 0, 0);     /* the latest ROOM's, the invited counted */
}

static void leave_room(om_onui *ui, int send)
{
    om_room_leave(&ui->room, ui->me);
    if (send) ask_link(ui, OM_LA_LEAVE, 0, 0);
    ui->sess.in_room = 0;
    ui->is_host = 0;
    ui->sc = OM_SC_LOBBY;
    ui->sel = 0;
}

static void press_dialog(om_onui *ui, uint16_t keys)
{
    uint8_t kind = ui->dl;
    if (kind == OM_DL_COUNT) { /* the start: B, the host's cancels it; a guest's leaves the
                                                            * room, as Leave the room's A */
        if ((keys & OM_PK_B) && ui->is_host) { om_onui_count(ui, 0); ask_link(ui, OM_LA_CANCEL, 0, 0); }
        else if (keys & OM_PK_B) { ui->dl = OM_DL_LEAVE_ROOM; ui->dl_sel = 0; press_dialog(ui, OM_PK_A); }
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
            if ((keys & OM_PK_A) && ui->dl_sel < 2) join_room(ui, ui->dl_sel);
        }
        return;
    }
    if (kind == OM_DL_ROOM_ACT) {                            /* a room place's actions: Up / Down, A takes one */
        if (keys & (OM_PK_UP | OM_PK_DOWN)) ui->dl_sel = om_onui_step(ui->dl_sel, ui->n_acts, keys);
        else if (keys & (OM_PK_A | OM_PK_B)) {
            ui->dl = OM_DL_NONE;
            if (keys & OM_PK_A) do_action(ui, ui->acts[ui->dl_sel]);
        }
        return;
    }
    if ((keys & (OM_PK_LEFT | OM_PK_RIGHT)) && has_two_buttons(kind)) { ui->dl_sel = (keys & OM_PK_RIGHT) ? 1 : 0;
                                                                      return; }
    if ((keys & OM_PK_A) && ui->dl_sel && has_two_buttons(kind)) keys = OM_PK_B;   /* A on the second button: as B */
    if (keys & OM_PK_B) {
        if (kind == OM_DL_INVITE) {                         /* Decline */
            if (ui->badge) ui->badge--;
            ask_link(ui, OM_LA_ANSWER, 0, 0);
        }
        ui->dl = OM_DL_NONE;
        if (kind == OM_DL_LEAVE_ROOM || kind == OM_DL_HOST_LEAVE) ui->host = 0;   /* Stay: no new room either */
        if (kind == OM_DL_REJOIN) {                         /* Leave it: then the room held for it, if any */
            leave_room(ui, !ui->host);
            if (ui->host) make_held_room(ui);
        }
        return;
    }
    if (!(keys & OM_PK_A)) return;
    ui->dl = OM_DL_NONE;
    switch (kind) {
    case OM_DL_GO_ONLINE:
    case OM_DL_RECONNECT_FAILED:                           /* Try again (B: Stay offline, already offline) */
        start_call(ui);
        break;
    case OM_DL_DISCONNECT:
    case OM_DL_DISCONNECT_TO_PLAY:
        go_offline(ui);
        ask_link(ui, OM_LA_DISCONNECT, 0, 0);
        break;
    case OM_DL_INVITE:
        join_inviter(ui);
        ask_link(ui, OM_LA_ANSWER, 0, 1);
        break;
    case OM_DL_REJOIN:                                     /* Rejoin: the room, and no new one */
        ui->host = 0;
        go_to(ui, OM_SC_ROOM, 0);
        break;
    case OM_DL_LEAVE_ROOM:
        leave_room(ui, 1);
        ui->host = 0;
        break;
    case OM_DL_REMOVE:                                     /* Remove: rm out of the room, then the game (the link) */
        ask_link(ui, OM_LA_SETGAME, 1, ui->rm_game);
        break;
    case OM_DL_HOST_LEAVE:                                 /* the helper's CREATE leaves the old room */
        leave_room(ui, 0);
        make_held_room(ui);
        break;
    default:
        break;
    }
}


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

const char *om_onui_ra_name(uint8_t action)
{
    static const char *const names[] = { "Take this seat", "Watch", "Join the wait line",
                                     "Watch instead", "Move to a seat", "Move to watching", "Remove from room",
                                     "Player card" };
    return action < sizeof names / sizeof names[0] ? names[action] : "";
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
            ask_link(ui, OM_LA_MOVE, seat, who);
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
    if (n == 1) { do_action(ui, ui->acts[0]); return; }      /* one thing to do (the bar's A says it): done at once */
    open_dialog(ui, OM_DL_ROOM_ACT, member ? member->name : "Open seat", "");
    ui->dl_sel = 0;
}

static void do_action(om_onui *ui, uint8_t action)
{
    const char *who = ui->act_m >= 0 ? ui->room.m[ui->act_m].name : "";   /* m[] as the popup opened */
    uint8_t member = (uint8_t)ui->act_m;
    switch (action) {
    case OM_RA_TAKE:
        if (om_room_take_seat(&ui->room, ui->me, ui->act_seat + 1u) == OM_RR_OK)   /* the model's seats from 1 */
            ask_link(ui, OM_LA_SEAT, ui->act_seat, 0);                              /* the helper's from 0 */
        break;
    case OM_RA_WATCH:
        if (om_room_watch(&ui->room, ui->me) == OM_RR_OK) ask_link(ui, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
        break;
    case OM_RA_WAIT: case OM_RA_UNWAIT: {                  /* into the line or out of it: the cursor follows us */
        int i = om_room_find(&ui->room, ui->me);
        if ((action == OM_RA_WAIT ? om_room_wait : om_room_unwait)(&ui->room, ui->me) != OM_RR_OK) break;
        ask_link(ui, action == OM_RA_WAIT ? OM_LA_WAIT : OM_LA_UNWAIT, 0, 0);
        ui->sel = (uint8_t)((ui->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : ui->room.g.seats) +
                           om_onui_room_place(&ui->room, i));
        break;
    }
    case OM_RA_MOVE: ui->mv = (uint8_t)(member + 1u); break;
    case OM_RA_BENCH:
        if (om_room_to_watching(&ui->room, ui->me, who) == OM_RR_OK) ask_link(ui, OM_LA_MOVE, OM_LA_SEAT_NONE, member);
        break;
    case OM_RA_KICK: ask_link(ui, OM_LA_KICK, 0, member); break;   /* the helper's room update removes them (no local
                                                            * removal first: it would shift m[] under the request) */
    case OM_RA_CARD:
        memset(&ui->hl, 0, sizeof ui->hl);
        ui->hl.kind = OM_HL_PEER;
        ui->hl.flags = OM_HLP_ROOM;
        strcpy(ui->hl.name, who);
        open_card(ui, OM_SC_ROOM);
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
        ask_link(ui, OM_LA_PRIVATE, ui->room.priv, 0);
    } else if (ui->sel == OM_RROW_PING) {
        unsigned i = 0;
        while (i + 1u < OM_PING_STEPS && om_onui_ping_step(i) != ui->room.ping_max) i++;
        ui->room.ping_max = om_onui_ping_step((i + ((keys & OM_PK_LEFT) ? OM_PING_STEPS - 1u : 1u)) % OM_PING_STEPS);
        ask_link(ui, OM_LA_PINGS, (uint8_t)(ui->room.ping_max / 10u), 0);
    } else {
        ui->room.dmode = (uint8_t)((ui->room.dmode + ((keys & OM_PK_LEFT) ? OM_DM_COUNT - 1u : 1u)) % OM_DM_COUNT);
        ask_link(ui, OM_LA_DELAY, ui->room.dmode, 0);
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

const char *om_onui_wait_label(const om_onui *ui)
{
    int i = om_room_find(&ui->room, ui->me);
    if (i < 0 || ui->room.m[i].role == OM_RM_INVITED) return 0;
    return ui->room.m[i].role == OM_RM_PLAYER ? "Watch" : ui->room.m[i].queue ? "Leave the wait line"
        : "Join the wait line";
}

static void press_room(om_onui *ui, uint16_t keys)
{
    if ((keys & OM_PK_B) && ui->mv) { ui->mv = 0; return; }   /* the move canceled */
    if (ui->is_host && !ui->mv && ui->sel >= OM_RROW_PRIV && (keys & (OM_PK_A | OM_PK_LEFT | OM_PK_RIGHT))) {
        change_setting(ui, keys);
        return;
    }
    /* the waiting area's button: the cursor stays on it */
    if (ui->sel == OM_RROW_WAIT && !ui->mv && (keys & OM_PK_A)) {
        const char *label = om_onui_wait_label(ui);
        if (label) do_action(ui, *label == 'W' ? OM_RA_WATCH : *label == 'J' ? OM_RA_WAIT : OM_RA_UNWAIT);
        ui->sel = OM_RROW_WAIT;
        return;
    }
    if (keys & OM_PK_B) { open_dialog(ui, OM_DL_LEAVE_ROOM, "Leave the room?", ""); return; }
    if (keys & OM_PK_A) { choose_place(ui); return; }
    /* the room list, ours kept: B or Z comes back */
    if (keys & OM_PK_Z) { ui->mv = 0; go_to(ui, OM_SC_LOBBY, 0); return; }
    if (!ui->is_host) return;
    if (keys & OM_PK_Y) { ui->act_seat = ui->sel; open_games(ui); }   /* Change game (and Pick game) */
    else if (keys & OM_PK_X) { ui->sc = OM_SC_PLAYERS; ui->sel = 0; }
    else if ((keys & OM_PK_ST) && ui->nogame) open_dialog(ui, OM_DL_CANT_JOIN, "Pick a game first", "");
    else if (keys & OM_PK_ST) { om_room_start(&ui->room, ui->me); ask_link(ui, OM_LA_START, 0, 0); }
}

uint8_t om_onui_step(uint8_t sel, uint8_t n, uint16_t keys)
{
    if (!n) return 0;
    if (keys & OM_PK_UP) return sel ? (uint8_t)(sel - 1u) : (keys & OM_PK_REP) ? 0 : (uint8_t)(n - 1u);
    if (keys & OM_PK_DOWN) return sel + 1u < n ? (uint8_t)(sel + 1u) : (keys & OM_PK_REP) ? sel : 0;
    return sel;
}

void om_onui_press(om_onui *ui, uint16_t keys)
{
    const char *term;
    if (ui->dl != OM_DL_NONE) {
        uint8_t was = ui->dl;
        press_dialog(ui, keys);
        if (was == OM_DL_CANT_JOIN && ui->dl == OM_DL_NONE && ui->badge && ui->sc != OM_SC_LIBRARY)
            open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);     /* an invite that came while the notice was up */
        return;
    }
    if ((keys & OM_PK_R) && (term = om_onui_term(ui)) != 0) {   /* R: the highlighted item's term (G.1, G.2) */
        open_dialog(ui, OM_DL_HELP, term, om_term_line(term));
        return;
    }
    if ((keys & OM_PK_A) && (ui->sc == OM_SC_LOBBY || ui->sc == OM_SC_PLAYERS) && ui->hl.kind == OM_HL_PEER &&
        !strcmp(ui->hl.name, ui->me)) return; /* our own row (ongluerooms.c om_glue_peer's first): nothing */
    switch (ui->sc) {
    case OM_SC_LIBRARY:
        if (ui->sel != 0 || !(keys & OM_PK_A)) return;
        if (ui->sess.st == OM_SS_OFF) open_dialog(ui, OM_DL_GO_ONLINE, "Go online?", "");
        else if (ui->badge) open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);
        else { ui->sc = OM_SC_LOBBY; ui->sel = 0; }
        return;
    case OM_SC_CONNECT:
        if (keys & OM_PK_B) { go_offline(ui); ask_link(ui, OM_LA_DISCONNECT, 0, 0); }
        else if ((keys & OM_PK_A) && ui->sess.st == OM_SS_OFF) start_call(ui);   /* a step failed: Try again */
        return;
    case OM_SC_NAME:
        press_name(ui, keys);
        return;
    case OM_SC_LOBBY:
        if (ui->sess.in_room && (keys & (OM_PK_B | OM_PK_Z))) go_to(ui, OM_SC_ROOM, 0);   /* browsing from our room */
        else if (ui->sess.in_room && (keys & OM_PK_A) && (ui->hl.kind == OM_HL_ROOM || ui->hl.kind == OM_HL_CREATE)) {
            if (ui->hl.kind == OM_HL_ROOM && (ui->hl.flags & OM_HLF_MINE)) go_to(ui, OM_SC_ROOM, 0);
            else open_dialog(ui, OM_DL_CANT_JOIN, k_leave_first, "");
        }
        else if (keys & OM_PK_B) to_library(ui);
        else if (keys & OM_PK_C) open_dialog(ui, OM_DL_DISCONNECT, "Disconnect?", "");
        else if (keys & OM_PK_X) go_to(ui, OM_SC_PLAYERS, 0);
        else if (keys & OM_PK_ST) go_to(ui, OM_SC_SETTINGS, 0);           /* Online settings (F1.b6) */
        else if (!(keys & OM_PK_A)) return;
        else if (ui->hl.kind == OM_HL_PEER) open_card(ui, OM_SC_LOBBY);
        else if (ui->hl.kind == OM_HL_CLASSIC) { to_library(ui); ui->classic = 1; }   /* the library's Classic Online
                                                            * folder (onnet.c OM_ON_F_CLASSIC;
                                                                      the Classic list is gone) */
        else if (ui->hl.kind == OM_HL_ROOM) open_dialog(ui, OM_DL_JOINQ, "", "");   /* Play, Watch or Cancel */
        else { ui->inv_after = 0; hold_new_room(ui); }                     /* New room: open, its game picked inside */
        return;
    case OM_SC_PLAYERS:
        if (keys & OM_PK_B) go_to(ui, ui->sess.in_room ? OM_SC_ROOM : OM_SC_LOBBY, 0);
        else if ((keys & OM_PK_A) && ui->hl.kind == OM_HL_PEER) {
            if (ui->sess.in_room && ui->is_host) send_invite(ui, &ui->hl);    /* Invite (the host's) */
            else open_card(ui, OM_SC_PLAYERS);
        }
        return;
    case OM_SC_PLAYER: {
        uint8_t rows[3], n_rows = om_onui_card_rows(ui, rows);
        if (keys & OM_PK_B) go_to(ui, ui->back, 0);
        else if (!(keys & OM_PK_A) || ui->sel >= n_rows) return;
        else if (rows[ui->sel] == OM_PR_NEW && ui->sess.in_room && ui->back != OM_SC_ROOM)
            open_dialog(ui, OM_DL_CANT_JOIN, k_leave_first, "");
        else if (rows[ui->sel] == OM_PR_NEW) {                         /* the room, then the invite */
            ui->inv_after = (uint8_t)(ui->card.id + 1u);
            strcpy(ui->sent, ui->card.name);
            hold_new_room(ui);
        } else if (rows[ui->sel] == OM_PR_ASK) {                       /* their room: joined */
            om_room_init(&ui->room, ui->card.name, s_n_card ? &s_card[0].g : &k_two_seats, 0);
            om_room_join(&ui->room, ui->me, 0);
            enter_room(ui, 0);
            ask_link(ui, OM_LA_ASKJOIN, 0, ui->card.id);
        }
        else { send_invite(ui, &ui->card); go_to(ui, OM_SC_ROOM, 0); }
        return;
    }
    case OM_SC_SETTINGS:
        if (keys & OM_PK_B) go_to(ui, OM_SC_LOBBY, 0);
        else if (!(keys & OM_PK_A)) return;
        else if (ui->sel == 0) ui->at_start ^= ui->at_start != OM_AT_ALWAYS;
        else if (ui->sel == 1 && om_sess_can_rename(&ui->sess)) name_open(ui, ui->me);   /* F1.b7: from the name */
        else if (ui->sel == 2) ui->pop_all ^= 1;
        else if (ui->sel == 3) ui->modem = ui->modem == 0 ? 8 : ui->modem == 8 ? 4 : 0;   /* Auto, 14400, 28800 */
        else if (ui->sel == 4) open_dialog(ui, OM_DL_CONNTEST, "Connection test", "");
        else if (ui->sel == 5) go_to(ui, OM_SC_TERMS, 0);
        else if (ui->sel == 6) open_dialog(ui, OM_DL_DISCONNECT, "Disconnect?", "");
        return;
    case OM_SC_TERMS:
        if (keys & OM_PK_B) go_to(ui, OM_SC_SETTINGS, 5);
        return;
    case OM_SC_ROOM:
        press_room(ui, keys);
        return;
    case OM_SC_CHANGE_GAME: /* A: the link's row sel (onpicker.c), the room's own (0) none */
        if ((keys & OM_PK_A) && ui->sel && ui->sel < ui->n_games) ask_link(ui, OM_LA_SETGAME, 0, ui->sel);
        if (keys & (OM_PK_A | OM_PK_B)) go_to(ui, OM_SC_ROOM, ui->act_seat);
        return;
    default:
        return;
    }
}

static void connect_step_done(om_onui *ui, uint8_t step)
{
    if (ui->sess.st != OM_SS_CONNECTING) return;
    if (step == OM_STEP_LOBBY && !ui->me[0]) {
        ui->check_step = OM_STEP_NAME;
        name_open(ui, "");
        return;
    }
    if (step == OM_STEP_LOBBY || step == OM_STEP_NAME) {
        om_sess_connected(&ui->sess);
        ui->sc = OM_SC_LOBBY;
        ui->sel = 0;
        if (ui->host && !ui->sync) make_held_room(ui);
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
            if (ui->sess.st == OM_SS_OFF) { go_offline(ui); open_dialog(ui, OM_DL_RECONNECT_FAILED, "", ""); }
        }
        break;
    case OM_LE_NAME_TAKEN:
        open_dialog(ui, OM_DL_NAME_TAKEN, "That name is taken", "");
        break;
    case OM_LE_INVITE:
        copy_name(ui->inv, event->room);
        ui->badge++;
        if (ui->sc != OM_SC_LIBRARY && ui->dl != OM_DL_CANT_JOIN) open_dialog(ui, OM_DL_INVITE, "Invite", ui->inv);
                                                            /* over a notice (the room's news): opened once it is
                                                             * closed (om_onui_press) */
        break;
    case OM_LE_LINK_LOST:
        om_sess_link_lost(&ui->sess);
        break;
    case OM_LE_INVITED:
        join_words(ui->note, event->step ? "Asked " : "Invited ", ui->sent, event->step
                   ? " to play: no rooms on their menu" : "");
        open_dialog(ui, OM_DL_CANT_JOIN, ui->note, "");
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
            go_to(ui, OM_SC_LOBBY, 0);
        /* fall through */
    case OM_LE_REFUSED: {                                  /* the helper's reason, never silence */
        static const char *const reasons[] = {
            "That player isn't linked", 0, "That room is full", 0, 0, 0, 0, 0, 0, "Only the host can do that",
            "That room is gone", "That room is by invite only", "That room is playing a game", "Pick a game first",
            "Not enough players have the game", "That seat is taken", "The game is starting",
            "Not everyone here has the game" };
        uint8_t code = event->step;
        if (code == OM_ONUI_E_OLD_HELPER && event->kind == OM_LE_REFUSED) {
            open_dialog(ui, OM_DL_CANT_JOIN, OM_ONUI_OLD_HELPER, OM_ONUI_OLD_HELPER_2);
            break;
        }
        open_dialog(ui, OM_DL_CANT_JOIN,
                    code >= 6 && code <= 23 && reasons[code - 6] ? reasons[code - 6] : code == 28 ? OM_ONUI_DISC :
                    event->kind == OM_LE_LEFT ? "You're no longer in the room" : "Not possible right now", "");
        break;
    }
    case OM_LE_RECONNECTED:
        om_sess_connected(&ui->sess);
        break;
    case OM_LE_START:                                      /* step 1: the room's game is not on this card (onlink.c) */
        if (event->step) open_dialog(ui, OM_DL_CANT_JOIN, "You don't have this room's game", "");
        break;
    default:
        break;
    }
}

void om_onui_no_card(om_onui *ui)
{
    if (ui->sc != OM_SC_CHANGE_GAME) return;
    go_to(ui, OM_SC_ROOM, ui->act_seat);
    open_dialog(ui, OM_DL_CANT_JOIN, OM_ONUI_NO_CARD, "");
}

void om_onui_news(om_onui *ui, const char *news, uint16_t frames)
{
    ui->news = news;
    ui->news_n = news && *news ? frames : 0;
}

void om_onui_returned(om_onui *ui, int back, const char *news)
{
    ui->sync = 0;
    if (ui->dl != OM_DL_NONE || back) ui->host = 0; /* a held New room / Host online: dropped, never fired later */
    if (ui->dl != OM_DL_NONE) return;
    if (!back) {
        if (ui->sess.in_room) open_dialog(ui, OM_DL_REJOIN, "", "");   /* Leave it: then the held room */
        else {
            if (ui->sc == OM_SC_ROOM || ui->sc == OM_SC_PLAYERS || ui->sc == OM_SC_PLAYER ||
                ui->sc == OM_SC_CHANGE_GAME)
                go_to(ui, OM_SC_LOBBY, 0);                     /* a room screen held through a lost call: no room now */
            if (ui->host && ui->sess.st == OM_SS_ONLINE) make_held_room(ui);
        }
        return;
    }
    if (ui->sess.in_room && ui->sc == OM_SC_LOBBY) go_to(ui, OM_SC_ROOM, 0);
    if (back == OM_RET_BACK && news && *news) open_dialog(ui, OM_DL_CANT_JOIN, news, "");
}

void om_onui_count(om_onui *ui, uint8_t seconds)
{
    ui->count = seconds;
    /* over whatever is open, on the room: never a launch unseen */
    if (seconds && ui->dl != OM_DL_COUNT && ui->sess.in_room) {
        if (ui->sc != OM_SC_ROOM) go_to(ui, OM_SC_ROOM, 0);
        ui->mv = 0;
        open_dialog(ui, OM_DL_COUNT, "", "");
    }
    if (!seconds && ui->dl == OM_DL_COUNT) ui->dl = OM_DL_NONE;
}

int om_onui_launch(om_onui *ui, uint8_t kind)
{
    if (!om_sess_needs_disconnect(&ui->sess, kind)) return 1;
    open_dialog(ui, OM_DL_DISCONNECT_TO_PLAY, "Disconnect to play this?", "");
    return 0;
}

void om_onui_remove_q(om_onui *ui, const char *who, uint32_t game)
{
    if (ui->sc != OM_SC_CHANGE_GAME || ui->dl != OM_DL_NONE || !ui->is_host || !ui->sess.in_room) return;
    if (!who || !*who || strlen(who) > OM_NAME_MAX || !game) return;
    strcpy(ui->rm, who);
    ui->rm_game = game;
    go_to(ui, OM_SC_ROOM, ui->act_seat);                        /* over the room, as a pick taken leaves the list */
    open_dialog(ui, OM_DL_REMOVE, "", "");                       /* its words: ondialog.c, of rm and the game's title */
}
