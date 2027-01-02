/* menu/views/ondraw.c -- see ondraw.h: which Online screen shows, its status chip and button bar. BSD-3-Clause. */
#include "ondraw.h"
#include <string.h>
#include "omlayout.h"
#include "onhint.h"
#include "onsignal.h"
#include "onterms.h"
#include "onviews.h"
#include "remap.h"
#include "v1.h"

/* the body: a Gouraud quad through the theme background's colours at its corners (an offset is +-16 steps a
 * channel, VDP1_Manual 5.3: the Aether themes' backgrounds stay inside that over the body) */
typedef char body_table_fits[OM_G_ON0 < OM_VRAM_GOUR_N ? 1 : -1];
static uint16_t s_body_colour;

static void body_shade(void)
{
    int i, channel, offset[4][3], base[3];
    uint16_t corner[4], delta[4];
    corner[0] = on_backdrop(4, 34);
    corner[1] = on_backdrop(315, 34);
    corner[2] = on_backdrop(315, 202);
    corner[3] = on_backdrop(4, 202);
    for (channel = 0; channel < 3; channel++) {
        int sum = 0;
        for (i = 0; i < 4; i++) sum += (corner[i] >> (5 * channel)) & 31;
        base[channel] = (sum + 2) >> 2;
        for (i = 0; i < 4; i++) offset[i][channel] = ((corner[i] >> (5 * channel)) & 31) - base[channel];
    }
    for (i = 0; i < 4; i++) delta[i] = om_v1_gour_delta(offset[i][0], offset[i][1], offset[i][2]);
    s_body_colour = (uint16_t)(0x8000u | base[0] | base[1] << 5 | base[2] << 10);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * OM_G_ON0, delta[0], delta[1], delta[2], delta[3]);
}

/* the status chip in the header: how we are connected, and online the players there or our room's game */
#define CHIP_X1     266                                 /* the wordmark ends near 150, the clock starts near 280 */
#define CHIP_TEXT_W 100

static uint16_t chip_words(const om_onui *ui, const om_odlobby *lobby, char text[40])
{   /* returns their colour; the game after "In room" is drawn by itself */
    if (ui->sess.st == OM_SS_OFF) { on_cat(text, "Offline"); return ON_RGB(0x6F86B8); }
    if (ui->sess.st != OM_SS_ONLINE && ui->sc != OM_SC_NAME) {   /* at the name the lobby has answered */
        on_cat(text, ui->sess.st == OM_SS_CONNECTING ? "Connecting" ELLIPSIS : "Reconnecting" ELLIPSIS);
        return g_colour[C_AMBER];
    }
    if (lobby->checking) on_cat(text, "Checking games" ELLIPSIS);
    else if (ui->sess.in_room) on_cat(text, "In room" DOT);
    else om_od_num(on_cat(text, "Online" DOT), lobby->online);
    return g_colour[C_GREEN];
}

static void status_chip(const om_onui *ui, const om_odlobby *lobby)
{
    char text[40];
    uint16_t ink = chip_words(ui, lobby, text), fill;
    int in_room = ui->sess.in_room && ui->sess.st == OM_SS_ONLINE && !lobby->checking;
    const char *game = in_room ? on_room_game(ui, lobby) : 0;
    int w = on_text_w(text) + (game ? on_text_w(game) : 0), x0;
    x0 = CHIP_X1 - (w > CHIP_TEXT_W ? CHIP_TEXT_W : w) - 20;
    fill = om_ui_mix(on_backdrop(x0, 18), ON_BLACK, 110);
    on_rect(x0, 11, CHIP_X1, 25, ink, Z_ON_PANEL);
    on_rect(x0 + 1, 12, CHIP_X1 - 1, 24, fill, Z_ON_BAR);
    on_rect(x0 + 6, 16, x0 + 10, 20, ink, Z_ON_DECO);
    on_pen(om_ui_mix(ink, 0xFFFF, 150), fill);
    g_text_max_w = CHIP_TEXT_W;
    w = on_text(ui->sc == OM_SC_CONNECT ? SLOT_WIDE : SLOT_MEDIUM, text, x0 + 14, 22);   /* onpaint.c k_past_scene */
    if (!game) return;
    g_text_max_w = (int16_t)(CHIP_TEXT_W - w);
    g_text_scroll = 1;
    on_text(SLOT_MEDIUM, game, x0 + 14 + w, 22);
}

/* OM_HK_* below R is the action whose default button is that key */
typedef char hint_keys_agree[(int)OM_HK_C == (int)OM_ACT_INFO && (int)OM_HK_Z == (int)OM_ACT_FILTER ? 1 : -1];

static const om_icon *badge_icon(uint8_t key)
{
    return key == OM_HK_ST ? &om_icon_badge_st : om_act_badge(key == OM_HK_R ? OM_ACT_PGDN : key);
}

static void badge_colours(om_ut *badge, uint8_t tone, uint16_t band)
{
    uint16_t fill = g_colour[C_LIGHT], letter = ON_RGB(0x0A1A4D);
    if (tone == OM_HT_GREEN) { fill = g_colour[C_GREEN]; letter = ON_RGB(0x06301B); }
    else if (tone == OM_HT_RED) { fill = g_colour[C_RED]; letter = ON_RGB(0x3A0B06); }
    else if (tone == OM_HT_DIM) { fill = om_ui_mix(band, g_colour[C_DIM], 120); letter = band; }
    om_ut_badge_colors(badge, band, fill, letter);
}

static void hint_bar(const om_onui *ui)
{   /* one text with blanks where the badges go */
    om_hint hints[7];
    char text[96], *end = text;
    uint8_t n = om_hints(ui, hints), i, blank_w = (uint8_t)on_text_w(" ");
    int total = 0, gap;
    uint16_t band = om_ui_mix(on_backdrop(160, 213), ON_BLACK, 190);
    *end = 0;                                           /* no hint at all: while the adapter updates */
    for (i = 0; i < n; i++) total += badge_icon(hints[i].key)->w + 4 + on_text_w(hints[i].label);
    gap = n > 1 ? (296 - total - n * (blank_w - 1)) / (n - 1) : 0;   /* an item's blanks round up */
    gap = gap > 16 ? 16 : gap < 4 ? 4 : gap;
    on_rect(0, 199, 319, 217, band, Z_ON_PANEL);        /* inside the menu's FOOTER (layout.h, ends at 215) */
    for (i = 0; i < n; i++) {
        const om_icon *icon = badge_icon(hints[i].key);
        om_ut *badge = on_badge(i, icon);
        int blanks = (icon->w + 4 + (i ? gap : 0) + blank_w - 1) / blank_w;
        while (blanks--) *end++ = ' ';
        *end = 0;
        badge_colours(badge, hints[i].tone, band);
        om_ut_draw(badge, 8 + on_text_w(text) - icon->w - 4, 203, 0, LAYER(Z_ON_TEXT));
        end = on_cat(end, hints[i].label);
    }
    on_pen(g_colour[C_LIGHT], band);
    g_text_max_w = 304;                                 /* the wide slot's whole width: ends at 312 */
    on_text(SLOT_WIDE, text, 8, 212);
}

uint8_t om_ondraw_lobby_players(const om_odlobby *lobby) { return (uint8_t)(lobby->nr + 1u); }

uint8_t om_ondraw_rows(const om_onui *ui, const om_odlobby *lobby)
{
    on_row row;
    char text[LINE_CAP];
    uint8_t rows = 0;
    if (ui->sc == OM_SC_LOBBY) return (uint8_t)(lobby->nr + 2u + on_free_players(lobby));
    if (ui->sc == OM_SC_TERMS) return om_term_count();
    if (ui->sc == OM_SC_ROOM) return om_onui_room_rows(ui);
    while (rows < 32 && on_list_row(ui, lobby, rows, &row, text)) rows++;
    if (ui->sc == OM_SC_PLAYER && lobby->card_games) rows = (uint8_t)(rows + lobby->card_games->total);
    return rows;
}

static void highlight(om_onhl *hl, uint8_t kind, uint8_t id, uint8_t flags, const char *name)
{
    memset(hl, 0, sizeof *hl);
    hl->kind = kind;
    hl->id = id;
    hl->flags = flags;
    strcpy(hl->name, name);
}

static void follow_room(om_onui *ui, const om_odlobby *lobby)
{   /* Play / Watch is about the room it was opened on, wherever its row is now. No longer listed: A changes nothing */
    uint8_t i = 0;
    while (i < lobby->nr && lobby->r[i].handle != ui->hl.id) i++;
    if (i < lobby->nr) ui->sel = (uint8_t)(i + 1u);
    else ui->dl_sel = OM_JOIN_CANCEL;
}

void om_ondraw_hl(om_onui *ui, const om_odlobby *lobby)
{
    const om_odpeer *peer = 0;
    int room = ui->sel - 1;                             /* the Lobby: row 0 is New room */
    uint8_t kind = OM_HL_NONE;
    if (ui->dl == OM_DL_JOINQ) follow_room(ui, lobby);
    if (ui->dl != OM_DL_NONE) return;
    if (ui->sc == OM_SC_LOBBY) {
        if (room >= 0 && room < lobby->nr) {
            const om_odroom *r = &lobby->r[room];
            highlight(&ui->hl, OM_HL_ROOM, r->handle, r->flags, r->host);
            return;
        }
        if (room >= 0) peer = on_free_player(lobby, room - lobby->nr);
        kind = room < 0 ? OM_HL_CREATE : OM_HL_CLASSIC;
    } else if (ui->sc == OM_SC_PLAYERS && ui->sel < lobby->np)
        peer = &lobby->p[ui->sel];
    if (peer) highlight(&ui->hl, OM_HL_PEER, peer->idx, peer->where, peer->name);
    else highlight(&ui->hl, kind, 0, 0, "");
    if (peer) ui->hl.no_shared = peer->no_shared;
    if (ui->sc == OM_SC_PLAYER && (peer = on_peer_named(lobby, ui->card.name)) != 0) ui->card.no_shared = peer->no_shared;
}

static void draw_screen(const om_onui *ui, const om_odlobby *lobby)
{
    switch (ui->sc) {
    case OM_SC_CONNECT: on_connect_view(ui); break;
    case OM_SC_NAME: on_name_view(ui); break;
    case OM_SC_LOBBY: on_lobby_view(ui, lobby); break;
    case OM_SC_PLAYERS: on_players_view(ui, lobby); break;
    case OM_SC_ROOM:
    case OM_SC_CHANGE_GAME: on_room_view(ui, lobby); break;   /* until the library's list is read */
    case OM_SC_PLAYER: on_player_view(ui, lobby); break;
    case OM_SC_SETTINGS: on_settings_view(ui, lobby); break;
    case OM_SC_TERMS: on_terms_view(ui); break;
    default: break;
    }
}

void om_ondraw(const om_onui *ui, const om_odlobby *lobby, const om_style *style, uint16_t fade, uint32_t frame)
{
    int lost = on_paint_begin(style, fade, frame, (uint32_t)ui->sc << 8 | ui->sel, ui->sc == OM_SC_CONNECT);
    if (lost < 0) return;
    if (lost) {
        on_conn_words_lost();
        on_name_letters_lost();
        body_shade();
    }
    om_ut_budget_us(40000);                             /* a new screen's words at once (a frame or two late) */
    if (ui->dl == OM_DL_NONE && (ui->sc == OM_SC_LIBRARY || (ui->sc == OM_SC_CHANGE_GAME && lobby->room_ok))) {
        status_chip(ui, lobby);                         /* over the library's own header (frame.c, OM_ON_F_CHIP) */
        return;
    }
    /* submitted first what must not be dropped when the command list fills (Z orders them, not submission): the body,
     * the bar, a dialog or the bubble; then the screen */
    if (ui->sc != OM_SC_LIBRARY)
        om_v1_quad(0, 34, 319, 202, s_body_colour, OM_VRAM_GOUR + 8u * OM_G_ON0, 0, Z_ON_BODY);
    hint_bar(ui);
    if (ui->dl == OM_DL_HELP) on_term_bubble(ui);
    else if (ui->dl != OM_DL_NONE) on_dialog(ui, lobby);
    g_layer = 0;
    if (ui->sc != OM_SC_LIBRARY) status_chip(ui, lobby);
    if (ui->dl == OM_DL_NONE || ui->dl == OM_DL_HELP || ui->dl == OM_DL_CANT_JOIN || ui->sc <= OM_SC_NAME)
        draw_screen(ui, lobby);                         /* else the box alone */
}
