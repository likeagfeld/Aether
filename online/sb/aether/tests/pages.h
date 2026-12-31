/* pages.h - page changes as VDP1 and the TV see them: pages kept from a test's scenes are drawn after one another by
 * screen.c while vdptime.c runs the clock. Included after screen.c, fake_sbc.h, the test's P, host and CHECK. */

typedef struct { char name[40]; panel_t p; panel_host_t host; uint32_t caps, cover; uint16_t cw, ch; uint8_t secs; } view_t;
static view_t g_view[220];
static int g_views;

static void keep_view(const char* name)
{
    view_t* v = &g_view[g_views++];
    snprintf(v->name, sizeof(v->name), "%s", name);
    v->p = P;
    v->host = host;
    v->caps = sbc_helper_caps;
    v->secs = sbc_room_secs;
    v->cover = s_cover; v->cw = s_cover_w; v->ch = s_cover_h;
}

static const view_t* view(const char* name)
{
    for (int i = 0; i < g_views; i++) if (!strncmp(g_view[i].name, name, strlen(name))) return &g_view[i];
    CHECK(0, "no page '%s'", name);
    return &g_view[0];
}

/* ---- the program: its frame clock, and what it does between two pages ---- */

static unsigned g_seed = 1;
static int dice(int n) { g_seed = g_seed * 1103515245u + 12345u; return (int)((g_seed >> 8) % (unsigned)n); }

static void clock_for(int ticks)
{
    static int last;
    for (int64_t end = vt_now() + ticks; vt_now() < end; vt_pass(20)) {
        int vb = vt_tvstat() != 0;
        if (vb && !last) screen_vblank();
        last = vb;
    }
}

/* ---- what the TV shows ---- */

typedef struct { uint64_t pic; uint16_t rest; int card, dots, passed; } page_t;    /* passed: another came before it was up */
static page_t g_page[8];                             /* the last eight; g_page[g_n & 7] the newest */
static int g_n, g_drawing, g_n_unsaid;
static uint64_t g_unsaid[64];                        /* drawn while a page was written: checked once it is done */
static struct {
    int pages, torn, drawn, switches, live, strays, bright, late, dots, fields;
    int64_t waits, most_wait;
} g_c;

static int page_of(uint64_t pic)
{
    for (int i = 0; i < 8 && i <= g_n; i++) if (g_page[(g_n - i) & 7].pic == pic) return (g_n - i) & 7;
    return -1;
}

static void drawn(uint64_t pic)
{
    if (g_drawing) { if (g_n_unsaid < 64) g_unsaid[g_n_unsaid++] = pic; }
    else if (g_page[g_n & 7].pic != pic && !s_blank) g_c.drawn++;
}

/* The fade's level on the screen, 0 to 256, as offset() wrote it. */
static int level(void)
{
    int v = g_regs[0x114 / 2] & 0x1FF;
    return !g_regs[0x110 / 2] || !v ? 256 : 256 - (0x200 - v) * 256 / 255;
}

/* A field on the TV: a card's fade goes up 25 a field, a list is lit by its second one; the dots glow in the page's own
 * colour. */
static void shown(uint64_t pic)
{
    static uint64_t was;
    static int lv, half;
    int i = page_of(pic), now = level();
    half = pic == was ? half + 1 : 0;                /* called twice a field */
    g_c.fields++;
    if (i >= 0) {
        const page_t* q = &g_page[i];
        g_c.bright += now > lv + 28 && (q->card || half > 3);
        g_c.late += !q->card && now < 256 && half > 3;
        if (q->dots && !q->passed && now > 0 && half > 1) {
            int rest = 0;
            for (int d = 0; d < 3; d++) rest |= g_cram[DOT_CODE + d] == q->rest;
            g_c.dots += !rest;
        }
    }
    was = pic;
    lv = now;
}

/* the page just drawn, for the checks of the fields after it */
static void shows(void)
{
    page_t* n = &g_page[++g_n & 7];
    n->pic = vt.now;
    n->card = s_has_card;
    n->passed = 0;
    n->dots = s_has_card && DOT_Y;
    n->rest = (uint16_t)(c555(mixc(DOT_BG, C_HI, 96)) & 0x7FFFu);
    g_c.pages++;
}

static void page(const view_t* v)
{
    static panel_t q;
    int wrong = 0;
    q = v->p;
    host = v->host;
    sbc_helper_caps = v->caps;
    sbc_room_secs = v->secs;
    screen_cover_use(v->cover ? v->cover - 16u : 0u, v->cw, v->ch);
#ifdef SB_TWO_LISTS
    g_page[g_n & 7].passed = s_due != 0;
#endif
    g_drawing = 1;
    g_n_unsaid = 0;
    vt_page_begin();
    panel_draw(&q, &screen_ops);
    vt_page_end();
    g_drawing = 0;
    for (int i = 0; i < g_n_unsaid; i++) wrong |= g_unsaid[i] != vt.was && g_unsaid[i] != vt.now;
    shows();
    g_c.torn += vt.torn;
    g_c.drawn += wrong;
    g_c.switches += vt.live != 1 || !vt.live_last;
    g_c.live += vt.left != 0;
    g_c.strays += vt.strays != 0;
    g_c.waits += vt.first - vt.began;
    if (vt.first - vt.began > g_c.most_wait) g_c.most_wait = vt.first - vt.began;
}

static void speed(int tenths) { vt.store_cost = VT_FIELD * tenths / 10 / 7000; }      /* a full room's page in tenths of a field */

/* v up and lit, and the counts from here */
static void lit(const view_t* v)
{
    vt.drawn = vt.shown = 0;
    page(v);
    clock_for(4 * VT_FIELD);
    memset(&g_c, 0, sizeof(g_c));
    vt.drawn = drawn;
    vt.shown = shown;
}

static void whole(const char* what)
{
    g_scene = what;
    CHECK(!g_c.torn, "%d of %d pages: at some point neither the whole old page nor the whole new one", g_c.torn, g_c.pages);
    CHECK(!g_c.drawn, "%d of %d pages: VDP1 drew a half-written one", g_c.drawn, g_c.pages);
    CHECK(!g_c.switches, "%d of %d pages: the switch is not one write, the last", g_c.switches, g_c.pages);
    CHECK(!g_c.live, "%d of %d pages: written into the list drawn since the last frame change", g_c.live, g_c.pages);
    CHECK(!g_c.strays, "%d of %d pages: written outside the lists and tables", g_c.strays, g_c.pages);
    CHECK(!g_c.bright, "%d fields: a page lit before its time", g_c.bright);
    CHECK(!g_c.late, "%d fields: a list still dark", g_c.late);
    CHECK(!g_c.dots, "%d fields: the dots in another page's colours", g_c.dots);
    printf("%s: %d pages, %d drawn wrong; before the first write %.2f fields, at most %.2f\n", what, g_c.pages, g_c.drawn,
           (double)g_c.waits / g_c.pages / VT_FIELD, (double)g_c.most_wait / VT_FIELD);
}

/* Every kept page after every other, then any of them at any speed, with the frame change at the V-blank's end and a
 * line after it. */
static void all_pairs(int n)
{
    speed(5);
    vt.draw_time = VT_FIELD / 4;
    lit(&g_view[0]);
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++) {
            page(&g_view[i]);
            clock_for(VT_FIELD / 2 + dice(2 * VT_FIELD));
            page(&g_view[j]);
            clock_for(VT_FIELD / 2 + dice(2 * VT_FIELD));
        }
    whole("every page after every other");
    for (int late = 0; late < 2; late++) {
        vt.change_late = late * VT_LINE;
        lit(&g_view[0]);
        for (int i = 0; i < 2500; i++) {
            speed(1 + dice(25));
            vt.draw_time = VT_FIELD * (1 + dice(8)) / 10;
            page(&g_view[dice(g_views)]);
            if (dice(5)) clock_for(dice(3 * VT_FIELD));
        }
        whole(late ? "any pages at any speed, the change a line late" : "any pages at any speed");
    }
    vt.change_late = 0;
}
