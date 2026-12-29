/* menu/views/onlists.c -- Aether Online's lists: players, a player's card, settings, terms. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "onsignal.h"
#include "onterms.h"

enum { ROW_TEXT, ROW_AVATAR };
enum { SET_AT_START, SET_NAME, SET_INVITES, SET_MODEM, SET_TEST, SET_TERMS, SET_DISCONNECT };
static const char *const k_setting[OM_ONUI_SET_ROWS] = {
    "Go online at start", "Your name", "Invites pop up", "Modem speed", "Connection test", "Online terms", "Disconnect"
};

static const char *setting_value(const om_onui *ui, int row)
{
    switch (row) {
    case SET_AT_START: return ui->at_start == OM_AT_ALWAYS ? "Always" : ui->at_start ? "On" : "Off";
    case SET_NAME: return ui->me;
    case SET_INVITES: return ui->pop_all ? "Everywhere" : "In Online";
    case SET_MODEM: return ui->modem == 8 ? "14400" : ui->modem == 4 ? "28800" : "Auto";
    case SET_DISCONNECT: return "";
    default: return ARROW;                              /* opens */
    }
}

static const char *peer_line(const om_odpeer *p, char text[LINE_CAP])
{
    switch (p->where) {
    case OM_ODP_LOBBY: return "In the lobby";
    case OM_ODP_RETURNING: return "Returning...";
    case OM_ODP_RECONNECTING: return "Reconnecting...";
    case OM_ODP_OFFLINE: return "Offline";
    case OM_ODP_ROOM:
        if (p->host) on_cat(on_cat(on_cat(text, "In "), p->host), "'s room");
        else on_cat_max(on_cat(text, "In "), p->what ? p->what : "a room", TITLE_SHOWN);
        return text;
    default:
        on_cat_max(on_cat(text, p->where == OM_ODP_LOADING ? "Loading " : "Playing "), p->what ? p->what : "a game",
                   TITLE_SHOWN);
        return text;
    }
}

static int player_row(const om_odpeer *player, on_row *row, char text[LINE_CAP])
{
    row->name = player->name;
    row->detail = peer_line(player, text);
    row->kind = ROW_AVATAR;
    row->tag_colour = ON_RGB(0xFFD9A0);
    switch (player->where) {
    case OM_ODP_LOBBY: row->tag = "FREE"; row->tag_colour = ON_RGB(0xC8F5DB); break;
    case OM_ODP_PLAYING: row->tag = "PLAYING"; break;
    case OM_ODP_LOADING: row->tag = "LOADING"; break;
    case OM_ODP_OFFLINE: row->tag = "OFFLINE"; row->tag_colour = g_colour[C_DIM]; break;
    default: break;
    }
    return 1;
}

static int card_row(const om_onui *ui, const om_odlobby *lobby, int i, on_row *row, char text[LINE_CAP])
{   /* what a player's card offers */
    uint8_t acts[3], count = om_onui_card_rows(ui, acts);
    const char *game;
    if (i >= count) return 0;
    row->name = text;
    if (acts[i] == OM_PR_NEW) row->name = "Invite to a new room " ARROW;
    else if (acts[i] == OM_PR_ASK) on_cat(on_cat(on_cat(text, "Ask to join "), ui->card.name), "'s room");
    else {
        game = on_room_game(ui, lobby);
        on_cat(on_cat_max(on_cat(text, "Invite to my room ("), *game ? game : "it", TITLE_SHOWN), ")");
    }
    return 1;
}

int on_list_row(const om_onui *ui, const om_odlobby *lobby, int i, on_row *row, char text[LINE_CAP])
{   /* row i of the screen showing; text holds the words put together */
    memset(row, 0, sizeof *row);
    if (ui->sc == OM_SC_PLAYERS) return i < lobby->np && player_row(&lobby->p[i], row, text);
    if (ui->sc == OM_SC_PLAYER) return card_row(ui, lobby, i, row, text);
    if (ui->sc != OM_SC_SETTINGS || i >= OM_ONUI_SET_ROWS) return 0;
    row->name = k_setting[i];
    row->value = setting_value(ui, i);
    return 1;
}

/* rows of 22 px with a second line, 16 px without: the bar, an avatar, the words, a tag or a value */
static int row_height(const on_row *row) { return row->detail ? 22 : 16; }

static void draw_row(const on_row *row, int x0, int x1, int y, int selected, uint16_t paper)
{
    int text_x = row->kind ? x0 + 21 : x0 + 6;
    if (row->kind)
        on_letter(row->name, x0 + 5, y + (row_height(row) - 13) / 2, 11, om_ui_mix(paper, g_colour[C_ACCENT], 200));
    on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
    g_text_max_w = (int16_t)(x1 - text_x - 30);
    g_text_scroll = (uint8_t)selected;
    on_text(SLOT_MEDIUM, row->name, text_x, y + 11);
    if (row->detail) {                                  /* ends 2 px before the tag's pill */
        on_pen(selected ? g_colour[C_LIGHT] : g_colour[C_DIM], paper);
        g_text_max_w = (int16_t)(x1 - text_x - (row->tag ? on_text_w(row->tag) + 13 : 4));
        on_text(SLOT_MEDIUM, row->detail, text_x, y + 21);
    }
    if (row->tag) on_tag(row->tag, row->tag_colour | 0x8000u, paper, x1 - 4, y + 5);
    if (row->value) {
        on_pen(g_colour[C_TEXT], paper);
        g_text_align = TEXT_RIGHT;
        on_text(SLOT_SMALL, row->value, x1 - 5, y + 11);
    }
}

/* panel: the fill of the panel the list lies on, 0 for the bare background */
static void draw_list_rows(const om_onui *ui, const om_odlobby *lobby, int x0, int x1, int y0, int shown,
                           uint16_t panel)
{
    char text[LINE_CAP];
    on_row row;
    int i, rows, top = on_list_top(ui->sel, shown), y = y0;
    for (i = top; i < top + shown && on_list_row(ui, lobby, i, &row, text); i++) {
        int selected = ui->sel == i, bar_y1 = y + (row.detail ? 22 : 14);   /* a second line's descent too */
        uint16_t paper = selected ? on_cursor_bar(x0, y, x1, bar_y1) : panel ? panel : on_backdrop(x0 + 40, y + 8);
        draw_row(&row, x0, x1, y, selected, paper);
        y += row_height(&row);
    }
    rows = i;
    if (i == top + shown)                               /* the window is full: count the rows past it */
        while (rows < 32 && on_list_row(ui, lobby, rows, &row, text)) rows++;
    on_scroll_mark(x1, y0, y - 2, top, rows, shown);
}

void on_players_view(const om_onui *ui, const om_odlobby *lobby)
{
    char online[16];
    om_od_num(on_cat(online, DOT), lobby->online);
    if (ui->sess.in_room) on_crumb("Online " ARROW " Invite", 0);
    else on_crumb("Online " ARROW " Players", online);
    draw_list_rows(ui, lobby, 10, 196, 48, 7, 0);
}

#define PANEL_Y 48                                      /* below the crumb: its descent ends at 47 */

static const om_odpeer *peer_named(const om_odlobby *lobby, const char *name)
{
    uint8_t i;
    for (i = 0; i < lobby->np; i++)
        if (!strcmp(lobby->p[i].name, name)) return &lobby->p[i];
    return 0;
}

void on_player_view(const om_onui *ui, const om_odlobby *lobby)
{
    const om_odpeer *peer = peer_named(lobby, ui->card.name);
    uint8_t acts[3], n = om_onui_card_rows(ui, acts);
    char text[LINE_CAP];
    on_crumb("Online " ARROW " Players", 0);
    on_box(40, PANEL_Y, 280, 99 + 17 * n, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    on_letter(ui->card.name, 50, 58, 21, g_colour[C_ACCENT]);
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, ui->card.name, 77, 69, 0);
    on_pen(g_colour[C_DIM], g_colour[C_PANEL]);
    if (peer) {
        on_text(SLOT_WIDE, peer_line(peer, text), 77, 80);
        on_ping_bars(262, 68, peer->ping);
        on_conn_tag(peer->conn, 258, 68, g_colour[C_DIM], g_colour[C_PANEL]);
    }
    draw_list_rows(ui, lobby, 50, 270, 98, 3, g_colour[C_PANEL]);
}

void on_settings_view(const om_onui *ui, const om_odlobby *lobby)
{
    on_crumb("Settings", 0);
    on_box(24, PANEL_Y, 296, 193, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, "Online", 33, 68, 0);
    draw_list_rows(ui, lobby, 33, 287, 75, OM_ONUI_SET_ROWS, g_colour[C_PANEL]);
}

void on_terms_view(const om_onui *ui)
{   /* four terms at a time (the text pool's wide slots), the highlighted one barred; Up / Down scroll */
    int i, top = on_list_top(ui->sel, 4), y;
    on_crumb("Settings " ARROW " Online " ARROW " Online terms", 0);
    on_box(13, PANEL_Y, 307, 196, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    for (i = top; i < top + 4 && i < om_term_count(); i++) {
        const om_term *term = om_term_at((uint8_t)i);
        uint16_t paper = g_colour[C_PANEL];
        y = 52 + 36 * (i - top);
        if (i == ui->sel) paper = on_cursor_bar(15, y, 305, y + 34);
        on_pen(g_colour[C_ACCENT2], paper);
        on_text(SLOT_MEDIUM, term->term, 22, y + 13);
        on_pen(g_colour[C_PALE], paper);
        g_text_max_w = 280;
        g_text_scroll = i == ui->sel;
        on_text(SLOT_WIDE, term->line, 22, y + 28);
    }
    on_scroll_mark(305, 52, 52 + 36 * 4 - 3, top, om_term_count(), 4);
}
