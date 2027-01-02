/* menu/views/ondialog.c -- the boxes over an Aether Online screen: the dialogs and a term explained. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "onterms.h"
#include "uiline.h"

void on_term_bubble(const om_onui *ui)
{   /* the highlighted item's term, its line in up to three lines broken at spaces */
    const char *rest = om_term_line(ui->dl_title);      /* TERMS.TXT's, read on a quiet frame (onlink.c terms_tick) */
    char line[128], next[2][128];                       /* om_title_wrap leaves a longer string unwrapped */
    int base = 138, i = 0;
    g_layer = DIALOG_LAYER;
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

static uint16_t box_edge(void) { return om_ui_mix(g_colour[C_DIALOG], g_colour[C_ACCENT2], 140); }

static void box_title(const char *title, int x, int base, int max_w)
{
    on_pen(g_colour[C_TEXT], g_colour[C_DIALOG]);
    g_text_max_w = (int16_t)max_w;
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, title, x, base, 0);
}

/* --- the start counting down --- */
static void seated_lines(const om_room *room, char line1[48], char line2[48])
{   /* "P1 RUDGER . P2 KAZ ..." in seat order, on two lines of 196 px; a name that fits neither is left out */
    int seat, i, second = 0;
    *line1 = *line2 = 0;
    for (seat = 1; seat <= OM_SEATS_MAX; seat++)
        for (i = 0; i < room->n; i++) {
            char player[24], *line;
            int w;
            if (room->m[i].role != OM_RM_PLAYER || om_member_seat(&room->m[i]) != seat) continue;
            on_cat(on_cat(om_od_num(on_cat(player, "P"), (uint32_t)seat), " "), room->m[i].name);
            w = on_text_w(DOT) + on_text_w(player);
            if (!second && *line1 && on_text_w(line1) + w > 196) second = 1;
            line = second ? line2 : line1;
            if ((*line && on_text_w(line) + w > 196) || strlen(line) + strlen(player) + 5 > 48) continue;
            if (*line) strcat(line, DOT);
            strcat(line, player);
        }
}

static void countdown_box(const om_onui *ui, const om_odlobby *lobby)
{
    const om_room *room = &ui->room;
    const char *game = on_room_game(ui, lobby);
    char text[48], text2[48];
    int own = om_room_find(room, ui->me);
    on_box(50, 57, 270, 139, g_colour[C_DIALOG], box_edge());
    box_title(*game ? game : "The game", 60, 80, 200);
    om_od_num(on_cat(text, "Starting in "), ui->count);
    on_pen(g_colour[C_ACCENT2], g_colour[C_DIALOG]);
    on_text(SLOT_WIDE, text, 60, 96);
    seated_lines(room, text, text2);
    on_pen(g_colour[C_PALE], g_colour[C_DIALOG]);
    on_text(SLOT_WIDE, text, 60, 111);
    on_text(SLOT_WIDE, text2, 60, 123);
    if (own >= 0 && room->m[own].role != OM_RM_PLAYER) {
        on_pen(g_colour[C_LIGHT], g_colour[C_DIALOG]);
        on_text(SLOT_WIDE, "You're watching", 60, 135);
    }
}

/* --- joining a room: Play, Watch, Cancel --- */
static const char *play_detail(const om_odroom *room, char text[LINE_CAP])
{
    if (room->flags & OM_ODR_PLAYING) return "A game is on: you watch, then play";
    if (!room->seats) return OM_ONUI_PLAY_ANY;          /* the game's seats not known (onlobbyfill.c) */
    if (room->taken >= room->seats) return "Joins the wait line for the next game";
    on_cat(om_od_num(on_cat(text, "Takes an open seat" DOT), (uint32_t)(room->seats - room->taken)), " free");
    return text;
}

static void join_box(const om_onui *ui, const om_odroom *room)
{
    static const char *const k_choice[3] = { "Play", "Watch", "Cancel" };
    char text[48], play[LINE_CAP];
    const char *detail[3] = { play_detail(room, play), "No seat: you see the game", 0 };
    int i, y = 82;
    on_box(64, 50, 256, 160, g_colour[C_DIALOG], box_edge());
    box_title(room->game, 74, 64, 176);
    on_cat(on_cat(text, room->flags & OM_ODR_PRIVATE ? "Private" : room->host), "'s room");
    on_pen(g_colour[C_PALE], g_colour[C_DIALOG]);
    on_text(SLOT_WIDE, text, 74, 75);
    for (i = 0; i < 3; i++) {
        int h = detail[i] ? 24 : 15, selected = i == ui->dl_sel;
        uint16_t paper = selected ? on_cursor_bar(70, y, 250, y + h - 2) : g_colour[C_DIALOG];
        on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
        on_text(SLOT_MEDIUM, k_choice[i], 78, y + 11);
        if (detail[i]) {
            on_pen(selected ? g_colour[C_LIGHT] : g_colour[C_DIM], paper);
            g_text_max_w = 168;
            on_text(SLOT_WIDE, detail[i], 78, y + 21);
        }
        y += h + 2;
    }
}

/* --- a room place's actions --- */
static void actions_box(const om_onui *ui)
{
    int i;
    on_box(90, 57, 230, 90 + 16 * ui->n_acts, g_colour[C_DIALOG], box_edge());
    box_title(ui->dl_title, 100, 80, 130);
    for (i = 0; i < ui->n_acts; i++) {
        int y = 87 + 16 * i, selected = i == ui->dl_sel;
        uint16_t paper = selected ? on_cursor_bar(96, y, 224, y + 13) : g_colour[C_DIALOG];
        on_pen(selected ? g_colour[C_TEXT] : g_colour[C_LIGHT], paper);
        on_text(SLOT_MEDIUM, om_onui_ra_name(ui->acts[i]), 102, y + 11);
    }
}

/* --- a room setting's choices --- */
static const char *choice_words(const om_onui *ui, int at)
{   /* what the one under the cursor does */
    static const char *const k_delay[OM_DM_COUNT] = { "Follows the line while you play", "Measured at the start, then kept",
                                                      "Changes only when play pauses", "Each player's own, by their line" };
    if (ui->sel == OM_RROW_PRIV) return at ? "Only players you invite" : "Anyone in the lobby can join";
    if (ui->sel == OM_RROW_PING) return at ? "Slower players can only watch" : "Everyone can take a seat";
    if (at != OM_DM_FIXED || ui->room.dmode_fix == OM_FIX_NONE) return k_delay[at];
    if (!ui->fix) return "Measured. Right: your own number";
    return "Left and Right: 6 to 20 frames";
}

static void choice_name(const om_onui *ui, int at, char text[LINE_CAP])
{
    static const char *const k_room[2] = { "Public", "Private" };
    if (ui->sel == OM_RROW_PRIV) on_cat(text, k_room[at]);
    else if (ui->sel == OM_RROW_DELAY) om_onui_delay_value(text, (uint8_t)at, ui->fix);
    else if (at) on_cat(om_od_num(text, om_onui_ping_step((unsigned)at)), " ms");
    else on_cat(text, "Off");
}

static void choices_box(const om_onui *ui)
{
    static const char *const k_title[3] = { "Room", "Delay", "Ping limit" };
    int n = om_onui_choices(ui), is_delay = ui->sel == OM_RROW_DELAY, i, y = 83;
    char text[LINE_CAP];
    on_box(64, 53, 256, y + 15 * n + (is_delay ? 30 : 18), g_colour[C_DIALOG], box_edge());
    box_title(k_title[ui->sel - OM_RROW_PRIV], 74, 74, 176);
    for (i = 0; i < n; i++, y += 15) {
        int selected = i == ui->dl_sel;
        uint16_t paper = selected ? on_cursor_bar(70, y, 250, y + 13) : g_colour[C_DIALOG];
        choice_name(ui, i, text);
        on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
        on_text(SLOT_MEDIUM, text, 84, y + 11);
        if (is_delay && i == ui->room.dmode_def) on_default_mark(75, y + 5, g_colour[C_ACCENT2]);
    }
    on_pen(g_colour[C_PALE], g_colour[C_DIALOG]);
    g_text_max_w = 180;
    on_text(SLOT_WIDE, choice_words(ui, ui->dl_sel), 74, y + 12);
    if (!is_delay || ui->dl_sel != ui->room.dmode_def) return;
    on_pen(g_colour[C_ACCENT2], g_colour[C_DIALOG]);
    on_default_mark(75, y + 18, g_colour[C_ACCENT2]);
    on_text(SLOT_WIDE, "Aether's default for this game", 84, y + 24);
}

/* --- a question or a notice: a title, a line, one or two buttons --- */
typedef struct {
    const char *title, *line, *button[2];
    uint16_t edge, line_colour;
    uint8_t bar;                                        /* percent + 1 in place of the buttons; 0: none */
    char text[48], text2[LINE_CAP];                     /* room for the words put together */
} message;

static void buttons_set(message *m, const char *first, const char *second)
{
    m->button[0] = first;
    m->button[1] = second;
}

static void invite_words(message *m, const om_onui *ui, const om_odlobby *lobby)
{
    int i;
    on_cat(on_cat(m->text, ui->inv), " invites you");
    m->title = m->text;
    m->line = 0;
    for (i = 0; i < lobby->nr; i++)
        if (!strcmp(lobby->r[i].host, ui->inv)) {
            char *end = on_cat(on_cat_max(m->text2, lobby->r[i].game, TITLE_SHOWN), DOT);
            on_cat(om_od_num(end, lobby->r[i].n), " in room");
            m->line = m->text2;
        }
    if (ui->sess.in_room) {
        on_cat(on_cat(on_cat(m->text2, "You'll leave "), om_room_host(&ui->room)), "'s room.");
        m->line = m->text2;
        m->line_colour = m->edge = g_colour[C_AMBER];
    }
    buttons_set(m, "Accept", "Decline");
}

static void leave_words(message *m, const om_onui *ui)
{
    int i;
    buttons_set(m, "Leave", "Stay");
    if (!ui->is_host) return;
    m->title = "Leave your room?";
    m->line = 0;
    for (i = 0; i < ui->room.n && !m->line; i++)
        if ((uint8_t)i != ui->room.host && ui->room.m[i].role == OM_RM_PLAYER) {
            on_cat(on_cat(m->text2, ui->room.m[i].name), " becomes host.");
            m->line = m->text2;
        }
}

static void remove_words(message *m, const om_onui *ui, const om_odlobby *lobby)
{   /* the host picked a game one player lacks. The name first: what the wrap and the box cut is the title, never it */
    const char *pick = lobby->pick && *lobby->pick ? lobby->pick : OM_ONUI_LACKS_IT;
    on_cat_max(on_cat(on_cat(m->text2, ui->rm), OM_ONUI_LACKS), pick, TITLE_SHOWN);
    on_cat(on_cat(on_cat(m->text, OM_ONUI_REMOVE_1), ui->rm), OM_ONUI_REMOVE_2);
    m->title = m->text2;
    m->line = m->text;
    buttons_set(m, "Remove", "Cancel");
}

static void not_back_words(message *m, const om_onui *ui)
{   /* Start while someone is still on the way back */
    int first, n = om_room_coming(&ui->room, &first);
    if (n) on_cat(on_cat(m->text, ui->room.m[first].name), " isn't back yet");
    m->title = n ? m->text : "";
    if (n > 1) {
        on_cat(om_od_num(m->text2, (uint32_t)n - 1u), " more on the way");
        m->line = m->text2;
    }
    buttons_set(m, "Start anyway", "Wait");
}

static void link_test_words(message *m, const om_onui *ui, const om_odlobby *lobby)
{
    char *end;
    if (ui->sess.st != OM_SS_ONLINE || !lobby->bps) { m->line = "Go online first."; return; }
    end = on_cat(om_od_num(m->text2, lobby->bps), " bps" DOT "answers in ");
    end = on_cat(om_od_num(end, lobby->rtt ? (uint32_t)lobby->rtt * 17u : 17u), " ms");   /* rtt: in frames */
    if (!lobby->rtt) end = on_cat(end, " or less");
    if (lobby->waits) on_cat(end, " (W)");
    m->line = m->text2;
}

static void message_words(message *m, const om_onui *ui, const om_odlobby *lobby)
{
    m->title = ui->dl_title;
    m->line = ui->dl_line;
    m->edge = box_edge();
    m->bar = 0;
    m->line_colour = g_colour[C_PALE];
    buttons_set(m, "OK", 0);
    switch (ui->dl) {
    case OM_DL_GO_ONLINE: buttons_set(m, "Go online", "Not now"); break;
    case OM_DL_DISCONNECT: buttons_set(m, "Disconnect", "Cancel"); break;
    case OM_DL_DISCONNECT_TO_PLAY: buttons_set(m, "Disconnect and play", "Cancel"); break;
    case OM_DL_INVITE: invite_words(m, ui, lobby); break;
    case OM_DL_HOST_LEAVE:                              /* Host online from a room */
    case OM_DL_LEAVE_ROOM: leave_words(m, ui); break;
    case OM_DL_NAME_TAKEN:
        on_cat(on_cat(m->text, ui->me[0] ? ui->me : ui->edit), " is taken");
        m->title = m->text;
        buttons_set(m, "Pick another", 0);
        break;
    case OM_DL_RECONNECT_FAILED:
        m->title = "Couldn't reconnect";
        buttons_set(m, "Try again", "Stay offline");
        break;
    case OM_DL_REJOIN:                                  /* a redial, the helper held our room */
        on_cat(on_cat(on_cat(m->text, "Rejoin "), om_room_host(&ui->room)), "'s room?");
        m->title = m->text;
        buttons_set(m, "Rejoin", "Leave it");
        break;
    case OM_DL_REMOVE: remove_words(m, ui, lobby); break;
    case OM_DL_NOT_BACK: not_back_words(m, ui); break;
    case OM_DL_CONNTEST: link_test_words(m, ui, lobby); break;
    case OM_DL_UPDATE:
        buttons_set(m, ui->dl_line, "Later");
        m->line = 0;
        break;
    case OM_DL_UPDATING:
        buttons_set(m, 0, 0);
        m->bar = ui->upd_bar;
        break;
    case OM_DL_JOINQ: m->title = "That room is gone"; break;
    default: break;
    }
}

static void draw_buttons(const char *const button[2], int selected, int y)
{   /* the highlighted one filled (A takes it), the other edged */
    int i, x = 60;
    for (i = 0; i < 2 && button[i]; i++) {
        int w = on_text_w(button[i]) + 16, on = i == selected;
        uint16_t fill = on ? g_colour[C_ACCENT] : g_colour[C_DIALOG];
        on_rect(x, y, x + w, y + 14, on ? fill : om_ui_mix(g_colour[C_DIALOG], g_colour[C_ACCENT2], 90), Z_ON_BAR);
        if (!on) on_rect(x + 1, y + 1, x + w - 1, y + 13, g_colour[C_DIALOG], Z_ON_DECO);
        on_pen(on ? g_colour[C_TEXT] : g_colour[C_LIGHT], fill);
        on_text(SLOT_MEDIUM, button[i], x + 8, y + 11);
        x += w + 5;
    }
}

static void message_box(const message *m, int selected)
{
    char title1[128], title2[128];
    int two_lines = om_uf_width(&om_face_title, m->title) > 200, has_line = m->line && *m->line, y = 67;
    if (two_lines)                                      /* whole on line 1 if the small face fits it */
        om_title_wrap(&om_face_small, m->title, 200, title1, sizeof title1, title2, sizeof title2);
    on_box(50, 57, 270, 111 + (has_line ? 15 : 0) + (two_lines ? 10 : 0), g_colour[C_DIALOG], m->edge);
    if (two_lines) {
        on_pen(g_colour[C_TEXT], g_colour[C_DIALOG]);
        on_text(SLOT_WIDE, title1, 60, y + 11);
        g_text_max_w = 200;
        on_text(SLOT_WIDE, title2, 60, y + 23);
        y += 10;
    } else
        box_title(m->title, 60, y + 13, 0);
    y += 18;
    if (has_line) {
        on_pen(m->line_colour, g_colour[C_DIALOG]);
        g_text_max_w = 200;
        on_text(SLOT_WIDE, m->line, 60, y + 11);
        y += 15;
    }
    if (m->bar) {
        on_rect(60, y + 6, 260, y + 12, om_ui_mix(g_colour[C_DIALOG], g_colour[C_ACCENT2], 90), Z_ON_BAR);
        if (m->bar > 1) on_rect(60, y + 6, 60 + (m->bar - 1) * 2, y + 12, g_colour[C_ACCENT], Z_ON_DECO);
    }
    draw_buttons(m->button, m->button[1] ? selected : 0, y + 2);
}

void on_dialog(const om_onui *ui, const om_odlobby *lobby)
{
    message m;
    g_layer = ui->sc == OM_SC_CONNECT ? CONNECT_LAYER : DIALOG_LAYER;
    if (ui->dl == OM_DL_COUNT) { countdown_box(ui, lobby); return; }
    if (ui->dl == OM_DL_ROOM_ACT) { actions_box(ui); return; }
    if (ui->dl == OM_DL_CHOICES) { choices_box(ui); return; }
    if (ui->dl == OM_DL_JOINQ && ui->sel >= 1 && ui->sel <= lobby->nr && lobby->r[ui->sel - 1].handle == ui->hl.id) {
        join_box(ui, &lobby->r[ui->sel - 1]);
        return;
    }
    message_words(&m, ui, lobby);
    message_box(&m, ui->dl_sel);
}
