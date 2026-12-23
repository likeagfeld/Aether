/* lobby/pages.h - aether/screen.c's part for the lobby disc (SB_LOBBY_DISC): lobby/page.h's pages in the menu's type on
 * the menu's panels (menu/views/ondraw.c: settings, list, card, dialog), and a game's letter where a game disc has its
 * cover. Included by screen.c once, before its room and lobby. */

static void circle(int x, int y, int d, uint32_t fill)
{
    for (int r = 0, k; r < d; r = k) {
        int w[2];
        for (k = r; k < d; k++) {
            int dy = 2 * k + 1 - d, n = d;
            while (n * n + dy * dy > d * d + d) n -= 2;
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

/* The room's news over at most two lines; past that its start gives way, never its end ("<game> needs 2 players"). */
static void room_news(const char* s)
{
    const int w = 146;
    char a[104];
    const char *b = 0, *e = s + strlen(s);
    if (tw(F_SMALL, s, 0) <= w || e - s > 100) { s_clip = w; tx(F_SMALL, s, 50, 93, C_AMB, bgat(88)); return; }
    for (const char* k = s + 1; k < e; k++) {            /* the longest first line that fits, once the rest fits too */
        if (k[-1] != ' ' || tw(F_SMALL, k, 0) > w) continue;
        memcpy(a, s, (size_t)(k - s) - 1u);
        a[k - s - 1] = '\0';
        if (b && tw(F_SMALL, a, 0) > w) break;
        b = k;
    }
    if (!b) b = e;
    if (*b) {
        size_t n = (size_t)(b - s) - 1u;
        memcpy(a, s, n);
        a[n] = '\0';
        s_clip = w;
        tx(F_SMALL, a, 50, 87, C_AMB, bgat(84));
        s = b;
    }
    s_clip = w;
    tx(F_SMALL, s, 50, 96, C_AMB, bgat(92));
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
    tx(F_SMALL, d->who, 74, 90, C_DIM, f);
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

void screen_title(char* title, int size)
{
    char t[40];
    pretty(title, t, sizeof(t) < (size_t)size ? sizeof(t) : (size_t)size);
    strcpy(title, t);
}
