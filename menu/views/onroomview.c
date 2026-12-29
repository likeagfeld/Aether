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

static int s_chip_x;                                        /* the next chip's x */

static void room_chip(const char *const *words, int x, int y)
{
    uint16_t fill;
    int w = on_text_w(words[0]) + on_text_w(words[1]) + 12;
    if (x < 0) x = s_chip_x;
    fill = om_ui_mix(on_backdrop(x, y + 7), ON_BLACK, 120);
    on_rect(x, y, x + w, y + 14, fill, Z_ON_PANEL);
    on_pen(g_colour[C_ACCENT2], fill);
    on_text(SLOT_SMALL, words[0], x + 4, y + 11);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, words[1], x + w - 3, y + 11);
    s_chip_x = x + w + 3;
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

static void room_head(const om_onui *ui, const om_odlobby *lobby, const char *const *chips, int count)
{   /* a room's head: the cover, the game, the chips (IN ROOM 2 / 16, SAVE Host's) */
    int i;
    room_cover();
    on_pen(g_colour[C_TEXT], on_backdrop(60, 54));
    g_text_max_w = 250;
    g_text_scroll = 1;
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, on_room_game(ui, lobby), 50, 61, 0);
    for (i = 0; i < count; i++) room_chip(chips + 2 * i, i ? -1 : 50, 65);
}

static const char *const k_group[3] = { "NEXT UP", "WATCHING", "INVITED" };

static int group_of(const om_member *p) { return p->role == OM_RM_INVITED ? 2 : p->queue ? 0 : 1; }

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

/* one seat: the bar when selected, "P1  NAME" (ours in the pale accent; sideways when selected and long), the state
 * dot, the ping column */
static void seat_cell(const om_onui *ui, int seat, int x0, int y0, int x1, int y1, int selected)
{
    const om_room *room = &ui->room;
    int i, member = -1;
    uint16_t paper, dot;
    char text[24];
    int tag_w = 0, right, two_columns = x1 - x0 < 120;
    for (i = 0; i < room->n; i++)
        if (room->m[i].role == OM_RM_PLAYER && ((room->m[i].seats >> (seat - 1)) & 1u)) member = i;
    paper = om_ui_mix(on_backdrop(x0 + 30, y0 + 4), g_colour[C_ACCENT2], member < 0 ? 10 : 34);
    if (selected) paper = on_cursor_bar(x0, y0, x1, y1);
    else on_rect(x0, y0, x1, y1, paper, Z_ON_DECO);
    on_cat(on_cat(om_od_num(on_cat(text, "P"), (uint32_t)seat), seat < 10 ? "  " : " "), member < 0 ? "Open"
           : room->m[member].name);
    /* two columns: the text alone, in the way's colour, for the bars */
    if (member >= 0 && two_columns && on_conn_text(room->m[member].conn)) {
        tag_w = on_text_w(on_conn_text(room->m[member].conn));
        on_conn_word(room->m[member].conn, x1 + 1 - tag_w, (y0 + y1) / 2 + 5, selected ? g_colour[C_TEXT]
                     : on_ping_colour(room->m[member].ping), paper);
    } else if (member >= 0)
        tag_w = on_conn_tag(room->m[member].conn, x1 - PING_COLUMN_W - 8, (y0 + y1) / 2 + 5, selected
                            ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
    right = two_columns && tag_w ? x1 - 1 - tag_w : x1 - PING_COLUMN_W - 2;
    /* the name stops short of the dot, or of the tag */
    i = two_columns && tag_w ? right - 3 - (x0 + 3) : right - 6 - x0 - 4 - (tag_w ? tag_w + 3 : 0);
    on_pen(member < 0 ? g_colour[C_DIM] : !strcmp(room->m[member].name, ui->me) && !selected ? g_colour[C_PALE]
           : g_colour[C_TEXT], paper);
    g_text_max_w = (int16_t)i;
    g_text_scroll = (uint8_t)selected;
    on_text(SLOT_MEDIUM, text, x0 + (two_columns ? 3 : 4), (y0 + y1) / 2 + 5);
    if (member < 0) return;
    if ((dot = seat_colour(room, member)) != 0) on_rect(right - 3, (y0 + y1) / 2 - 2, right, (y0 + y1) / 2 + 1, dot,
                                          Z_ON_TEXT);
    if (!two_columns || !tag_w)                         /* dim is lost on the bar */
        on_ping_column(x1, y0, y1, room->m[member].ping, selected ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
}

/* a member's row: "1   MAYU" in the line (its fill in the accent, the first brighter), an eye and the name watching */
static void member_row(const om_room *room, int member, int place, int x, int y, int w, int selected)
{
    const om_member *who = &room->m[member];
    int group = group_of(who), eye_w = group == 1 ? 11 : 0;
    uint16_t fill = g_colour[C_PANEL];
    char text[20];
    if (selected) fill = on_cursor_bar(x, y, x + w, y + 9);
    else if (!group)
        on_rect(x, y, x + w, y + 9, (fill = om_ui_mix(fill, g_colour[C_ACCENT], place ? 46 : 96)), Z_ON_DECO);
    if (eye_w) eye(x + 3, y + 2, fill);
    on_cat(group ? text : on_cat(om_od_num(text, (uint32_t)place + 1u), "   "), who->name);
    on_pen(selected || !group ? g_colour[C_TEXT] : g_colour[C_LIGHT], fill);
    g_text_max_w = (int16_t)(w - 4 - eye_w - PING_COLUMN_W - 1);
    g_text_scroll = (uint8_t)selected;
    on_text(selected ? SLOT_MEDIUM : on_small_slot(), text, x + 4 + eye_w, y + 9);
    on_ping_column(x + w, y, y + 9, who->ping, g_colour[C_DIM], fill);
}

/* Returns the window's height; the window is masked above and below afterwards (lists_mask). */
#define FRAMES_PER_PX 5u

static int s_window[3][2], s_windows; /* the windows drawn this frame (y0, y1), for their masks */

static int group_list(const om_room *room, int group, int count, int first_place, int y, int rows, int selected)
{
    int k, line, first = 0, at = -1, scrolled = 0, member, cycle, loop;
    y += 12;
    for (k = 0; k < count; k++)
        if (om_onui_room_nth(room, (uint8_t)(first_place + k)) == selected) at = k;
    loop = count > rows && at < 0 && g_on_fps;                 /* Animations Off (g_on_fps 0): the first rows, still */
    if (loop) {                                         /* a loop of n rows and a blank one, 11 px each */
        cycle = (count + 1) * 11;
        scrolled = (int)((g_on_frame / FRAMES_PER_PX) % (uint32_t)cycle);
        first = scrolled / 11;
        scrolled %= 11;
    } else if (at >= rows) first = at - rows + 1;
    for (line = 0; line <= rows; line++) {                       /* one row more: the one coming in */
        int i = first + line;
        if (loop) i %= count + 1;
        if (i >= count || (line == rows && !scrolled) || y + 11 * line - scrolled + 9 > 194)
            continue; /* none below the panel: the
                                                         * last list's next row comes in whole */
        member = om_onui_room_nth(room, (uint8_t)(first_place + i));
        member_row(room, member, group ? i : first_place + i, 204, y + 11 * line - scrolled, 100, member == selected);
    }
    if (s_windows < 3) {                                   /* a scrolling window keeps 2 px clear under its caption */
        s_window[s_windows][0] = y + (loop ? 2 : 0);
        s_window[s_windows++][1] = y + 11 * rows - 2;
    }
    return 12 + 11 * rows;
}

static void lists_mask(int top, int bottom)
{   /* the panel's fill over what scrolled out of each window (in front of the rows: drawn after them) */
    int i, y = top;
    for (i = 0; i < s_windows; i++) {
        if (s_window[i][0] - 1 >= y) on_rect(201, y, 307, s_window[i][0] - 1, g_colour[C_PANEL], Z_ON_TEXT);
        y = s_window[i][1] + 1;
    }
    if (y <= bottom) on_rect(201, y, 307, bottom, g_colour[C_PANEL], Z_ON_TEXT);
}

/* the room's settings, the host's to change (onui.h OM_RROW_*), everyone's to read: option rows in the head's right
 * column, the caption left and the value right as Aether's other option rows */
static void room_setting(const om_onui *ui, uint8_t row, const char *name, const char *value, int y)
{
    uint16_t fill;
    int selected = ui->is_host && ui->sel == row;
    if (selected) fill = on_cursor_bar(200, y, 308, y + 10);
    else on_rect(200, y, 308, y + 10, (fill = om_ui_mix(on_backdrop(254, y + 7), ON_BLACK, 120)), Z_ON_PANEL);
    on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ACCENT2], fill);
    on_text(SLOT_SMALL, name, 204, y + 8);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, value, 304, y + 8);
}

/* the waiting area's button, on top of its panel as a seat is in its own: where A takes us (onui.c om_onui_wait_label) */
#define WAIT_BOTTOM 114

static void wait_button(const om_onui *ui)
{
    const char *label = om_onui_wait_label(ui);
    uint16_t fill;
    if (!label) return;
    if (ui->sel == OM_RROW_WAIT) fill = on_cursor_bar(204, 102, 304, WAIT_BOTTOM - 1);
    else on_rect(204, 102, 304, WAIT_BOTTOM - 1, (fill = om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT2], 34)),
                 Z_ON_DECO);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_CENTRE;
    on_text(SLOT_WIDE, label, 254, WAIT_BOTTOM - 3);
}

/* our own place as a room_chip under the room's chips: YOU 2nd in line / YOU next up / YOU watching / YOU P3 */
static void own_place_chip(const om_onui *ui)
{
    const om_room *room = &ui->room;
    int own = om_room_find(room, ui->me), place;
    char value[16];
    const char *words[2] = { "YOU", value };
    if (own < 0) return;
    if (room->m[own].role == OM_RM_PLAYER) om_od_num(on_cat(value, "P"), (uint32_t)om_member_seat(&room->m[own]));
    else if (room->m[own].role != OM_RM_WATCHER) return;
    else if (!room->m[own].queue) on_cat(value, "Watching");
    else if ((place = om_onui_room_place(room, own) + 1) == 1) on_cat(value, "Next up");
    else on_cat(om_od_num(value, (uint32_t)place), place == 2 ? "nd in line" : place == 3 ? "rd in line"
                : "th in line");
    room_chip(words, 50, 81);
}

#define PICK_SEAT "Pick a seat for "

void on_room_view(const om_onui *ui, const om_odlobby *lobby)
{
    const om_room *room = &ui->room;
    const char *chips[4] = { "IN ROOM", 0, "SAVE", "Host's" };
    char text[32], in_room[8], limit[10];
    _Static_assert(sizeof text >= sizeof PICK_SEAT + OM_NAME_MAX, "the longest name does not fit its line");
    int seats = room->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : room->g.seats, waiting[3] = { 0, 0, 0 }, y, group,
        first_place, i;
    int cols = seats > 5 ? 2 : 1, rows = (seats + cols - 1) / cols, pitch = 79 / (rows ? rows : 1), column_w, seat,
        rows_of[3];
    uint8_t seat_at;
    int member_at = om_onui_room_at(ui, ui->sel, &seat_at), selected = seat_at == 0xFFu ? member_at : -1;
    /* the helper's cap (ROOM_MEMBERS 16) */
    om_od_num(on_cat(om_od_num(in_room, om_room_in_room(room)), " / "), OM_ROOM_SLOTS);
    chips[1] = in_room;
    on_cat(on_cat(text, om_room_host(room)), "'s room");
    on_crumb("Online " ARROW " ", text);
    room_head(ui, lobby, chips, om_room_in_room(room) > 1 ? 2 : 1);       /* SAVE: with others in */
    room_setting(ui, OM_RROW_PRIV, "ROOM", room->priv ? "Private" : "Public", 65);
    room_setting(ui, OM_RROW_DELAY, "DELAY", om_onui_dmode_name(room->dmode), 76);
    if (room->ping_max) on_cat(om_od_num(limit, room->ping_max), " ms");
    room_setting(ui, OM_RROW_PING, "PING LIMIT", room->ping_max ? limit : "Off", 87);
    if (ui->mv) {                                            /* the host's "Move to a seat": which seat */
        on_pen(g_colour[C_AMBER], on_backdrop(80, 88));
        g_text_max_w = 146;
        on_cat_max(on_cat(text, PICK_SEAT), room->m[ui->mv - 1].name, OM_NAME_MAX);
        on_text(SLOT_WIDE, text, 50, 93);
    } else if (ui->news_n && ui->news) { /* the room's news (onglue.c our_room), for a few seconds */
        on_pen(g_colour[C_AMBER], on_backdrop(80, 88));
        g_text_max_w = 146;                                       /* clear of the settings column */
        g_text_scroll = 1;
        on_text(SLOT_WIDE, ui->news, 50, 93);
    } else
        own_place_chip(ui);
    for (i = 0; i < room->n; i++)
        if (room->m[i].role != OM_RM_PLAYER) waiting[group_of(&room->m[i])]++;
    if (pitch > 16) pitch = 16;
    on_box(12, 99, 196, 196, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_box(200, 99, 308, 196, g_colour[C_PANEL], g_colour[C_EDGE]);
    column_w = (193 - 16 + 3) / cols;                             /* the seats: 1 column up to 5, else 2 */
    for (seat = 1; seat <= seats; seat++) {
        int cx = 16 + (seat - 1) % cols * column_w, cy = 114 + (seat - 1) / cols * pitch;
        seat_cell(ui, seat, cx, cy, cx + column_w - 4, cy + pitch - 2, seat_at == seat - 1);
    }
    wait_button(ui);
    /* rows a window: 2 + 2, or 1 + 1 + 1 with the invited */
    rows_of[0] = waiting[2] ? 1 : 2; rows_of[1] = waiting[2] ? 1 : 2; rows_of[2] = 1;
    if (!waiting[0]) { rows_of[1] += rows_of[0]; rows_of[0] = 0; } /* an empty group gives its rows to the next */
    if (!waiting[1]) { rows_of[2 - !waiting[2]] += rows_of[1]; rows_of[1] = 0; }
    s_windows = 0;
    for (group = 0, first_place = 0, y = WAIT_BOTTOM + 3; group < 3; first_place += waiting[group++])
        if (waiting[group]) y += group_list(room, group, waiting[group], first_place, y, rows_of[group], selected) + 3;
    lists_mask(WAIT_BOTTOM + 2, 194);                           /* then the captions, in front of the masks */
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(om_od_num(on_cat(text, "PLAYERS "), om_room_players(room)), " / "), (uint32_t)seats);
    on_caption(text, 18, 110);
    for (group = 0, y = WAIT_BOTTOM + 3; group < 3; group++)
        if (waiting[group]) {
            om_od_num(on_cat(on_cat(text, k_group[group]), " "), (uint32_t)waiting[group]);
            on_pen(0, g_colour[C_PANEL]);
            on_caption(text, 204, y + 9);
            y += 15 + 11 * rows_of[group];
        }
    if (!waiting[0] && !waiting[1] && !waiting[2]) { on_pen(g_colour[C_DIM], g_colour[C_PANEL]);
                                                     on_text(SLOT_WIDE, "No one waiting", 206, WAIT_BOTTOM + 13); }
}
