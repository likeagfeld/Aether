/* menu/views/ondraw.c -- see ondraw.h: the frame of an Aether Online screen, its status chip and button bar. BSD-3-Clause. */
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
    corner[0] = on_backdrop(4, 34); corner[1] = on_backdrop(315, 34); corner[2] = on_backdrop(315, 202);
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

#define CHIP_X1 266

static void status_chip(const om_onui *ui, const om_odlobby *lobby)
{
    char text[40], *end = text;
    uint16_t ink = g_colour[C_GREEN], fill;
    int w, x0;
    if (ui->sess.st == OM_SS_OFF) { ink = ON_RGB(0x6F86B8); on_cat(end, "Offline"); }
    else if (ui->sess.st != OM_SS_ONLINE &&
             ui->sc != OM_SC_NAME) { /* at the name the lobby has answered (F1.4) */ ink = g_colour[C_AMBER];
                                     on_cat(end, ui->sess.st == OM_SS_CONNECTING ? "Connecting" ELLIPSIS
                                            : "Reconnecting" ELLIPSIS); }
    else if (lobby->checking) on_cat(end, "Checking games" ELLIPSIS);
    else if (ui->sess.in_room) on_cat(end, "In room" DOT);     /* the game after it, scrolling (below) */
    else om_od_num(on_cat(end, "Online" DOT), lobby->online);
    w = on_text_w(text) + (ui->sess.in_room && ui->sess.st == OM_SS_ONLINE && !lobby->checking
                           ? on_text_w(on_room_game(ui, lobby)) : 0);
    if (w > 100) w = 100;
    x0 = CHIP_X1 - w - 20;                              /* the wordmark ends near 150, the clock starts near 280 */
    fill = om_ui_mix(on_backdrop(x0, 18), ON_BLACK, 110);
    on_rect(x0, 11, CHIP_X1, 25, ink, Z_ON_PANEL);
    on_rect(x0 + 1, 12, CHIP_X1 - 1, 24, fill, Z_ON_BAR);
    on_rect(x0 + 6, 16, x0 + 10, 20, ink, Z_ON_DECO);
    on_pen(om_ui_mix(ink, 0xFFFF, 150), fill);
    g_text_max_w = 100;
    /* the connect screen: a slot past the scene's logo */
    w = on_text(ui->sc == OM_SC_CONNECT ? SLOT_WIDE : SLOT_MEDIUM, text, x0 + 14, 22);
    if (ui->sess.in_room && ui->sess.st == OM_SS_ONLINE && !lobby->checking) {
        on_pen(om_ui_mix(ink, 0xFFFF, 150), fill);
        g_text_max_w = (int16_t)(100 - w);
        g_text_scroll = 1;
        on_text(SLOT_MEDIUM, on_room_game(ui, lobby), x0 + 14 + w, 22);
    }
}

/* OM_HK_* below R is the action whose default button is that key */
typedef char hint_keys_agree[(int)OM_HK_C == (int)OM_ACT_INFO && (int)OM_HK_Z == (int)OM_ACT_FILTER ? 1 : -1];

static const om_icon *badge_icon(uint8_t key)
{
    return key == OM_HK_ST ? &om_icon_badge_st : om_act_badge(key == OM_HK_R ? OM_ACT_PGDN : key);
}

static void hint_bar(const om_onui *ui)
{
    om_hint hints[7];
    char text[96], *end = text;
    uint8_t n = om_hints(ui, hints), i, blanks, blank_w = (uint8_t)on_text_w(" ");
    int total = 0, gap;
    uint16_t band = om_ui_mix(on_backdrop(160, 213), ON_BLACK, 190);
    for (i = 0; i < n; i++) total += badge_icon(hints[i].key)->w + 4 + on_text_w(hints[i].label);
    gap = n > 1 ? (296 - total - n * (blank_w - 1)) / (n - 1) : 0;   /* each item's blanks round up by up to sp - 1 */
    gap = gap > 16 ? 16 : gap < 4 ? 4 : gap;
    on_rect(0, 199, 319, 217, band, Z_ON_PANEL);   /* inside the menu's FOOTER (layout.h, ends at 215): 223 bled off */
    for (i = 0; i < n; i++) {
        const om_icon *icon = badge_icon(hints[i].key);
        uint8_t tone = hints[i].tone;
        for (blanks = (uint8_t)((icon->w + 4 + (i ? gap : 0) + blank_w - 1) / blank_w); blanks; blanks--) *end++ = ' ';
        *end = 0;
        om_ut *badge = on_badge(i, icon);
        om_ut_badge_colors(badge, band, tone == OM_HT_GREEN ? g_colour[C_GREEN] : tone == OM_HT_RED ? g_colour[C_RED] :
                                            tone == OM_HT_DIM ? om_ui_mix(band, g_colour[C_DIM], 120)
                                                : g_colour[C_LIGHT],
                           tone == OM_HT_GREEN ? ON_RGB(0x06301B) : tone == OM_HT_RED ? ON_RGB(0x3A0B06) :
                           tone == OM_HT_DIM ? band : ON_RGB(0x0A1A4D));
        om_ut_draw(badge, 8 + on_text_w(text) - icon->w - 4, 203, 0, LAYER(Z_ON_TEXT));
        end = on_cat(end, hints[i].label);
    }
    on_pen(g_colour[C_LIGHT], band);
    g_text_max_w = 304;                                       /* the wide slot's whole width: ends at 312 */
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
    return rows;
}

void om_ondraw_hl(om_onui *ui, const om_odlobby *lobby)
{
    om_onhl *hl = &ui->hl;
    const om_odpeer *peer = 0;
    int i = ui->sel;
    memset(hl, 0, sizeof *hl);
    if (ui->sc == OM_SC_LOBBY) {
        if (!i) hl->kind = OM_HL_CREATE;
        else if (i <= lobby->nr) {
            hl->kind = OM_HL_ROOM; hl->id = lobby->r[i - 1].handle; hl->flags = lobby->r[i - 1].flags;
            strcpy(hl->name, lobby->r[i - 1].host);
        } else if (!(peer = on_free_player(lobby, i - lobby->nr - 1))) hl->kind = OM_HL_CLASSIC;
    } else if (ui->sc == OM_SC_PLAYERS && i < lobby->np)
        peer = &lobby->p[i];
    if (peer) { hl->kind = OM_HL_PEER; hl->id = peer->idx; hl->flags = peer->where; strcpy(hl->name, peer->name); }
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
    if ((ui->sc == OM_SC_LIBRARY || (ui->sc == OM_SC_CHANGE_GAME && lobby->room_ok)) &&
        ui->dl == OM_DL_NONE) { status_chip(ui, lobby); return; }   /* online in the library (frame.c,
                                                         * OM_ON_F_CHIP): only the status chip over its header */
    /* submitted first what must not be dropped when the command list fills (Z orders them, not submission): the body,
     * the bar, a dialog or the bubble; then the screen */
    if (ui->sc != OM_SC_LIBRARY) om_v1_quad(0, 34, 319, 202, s_body_colour, OM_VRAM_GOUR + 8u * OM_G_ON0, 0, Z_ON_BODY);
    hint_bar(ui);
    if (ui->dl == OM_DL_HELP) on_term_bubble(ui);
    else if (ui->dl != OM_DL_NONE) on_dialog(ui, lobby);
    g_layer = 0;
    if (ui->sc != OM_SC_LIBRARY) status_chip(ui, lobby);
    if (ui->dl && ui->dl != OM_DL_HELP && ui->dl != OM_DL_CANT_JOIN && ui->sc > OM_SC_NAME) return;
    switch (ui->sc) {
    case OM_SC_CONNECT: on_connect_view(ui); break;
    case OM_SC_NAME: on_name_view(ui); break;
    case OM_SC_LOBBY: on_lobby_view(ui, lobby); break;
    case OM_SC_PLAYERS: on_players_view(ui, lobby); break;
    /* CHANGE_GAME: until the library's list is read */
    case OM_SC_ROOM: case OM_SC_CHANGE_GAME: on_room_view(ui, lobby); break;
    case OM_SC_PLAYER: on_player_view(ui, lobby); break;
    case OM_SC_SETTINGS: on_settings_view(ui, lobby); break;
    case OM_SC_TERMS: on_terms_view(ui); break;
    default: break;
    }
}
