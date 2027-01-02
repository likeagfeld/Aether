/* menu/views/onplayercard.c -- a player's card: who they are, what to do with them, and the games they have, the ones
 * you share first. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "onsignal.h"

#define CARD_X0  24
#define CARD_X1  296
#define CARD_Y0  48
#define CARD_Y1  196
#define ROWS_Y   84
#define ROW_H    16
#define GAME_H   15

const om_odpeer *on_peer_named(const om_odlobby *lobby, const char *name)
{
    uint8_t i;
    for (i = 0; i < lobby->np; i++)
        if (!strcmp(lobby->p[i].name, name)) return &lobby->p[i];
    return 0;
}

int on_card_row(const om_onui *ui, const om_odlobby *lobby, int i, on_row *row, char text[LINE_CAP])
{   /* what the card offers */
    uint8_t acts[3], count = om_onui_card_rows(ui, acts);
    const char *game;
    if (i >= count) return 0;
    row->name = text;
    row->grey = (uint8_t)om_onui_card_blocked(ui, acts[i]);
    if (acts[i] == OM_PR_NEW) row->name = "Invite to a new room " ARROW;
    else if (acts[i] == OM_PR_ASK) on_cat(on_cat(on_cat(text, "Ask to join "), ui->card.name), "'s room");
    else {
        game = on_room_game(ui, lobby);
        on_cat(on_cat_max(on_cat(text, "Invite to my room ("), *game ? game : "it", TITLE_SHOWN), ")");
    }
    return 1;
}

static void player_head(const om_onui *ui, const om_odpeer *peer)
{
    char text[LINE_CAP];
    on_letter(ui->card.name, 34, 55, 21, g_colour[C_ACCENT]);
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, ui->card.name, 61, 66, 0);
    if (!peer) return;
    on_pen(g_colour[C_DIM], g_colour[C_PANEL]);
    on_text(SLOT_WIDE, on_peer_line(peer, text), 61, 77);
    on_ping_bars(278, 65, peer->ping);
    on_conn_tag(peer->conn, 274, 65, g_colour[C_DIM], g_colour[C_PANEL]);
}

static void games_caption(const om_onui *ui, const om_cardgames *games, int y)
{
    char text[24], *end = on_cat(text, "GAMES");
    on_pen(0, g_colour[C_PANEL]);
    if (games->state == OM_CG_READ) om_od_num(on_cat(end, DOT), games->total);
    else on_cat(end, ELLIPSIS);
    on_caption(text, 34, y);
    if (!ui->card.no_shared) return;
    on_pen(g_colour[C_AMBER], g_colour[C_PANEL]);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_MEDIUM, ON_NO_SHARED, 286, y);
}

static void games_list(const om_cardgames *games, int selected, int y0)
{   /* a game you have too in the rows' white, the others grey */
    int shown = (CARD_Y1 - 1 - y0) / GAME_H, i, top, y = y0;
    if (shown > OM_CG_SHOWN) shown = OM_CG_SHOWN;
    top = on_list_top(selected, shown);
    for (i = top; i < top + shown && i < games->total; i++, y += GAME_H) {
        int on = i == selected, slot = om_cardgames_slot(games, i), who = slot < 0 ? OM_CG_THEIRS : games->row[slot].who;
        uint16_t paper = on ? on_cursor_bar(34, y, 286, y + GAME_H - 2) : g_colour[C_PANEL];
        on_pen(g_colour[who == OM_CG_SHARED ? on ? C_TEXT : C_ROW : on ? C_LIGHT : C_DIM], paper);
        g_text_max_w = 176;
        g_text_scroll = (uint8_t)on;
        on_text(on ? SLOT_WIDE : SLOT_MEDIUM, slot < 0 ? ELLIPSIS : games->row[slot].title, 40, y + 10);   /* the cursor's title whole */
        if (who == OM_CG_SHARED) on_tag("You too", ON_RGB(0xC8F5DB), paper, 282, y + 1);
        else if (who == OM_CG_OTHER_DISC) on_tag("Another disc", g_colour[C_AMBER], paper, 282, y + 1);
    }
    on_scroll_mark(286, y0, y0 + shown * GAME_H - 2, top, games->total, shown);
}

void on_player_view(const om_onui *ui, const om_odlobby *lobby)
{
    const om_cardgames *games = lobby->card_games;
    uint8_t acts[3], count = om_onui_card_rows(ui, acts);
    int told = games && games->state != OM_CG_UNTOLD, end = ROWS_Y + ROW_H * count;
    on_crumb("Online " ARROW " Players", 0);
    on_box(CARD_X0, CARD_Y0, CARD_X1, told ? CARD_Y1 : end + 4, g_colour[C_PANEL], g_colour[C_ACCENT2]);
    player_head(ui, on_peer_named(lobby, ui->card.name));
    on_list_rows(ui, lobby, ui->sel < count ? ui->sel : -1, 34, 286, ROWS_Y, count, g_colour[C_PANEL]);
    if (!told) return;
    games_caption(ui, games, end + 12);
    games_list(games, ui->sel < count ? -1 : om_cardgames_cursor(games, ui), end + 17);
}
