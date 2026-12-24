/* lobby/pages.h - aether/screen.c's part for the lobby disc (SB_LOBBY_DISC): lobby/page.h's pages in the menu's type on
 * the menu's panels (menu/views/ondraw.c: settings, list, card, dialog), and a game's letter where a game disc has its
 * cover. Included by screen.c once, before its room and lobby. */

static panel_lpage_t s_lp;
static int s_lpage;

static void letter(const char* s, int x, int y, int d, uint32_t fill);
static void bars(int x, int yb, uint16_t ms, uint32_t bg);
static void list_begin(void);
static void list_end(void);

static void circle(int x, int y, int d, uint32_t fill)
{
    for (int r = 0, k; r < d; r = k) {
        int w[2];
        for (k = r; k < d; k++) {
            int dy = 2 * k + 1 - d, n = d;
            while (n * n + dy * dy > d * d + d + 3) n -= 2;
            w[k > r] = n;
            if (k > r && w[1] != w[0]) break;
        }
        rect(x + (d - w[0]) / 2, y + r, x + (d - w[0]) / 2 + w[0] - 1, y + k - 1, fill);
    }
}

/* A game's cover stand-in: its first letter in a circle d across, dim and empty without a game. */
static void game_mark(const char* title, int x, int y, int d)
{
    int none = !strcmp(title, PANEL_NO_GAME), f = d < 24 ? F_SMALL : F_TITLE;
    uint32_t fill = none ? mixc(c_box(), C_DIM, 110) : C_ACC;
    char t[2] = { title[0], 0 };
    circle(x, y, d, fill);
    if (none) return;
    if (t[0] >= 'a' && t[0] <= 'z') t[0] = (char)(t[0] - 'a' + 'A');
    s_al = 2;
    tx(f, t, x + d / 2, y + d / 2 + (f == F_SMALL ? 4 : 6), C_TXT, fill);
}

/* A button with no icon in aether_icons.c (C), as wide as hintbar counts it. */
static int key_badge(char key, int x, uint32_t fill, uint32_t ink)
{
    char t[2] = { key, 0 };
    static const uint8_t k_row[5][3] = { { 0, 0, 3 }, { 1, 1, 1 }, { 2, 8, 0 }, { 9, 9, 1 }, { 10, 10, 3 } };   /* the icons' 12x11 */
    for (int i = 0; i < 5; i++) rect(x + k_row[i][2], 203 + k_row[i][0], x + 11 - k_row[i][2], 203 + k_row[i][1], fill);
    s_al = 2;
    tx(F_SMALL, t, x + 6, 212, ink, fill);
    return 12 + 4;
}

static void state_chip(const char* t, uint32_t k)
{
    int w = tw(F_SMALL, t, 0), x0;
    uint32_t f = mixc(bgat(18), BLACK, 110);
    if (w > 100) w = 100;
    x0 = 266 - w - 20;
    rect(x0, 11, 266, 25, k);
    rect(x0 + 1, 12, 265, 24, f);
    rect(x0 + 6, 16, x0 + 10, 20, k);
    s_clip = 100;
    tx(F_SMALL, t, x0 + 14, 22, mixc(k, 0xFFFFFFu, 150), f);
}

/* A ping's column: wider by the digits past two, so its bars, the dot and the name make room for them. */
static int ping_w(uint16_t ms)
{
    int n = !known(ms) || ms < 100 ? 2 : ms < 1000 ? 3 : 4;
    return A_PING_W + tw(F_SMALL, &"0000"[4 - n], 0) - tw(F_SMALL, "00", 0);
}

static void number(char* o, uint16_t ms) { o[0] = '\0'; num(o, ms > 9999u ? 9999u : ms); }

/* A seat of two columns from 100 ms on: the number alone, in its bars' colour, and the name has the bars' place. */
static int bare(const panel_lroom_t* r, const panel_lseat_t* c)
{
    return r->seats > 5 && c->taken && known(c->ping) && c->ping >= 100;
}

/* A seat's column at its right end; the dot's place is before it, with a dot or not. */
static int seat_w(const panel_lroom_t* r, const panel_lseat_t* c)
{
    char t[8];
    if (!bare(r, c)) return ping_w(c->taken ? c->ping : SB_PING_NONE);
    number(t, c->ping);
    return tw(F_SMALL, t, 0) + 2;
}

static int seat_number(const panel_lroom_t* r, const panel_lseat_t* c, int x1, int base, uint32_t bg)
{
    char t[8];
    if (!bare(r, c)) return 0;
    number(t, c->ping);
    s_al = 1;
    tx(F_SMALL, t, x1 - 2, base, c->ping <= 120 ? C_AMB : C_RED, bg);
    return 1;
}

/* The room's news on its one line; cut, it keeps its end: "<game> needs 2 players", "Waiting ... (45 s)". */
static void room_news(const char* s)
{
    const int w = 146;
    const char* end = strstr(s, " needs ");
    char a[104];
    int x = 50;
    if (!end && s[0] && s[strlen(s) - 1u] == ')') end = strrchr(s, '(');
    if (end && end > s && end[-1] == ' ') end--;
    if (end && end > s && end - s < (int)sizeof(a) && tw(F_SMALL, s, 0) > w && tw(F_SMALL, end, 0) < w) {
        memcpy(a, s, (size_t)(end - s));
        a[end - s] = '\0';
        s_clip = w - tw(F_SMALL, end, 0);
        x += tx(F_SMALL, a, x, 93, C_AMB, bgat(88));
        s = end;
    }
    s_clip = 50 + w - x;
    tx(F_SMALL, s, x, 93, C_AMB, bgat(88));
}

/* The room's start: the count dialog's box with four lines, the last what this console does. */
static void start_dialog(const panel_lroom_t* r)
{
    uint32_t f = c_ov();
    const char* const t[4] = { r->dl_line, r->count[0], r->count[1], r->opt[0] };
    const uint32_t ink[4] = { C_HI, C_PALE, C_PALE, C_LIT };
    box(50, 57, 270, 139, f, mixc(f, C_HI, 140));
    s_clip = 200;
    tx(F_TITLE, r->game, 60, 80, C_TXT, f);
    for (int i = 0; i < 4; i++) { s_clip = 200; tx(F_SMALL, t[i], 60, 97 + 12 * i, ink[i], f); }
}

/* A on a room: the game, whose room and who is in it, then Play, Watch and Cancel, each with its line. */
static void join_dialog(const panel_llobby_t* l)
{
    const panel_lldisc_t* d = &l->disc;
    uint32_t f = c_ov();
    int y = 85, y1;
    if (l->dl_seats) y += 11;
    if (d->who[0]) y += 11;
    if (d->note[0]) y += 14;
    y1 = y + 4;
    for (int i = 0; i < l->n_opt; i++) y1 += d->sub[i][0] ? 26 : 17;
    box(64, 50, 256, y1, f, mixc(f, C_HI, 140));
    s_clip = 176;
    tx(F_TITLE, l->dl_title, 74, 67, C_TXT, f);
    s_clip = 176;
    tx(F_SMALL, d->host, 74, 79, C_PALE, f);
    s_clip = 176;
    if (l->dl_seats) tx(F_SMALL, l->dl_seats, 74, 90, C_PALE, f);
    s_clip = 176;
    tx(F_SMALL, d->who, 74, l->dl_seats ? 101 : 90, C_DIM, f);
    s_clip = 176;
    tx(F_SMALL, d->note, 74, y - 5, C_AMB, f);
    for (int i = 0; i < l->n_opt; i++) {
        int h = d->sub[i][0] ? 24 : 15, on = i == l->dl_sel;
        uint32_t bf = on ? selbar(70, y, 250, y + h - 2) : f;
        tx(F_SMALL, l->opt[i], 78, y + 10, on ? C_TXT : C_LIT, bf);
        s_clip = 168;
        tx(F_SMALL, d->sub[i], 78, y + 20, on ? C_LIT : C_DIM, bf);
        y += h + 2;
    }
}

/* ---- the pages ---- */

static void page_rows(const panel_lpage_t* v, int x0, int x1, int y0)
{
    int y = y0;
    for (int i = 0; i < v->n; i++) {
        const panel_lprow_t* r = &v->row[i];
        int h = r->b[0] ? LP_TALL : LP_SHORT, ax = x0 + (r->mark ? 21 : 6), right = x1 - 5, w;
        uint32_t bg = r->on ? selbar(x0, y, x1, y + (r->b[0] ? h : h - 2)) : c_box();
        if (r->mark == LP_PLAYER) letter(r->a, x0 + 5, y + (h - 13) / 2, 11, mixc(bg, C_ACC, 200));
        else if (r->mark == LP_GAME) game_mark(r->a, x0 + 5, y + 1, 13);
        if (r->val[0]) {
            s_al = 1;
            s_clip = 90;
            w = tx(F_SMALL, r->val, right, y + 11, r->on ? C_TXT : C_HI, bg);
            right -= w + 8;
        }
        if (r->tag[0]) {
            uint32_t k = r->tone == LP_TAG_FREE ? 0xC8F5DBu : r->tone == LP_TAG_PLAYING ? 0xFFD9A0u : C_HI, f = mixc(bg, k, 60);
            w = tw(F_SMALL, r->tag, 0);
            rect(right - w - 7, y + 5, right, y + 15, f);
            s_al = 1;
            tx(F_SMALL, r->tag, right - 3, y + 14, k, f);
            right -= w + 7 + 5;
        }
        s_clip = right - ax;
        tx(F_BODY, r->a, ax, y + 11, r->grey ? C_DIM : r->on ? C_TXT : C_LIT, bg);
        s_clip = right - ax;
        tx(F_SMALL, r->b, ax, y + 20, r->on ? C_LIT : C_DIM, bg);
        y += h;
    }
    if (v->total > v->n && v->n) {                       /* the scroll thumb */
        int hh = y - y0;
        rect(x1 + 2, y0 + hh * v->top / v->total, x1 + 3, y0 + hh * (v->top + v->n) / v->total - 1, C_DIM);
    }
}

static void page_dialog(const panel_lpage_t* v)
{
    uint32_t f = c_ov();
    int y = 85, tot = -5, face = tw(F_TITLE, v->title, 0) <= 200 ? F_TITLE : F_BODY, column;
    for (int i = 0; i < v->n_opt; i++) tot += tw(F_SMALL, v->opt[i], 0) + 16 + 5;
    column = tot > 200;                                  /* the choices side by side, else one under the other */
    box(50, 57, 270, 57 + 54 + 15 * v->n_line + (column ? 16 * (v->n_opt - 1) + 2 : 0), f,
        v->warn ? C_AMB : mixc(f, C_HI, 140));
    s_clip = 200;
    tx(face, v->title, 60, 80, C_TXT, f);
    for (int i = 0; i < v->n_line; i++, y += 15) {
        s_clip = 200;
        tx(F_SMALL, v->line[i], 60, y + 11, v->warn && i == v->n_line - 1 ? C_AMB : C_PALE, f);
    }
    for (int i = 0, x = 60; i < v->n_opt; i++) {
        int on = i == v->sel, w = tw(F_SMALL, v->opt[i], 0) + 16;
        if (column) {
            uint32_t bf = on ? selbar(56, y + 2, 264, y + 15) : f;
            tx(F_SMALL, v->opt[i], 62, y + 13, on ? C_TXT : C_LIT, bf);
            y += 16;
            continue;
        }
        rect(x, y + 2, x + w, y + 16, on ? C_ACC : mixc(f, C_HI, 90));
        if (!on) rect(x + 1, y + 3, x + w - 1, y + 15, f);
        tx(F_SMALL, v->opt[i], x + 8, y + 13, on ? C_TXT : C_LIT, on ? C_ACC : f);
        x += w + 5;
    }
}

static void end_lpage(void)
{
    const panel_lpage_t* v = &s_lp;
    char t[40];
    list_begin();
    header();
    if (v->chip == LP_ROOM) {
        pretty(v->game, t, sizeof(t));
        chip(t);
    } else if (v->chip == LP_ONLINE) {
        strcpy(t, "Online \x7F ");
        num(t, v->online);
        state_chip(t, C_GRN);
    } else state_chip("Offline", 0x6F86B8u);
    hintbar(v->hint, v->n_hint);
    if (v->kind == LP_DIALOG) {
        page_dialog(v);
        version_row(12);
        list_end();
        return;
    }
    version_row(crumb(v->crumb, v->sub[0] ? v->sub : 0));
    if (v->kind == LP_CARD) {
        box(40, 48, 280, LP_CARD_Y + 1 + 17 * v->n, c_box(), C_HI);
        letter(v->title, 50, 58, 21, C_ACC);
        s_clip = 178;
        tx(F_TITLE, v->title, 77, 69, C_TXT, c_box());
        s_clip = 195;
        tx(F_SMALL, v->line[0], 77, 81, C_DIM, c_box());
        bars(262, 68, v->ping, c_box());
        page_rows(v, 50, 270, LP_CARD_Y);
    } else if (v->kind == LP_PEOPLE) {
        box(24, 48, 296, 193, c_box(), C_HI);
        page_rows(v, 28, 290, LP_PEOPLE_Y);
    } else {
        box(24, 48, 296, 193, c_box(), C_HI);
        s_clip = 254;
        tx(F_TITLE, v->title, 33, 68, C_TXT, c_box());
        for (int i = 0; i < v->n_line; i++) { s_clip = 254; tx(F_SMALL, v->line[i], 33, 81 + 12 * i, C_PALE, c_box()); }
        page_rows(v, 33, 287, LP_PANEL_Y(v->n_line));
    }
    list_end();
}

static void d_lpage(void* u, const panel_lpage_t* v) { (void)u; s_lp = *v; s_lpage = 1; }

void screen_title(char* title, int size)
{
    char t[40];
    pretty(title, t, sizeof(t) < (size_t)size ? sizeof(t) : (size_t)size);
    strcpy(title, t);
}
