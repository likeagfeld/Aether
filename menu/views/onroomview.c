/* menu/views/onroomview.c -- a room: its game, its settings, the seats, who waits and who watches. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "art.h"
#include "onsignal.h"
#include "v1.h"

const char *on_room_game(const om_onui *ui, const om_odlobby *lobby)
{
    uint8_t n;
    const om_ongame *games = om_onui_card(&n);
    if (ui->nogame && ui->sess.in_room) return "No game yet";
    if (lobby->game) return lobby->game;
    return ui->is_host && ui->game < n ? games[ui->game].title : "";
}

typedef struct { const char *name, *value; } chip_words;

static int room_chip(const chip_words *chip, int x, int y)
{   /* returns the next chip's x */
    int w = on_text_w(chip->name) + on_text_w(chip->value) + 12;
    uint16_t fill = om_ui_mix(on_backdrop(x, y + 7), ON_BLACK, 120);
    on_rect(x, y, x + w, y + 14, fill, Z_ON_PANEL);
    on_pen(g_colour[C_ACCENT2], fill);
    on_text(SLOT_SMALL, chip->name, x + 4, y + 11);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, chip->value, x + w - 3, y + 11);
    return x + w + 3;
}

static void room_cover(void)
{
    uint32_t tex;
    int w, h, tall;
    if (om_art_want_lib && om_art_shows((uint16_t)(om_art_want_lib - 1u)) && !om_art_loading() &&
        om_art_hero(&tex, &w, &h, &tall))
        om_v1_scaled(12, tall ? 48 : 52, 41, tall ? 93 : 81, tex, w, h, 0, 0, 0, LAYER(Z_ON_DECO));
    else
        on_no_art_card(12, 48, 43, 79);
}

static void room_head(const om_onui *ui, const om_odlobby *lobby)
{   /* whose room, the cover, the game, how many are in, and with others in that the save is the host's */
    char text[32], in_room[8];
    chip_words in = { "IN ROOM", in_room }, save = { "SAVE", "Host's" };
    int count = om_room_in_room(&ui->room), x;
    on_cat(on_cat(text, om_room_host(&ui->room)), "'s room");
    on_crumb("Online " ARROW " ", text);
    room_cover();
    on_pen(g_colour[C_TEXT], on_backdrop(60, 54));
    g_text_max_w = 250;
    g_text_scroll = 1;
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, on_room_game(ui, lobby), 50, 61, 0);
    om_od_num(on_cat(om_od_num(in_room, (uint32_t)count), " / "), OM_ROOM_SLOTS);   /* the helper's cap */
    x = room_chip(&in, 50, 65);
    if (count > 1) room_chip(&save, x, 65);
}

static void eye(int x, int y, uint16_t paper)
{   /* 7 x 5: its white, then its iris */
    on_rect(x, y + 1, x + 6, y + 3, om_ui_mix(paper, g_colour[C_LIGHT], 210), Z_ON_DECO);
    on_rect(x + 2, y, x + 4, y + 4, om_ui_mix(paper, ON_BLACK, 150), Z_ON_TEXT);
}

static uint16_t seat_colour(const om_room *room, int member)
{   /* a seat's state: the host gold, ready green, playing amber, left / idle dim, else none (0) */
    int state = room->m[member].st;
    return (uint8_t)member == room->host ? ON_RGB(0xF5C542) : state == OM_ST_READY ? g_colour[C_GREEN] :
           state == OM_ST_PLAYING || state == OM_ST_LOADING ? g_colour[C_AMBER] :
           state == OM_ST_LEFT || state == OM_ST_IDLE || state >= OM_ST_RETURNING ? g_colour[C_DIM] : 0;
}

static int seat_conn(const om_member *who, int x1, int base, int narrow, int selected, uint16_t paper)
{   /* the connection's tag beside the ping, or in a narrow cell its word alone in the ping's colour; its width */
    uint16_t ink = selected ? g_colour[C_TEXT] : g_colour[C_DIM];
    int w;
    if (!narrow || !on_conn_text(who->conn)) return on_conn_tag(who->conn, x1 - PING_COLUMN_W - 8, base, ink, paper);
    w = on_text_w(on_conn_text(who->conn));
    on_conn_word(who->conn, x1 + 1 - w, base, selected ? ink : on_ping_colour(who->ping), paper);
    return w;
}

static const char *state_words(const om_member *who)
{   /* a player who is not here, or cannot play here, in words (NULL: nothing to say) */
    return who->st == OM_ST_RETURNING ? "Coming back" : who->st == OM_ST_RECONNECTING ? "Reconnecting" :
           who->st == OM_ST_LOADING ? "Loading" : who->cant ? "Can't play this" : 0;
}

#define TURN 90u                                        /* a narrow cell has room for the name or the words: in turns */

static int member_in_seat(const om_room *room, int seat)
{
    int i, member = -1;
    for (i = 0; i < room->n; i++)
        if (room->m[i].role == OM_RM_PLAYER && ((room->m[i].seats >> (seat - 1)) & 1u)) member = i;
    return member;
}

/* one seat: the bar when selected, "P1  NAME" (ours in the pale accent; sideways when selected and long), the state's
 * dot, how the player is connected, the ping */
static void seat_cell(const om_onui *ui, int seat, int x0, int y0, int x1, int y1, int selected)
{
    const om_room *room = &ui->room;
    int member = member_in_seat(room, seat), narrow = x1 - x0 < 120, middle = (y0 + y1) / 2, conn_w = 0, dot_x1;
    const om_member *who = member < 0 ? 0 : &room->m[member];
    const char *words = who ? state_words(who) : 0;
    uint16_t paper, ink = g_colour[C_TEXT], dot;
    char text[24];
    if (selected) paper = on_cursor_bar(x0, y0, x1, y1);
    else {
        paper = om_ui_mix(on_backdrop(x0 + 30, y0 + 4), g_colour[C_ACCENT2], who ? 34 : 10);
        on_rect(x0, y0, x1, y1, paper, Z_ON_DECO);
    }
    on_cat(on_cat(om_od_num(on_cat(text, "P"), (uint32_t)seat), seat < 10 ? "  " : " "),
           !who ? "Open" : words && narrow && g_on_frame / TURN % 2u ? words : who->name);
    if (words) conn_w = narrow ? 0 : on_text_w(words) + 2 - PING_COLUMN_W;
    else if (who) conn_w = seat_conn(who, x1, middle + 5, narrow, selected, paper);
    if (words && narrow) {
        dot_x1 = x1 - 3;
        g_text_max_w = (int16_t)(dot_x1 - x0 - 8);
    } else if (narrow && conn_w) {
        dot_x1 = x1 - 1 - conn_w;
        g_text_max_w = (int16_t)(dot_x1 - x0 - 6);
    } else {
        dot_x1 = x1 - PING_COLUMN_W - 2;
        g_text_max_w = (int16_t)(dot_x1 - x0 - 10 - (conn_w ? conn_w + 3 : 0));
    }
    if (!who) ink = g_colour[C_DIM];
    else if (!selected && !strcmp(who->name, ui->me)) ink = g_colour[C_PALE];
    else if (words && !selected && narrow && g_on_frame / TURN % 2u) ink = g_colour[C_DIM];
    on_pen(ink, paper);
    g_text_scroll = (uint8_t)selected;
    on_text(SLOT_MEDIUM, text, x0 + (narrow ? 3 : 4), middle + 5);
    if (!who) return;
    if (words && !narrow) {
        on_pen(selected ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
        g_text_align = TEXT_RIGHT;
        on_text(SLOT_MEDIUM, words, x1 - 4, middle + 5);
        return;
    }
    dot = seat_colour(room, member);
    if (dot) on_rect(dot_x1 - 3, middle - 2, dot_x1, middle + 1, dot, Z_ON_TEXT);
    if (!words && (!narrow || !conn_w))                 /* dim is lost on the bar */
        on_ping_column(x1, y0, y1, who->ping, selected ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
}

static void seats_panel(const om_onui *ui, int seats, int selected)
{   /* one column up to 5 seats, else two */
    int columns = seats > 5 ? 2 : 1, rows = (seats + columns - 1) / columns, w = 180 / columns, h = 16, i;
    if (rows && 79 / rows < h) h = 79 / rows;
    on_box(12, 99, 196, 196, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_box(200, 99, 308, 196, g_colour[C_PANEL], g_colour[C_EDGE]);
    for (i = 0; i < seats; i++) {
        int x = 16 + i % columns * w, y = 114 + i / columns * h;
        seat_cell(ui, i + 1, x, y, x + w - 4, y + h - 2, i == selected);
    }
}

enum { NEXT_UP, WATCHING, INVITED, GROUPS };
static int group_of(const om_member *p) { return p->role == OM_RM_INVITED ? INVITED : p->queue ? NEXT_UP : WATCHING; }

/* a member's row: "1   MAYU" in the line (its fill in the accent, the first brighter), an eye and the name watching */
static void member_row(const om_member *who, int place, int y, int selected)
{
    enum { X0 = 204, X1 = 304 };
    int group = group_of(who), eye_w = group == WATCHING ? 11 : 0;
    uint16_t fill = g_colour[C_PANEL];
    const char *words;
    char text[24], *end = text;
    if (selected) fill = on_cursor_bar(X0, y, X1, y + 9);
    else if (group == NEXT_UP) {
        fill = om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT], place ? 46 : 96);
        on_rect(X0, y, X1, y + 9, fill, Z_ON_DECO);
    }
    if (eye_w) eye(X0 + 3, y + 2, fill);
    if (group == NEXT_UP) end = on_cat(om_od_num(text, (uint32_t)place + 1u), "   ");
    words = group == INVITED ? 0 : state_words(who);
    words = words && g_on_frame / TURN % 2u ? words : 0;
    on_cat(end, words ? words : who->name);
    on_pen(words && !selected ? g_colour[C_DIM] : selected || group == NEXT_UP ? g_colour[C_TEXT] : g_colour[C_LIGHT], fill);
    g_text_max_w = (int16_t)(X1 - X0 - 5 - eye_w - PING_COLUMN_W);
    g_text_scroll = (uint8_t)selected;
    on_text(selected ? SLOT_MEDIUM : on_small_slot(), text, X0 + 4 + eye_w, y + 9);
    on_ping_column(X1, y, y + 9, who->ping, g_colour[C_DIM], fill);
}

/* The three groups' windows, drawn below their captions. A window that is too low for its group scrolls by itself, or
 * follows the cursor in it; what scrolled out of it is masked afterwards. */
#define WAIT_BOTTOM   114                               /* the button's (wait_button) */
#define GROUPS_Y      (WAIT_BOTTOM + 3)
#define GROUPS_BOTTOM 194
#define CAPTION_H     12
#define ROW_H         11
#define FRAMES_PER_PX 5u
typedef struct { int count, first_place, rows, y, clear_y; } group_window;   /* clear_y: the first row not masked */

static void groups_lay_out(const om_room *room, group_window win[GROUPS])
{   /* 2 + 2 rows, or 1 + 1 + 1 with the invited; an empty group gives its rows to the next, or to one alone above it */
    int i, place = 0, y = GROUPS_Y;
    memset(win, 0, GROUPS * sizeof *win);
    for (i = 0; i < room->n; i++)
        if (room->m[i].role != OM_RM_PLAYER) win[group_of(&room->m[i])].count++;
    win[NEXT_UP].rows = win[WATCHING].rows = win[INVITED].count ? 1 : 2;
    win[INVITED].rows = 1;
    if (!win[NEXT_UP].count) win[WATCHING].rows += win[NEXT_UP].rows;
    if (!win[WATCHING].count) win[win[INVITED].count ? INVITED : NEXT_UP].rows += win[WATCHING].rows;
    for (i = 0; i < GROUPS; i++) {
        if (!win[i].count) continue;
        win[i].first_place = place;
        win[i].y = y + CAPTION_H;
        place += win[i].count;
        y += CAPTION_H + ROW_H * win[i].rows + 3;
    }
}

static void group_draw(const om_room *room, group_window *win, int selected)
{
    int i, first = 0, at = -1, scrolled = 0, loops;
    for (i = 0; i < win->count; i++)
        if (om_onui_room_nth(room, (uint8_t)(win->first_place + i)) == selected) at = i;
    loops = win->count > win->rows && at < 0 && g_on_fps;
    if (loops) {                                        /* all its rows and a blank one, round and round */
        scrolled = (int)((g_on_frame / FRAMES_PER_PX) % (uint32_t)((win->count + 1) * ROW_H));
        first = scrolled / ROW_H;
        scrolled %= ROW_H;
    } else if (at >= win->rows)
        first = at - win->rows + 1;
    win->clear_y = win->y + (loops ? 2 : 0);            /* 2 px under the caption */
    for (i = 0; i <= win->rows; i++) {                  /* one row more: the one coming in, unless below the panel */
        int k = loops ? (first + i) % (win->count + 1) : first + i, y = win->y + ROW_H * i - scrolled, member;
        if (k >= win->count || (i == win->rows && !scrolled) || y + 9 > GROUPS_BOTTOM) continue;
        member = om_onui_room_nth(room, (uint8_t)(win->first_place + k));
        if (member < 0) continue;                       /* two members with one place in the queue: the other shows */
        member_row(&room->m[member], k, y, member == selected);
    }
}

static void groups_mask(const group_window win[GROUPS])
{   /* the panel's fill over what scrolled out of each window: in front of the rows, so drawn after them */
    int i, y = WAIT_BOTTOM + 2;
    for (i = 0; i < GROUPS; i++) {
        if (!win[i].count) continue;
        if (win[i].clear_y - 1 >= y) on_rect(201, y, 307, win[i].clear_y - 1, g_colour[C_PANEL], Z_ON_TEXT);
        y = win[i].y + ROW_H * win[i].rows - 1;
    }
    if (y <= GROUPS_BOTTOM) on_rect(201, y, 307, GROUPS_BOTTOM, g_colour[C_PANEL], Z_ON_TEXT);
}

static void groups_captions(const group_window win[GROUPS])
{   /* in front of the masks */
    static const char *const k_group[GROUPS] = { "NEXT UP", "WATCHING", "INVITED" };
    char text[32];
    int i, none = 1;
    for (i = 0; i < GROUPS; i++) {
        if (!win[i].count) continue;
        none = 0;
        om_od_num(on_cat(on_cat(text, k_group[i]), " "), (uint32_t)win[i].count);
        on_pen(0, g_colour[C_PANEL]);
        on_caption(text, 204, win[i].y - 3);
    }
    if (!none) return;
    on_pen(g_colour[C_DIM], g_colour[C_PANEL]);
    on_text(SLOT_WIDE, "No one waiting", 206, WAIT_BOTTOM + 13);
}

/* the room's settings, the host's to change (onui.h OM_RROW_*), everyone's to read: option rows in the head's right
 * column, the caption left and the value right as Aether's other option rows */
void on_default_mark(int x, int y, uint16_t ink)
{
    on_rect(x + 2, y, x + 2, y + 4, ink, Z_ON_TEXT);
    on_rect(x + 1, y + 1, x + 3, y + 3, ink, Z_ON_TEXT);
    on_rect(x, y + 2, x + 4, y + 2, ink, Z_ON_TEXT);
}

static void room_setting(const om_onui *ui, uint8_t row, const char *name, const char *value, int y, int is_default)
{
    uint16_t fill;
    int selected = ui->is_host && ui->sel == row;
    if (selected) fill = on_cursor_bar(200, y, 308, y + 10);
    else {
        fill = om_ui_mix(on_backdrop(254, y + 7), ON_BLACK, 120);
        on_rect(200, y, 308, y + 10, fill, Z_ON_PANEL);
    }
    on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ACCENT2], fill);
    on_text(SLOT_SMALL, name, 204, y + 8);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, value, 304, y + 8);
    if (is_default) on_default_mark(304 - on_text_w(value) - 9, y + 3, g_colour[C_ACCENT2]);
}

static void wait_button(const om_onui *ui)
{   /* on top of its panel as a seat is in its own: where A takes us */
    const char *label = om_onui_wait_label(ui);
    uint16_t fill;
    if (!label) return;
    if (ui->sel == OM_RROW_WAIT) fill = on_cursor_bar(204, 102, 304, WAIT_BOTTOM - 1);
    else {
        fill = om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT2], 34);
        on_rect(204, 102, 304, WAIT_BOTTOM - 1, fill, Z_ON_DECO);
    }
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_CENTRE;
    on_text(SLOT_WIDE, label, 254, WAIT_BOTTOM - 3);
}

static void own_place_chip(const om_onui *ui)
{   /* under the room's chips: YOU 2nd in line, YOU Next up, YOU Watching, YOU P3 */
    const om_room *room = &ui->room;
    int own = om_room_find(room, ui->me), place;
    char value[16];                                     /* "10th in line" */
    const chip_words chip = { "YOU", value };
    if (own < 0 || room->m[own].role == OM_RM_INVITED) return;
    place = om_onui_room_place(room, own) + 1;
    if (room->m[own].role == OM_RM_PLAYER) om_od_num(on_cat(value, "P"), (uint32_t)om_member_seat(&room->m[own]));
    else if (!room->m[own].queue) on_cat(value, "Watching");
    else if (place == 1) on_cat(value, "Next up");
    else on_cat(on_cat(om_od_num(value, (uint32_t)place), place == 2 ? "nd" : place == 3 ? "rd" : "th"), " in line");
    room_chip(&chip, 50, 81);
}

static void settings_column(const om_onui *ui)
{
    char limit[10], delay[16];
    om_onui_delay_value(delay, ui->room.dmode, ui->room.dmode_fix == OM_FIX_NONE ? 0 : ui->room.dmode_fix);
    if (ui->room.ping_max) on_cat(om_od_num(limit, ui->room.ping_max), " ms");
    room_setting(ui, OM_RROW_PRIV, "ROOM", ui->room.priv ? "Private" : "Public", 65, 0);
    room_setting(ui, OM_RROW_DELAY, "DELAY", delay, 76, ui->room.dmode == ui->room.dmode_def);
    room_setting(ui, OM_RROW_PING, "PING LIMIT", ui->room.ping_max ? limit : "Off", 87, 0);
}

#define PICK_SEAT "Pick a seat for "

static const char *waiting_for(const om_room *room, char text[56])
{   /* NULL: everyone is here */
    int first, n = om_room_coming(room, &first);
    char *end;
    if (!n) return 0;
    end = on_cat(on_cat(text, "Waiting for "), room->m[first].name);
    if (n > 1) on_cat(om_od_num(on_cat(end, " and "), (uint32_t)n - 1u), " more");
    else on_cat(end, room->m[first].st == OM_ST_RETURNING ? " to come back" : " to reconnect");
    return text;
}

static void notice_line(const om_onui *ui)
{   /* the host moving a player: pick a seat for them; else the room's news while it is fresh; else our own place */
    char text[56];
    _Static_assert(sizeof text >= sizeof PICK_SEAT + OM_NAME_MAX, "the longest name does not fit its line");
    const char *notice = ui->news;
    if (ui->mv) {
        on_cat_max(on_cat(text, PICK_SEAT), ui->room.m[ui->mv - 1].name, OM_NAME_MAX);
        notice = text;
    } else if ((!ui->news_n || !ui->news) && !(notice = waiting_for(&ui->room, text))) {
        own_place_chip(ui);
        return;
    }
    on_pen(g_colour[C_AMBER], on_backdrop(80, 88));
    g_text_max_w = 146;                                 /* clear of the settings column */
    g_text_scroll = !ui->mv;
    on_text(SLOT_WIDE, notice, 50, 93);
}

void on_room_view(const om_onui *ui, const om_odlobby *lobby)
{
    const om_room *room = &ui->room;
    int seats = room->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : room->g.seats, member, i;
    group_window win[GROUPS];
    char text[32];
    uint8_t seat;
    member = om_onui_room_at(ui, ui->sel, &seat);
    room_head(ui, lobby);
    settings_column(ui);
    notice_line(ui);
    seats_panel(ui, seats, seat);
    wait_button(ui);
    groups_lay_out(room, win);
    for (i = 0; i < GROUPS; i++)
        if (win[i].count) group_draw(room, &win[i], seat == 0xFFu ? member : -1);
    groups_mask(win);
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(om_od_num(on_cat(text, "PLAYERS "), om_room_players(room)), " / "), (uint32_t)seats);
    on_caption(text, 18, 110);
    groups_captions(win);
}
