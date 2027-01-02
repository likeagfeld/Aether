/* menu/views/onlobby.c -- the Lobby: the rooms, the players in none of them, the classic link. BSD-3-Clause. */
#include "onviews.h"
#include "onsignal.h"

#define ROOMS_SHOWN   4
#define ROOM_H        26
#define PLAYERS_SHOWN 6
#define PLAYER_H      17
#define LISTS_Y       63

uint8_t on_free_players(const om_odlobby *lobby)
{
    uint8_t i, free = 0;
    for (i = 0; i < lobby->np; i++) free += lobby->p[i].where == OM_ODP_LOBBY;
    return free;
}

const om_odpeer *on_free_player(const om_odlobby *lobby, int j)
{   /* the j-th player not in a room */
    uint8_t i;
    for (i = 0; i < lobby->np; i++)
        if (lobby->p[i].where == OM_ODP_LOBBY && !j--) return &lobby->p[i];
    return 0;
}

typedef char on_flags_agree[(int)OM_ODR_PRIVATE == (int)OM_HLF_PRIVATE && (int)OM_ODR_PLAYING == (int)OM_HLF_PLAYING &&
                            (int)OM_ODR_MINE == (int)OM_HLF_MINE && (int)OM_ODP_ROOM == (int)OM_HLP_ROOM &&
                            (int)OM_ODP_PLAYING == (int)OM_HLP_PLAYING &&
                            (int)OM_ODP_OFFLINE == (int)OM_HLP_OFFLINE ? 1 : -1];

static void create_row(int y, int selected, uint16_t paper)
{
    on_letter("+", 18, y + 6, 13, om_ui_mix(paper, g_colour[C_ACCENT], 120));
    on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
    on_text(SLOT_MEDIUM, "New room", 36, y + 16);
}

static void room_row(const om_odroom *room, int y, int selected, uint16_t paper)
{   /* the cover, the game, the ping, and under them "RUDGER . 5 in room . playing" and how the host is connected */
    char text[40], *end;
    int tag_w;
    on_thumb(18, y + 4, 30, y + 20, room->lib);
    on_ping_bars(164, y + 11, room->ping);
    on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
    on_text(SLOT_MEDIUM, room->game, 36, y + 11);
    end = on_cat(text, room->flags & OM_ODR_PRIVATE ? "Private" : room->host);
    end = on_cat(om_od_num(on_cat(end, DOT), room->n), " in room");
    if (room->flags & OM_ODR_PLAYING) on_cat(end, DOT "playing");
    tag_w = on_conn_tag(room->conn, 174, y + 22, selected ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
    on_pen(selected ? g_colour[C_LIGHT] : g_colour[C_DIM], paper);
    g_text_max_w = (int16_t)(tag_w ? 174 - tag_w - 3 - 36 : 136);
    on_text(SLOT_WIDE, text, 36, y + 22);
}

static void rooms_list(const om_odlobby *lobby, int selected)
{
    int i, top = selected <= lobby->nr ? on_list_top(selected, ROOMS_SHOWN) : 0;
    for (i = top; i <= lobby->nr && i < top + ROOMS_SHOWN; i++) {
        int y = LISTS_Y + ROOM_H * (i - top), on = i == selected;
        uint16_t paper = on ? on_cursor_bar(14, y, 176, y + ROOM_H - 2) : g_colour[C_PANEL];
        if (i) room_row(&lobby->r[i - 1], y, on, paper);
        else create_row(y, on, paper);
    }
    on_scroll_mark(176, LISTS_Y, LISTS_Y + ROOM_H * ROOMS_SHOWN - 2, top, lobby->nr + 1, ROOMS_SHOWN);
}

static void player_row(const om_odpeer *player, int y, int selected)
{
    uint16_t paper = selected ? on_cursor_bar(193, y, 306, y + PLAYER_H - 2) : g_colour[C_PANEL];
    char text[40];
    int tag_w;
    on_cat(on_cat(text, player->name), player->no_shared && selected ? DOT ON_NO_SHARED : "");
    on_letter(player->name, 197, y + 3, 10, g_colour[C_ACCENT]);
    on_ping_bars(294, y + 12, player->ping);
    tag_w = on_conn_tag(player->conn, 290, y + 12, selected ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
    if (player->no_shared) on_pen(g_colour[selected ? C_LIGHT : C_DIM], paper);
    else on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
    g_text_max_w = (int16_t)(290 - tag_w - 3 - 212);
    g_text_scroll = (uint8_t)selected;                  /* only a text its slot holds whole scrolls: a title's, free here */
    on_text_face(player->no_shared && selected ? SLOT_TITLE : SLOT_MEDIUM, OM_FACE_SMALL, text, 212, y + 12, 0);
}

static void players_list(const om_odlobby *lobby, int free, int selected)
{   /* selected: the place among the free players, or outside them */
    int j, top = selected >= 0 && selected < free ? on_list_top(selected, PLAYERS_SHOWN) : 0;
    for (j = top; j < free && j < top + PLAYERS_SHOWN; j++)
        player_row(on_free_player(lobby, j), LISTS_Y + PLAYER_H * (j - top), j == selected);
    on_scroll_mark(306, LISTS_Y, LISTS_Y + PLAYER_H * PLAYERS_SHOWN - 2, top, free, PLAYERS_SHOWN);
}

static void classic_row(int selected)
{
    uint16_t paper = selected ? om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT], 150) : g_colour[C_PANEL];
    int w;
    on_box(12, 175, 308, 194, paper, selected ? g_colour[C_ACCENT2] : g_colour[C_EDGE]);
    on_pen(g_colour[C_TEXT], paper);
    w = on_text(SLOT_MEDIUM, "Opponent not on Aether?", 20, 188);
    on_pen(g_colour[C_LIGHT], paper);
    on_text(SLOT_MEDIUM, "Classic Online", 28 + w, 188);
    on_pen(g_colour[C_ACCENT2], paper);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_MEDIUM, "Open folder " ARROW, 300, 188);
}

static void count_caption(const char *name, int count, int x)
{
    char text[40];
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(on_cat(text, name), DOT), (uint32_t)count);
    on_caption(text, x, 59);
}

void on_lobby_view(const om_onui *ui, const om_odlobby *lobby)
{   /* the rows in the cursor's order: New room, the rooms, the free players, the classic link */
    int free = on_free_players(lobby), first_player = lobby->nr + 1;
    on_crumb("Online" DOT "Lobby", 0);
    on_box(12, 48, 178, 170, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_box(191, 48, 308, 170, g_colour[C_PANEL], g_colour[C_EDGE]);
    count_caption("ROOMS", lobby->nr, 18);
    count_caption("IN THE LOBBY", free, 197);
    rooms_list(lobby, ui->sel);
    players_list(lobby, free, ui->sel - first_player);
    classic_row(ui->sel == first_player + free);
}
