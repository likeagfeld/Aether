/* menu/views/onlobby.c -- the Lobby: the rooms, the players in none of them, the classic link. BSD-3-Clause. */
#include "onviews.h"
#include "onsignal.h"

uint8_t on_free_players(const om_odlobby *lobby)
{
    uint8_t i, free = 0;
    for (i = 0; i < lobby->np; i++) free += lobby->p[i].where == OM_ODP_LOBBY;
    return free;
}

const om_odpeer *on_free_player(const om_odlobby *lobby, int j)
{   /* the Lobby's j-th player not in a room */
    uint8_t i;
    for (i = 0; i < lobby->np; i++)
        if (lobby->p[i].where == OM_ODP_LOBBY && !j--) return &lobby->p[i];
    return 0;
}

typedef char on_flags_agree[OM_ODR_PRIVATE == OM_HLF_PRIVATE && OM_ODR_PLAYING == OM_HLF_PLAYING &&
                            OM_ODR_MINE == OM_HLF_MINE &&
                            OM_ODP_ROOM == OM_HLP_ROOM && OM_ODP_PLAYING == OM_HLP_PLAYING &&
                            OM_ODP_OFFLINE == OM_HLP_OFFLINE ? 1 : -1];

static void room_line(const om_odroom *room, char *text)
{   /* "RUDGER . 5 in room" */
    char *end = text;
    end = on_cat(end, room->flags & OM_ODR_PRIVATE ? "Private" : room->host);
    end = on_cat(om_od_num(on_cat(end, DOT), room->n), " in room");
    if (room->flags & OM_ODR_PLAYING) on_cat(end, DOT "playing");
}

void on_lobby_view(const om_onui *ui, const om_odlobby *lobby)
{
    char t[40];
    int k, i, j, nf = on_free_players(lobby), ncl = lobby->nr + 1 + nf, y, top, ps = ui->sel - (lobby->nr + 1);
    on_crumb("Online" DOT "Lobby", 0);
    on_box(12, 48, 178, 170, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_box(191, 48, 308, 170, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(t, "ROOMS" DOT), lobby->nr);
    on_caption(t, 18, 59);
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(t, "IN THE LOBBY" DOT), (uint32_t)nf);
    on_caption(t, 197, 59);
    top = ui->sel <= lobby->nr ? on_list_top(ui->sel, 4) : 0;
    for (i = top; i <= lobby->nr && i < top + 4; i++) {
        int sel = ui->sel == i;
        uint16_t bg;
        y = 63 + 26 * (i - top);
        bg = sel ? on_cursor_bar(14, y, 176, y + 24) : g_colour[C_PANEL];
        if (!i) {
            on_letter("+", 18, y + 6, 13, om_ui_mix(bg, g_colour[C_ACCENT], 120));
            on_pen(sel ? g_colour[C_TEXT] : g_colour[C_ROW], bg);
            on_text(SLOT_MEDIUM, "New room", 36, y + 16);
            continue;
        }
        on_thumb(18, y + 4, 30, y + 20, lobby->r[i - 1].lib);
        on_ping_bars(164, y + 11, lobby->r[i - 1].ping);
        on_pen(sel ? g_colour[C_TEXT] : g_colour[C_ROW], bg);
        on_text(SLOT_MEDIUM, lobby->r[i - 1].game, 36, y + 11);
        *t = 0;
        room_line(&lobby->r[i - 1], t);
        /* the host's */
        k = on_conn_tag(lobby->r[i - 1].conn, 174, y + 22, sel ? g_colour[C_TEXT] : g_colour[C_DIM], bg);
        on_pen(sel ? g_colour[C_LIGHT] : g_colour[C_DIM], bg);
        g_text_max_w = (int16_t)(k ? 174 - k - 3 - 36 : 136);
        on_text(SLOT_WIDE, t, 36, y + 22);
    }
    on_scroll_mark(176, 63, 63 + 26 * 4 - 2, top, lobby->nr + 1, 4);
    top = ps >= 0 && ps < nf ? on_list_top(ps, 6) : 0;
    for (i = j = 0; i < lobby->np; i++) {
        const om_odpeer *p = &lobby->p[i];
        uint16_t bg;
        if (p->where != OM_ODP_LOBBY) continue;
        if (j < top || j >= top + 6) { j++; continue; }
        y = 63 + 17 * (j - top);
        bg = ps == j ? on_cursor_bar(193, y, 306, y + 15) : g_colour[C_PANEL];
        on_letter(p->name, 197, y + 3, 10, g_colour[C_ACCENT]);
        on_ping_bars(294, y + 12, p->ping);
        k = on_conn_tag(p->conn, 290, y + 12, ps == j ? g_colour[C_TEXT] : g_colour[C_DIM], bg);
        on_pen(ps == j ? g_colour[C_TEXT] : g_colour[C_ROW], bg);
        g_text_max_w = (int16_t)(290 - k - 3 - 212);
        on_text(SLOT_MEDIUM, p->name, 212, y + 12);
        j++;
    }
    on_scroll_mark(306, 63, 63 + 17 * 6 - 2, top, nf, 6);
    {   /* the classic link (F11) */
        uint16_t lf = ui->sel == ncl ? om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT], 150) : g_colour[C_PANEL];
        on_box(12, 175, 308, 194, lf, ui->sel == ncl ? g_colour[C_ACCENT2] : g_colour[C_EDGE]);
        on_pen(g_colour[C_TEXT], lf);
        i = on_text(SLOT_MEDIUM, "Opponent not on Aether?", 20, 188);
        on_pen(g_colour[C_LIGHT], lf);
        on_text(SLOT_MEDIUM, "Classic Online", 28 + i, 188);
        on_pen(g_colour[C_ACCENT2], lf);
        g_text_align = TEXT_RIGHT;
        on_text(SLOT_MEDIUM, "Open folder " ARROW, 300, 188);
    }
}
