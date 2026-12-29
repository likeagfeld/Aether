/* menu/views/ondialog.c -- the boxes over an Aether Online screen: the dialogs and a term explained. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "onterms.h"
#include "uiline.h"

void on_term_bubble(const om_onui *ui)
{   /* G.1 / G.2: the highlighted item's term, its line in up to three lines broken at spaces */
    const char *rest = om_term_line(ui->dl_title);         /* TERMS.TXT's, read on a quiet frame (onnet.c terms_tick) */
    char line[128], next[2][128];               /* om_title_wrap leaves a string longer than its buffer unwrapped */
    int base = 138, i = 0;
    g_layer = DIALOG_LAYER;                                           /* in front of the cells' words */
    on_box(157, 112, 297, 162, g_colour[C_DIALOG], g_colour[C_ACCENT2]);
    on_pen(g_colour[C_TEXT], g_colour[C_DIALOG]);
    on_text(SLOT_MEDIUM, ui->dl_title, 164, 125);
    on_pen(g_colour[C_PALE], g_colour[C_DIALOG]);
    while (*rest && base < 170) {
        int lines = om_title_wrap(&om_face_small, rest, 126, line, sizeof line, next[i], sizeof next[i]);
        on_text(SLOT_WIDE, line, 164, base);
        base += 12;
        if (lines < 2) break;
        rest = next[i];
        i ^= 1;
    }
}

void on_dialog(const om_onui *ui, const om_odlobby *lobby)
{
    const char *title = ui->dl_title, *line = ui->dl_line, *button[2] = { "OK", 0 };
    char text[48], text2[LINE_CAP], title1[128];
    uint16_t paper = g_colour[C_DIALOG], edge = om_ui_mix(paper, g_colour[C_ACCENT2], 140),
        line_colour = g_colour[C_PALE];
    int i, x, y = 67;
    switch (ui->dl) {
    case OM_DL_GO_ONLINE: button[0] = "Go online"; button[1] = "Not now"; break;
    case OM_DL_DISCONNECT: button[0] = "Disconnect"; button[1] = "Cancel"; break;
    case OM_DL_DISCONNECT_TO_PLAY: button[0] = "Disconnect and play"; button[1] = "Cancel"; break;
    case OM_DL_INVITE:                                  /* F6.2, F6.b1 */
        on_cat(on_cat(text, ui->inv), " invites you");
        title = text;
        line = 0;
        for (i = 0; i < lobby->nr; i++)
            if (!strcmp(lobby->r[i].host,
                        ui->inv)) { on_cat(om_od_num(on_cat(on_cat_max(text2, lobby->r[i].game, TITLE_SHOWN), DOT),
                                                     lobby->r[i].n), " in room"); line = text2; }
        if (ui->sess.in_room) {
            on_cat(on_cat(on_cat(text2, "You'll leave "), om_room_host(&ui->room)), "'s room.");
            line = text2; line_colour = edge = g_colour[C_AMBER];
        }
        button[0] = "Accept"; button[1] = "Decline";
        break;
    case OM_DL_HOST_LEAVE:                              /* Host online from a room */
    case OM_DL_LEAVE_ROOM:                              /* F3.b3, F5.b5 */
        button[0] = "Leave"; button[1] = "Stay";
        if (ui->is_host) {
            title = "Leave your room?";
            line = 0;
            for (i = 0; i < ui->room.n && !line; i++)
                if ((uint8_t)i != ui->room.host && ui->room.m[i].role == OM_RM_PLAYER) {
                    on_cat(on_cat(text2, ui->room.m[i].name), " becomes host.");
                    line = text2;
                }
        }
        break;
    case OM_DL_NAME_TAKEN: on_cat(on_cat(text, ui->me[0] ? ui->me : ui->edit), " is taken"); title = text;
    button[0] = "Pick another"; break;
#if OM_ON_COUNTDOWN
    case OM_DL_COUNT: {
        const om_room *r = &ui->room;
        int k = om_room_find(r, ui->me), s, ln2 = 0;
        g_layer = DIALOG_LAYER;
        on_box(50, 57, 270, 57 + 82, paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        g_text_max_w = 200;
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, *on_room_game(ui, lobby) ? on_room_game(ui, lobby) : "The game", 60,
                     y + 13, 0);
        om_od_num(on_cat(text2, "Starting in "), ui->count);
        on_pen(g_colour[C_ACCENT2], paper);
        on_text(SLOT_WIDE, text2, 60, y + 29);
        *text = *text2 = 0;
        for (s = 1; s <= OM_SEATS_MAX; s++)             /* seat order */
            for (i = 0; i < r->n; i++)
                if (r->m[i].role == OM_RM_PLAYER && om_member_seat(&r->m[i]) == s) {
                    char p[24], *d;
                    on_cat(on_cat(om_od_num(on_cat(p, "P"), (uint32_t)s), " "), r->m[i].name);
                    if (!ln2 && *text && on_text_w(text) + on_text_w(DOT) + on_text_w(p) > 196) ln2 = 1;
                    d = ln2 ? text2 : text;
                    if ((*d && on_text_w(d) + on_text_w(DOT) + on_text_w(p) > 196) || strlen(d) + strlen(p) + 5 > 48)
                        continue;
                    if (*d) strcat(d, DOT);
                    strcat(d, p);
                }
        on_pen(line_colour, paper);
        on_text(SLOT_WIDE, text, 60, y + 44);
        on_text(SLOT_WIDE, text2, 60, y + 56);
        if (k >= 0 && r->m[k].role != OM_RM_PLAYER) { on_pen(g_colour[C_LIGHT], paper);
                                                      on_text(SLOT_WIDE, "You're watching", 60, y + 68); }
        return;
    }
#endif
    case OM_DL_RECONNECT_FAILED: title = "Couldn't reconnect"; button[0] = "Try again"; button[1] = "Stay offline";
    break;
    case OM_DL_REJOIN:                                  /* a redial, the helper held our room */
        on_cat(on_cat(on_cat(text, "Rejoin "), om_room_host(&ui->room)), "'s room?");
        title = text; button[0] = "Rejoin"; button[1] = "Leave it";
        break;
    case OM_DL_REMOVE:                                  /* the host picked a game one player lacks. The name first:
                                                         * what the wrap and the box cut is the title, never it */
        on_cat_max(on_cat(on_cat(text2, ui->rm), OM_ONUI_LACKS), lobby->pick && *lobby->pick ? lobby->pick
                   : OM_ONUI_LACKS_IT, TITLE_SHOWN);
        on_cat(on_cat(on_cat(text, OM_ONUI_REMOVE_1), ui->rm), OM_ONUI_REMOVE_2);
        title = text2; line = text; button[0] = "Remove"; button[1] = "Cancel";
        break;
    case OM_DL_CONNTEST:
        if (ui->sess.st != OM_SS_ONLINE || !lobby->bps) { line = "Go online first."; break; }
        on_cat(on_cat(on_cat(om_od_num(on_cat(on_cat(om_od_num(text2, lobby->bps), " bps"), DOT "answers in "),
                                       lobby->rtt ? (uint32_t)lobby->rtt * 17u : 17u),
                " ms"), lobby->rtt ? "" : " or less"), lobby->waits ? " (W)" : "");
        line = text2;
        break;
    case OM_DL_JOINQ: {
        static const char *const k_q[3] = { "Play", "Watch", "Cancel" };
        const om_odroom *rm = ui->sel >= 1 && ui->sel <= lobby->nr ? &lobby->r[ui->sel - 1] : 0;
        const char *sub[3] = { 0, "No seat: you see the game", 0 };
        int yy = 72;
        if (!rm) break;
        if (rm->flags & OM_ODR_PLAYING) sub[0] = "A game is on: you watch, then play";
        else if (!rm->seats) sub[0] = OM_ONUI_PLAY_ANY;   /* the game's seats not known (onnet.c lobby_of) */
        else if (rm->taken < rm->seats) {
            on_cat(om_od_num(on_cat(text2, "Takes an open seat" DOT), (uint32_t)(rm->seats - rm->taken)), " free");
            sub[0] = text2;
        } else sub[0] = "Joins the wait line for the next game";
        g_layer = DIALOG_LAYER;
        on_box(64, 50, 256, 160, paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        g_text_max_w = 176;
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, rm->game, 74, 64, 0);
        on_cat(on_cat(text, rm->flags & OM_ODR_PRIVATE ? "Private" : rm->host), "'s room");
        on_pen(line_colour, paper);
        on_text(SLOT_WIDE, text, 74, yy + 3);
        yy += 10;
        for (i = 0; i < 3; i++) {
            int h = sub[i] ? 24 : 15, on = i == ui->dl_sel;
            uint16_t bf = on ? on_cursor_bar(70, yy, 250, yy + h - 2) : paper;
            on_pen(on ? g_colour[C_TEXT] : g_colour[C_ROW], bf);
            on_text(SLOT_MEDIUM, k_q[i], 78, yy + 11);
            if (sub[i]) { on_pen(on ? g_colour[C_LIGHT] : g_colour[C_DIM], bf); g_text_max_w = 168;
                          on_text(SLOT_WIDE, sub[i], 78, yy + 21); }
            yy += h + 2;
        }
        return;
    }
    case OM_DL_ROOM_ACT: {                              /* a room place's actions: a list, Up / Down, A takes one */
        g_layer = DIALOG_LAYER;
        on_box(90, 57, 230, 57 + 33 + 16 * ui->n_acts, paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        g_text_max_w = 130;
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, title, 100, y + 13, 0);
        for (i = 0; i < ui->n_acts; i++) {
            int yy = y + 20 + 16 * i;
            uint16_t bf = i == ui->dl_sel ? on_cursor_bar(96, yy, 224, yy + 13) : paper;
            on_pen(i == ui->dl_sel ? g_colour[C_TEXT] : g_colour[C_LIGHT], bf);
            on_text(SLOT_MEDIUM, om_onui_ra_name(ui->acts[i]), 102, yy + 11);
        }
        return;
    }
    default: break;
    }
    g_layer = DIALOG_LAYER;
    {
        char title2[128];
        int two = om_uf_width(&om_face_title, title) > 200;
        /* whole on line 1 if it fits */
        if (two) om_title_wrap(&om_face_small, title, 200, title1, sizeof title1, title2, sizeof title2);
        on_box(50, 57, 270, 57 + 54 + (line && *line ? 15 : 0) + (two ? 10 : 0), paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        if (!two) on_text_face(SLOT_TITLE, OM_FACE_TITLE, title, 60, y + 13, 0);
        else {
            on_text(SLOT_WIDE, title1, 60, y + 11);
            g_text_max_w = 200;
            on_text(SLOT_WIDE, title2, 60, y + 23);
            y += 10;
        }
    }
    y += 18;
    if (line && *line) { on_pen(line_colour, paper); g_text_max_w = 200; on_text(SLOT_WIDE, line, 60, y + 11); y += 15;
                         }
    for (i = 0, x = 60; i < 2 && button[i]; i++) { /* the highlighted one filled (A takes it), the other edged */
        int w = on_text_w(button[i]) + 16, on = i == (button[1] ? ui->dl_sel : 0);
        uint16_t bf = on ? g_colour[C_ACCENT] : paper;
        on_rect(x, y + 2, x + w, y + 16, on ? bf : om_ui_mix(paper, g_colour[C_ACCENT2], 90), Z_ON_BAR);
        if (!on) on_rect(x + 1, y + 3, x + w - 1, y + 15, paper, Z_ON_DECO);
        on_pen(on ? g_colour[C_TEXT] : g_colour[C_LIGHT], bf);
        on_text(SLOT_MEDIUM, button[i], x + 8, y + 13);
        x += w + 5;
    }
}
