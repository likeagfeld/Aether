/* menu/host-tests/test_roomgeom.c -- the room screen's spacing over the real views, full rooms and long names:
 * nothing overlaps, meets the button bar or runs into the ping. ROOMGEOM_DUMP=dir writes the boxes. BSD-3-Clause. */
#include "th.h"
#include "omlayout.h"
#include "ondraw.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"

typedef struct { int x0, y0, x1, y1, z, txt; } box_t;
static box_t s_b[600];
static int apart(const box_t *a, const box_t *b);
static int nests(const box_t *a, const box_t *b);
static int s_nb;
static uint16_t s_dot[16];                              /* the seats' state dots (4 x 4), as drawn */
static int s_ndot;
static void add(int x0, int y0, int x1, int y1, int z, int txt)
{
    if (s_nb < 600) { s_b[s_nb].x0 = x0; s_b[s_nb].y0 = y0; s_b[s_nb].x1 = x1; s_b[s_nb].y1 = y1; s_b[s_nb].z = z; s_b[s_nb++].txt = txt; }
}

/* stubs: rasters do nothing but keep the width (the real font's), draws record their boxes */
/* each rasterised string this frame: its text and whether all of it fit (not cut by a clip or the slot's cap) */
static char s_str[80][48];
static uint8_t s_cut[80];
static int s_nstr, s_boxes;                    /* s_boxes: marquee draws */
/* VDP1 VRAM texture bytes written and drawn this frame (s_rw[0], s_rd[0]) and drawn last frame (s_rd[1]): VDP1 draws a
 * frame's list during the next frame, so a write over a texture the last list draws shows half-made */
typedef struct { uint32_t a, b; } span_t;
static span_t s_rw[64], s_rd[2][300];
static int s_nrw, s_nrd[2];
static void wrote(uint32_t a, uint32_t n) { if (s_nrw < 64) { s_rw[s_nrw].a = a; s_rw[s_nrw++].b = a + n; } }
static void drew(uint32_t a, uint32_t n) { if (s_nrd[0] < 300) { s_rd[0][s_nrd[0]].a = a; s_rd[0][s_nrd[0]++].b = a + n; } }
static void next_frame(void)
{
    memcpy(s_rd[1], s_rd[0], sizeof s_rd[0]); s_nrd[1] = s_nrd[0];
    s_nrd[0] = s_nrw = 0;
}
static int torn(void)
{   /* bytes written this frame that the last frame's list draws */
    int i, j, n = 0;
    for (i = 0; i < s_nrw; i++)
        for (j = 0; j < s_nrd[1]; j++) n += s_rw[i].a < s_rd[1][j].b && s_rd[1][j].a < s_rw[i].b;
    return n;
}
int om_ut_text(om_ut *t, int face, const char *s, int clipw)
{
    uint32_t w = om_uf_width(face == OM_FACE_TITLE ? &om_face_title : &om_face_small, s), k = 1u + (uint32_t)face;
    const char *q;
    for (q = s; *q; q++) k = k * 31u + (uint8_t)*q;
    if (t->key != k) { t->key = k; wrote(t->tex, (uint32_t)t->cap / 2u * t->h); }
    if (s_nstr < 80) {
        snprintf(s_str[s_nstr], sizeof s_str[0], "%s", s);
        s_cut[s_nstr++] = (clipw > 0 && w > (uint32_t)clipw) || w > t->cap;
    }
    if (clipw > 0 && w > (uint32_t)clipw) w = (uint32_t)clipw;
    if (w > t->cap) w = t->cap;
    t->w = (uint16_t)w;
    t->full_w = t->w;
    t->w8 = (uint16_t)((t->w + 7) & ~7);
    return 0;
}
void om_ut_draw_base(const om_ut *t, int x, int base, uint16_t pmod, int z)
{ (void)pmod; add(x, base - 8, x + t->w - 1, base + 1, z, 1); drew(t->tex, (uint32_t)t->w8 / 2u * t->h); }
void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{ (void)lut; (void)pmod; add(x, y, x + w - 1, y + h - 1, z, 1); drew(tex, (uint32_t)w / 2u * (uint32_t)h); }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t bytes) { (void)src; wrote(off, bytes); }
void om_ut_draw_box(const om_ut *t, int x0, int x1, int base, int right, int32_t off, int32_t period, uint16_t pmod,
                    int zclip, int z)
{ (void)right; (void)off; (void)period; (void)pmod; (void)zclip; s_boxes++; add(x0, base - 8, x1, base + 1, z, 1);
  drew(t->tex, (uint32_t)t->w8 / 2u * t->h); }
void om_v1_quad(int x0, int y0, int x1, int y1, uint16_t color, uint32_t gour, uint16_t pmod, int z)
{
    (void)gour; (void)pmod;
    if (x1 - x0 == 3 && y1 - y0 == 3 && s_ndot < 16) s_dot[s_ndot++] = color;
    add(x0, y0, x1, y1, z, 0);
}
int om_art_thumb(uint16_t idx, uint32_t *tex, int *tall) { (void)idx; *tex = 0; *tall = 1; return 1; }
void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod,
                  int z)
{ (void)tex; (void)w; (void)h; (void)lut; (void)gour; (void)pmod; add(x0, y0, x1, y1, z, 0); }

static om_onui u;
static om_odlobby l;
static om_style sty;
static uint32_t s_f = 100;

static void member(const char *n, uint8_t seat, int wait)
{
    om_member *m = &u.room.m[u.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, n);
    m->role = seat ? OM_RM_PLAYER : OM_RM_WATCHER;
    m->seats = seat ? (uint16_t)(1u << (seat - 1u)) : 0;
    m->st = seat & 1u ? OM_ST_READY : OM_ST_NOT_READY;
    m->ping = (uint16_t)(u.room.n % 4 == 0 ? 0xFFFFu : u.room.n % 4 == 1 ? 188u : 8u * u.room.n);   /* "--", 3 digits */
    if (wait) m->queue = ++u.room.qseq;
}
static const char *const k_s[] = { "RUDGER", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "DAN", "IVY", "OTTO" };
static const char *const k_long[] = { "ALEXANDRIA12", "WWWWWWWWWWWW", "MMMMMMMMMMMM", "BARTHOLOMEW", "KONSTANTINE",
                                      "MAXIMILIANA", "WOLFGANGXX", "GWENDOLYNNE", "FREDERICKSO", "JACQUELINE" };
static int s_long;
static const char *const k_l[] = { "MAYU", "FARKUS", "BRUNO", "YUKIO", "PETRA", "DANA" };
static const char *const k_w[] = { "TOMMY", "NINA", "KEIRA", "BRUNA", "IVAN", "OTTA" };
static void room_case(int seats, int line, int watch)
{
    static om_game_rules g;
    int i;
    g.seats = (uint8_t)seats; g.min_players = 2; g.per_saturn = 1;
    memset(&u, 0, sizeof u);
    strcpy(u.me, "FARKUS");
    u.sc = OM_SC_ROOM; u.dl = OM_DL_NONE; u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1;
    om_room_init(&u.room, k_s[0], &g, 0);
    u.room.n = 0;
    for (i = 0; i < seats; i++) member(s_long ? k_long[i] : k_s[i], (uint8_t)(i + 1), 0);
    for (i = 0; i < line; i++) member(k_l[i], 0, 1);
    for (i = 0; i < watch; i++) member(k_w[i], 0, 0);
    u.sel = (uint8_t)(seats + 1);                       /* on us: 2nd in line */
    l.game = "Bomberman";
}

static int small(const box_t *b) { return (b->x1 - b->x0 + 1) * (b->y1 - b->y0 + 1) <= 40; }
static int nests(const box_t *a, const box_t *b)
{ return a->x0 >= b->x0 && a->x1 <= b->x1 && a->y0 >= b->y0 && a->y1 <= b->y1; }
static int apart(const box_t *a, const box_t *b)
{ return a->x1 + 1 < b->x0 || b->x1 + 1 < a->x0 || a->y1 + 1 < b->y0 || b->y1 + 1 < a->y0; }

static void dump(const char *name)
{
    const char *d = getenv("ROOMGEOM_DUMP");
    char p[256];
    FILE *f;
    int i;
    if (!d) return;
    snprintf(p, sizeof p, "%s/%s.csv", d, name);
    if (!(f = fopen(p, "w"))) return;
    for (i = 0; i < s_nb; i++) fprintf(f, "%d,%d,%d,%d,%d,%d\n", s_b[i].x0, s_b[i].y0, s_b[i].x1, s_b[i].y1, s_b[i].z, s_b[i].txt);
    fclose(f);
}

static int is_mask(const box_t *b) { return b->x0 == 201 && b->x1 == 307; }   /* the lists' masks (onroomview.c) */
static int masked(const box_t *a, const box_t *b)
{   /* the part where a and b meet lies under a mask (drawn after both): hidden, not a clash */
    box_t x;
    int i;
    x.x0 = a->x0 > b->x0 ? a->x0 : b->x0; x.x1 = a->x1 < b->x1 ? a->x1 : b->x1;
    x.y0 = a->y0 > b->y0 ? a->y0 : b->y0; x.y1 = a->y1 < b->y1 ? a->y1 : b->y1;
    for (i = 0; i < s_nb; i++)
        if (is_mask(&s_b[i]) && x.x0 >= s_b[i].x0 && x.x1 <= s_b[i].x1 && x.y0 >= s_b[i].y0 && x.y1 <= s_b[i].y1) return 1;
    return 0;
}
static void check_room(int seats, int line, int watch, int sel, uint32_t frame, const char *name)
{
    int i, j, bad_in = 0, bad_gap = 0, bad_txt = 0, bad_col = 0, left = 320, right = 0, bottom = 0, cmds = 0;
    room_case(seats, line, watch);
    u.sel = (uint8_t)sel;
    om_ondraw(&u, &l, &sty, 256, frame - 1);           /* the text slots made */
    s_nb = 0;
    om_ondraw(&u, &l, &sty, 256, frame);
    dump(name);
    for (i = 0; i < s_nb; i++) cmds += s_b[i].y0 >= 34;
    for (i = 0; i < s_nb; i++) {                        /* each row (9..15 px tall): the name before its ping column */
        const box_t *r = &s_b[i];
        int h = r->y1 - r->y0;
        if (r->txt || h < 8 || h > 14 || r->y0 < 112 || r->x1 - r->x0 < 60) continue;
        for (j = 0; j < s_nb; j++) {
            const box_t *t = &s_b[j];
            if (!t->txt || t->x0 < r->x0 || t->x1 > r->x1 || t->y0 + 2 < r->y0 || t->y1 - 2 > r->y1) continue;
            if (t->x0 < r->x1 - 24 && t->x1 > r->x1 - 24 - 2) {
                bad_col++;
                printf("  %s name into the ping column: %d..%d, row %d..%d\n", name, t->x0, t->x1, r->x0, r->x1);
            }
        }
    }
    for (i = 0; i < s_nb; i++) {
        const box_t *a = &s_b[i];
        if (a->y0 < 97 || a->y0 >= 199) continue;       /* the body under the room's head, above the button bar */
        if (a->x0 < 12 || a->x1 > 308 || a->y1 > 196) { bad_in++; printf("  %s out: %d,%d..%d,%d\n", name, a->x0, a->y0, a->x1, a->y1); }
        if (a->x0 < left) left = a->x0;
        if (a->x1 > right) right = a->x1;
        if (a->y1 > bottom) bottom = a->y1;
        if (a->txt) {                                   /* inside each quad it meets (2 px for the glyphs' cells) */
            for (j = 0; j < s_nb; j++) {
                const box_t *b = &s_b[j];
                box_t in = *a;
                in.y0 += 2; in.y1 -= 2;
                if (b->txt || small(b) || is_mask(b) || b->y0 < 97 || b->y0 >= 199 || apart(&in, b) || nests(&in, b) ||
                    masked(&in, b))
                    continue;
                bad_txt++;
                printf("  %s text spills: %d,%d..%d,%d over %d,%d..%d,%d\n", name, a->x0, a->y0, a->x1, a->y1, b->x0,
                       b->y0, b->x1, b->y1);
            }
            continue;
        }
        if (small(a) || is_mask(a)) continue;
        for (j = i + 1; j < s_nb; j++) {
            const box_t *b = &s_b[j];
            if (b->txt || small(b) || is_mask(b) || b->y0 < 97 || b->y0 >= 199) continue;
            if (!nests(a, b) && !nests(b, a) && !apart(a, b) && !masked(a, b)) {
                bad_gap++;
                printf("  %s touch: %d,%d..%d,%d / %d,%d..%d,%d\n", name, a->x0, a->y0, a->x1, a->y1, b->x0, b->y0, b->x1, b->y1);
            }
        }
    }
    printf("%s: gutters %d..%d, bottom %d (bar at 199), %d VDP1 commands\n", name, left, right, bottom, cmds);
    CHECK_INT(bad_in, 0);
    CHECK_INT(bad_gap, 0);
    CHECK_INT(bad_txt, 0);
    CHECK_INT(bad_col, 0);
    CHECK(left >= 12 && right <= 308 && bottom <= 196);
}

int main(void)
{
    uint32_t f;
    char n[48];
    for (f = 1000; f < 1000 + 5u * 7u * 11u; f += 5u * 3u) {   /* the lists still and at scroll steps over a loop */
        snprintf(n, sizeof n, "panels_bomberman_%u", (unsigned)f); check_room(10, 3, 3, 11, f, n);
        snprintf(n, sizeof n, "panels_keriotosse_%u", (unsigned)f); check_room(4, 6, 6, 0, f, n);
        snprintf(n, sizeof n, "panels_small_%u", (unsigned)f); check_room(2, 1, 1, 3, f, n);
        s_long = 1;                                     /* long names, the cursor on one (its marquee's box) */
        snprintf(n, sizeof n, "panels_long_%u", (unsigned)f); check_room(10, 6, 0, 2, f, n);
        snprintf(n, sizeof n, "panels_full_%u", (unsigned)f); check_room(4, 6, 6, 12, f, n);
        snprintf(n, sizeof n, "panels_waitbtn_%u", (unsigned)f); check_room(10, 3, 3, OM_RROW_WAIT, f, n);
        snprintf(n, sizeof n, "panels_waitbtn_inv_%u", (unsigned)f); check_room(4, 2, 2, OM_RROW_WAIT, f, n);
        s_long = 0;
    }
    {   /* the Lobby's classic row: three texts in the 12..308 box, 6 px apart */
        int i, t = 0;
        box_t tb[3];
        memset(&u, 0, sizeof u);
        memset(&l, 0, sizeof l);
        u.sc = OM_SC_LOBBY; u.sess.st = OM_SS_ONLINE;
        l.nr = 5;                                       /* scrolled to the 4th room: 4 room lines on screen (their wide
                                                         * text slots: the middle text went missing in the render) */
        for (i = 0; i < 5; i++) { l.r[i].host = "RUDGER"; l.r[i].game = "Bomberman"; l.r[i].n = 5; }
        u.sel = 4;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        s_nb = 0;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        dump("lobby");
        for (i = 0; i < s_nb && t < 3; i++)
            if (s_b[i].txt && s_b[i].y0 >= 175 && s_b[i].y1 <= 194) tb[t++] = s_b[i];
        CHECK_INT(t, 3);
        if (t == 3) {
            printf("lobby classic row: %d..%d, %d..%d, %d..%d\n", tb[0].x0, tb[0].x1, tb[1].x0, tb[1].x1, tb[2].x0, tb[2].x1);
            CHECK(tb[0].x0 >= 18 && tb[2].x1 <= 302);
            CHECK(tb[1].x0 - tb[0].x1 >= 6 && tb[2].x0 - tb[1].x1 >= 6);
        }
    }
    {   /* every dialog (both selections), its boxes dumped for an A/B of a refactor (ROOMGEOM_DUMP), and none past the
         * body or into the button bar */
        int dl, sel, bad = 0;
        room_case(10, 3, 3);
        l.nr = 2; l.r[0].host = "RUDGER"; l.r[0].game = "Bomberman"; l.r[0].n = 5; l.r[0].seats = 10; l.r[0].taken = 10;
        l.r[1].host = "LEO"; l.r[1].game = "Sega Rally"; l.r[1].n = 1; l.r[1].seats = 2; l.r[1].taken = 1;
        l.bps = 14400; l.rtt = 9;
        strcpy(u.inv, "RUDGER"); strcpy(u.edit, "FARKUS"); u.count = 3; u.n_acts = 2; u.acts[0] = 0; u.acts[1] = 3;
        for (dl = 1; dl <= OM_DL_JOINQ; dl++)
            for (sel = 0; sel < 2; sel++) {
                char nm[32];
                int i;
                u.dl = (uint8_t)dl; u.dl_sel = (uint8_t)sel; u.dl_title = "Title"; u.dl_line = "A line";
                u.sel = (uint8_t)(dl == OM_DL_JOINQ ? 1 + sel : 11);
                u.is_host = (uint8_t)sel;
                om_ondraw(&u, &l, &sty, 256, s_f++);
                s_nb = 0;
                om_ondraw(&u, &l, &sty, 256, s_f++);
                snprintf(nm, sizeof nm, "dialog_%02d_%d", dl, sel);
                dump(nm);
                for (i = 0; i < s_nb; i++)
                    if (s_b[i].y0 >= 40 && s_b[i].y0 < 199 && s_b[i].y1 > 198 && s_b[i].y1 - s_b[i].y0 < 150) bad++;
            }
        u.dl = OM_DL_NONE;
        CHECK_INT(bad, 0);
    }
    {   /* the room's head chips (ROOM, DELAY, IN ROOM), public or private, every delay mode: inside the panels' right
         * gutter (308; "Invite only" and "INPUT DELAY" ran to 333, off the screen) */
        int pv, dm, i, worst;
        for (pv = 0; pv < 2; pv++)
            for (dm = 0; dm < OM_DM_COUNT; dm++) {
                worst = 0;
                room_case(10, 3, 3);
                u.room.priv = (uint8_t)pv; u.room.dmode = (uint8_t)dm;
                om_ondraw(&u, &l, &sty, 256, s_f++);
                s_nb = 0;
                om_ondraw(&u, &l, &sty, 256, s_f++);
                for (i = 0; i < s_nb; i++)
                    if (s_b[i].y0 == 65 && !s_b[i].txt && s_b[i].x1 > worst) worst = s_b[i].x1;
                CHECK(worst <= 308);
            }
    }
    {   /* the name keyboard: every key highlighted in turn, the widest name: every box below the title inside the
         * screen's 50..270 and above the bar, no text cut, the ring around its key's glyph only */
        int k, i, out = 0, cut = 0, rings = 0;
        memset(&u, 0, sizeof u);
        u.sc = OM_SC_NAME; u.sess.st = OM_SS_CONNECTING;
        strcpy(u.edit, "WWWWWWWWWWWW"); u.cur = 6;
        for (k = 0; k < OM_KEY_N; k++) {
            u.key = (uint8_t)k;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            s_nb = s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (i = 0; i < s_nb; i++) {
                const box_t *b = &s_b[i];
                if (b->y0 < 60 || b->y0 > 198) continue;
                if (b->x0 < 50 || b->x1 > 270 || b->y1 > 191) out++;
                if (!b->txt && b->y0 >= 91 && b->y0 < 168 && b->y1 - b->y0 == 16 && b->x1 - b->x0 < 24) rings++;
            }
            for (i = 0; i < s_nstr; i++) cut += s_cut[i];
        }
        CHECK_INT(out, 0); CHECK_INT(cut, 0); CHECK_INT(rings, OM_KEY_LT);
    }
    {   /* the host's button bar, on its own seat and an open one, with and without a game ("Y Pick game" gone, the
         * rest spreads): never cut at its right edge */
        int k, i, bars = 0, cut = 0;
        for (k = 0; k < 4; k++) {
            room_case(10, 0, 0);
            u.room.m[9].role = OM_RM_WATCHER;              /* P10 open: "A Take seat P10", the longest */
            strcpy(u.me, k_s[0]); u.is_host = 1; u.nogame = (uint8_t)(k & 1); u.sel = (uint8_t)(k & 2 ? 9 : 0);
            om_ondraw(&u, &l, &sty, 256, s_f++);
            s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (i = 0; i < s_nstr; i++)                   /* the bar: its words after a badge's blanks */
                if (s_str[i][0] == ' ' && strstr(s_str[i], "Start")) { bars++; cut += s_cut[i]; }
        }
        CHECK_INT(bars, 4); CHECK_INT(cut, 0);
    }
    {   /* the room's news after a return, up to the helper's 40 characters (NEWS_MAX): on two lines of the panel when
         * wide, whole, over the room */
        static const char *const news[] = { "WWWWWWWWWWWW ended the game - back to the", "The start was cancelled: not everyone lo",
                                             "MMMMMMMMMMMM is gone - game over, WWWWWWW", "Cancelled by the host" };
        int k, i;
        for (k = 0; k < 4; k++) {
            char all[120] = "";
            int seat = 0, bad = 0;
            room_case(4, 2, 2);
            u.dl = OM_DL_CANT_JOIN; u.dl_title = news[k]; u.dl_line = ""; u.dl_sel = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            s_nb = 0; s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (i = 0; i < s_nstr; i++) {
                if (!strncmp(s_str[i], "P1", 2)) seat = 1;                    /* the room behind it */
                if (strstr(news[k], s_str[i]) && strlen(s_str[i]) > 2) {
                    if (s_cut[i]) bad++;
                    if (*all) strcat(all, " ");
                    strcat(all, s_str[i]);
                }
            }
            CHECK_STR(all, news[k]);                                         /* every word, whole */
            CHECK_INT(bad, 0);
            CHECK_INT(seat, 1);
            for (i = 0; i < s_nb; i++)                                       /* the notice's words inside its panel */
                if (s_b[i].txt && s_b[i].y0 > 60 && s_b[i].y0 < 140 && s_b[i].x0 >= 50 && s_b[i].x0 < 70)
                    CHECK(s_b[i].x1 <= 268);
        }
        u.dl = OM_DL_NONE;
    }
    {   /* a long name selected in NEXT UP / WATCHING scrolls as a seat's does: rasterised whole (a medium slot), then
         * marqueed in its row */
        int i, whole = 0;
        room_case(4, 0, 0);
        member(k_long[1], 0, 1);                                             /* WWWWWWWWWWWW, next up: the widest */
        u.sel = 4;                                                           /* the 4 seats, then it */
        om_ondraw(&u, &l, &sty, 256, s_f++);
        s_nb = 0; s_nstr = 0;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        for (i = 0; i < s_nstr; i++)
            if (strstr(s_str[i], "WWWWWWWWWWWW")) whole += !s_cut[i];
        CHECK_INT(whole, 1);
    }
    {   /* Animations Off (fps 0, as the popups' req.fps): the same name fade-cut in its row, no marquee */
        int i, cut = 0;
        om_ondraw_fps(0);
        om_ondraw(&u, &l, &sty, 256, s_f++);
        s_nb = 0; s_nstr = 0; s_boxes = 0;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        for (i = 0; i < s_nstr; i++)
            if (strstr(s_str[i], "WWWWWWWWWWWW")) cut += s_cut[i];
        CHECK_INT(s_boxes, 0);
        CHECK_INT(cut, 1);
        om_ondraw_fps(6000);
        s_boxes = 0;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(s_boxes > 0);                                                  /* scrolling again */
    }
    {   /* Animations Off holds the room's member lists still (else they loop upward, SCROLL_F) */
        static box_t a[600];
        int na, k;
        for (k = 0; k < 2; k++) {
            om_ondraw_fps(k ? 6000 : 0);
            room_case(4, 6, 6);
            u.sel = 0;                                                       /* on a seat: both lists loop */
            om_ondraw(&u, &l, &sty, 256, 3000);
            s_nb = 0; om_ondraw(&u, &l, &sty, 256, 3001);
            memcpy(a, s_b, sizeof a); na = s_nb;
            s_nb = 0; om_ondraw(&u, &l, &sty, 256, 3001 + 5u * 4u);         /* four scroll steps on */
            if (!k) { CHECK_INT(s_nb, na); CHECK(!memcmp(a, s_b, sizeof(box_t) * (size_t)na)); }
            else CHECK(s_nb != na || memcmp(a, s_b, sizeof(box_t) * (size_t)na));
        }
        om_ondraw_fps(0);
        check_room(4, 6, 6, 0, 1000, "panels_still");                       /* still: the same spacing rules */
        check_room(10, 6, 0, 2, 1000, "panels_still_long");
        om_ondraw_fps(6000);
    }
    {   /* the name field while typing or deleting a letter a frame: no frame writes a texture the last frame's list
         * still draws, or the name shows garbled */
        static const char k[] = "WAMWARY_0912";
        int i, bad = 0, cmds = 0, f0;
        memset(&u, 0, sizeof u);
        u.sc = OM_SC_NAME; u.sess.st = OM_SS_ONLINE; u.key = OM_KEY_DEL;
        f0 = (int)s_f;
        for (i = 0; i <= 24; i++) {
            int n = i <= 12 ? i : 24 - i;
            memcpy(u.edit, k, (size_t)n); u.edit[n] = 0; u.cur = (uint8_t)n;
            next_frame();
            s_nb = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            if ((int)s_f - f0 > 1) bad += torn();
            if (n == 12) { int j; for (j = 0, cmds = 0; j < s_nb; j++) cmds += s_b[j].y0 >= 64 && s_b[j].y1 <= 88; }
        }
        printf("name field: %d torn textures over 24 edits; %d VDP1 commands in the field with 12 letters\n", bad, cmds);
        CHECK_INT(bad, 0);
        strcpy(u.edit, "RF-EMU"); u.cur = 6;                   /* the rig's name: a '-' the keyboard lacks */
        s_nb = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        {   /* each letter where the rasteriser puts it (om_uf_draw_tracked), the cursor after them */
            const char *t = "RF-EMU";
            int j, n = 0, pen8 = 0, k, want[6];
            for (k = 0; t[k]; k++) {
                const om_glyph *g = &om_face_title.g[t[k] - 0x20];
                if (k) pen8 += 16;
                want[k] = 57 + ((pen8 + 4) >> 3) + g->xoff;
                pen8 += g->adv8;
            }
            for (j = 0; j < s_nb; j++)
                if (s_b[j].txt && s_b[j].y0 >= 64 && s_b[j].y1 <= 88 && n < 6) CHECK_INT(s_b[j].x0, want[n++]);
            CHECK_INT(n, 6);
        }
    }
    {   /* Room and Delay are rows in the head's right column, the host's selectable; with IN ROOM, SAVE and YOU
         * beside them every other head quad keeps 1 px apart and every word inside its quad */
        int sel, pv, dm, i, j, bad = 0, rows = 0;
        for (sel = 0; sel < 4; sel++)
            for (pv = 0; pv < 2; pv++)
                for (dm = 0; dm < OM_DM_COUNT; dm++) {
                    room_case(10, 3, 3);
                    strcpy(u.me, k_s[0]); u.is_host = 1;
                    u.room.priv = (uint8_t)pv; u.room.dmode = (uint8_t)dm;
                    u.sel = sel == 0 ? OM_RROW_PRIV : sel == 1 ? OM_RROW_DELAY : sel == 2 ? OM_RROW_PING : 0;
                    u.room.ping_max = om_onui_ping_step((unsigned)dm);
                    om_ondraw(&u, &l, &sty, 256, s_f++);
                    s_nb = 0;
                    om_ondraw(&u, &l, &sty, 256, s_f++);
                    for (i = 0; i < s_nb; i++) {
                        const box_t *a = &s_b[i];
                        if (a->y0 < 63 || a->y0 >= 97 || a->x0 < 46) continue;
                        if (!a->txt && a->x0 == 200 && a->x1 == 308) rows++;
                        if (a->x1 > 308 || a->y1 > (a->txt ? 98 : 97)) bad++;   /* a text's box has a blank line below */
                        for (j = 0; j < s_nb; j++) {
                            const box_t *b = &s_b[j];
                            box_t in = *a;
                            if (j == i || b->txt || small(b) || b->y0 < 63 || b->y0 >= 97 || b->x0 < 46) continue;
                            /* the three setting rows touch, but never overlap */
                            if (!a->txt && a->x0 >= 200 && b->x0 >= 200 && (a->y1 < b->y0 || b->y1 < a->y0)) continue;
                            in.y0 += 2; in.y1 -= 2;
                            if (a->txt ? !apart(&in, b) && !nests(&in, b) : j > i && !apart(a, b) && !nests(a, b) && !nests(b, a)) {
                                bad++;
                                printf("  head %d/%d/%d: %d,%d..%d,%d meets %d,%d..%d,%d\n", sel, pv, dm, a->x0, a->y0, a->x1,
                                       a->y1, b->x0, b->y0, b->x1, b->y1);
                            }
                        }
                    }
                }
        CHECK_INT(bad, 0);
        CHECK(rows >= 4 * 2 * OM_DM_COUNT * 3);                             /* all three rows drawn in every case */
    }
    {   /* a member's popup: its last row, highlighted, keeps 4 px from the box's lower edge */
        int n, i, box1, bar1;
        for (n = 2; n <= 4; n++) {
            room_case(4, 0, 0);
            u.dl = OM_DL_ROOM_ACT; u.dl_title = "FARKUS"; u.dl_line = "";
            for (i = 0; i < n; i++) u.acts[i] = (uint8_t)(OM_RA_CARD - n + 1 + i);
            u.n_acts = (uint8_t)n; u.dl_sel = (uint8_t)(n - 1);
            s_nb = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (box1 = bar1 = i = 0; i < s_nb; i++) {
                if (!s_b[i].txt && s_b[i].x0 == 90 && s_b[i].x1 == 230) box1 = s_b[i].y1;
                if (!s_b[i].txt && s_b[i].x0 == 96 && s_b[i].x1 == 224) bar1 = s_b[i].y1;
            }
            CHECK(bar1 > 0 && bar1 + 4 <= box1);
        }
    }
    {   /* two columns: six letters are whole beside every tag, with the dot, on the bar or not */
        static const uint8_t kind[] = { 1, 2, 3, 4, 9 };
        int k, conn, sel, i, seen = 0;
        for (k = 0; k < 5; k++)
            for (sel = 0; sel < 2; sel++) {
                conn = kind[k];
                room_case(10, 0, 0);
                for (i = 0; i < u.room.n; i++) {
                    strcpy(u.room.m[i].name, i & 1 ? "FARKUS" : "RUDGER");
                    u.room.m[i].conn = (uint8_t)conn; u.room.m[i].st = OM_ST_READY; u.room.m[i].ping = 255;
                }
                u.sel = (uint8_t)sel;
                s_nstr = 0;
                om_ondraw(&u, &l, &sty, 256, s_f++);
                for (i = 0; i < s_nstr; i++)
                    if (s_str[i][0] == 'P' && (strstr(s_str[i], "FARKUS") || strstr(s_str[i], "RUDGER"))) {
                        seen++;
                        if (s_cut[i]) printf("  cut beside kind %d: %s\n", conn, s_str[i]);
                        CHECK(!s_cut[i]);
                    }
            }
        CHECK_INT(seen, 5 * 2 * 10);
    }
    {   /* the text slots last for the fullest room, whatever its players' tags: every name and heading is there */
        static const char *const want[] = { "PLAYERS 10 / 10", "NEXT UP 3", "WATCHING 3", "PING LIMIT" };
        unsigned conn, i;
        int j, n;
        for (conn = 0; conn < 10; conn++) {
            room_case(10, 3, 3);
            for (j = 0; j < u.room.n; j++) { u.room.m[j].conn = (uint8_t)conn; u.room.m[j].ping = 120; }
            s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (i = 0; i < sizeof want / sizeof want[0]; i++) {
                for (n = j = 0; j < s_nstr; j++) n += !strcmp(s_str[j], want[i]);
                if (!n) printf("  kind %u: no \"%s\"\n", conn, want[i]);
                CHECK(n > 0);
            }
            for (n = j = 0; j < s_nstr; j++) n += s_str[j][0] == 'P' && s_str[j][1] >= '1' && s_str[j][1] <= '9' && s_str[j][2] != 0;
            CHECK_INT(n, 10);
        }
    }
    {   /* a playing seat's dot, an away seat's is another; the players list says why in words (below) */
        static const uint8_t st[] = { OM_ST_NOT_READY, OM_ST_PLAYING, OM_ST_LOADING, OM_ST_OFFLINE, OM_ST_RECONNECTING };
        uint16_t dot[5];
        unsigned k, j;
        sty.dim = 0x9084u;
        for (k = 0; k < 5; k++) {
            room_case(4, 0, 0);
            for (j = 1; j < 4; j++) u.room.m[j].st = OM_ST_NOT_READY;
            u.room.m[1].st = st[k];
            u.sel = 3;
            s_ndot = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            CHECK_INT(s_ndot, k == 1 || k == 3 ? 2 : 1);        /* the host's, then P2's: with words it has no dot */
            dot[k] = s_ndot > 1 ? s_dot[1] : 0;
        }
        CHECK(dot[3] != dot[1]);
    }
    {   /* a setting's choices: every line of the box fits in it (180 px), the default has its words under the cursor only */
        static const uint8_t k_row[] = { OM_RROW_PRIV, OM_RROW_DELAY, OM_RROW_PING };
        unsigned row, fix;
        int j, at, told;
        for (row = 0; row < 3; row++)
            for (fix = 0; fix < 3; fix++) {
                room_case(4, 0, 0);
                u.is_host = 1; u.sel = k_row[row]; u.dl = OM_DL_CHOICES;
                u.room.dmode_def = OM_DM_EDGE; u.room.dmode_fix = fix ? 0 : OM_FIX_NONE; u.fix = fix == 2 ? 20 : 0;
                for (at = 0; at < om_onui_choices(&u); at++) {
                    u.dl_sel = (uint8_t)at;
                    s_nstr = told = 0;
                    om_ondraw(&u, &l, &sty, 256, s_f++);
                    for (j = 0; j < s_nstr; j++) {
                        if (strstr(s_str[j], "In room") || strstr(s_str[j], "room\xC2")) continue;     /* the header's chip */
                        CHECK(om_uf_width(&om_face_small, s_str[j]) <= 180);
                        told += !strcmp(s_str[j], "Aether's default for this game");
                    }
                    CHECK_INT(told, row == 1 && at == OM_DM_EDGE);
                }
            }
        u.dl = OM_DL_NONE;
    }
    {   /* who is not here: in words where the tag and the ping stand, and in a line of the room; gone with the state */
        static const struct { uint8_t st; const char *word, *line; } k_case[] = {
            { OM_ST_RETURNING, "Coming back", "Waiting for BARTHOLOMEW2 to come back" },
            { OM_ST_RECONNECTING, "Reconnecting", "Waiting for BARTHOLOMEW2 to reconnect" },
            { OM_ST_LOADING, "Loading", 0 }, { OM_ST_NOT_READY, 0, 0 }, { OM_ST_OFFLINE, 0, 0 },
            { OM_ST_NOT_READY, "Can't play this", 0 } };        /* the last: the helper's SB_W_CANT_START */
        unsigned k;
        int seats, j, f, words, lines, names;
        for (seats = 2; seats <= 10; seats += 8)                /* wide rows, then narrow cells */
            for (k = 0; k < sizeof k_case / sizeof k_case[0]; k++) {
                room_case(seats, 0, 0);
                for (j = 0; j < u.room.n; j++) u.room.m[j].st = OM_ST_NOT_READY;
                strcpy(u.room.m[1].name, "BARTHOLOMEW2");
                u.room.m[1].st = k_case[k].st;
                u.room.m[1].cant = k == 5;
                u.sel = 0;
                words = lines = names = 0;
                for (f = 0; f < 4; f++) {                       /* two turns of a narrow cell */
                    s_nstr = 0;
                    om_ondraw(&u, &l, &sty, 256, 9000u + 45u * (uint32_t)f);
                    for (j = 0; j < s_nstr; j++) {
                        words += k_case[k].word && strstr(s_str[j], k_case[k].word) != 0;
                        lines += !strncmp(s_str[j], "Waiting for ", 12) && (!k_case[k].line || !strcmp(s_str[j], k_case[k].line));
                        names += strstr(s_str[j], "P2  BARTHOLOMEW2") != 0;
                    }
                }
                CHECK_INT(words, k_case[k].word ? seats == 2 ? 4 : 2 : 0);
                CHECK_INT(lines, k_case[k].line ? 4 : 0);
                CHECK_INT(names, k_case[k].word && seats > 2 ? 2 : 4);
            }
    }
    {
        static const struct { uint8_t where; const char *line; } w[] = {
            { OM_ODP_RECONNECTING, "Reconnecting..." }, { OM_ODP_RETURNING, "Returning..." }, { OM_ODP_OFFLINE, "Offline" },
            { OM_ODP_LOADING, "Loading Bomberman" }, { OM_ODP_PLAYING, "Playing Bomberman" }, { OM_ODP_ROOM, "In CARA's room" } };
        unsigned k, j;
        for (k = 0; k < sizeof w / sizeof w[0]; k++) {
            int seen = 0;
            memset(&u, 0, sizeof u); memset(&l, 0, sizeof l);
            strcpy(u.me, "ANNA");
            u.sc = OM_SC_PLAYERS; u.sess.st = OM_SS_ONLINE;
            l.np = 1; l.p[0].name = "BEN"; l.p[0].where = w[k].where; l.p[0].what = "Bomberman"; l.p[0].host = "CARA";
            s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (j = 0; j < (unsigned)s_nstr; j++) seen |= !strcmp(s_str[j], w[k].line);
            CHECK_INT(seen, 1);
            if (!seen) for (j = 0; j < (unsigned)s_nstr; j++) printf("  '%s'\n", s_str[j]);
        }
        memset(&u, 0, sizeof u); memset(&l, 0, sizeof l);       /* our room's mark reaches what A acts on */
        u.sc = OM_SC_LOBBY; u.sel = 1;
        l.nr = 1; l.r[0].host = "CARA"; l.r[0].handle = 5; l.r[0].flags = OM_ODR_MINE;
        om_ondraw_hl(&u, &l);
        CHECK_INT(u.hl.kind, OM_HL_ROOM); CHECK_INT(u.hl.flags, OM_HLF_MINE);
    }
    {   /* the room list changes under Play / Watch / Cancel: the box stays with the room it was opened on, or says
         * that it is gone */
        int i, k, named = 0;
        memset(&u, 0, sizeof u); memset(&l, 0, sizeof l);
        u.sc = OM_SC_LOBBY; u.sess.st = OM_SS_ONLINE; u.sel = 2;
        l.nr = 2;
        l.r[0].host = "CARA"; l.r[0].game = "Bomberman"; l.r[0].handle = 5;
        l.r[1].host = "RUDGER"; l.r[1].game = "Sega Rally"; l.r[1].handle = 6;
        om_ondraw_hl(&u, &l);
        u.dl = OM_DL_JOINQ; u.dl_title = u.dl_line = "";
        l.r[0] = l.r[1]; l.nr = 1;
        om_ondraw_hl(&u, &l);
        CHECK_INT(u.dl, OM_DL_JOINQ); CHECK_INT(u.sel, 1); CHECK_INT(u.hl.id, 6);
        s_nstr = 0;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        for (i = 0; i < s_nstr; i++) named |= !strcmp(s_str[i], "RUDGER's room");
        CHECK_INT(named, 1);
        for (k = 0; k < 2; k++) {                               /* no list at all, then one with another room in its row */
            int gone = 0;
            l.nr = (uint8_t)k; l.r[0].host = "CARA"; l.r[0].handle = 5;
            om_ondraw_hl(&u, &l);
            s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f++);
            for (i = 0; i < s_nstr; i++) gone |= !strcmp(s_str[i], "That room is gone");
            CHECK_INT(gone, 1);
        }
        l.nr = 1; l.r[0].host = "RUDGER"; l.r[0].handle = 6;    /* a lost answer empties the list: the next one has it */
        om_ondraw_hl(&u, &l);
        CHECK_INT(u.dl, OM_DL_JOINQ);
        s_nstr = named = 0;
        om_ondraw(&u, &l, &sty, 256, s_f++);
        for (i = 0; i < s_nstr; i++) named |= !strcmp(s_str[i], "RUDGER's room");
        CHECK_INT(named, 1);
        l.nr = 0;
        om_ondraw_hl(&u, &l);
        om_onui_press(&u, OM_PK_A);                             /* OK: nobody's room is joined */
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    }
    {   /* four in NEXT UP and nobody watching: all four stand still, in the rows the empty groups leave */
        int i, k, n[2] = { 0, 0 }, y[2][8] = { { 0 } };
        room_case(4, 4, 0);
        u.sel = 0;
        for (k = 0; k < 2; k++) {
            om_ondraw(&u, &l, &sty, 256, s_f++);
            s_nb = 0; s_nstr = 0;
            om_ondraw(&u, &l, &sty, 256, s_f += 300);
            for (i = 0; i < s_nb; i++)
                if (s_b[i].txt && s_b[i].x0 == 208 && s_b[i].y0 > 126 && n[k] < 8) y[k][n[k]++] = s_b[i].y0;
        }
        CHECK_INT(n[0], 4); CHECK_INT(n[1], 4);
        CHECK(!memcmp(y[0], y[1], sizeof y[0]));
    }
    {   /* two members with one place in the queue: one of them shows, nothing is read past the list */
        room_case(4, 2, 0);
        u.sel = 0;
        u.room.m[u.room.n - 1].queue = u.room.m[u.room.n - 2].queue;
        om_ondraw(&u, &l, &sty, 256, s_f++);
    }
    return th_done("test_roomgeom");
}
