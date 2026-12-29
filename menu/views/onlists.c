/* menu/views/onlists.c -- Aether Online's lists: the players, one player's card, the settings, the terms. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "onsignal.h"
#include "onterms.h"

enum { ROW_TEXT, ROW_AVATAR };
static uint16_t s_list_paper;                                  /* a list on a panel: its fill (0: the background) */

static const char *setting_value(const om_onui *ui, int row)
{
    static const char *const k_fixed[OM_ONUI_SET_ROWS] = { 0, 0, 0, 0, ARROW, ARROW, "" };
    return row == 0 ? (ui->at_start == OM_AT_ALWAYS ? "Always" : ui->at_start ? "On" : "Off")
         : row == 1 ? ui->me : row == 2 ? (ui->pop_all ? "Everywhere" : "In Online")
         : row == 3 ? (ui->modem == 8 ? "14400" : ui->modem == 4 ? "28800" : "Auto") : k_fixed[row];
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

int on_list_row(const om_onui *ui, const om_odlobby *lobby, int i, on_row *row, char text[LINE_CAP])
{   /* row i of the screen showing; 0: none */
    static const char *const k_set[OM_ONUI_SET_ROWS] = { "Go online at start", "Your name", "Invites pop up",
                                                         "Modem speed",
                                                         "Connection test", "Online terms", "Disconnect" };
    memset(row, 0, sizeof *row);
    switch (ui->sc) {
    case OM_SC_PLAYER: {                                /* F2.3, F2.b1, F2.b2 */
        uint8_t acts[3], count = om_onui_card_rows(ui, acts);
        const char *game;
        if (i >= count) return 0;
        if (acts[i] == OM_PR_NEW) { row->name = "Invite to a new room " ARROW; return 1; }
        game = on_room_game(ui, lobby);
        if (acts[i] == OM_PR_ASK) on_cat(on_cat(on_cat(text, "Ask to join "), ui->card.name), "'s room");
        else on_cat(on_cat_max(on_cat(text, "Invite to my room ("), *game ? game : "it", TITLE_SHOWN), ")");
        row->name = text;
        return 1;
    }
    case OM_SC_SETTINGS:                                /* F1.b6 */
        if (i >= OM_ONUI_SET_ROWS) return 0;
        row->name = k_set[i]; row->value = setting_value(ui, i);
        return 1;
    case OM_SC_PLAYERS:
        if (i >= lobby->np) return 0;
        row->name = lobby->p[i].name; row->detail = peer_line(&lobby->p[i], text); row->kind = ROW_AVATAR;
        row->tag = lobby->p[i].where == OM_ODP_LOBBY ? "FREE" : lobby->p[i].where == OM_ODP_PLAYING ? "PLAYING" :
                lobby->p[i].where == OM_ODP_LOADING ? "LOADING" : lobby->p[i].where == OM_ODP_OFFLINE ? "OFFLINE" : 0;
        row->tag_colour = lobby->p[i].where == OM_ODP_LOBBY ? ON_RGB(0xC8F5DB) : lobby->p[i].where == OM_ODP_OFFLINE
            ? g_colour[C_DIM] : ON_RGB(0xFFD9A0);
        return 1;
    default:
        return 0;
    }
}

static void on_list(const om_onui *ui, const om_odlobby *lobby, int y0, int x0, int x1, int shown)
{   /* rows of 22 px with a second line, 16 px without: the bar, an avatar, the words, a tag or a value */
    char text[LINE_CAP];
    on_row row;
    int i, rows = 0, top = on_list_top(ui->sel, shown), y = y0;
    for (i = top; i < top + shown && on_list_row(ui, lobby, i, &row, text); i++) {
        int selected = ui->sel == i, height = row.detail ? 20 : 14, text_x = row.kind ? x0 + 21 : x0 + 6;
        uint16_t paper = selected ? on_cursor_bar(x0, y, x1, y + (row.detail ? height + 2 : height)) : s_list_paper
            ? s_list_paper : on_backdrop(x0 + 40, y + 8); /* the second
                                                         * line's descent (to y + 22) under the bar too */
        if (row.kind) on_letter(row.name, x0 + 5, y + (height - 11) / 2, 11, om_ui_mix(paper, g_colour[C_ACCENT], 200));
        on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
        g_text_max_w = (int16_t)(x1 - text_x - 30);
        g_text_scroll = (uint8_t)selected;
        on_text(SLOT_MEDIUM, row.name, text_x, y + 11);
        if (row.detail) {
            on_pen(selected ? g_colour[C_LIGHT] : g_colour[C_DIM], paper);
            /* ends 2 px before the tag's pill */
            g_text_max_w = (int16_t)(x1 - text_x - (row.tag ? on_text_w(row.tag) + 13 : 4));
            on_text(SLOT_MEDIUM, row.detail, text_x, y + 21);
        }
        if (row.tag) on_tag(row.tag, row.tag_colour | 0x8000u, paper, x1 - 4, y + 5);
        if (row.value) { on_pen(g_colour[C_TEXT], paper); g_text_align = TEXT_RIGHT;
                         on_text(SLOT_SMALL, row.value, x1 - 5, y + 11); }
        y += height + 2;
    }
    if (i == top + shown)                                 /* the window is full: count the rows past it */
        for (rows = i; rows < 32 && on_list_row(ui, lobby, rows, &row, text); rows++) {}
    on_scroll_mark(x1, y0, y - 2, top, i == top + shown ? rows : i, shown);
}
void on_players_view(const om_onui *ui, const om_odlobby *lobby)
{
    char online[16];
    om_od_num(on_cat(online, DOT), lobby->online);
    if (ui->sess.in_room) on_crumb("Online " ARROW " Invite", 0);
    else on_crumb("Online " ARROW " Players", online);
    on_list(ui, lobby, 48, 10, 196, 7);
}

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
    int y1 = 99 + 17 * n;                               /* no "games you both have" stand-ins (no data: art audit) */
    char text[LINE_CAP];
    on_crumb("Online " ARROW " Players", 0);
    /* below the heading's line (its descent ends at 47) */
    on_box(40, 48, 280, y1, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    on_letter(ui->card.name, 50, 58, 21, g_colour[C_ACCENT]);
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, ui->card.name, 77, 69, 0);
    on_pen(g_colour[C_DIM], g_colour[C_PANEL]);
    if (peer) on_text(SLOT_WIDE, peer_line(peer, text), 77, 80);
    if (peer) { on_ping_bars(262, 68, peer->ping);
                (void)on_conn_tag(peer->conn, 258, 68, g_colour[C_DIM], g_colour[C_PANEL]); }
    s_list_paper = g_colour[C_PANEL];
    on_list(ui, lobby, 98, 50, 270, 3);
    s_list_paper = 0;
}

void on_settings_view(const om_onui *ui, const om_odlobby *lobby)
{
    on_crumb("Settings", 0);
    /* below the heading's line (its descent ends at 47) */
    on_box(24, 48, 296, 193, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, "Online", 33, 68, 0);
    s_list_paper = g_colour[C_PANEL];
    on_list(ui, lobby, 75, 33, 287, OM_ONUI_SET_ROWS);
    s_list_paper = 0;
}

void on_terms_view(const om_onui *ui)
{   /* four terms at a time (the text pool's wide slots), the highlighted one barred; Up / Down scroll */
    int i, top = on_list_top(ui->sel, 4), y;
    on_crumb("Settings " ARROW " Online " ARROW " Online terms", 0);
    /* below the heading's line (its descent ends at 47) */
    on_box(13, 48, 307, 196, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    for (i = top; i < top + 4 && i < om_term_count(); i++) {
        const om_term *term = om_term_at((uint8_t)i);
        uint16_t paper = g_colour[C_PANEL];
        y = 52 + 36 * (i - top);
        if (i == ui->sel) paper = on_cursor_bar(15, y, 305, y + 34);
        on_pen(g_colour[C_ACCENT2], paper);
        on_text(SLOT_MEDIUM, term->term, 22, y + 13);
        on_pen(g_colour[C_PALE], paper);
        g_text_max_w = 280;
        g_text_scroll = i == ui->sel;                             /* the highlighted term's line scrolls when cut */
        on_text(SLOT_WIDE, term->line, 22, y + 28);
    }
    on_scroll_mark(305, 52, 52 + 36 * 4 - 3, top, om_term_count(), 4);
}
