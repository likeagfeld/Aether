/* menu/host-tests/test_ongeom.c -- every Aether Online screen's layout over the REAL ondraw.c (2026-12-10, the user:
 * the room's tall cover ran into the "Online > ..." heading). Each frame's VDP1 draws are recorded as rectangles --
 * quads, art (scaled sprites) and text sprites at their real size (the face's ascent above the baseline, the slot's
 * height) -- for every screen and dialog, with each art shape the art pipeline can hand the menu (tools/omsat/artpak.py
 * and menu/src/tga.c fit every cover into one of two canvases, tall 128x200 below 0.85 w/h, square 160x160 from it:
 * US/EU boxes and JP boxes; or no art), the longest titles and names, empty and full lists. Rules, per layer (a
 * dialog's elements are their own layer in front, ondraw.c s_zl): every element inside the 8 px safe area; two
 * elements either nest or do not meet, except the declared ones (the lists' masks, which hide what scrolled; marks of
 * 40 px or less). Art keeps its canvas's shape (within a pixel's rounding) and all three room-cover shapes share one
 * left edge. Symptom when RED: text runs into a cover or another text, a box leaves the screen. ONGEOM_DUMP=dir writes
 * each frame's boxes. BSD-3-Clause. */
#include "th.h"
#include "omlayout.h"
#include "ondraw.h"
#include "uitext.h"
#include "uifont.h"
#include "v1.h"
#include "vdp2theme.h"

enum { B_QUAD, B_TEXT, B_ART, B_GLYPH };   /* GLYPH: one letter's sprite (the name field's, om_v1_sprite) */
typedef struct { int x0, y0, x1, y1, z, kind, aw, ah, cy0, cy1; } box_t;   /* cy: a text's line (ascent + descent) */
static box_t s_b[900];
static int s_nb;
static void add(int x0, int y0, int x1, int y1, int z, int kind, int aw, int ah)
{
    if (s_nb < 900) { box_t *b = &s_b[s_nb++]; b->x0 = x0; b->y0 = y0; b->x1 = x1; b->y1 = y1; b->z = z; b->kind = kind; b->aw = aw; b->ah = ah; b->cy0 = y0; b->cy1 = y1; }
}

/* --- stubs: each raster is made with the real font (om_uf_draw) and its ink measured, so a text's box is its glyphs'
 * pixels (any coverage), not its sprite's transparent cell; draws record those boxes -------------------------- */
#define RUNS 12                                         /* ink runs: words split by 3+ blank columns (a badge's gap) */
typedef struct { const om_ut *t; int y0, y1, n, rx0[RUNS], rx1[RUNS], cell; } ink_t;
static ink_t s_ink[400];
static int s_nink;
static ink_t *ink_of(const om_ut *t)
{
    int i;
    for (i = 0; i < s_nink; i++) if (s_ink[i].t == t) return &s_ink[i];
    if (s_nink >= 400) return 0;
    s_ink[s_nink].t = t;
    return &s_ink[s_nink++];
}
static uint8_t s_ras[512 * 64];
static void measure(const om_ut *t, int sw, int sh, int cell)
{   /* the ink's rows and its runs of columns in the sprite, from s_ras (4 bpp, stride sw) */
    ink_t *k = ink_of(t);
    int x, y, gap = 99;
    if (!k) return;
    k->y0 = sh; k->y1 = -1; k->n = 0; k->cell = cell;
    for (x = 0; x < sw; x++) {
        int on = 0;
        for (y = 0; y < sh; y++)
            if ((s_ras[y * (sw / 2) + x / 2] >> (x & 1 ? 0 : 4)) & 15) {
                on = 1;
                k->y0 = y < k->y0 ? y : k->y0;
                k->y1 = y > k->y1 ? y : k->y1;
            }
        if (on) {
            if (gap >= 3 && k->n < RUNS) k->rx0[k->n++] = x;
            if (k->n) k->rx1[k->n - 1] = x;
            gap = 0;
        } else gap++;
    }
}
static char s_said[8192];                               /* the texts of the frame, one a line */
int om_ut_text(om_ut *t, int face, const char *s, int clipw)
{
    if (strlen(s_said) + strlen(s) + 2 < sizeof s_said) { strcat(s_said, s); strcat(s_said, "\n"); }
    const om_face *f = face == OM_FACE_TITLE ? &om_face_title : &om_face_small;
    uint32_t w = om_uf_width(f, s), k = 1u + (uint32_t)face;
    int sw = t->cap ? t->cap : 8, sh = t->h ? t->h : om_uf_height(f);
    const char *q;
    for (q = s; *q; q++) k = k * 31u + (uint8_t)*q;
    t->key = k;
    if (clipw > 0 && w > (uint32_t)clipw) w = (uint32_t)clipw;
    if (w > t->cap) w = t->cap;
    t->w = (uint16_t)w;
    t->full_w = t->w;
    t->w8 = (uint16_t)((t->w + 7) & ~7);
    t->asc = f->asc;
    if (sw > 512) sw = 512;
    if (sh > 64) sh = 64;
    memset(s_ras, 0, sizeof s_ras);
    om_uf_draw(f, s, s_ras, sw, (int)w, sh, 0, f->asc);
    measure(t, sw, sh, f->asc + f->desc);
    return 0;
}
int om_ut_text_tracked(om_ut *t, int face, const char *s, int track8) { (void)track8; return om_ut_text(t, face, s, 0); }
void om_ut_colors(om_ut *t, uint16_t fg, uint16_t bg, uint16_t fade256) { (void)t; (void)fg; (void)bg; (void)fade256; }
void om_ut_badge_colors(om_ut *t, uint16_t bg, uint16_t fill, uint16_t letter) { (void)t; (void)bg; (void)fill; (void)letter; }
void om_ut_icon(om_ut *t, const om_icon *ic)
{
    int sw = 24, sh = 16;
    t->w = ic->w; t->w8 = (uint16_t)((ic->w + 7) & ~7); t->asc = 0; t->key = 1;
    memset(s_ras, 0, sizeof s_ras);
    om_uf_icon(ic, s_ras, sw, sw, sh, 0, 0);
    measure(t, sw, sh, 0);
}
static void text_at(const om_ut *t, int x, int y, int xclip0, int xclip1, int z)
{
    const ink_t *k = ink_of(t);
    int i;
    if (!t->w || !k || k->y1 < 0) return;
    for (i = 0; i < k->n; i++) {
        int x0 = x + k->rx0[i], x1 = x + k->rx1[i];
        x0 = x0 < xclip0 ? xclip0 : x0;
        x1 = x1 > xclip1 ? xclip1 : x1;
        if (x1 < x0) continue;
        add(x0, y + k->y0, x1, y + k->y1, z, B_TEXT, 0, 0);
        if (k->cell) { s_b[s_nb - 1].cy0 = y; s_b[s_nb - 1].cy1 = y + k->cell - 1; }
    }
}
void om_ut_draw(const om_ut *t, int x, int y, uint16_t pmod, int z) { (void)pmod; text_at(t, x, y, x, x + t->w - 1, z); }
void om_ut_draw_base(const om_ut *t, int x, int base, uint16_t pmod, int z) { om_ut_draw(t, x, base - t->asc, pmod, z); }
void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{ (void)tex; (void)lut; (void)pmod; add(x, y, x + w - 1, y + h - 1, z, B_GLYPH, 0, 0); }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t bytes) { (void)off; (void)src; (void)bytes; }
void om_ut_draw_box(const om_ut *t, int x0, int x1, int base, int right, int32_t off, int32_t period, uint16_t pmod,
                    int zclip, int z)
{   /* a marquee: the text moves inside x0..x1; its whole box is what it may cover */
    const ink_t *k = ink_of(t);
    (void)right; (void)off; (void)period; (void)pmod; (void)zclip;
    if (k && k->y1 >= 0) {
        add(x0, base - t->asc + k->y0, x1, base - t->asc + k->y1, z, B_TEXT, 0, 0);
        if (k->cell) { s_b[s_nb - 1].cy0 = base - t->asc; s_b[s_nb - 1].cy1 = base - t->asc + k->cell - 1; }
    }
}
void om_ut_budget_us(int32_t us) { (void)us; }
const om_icon *om_act_badge(uint8_t act) { return act ? &om_icon_badge_b : &om_icon_badge_a; }
static uint32_t s_upool, s_uend;
void om_ut_pool_swap(uint32_t *pool, uint32_t *end) { uint32_t p = s_upool, e = s_uend; s_upool = *pool; s_uend = *end; *pool = p; *end = e; }
int om_ut_alloc(om_ut *t, int cap, int h)
{
    uint32_t c = ((uint32_t)cap + 7u) & ~7u, bytes = 32u + ((c / 2u * (uint32_t)h + 31u) & ~31u) + (c >= 128u ? 96u : 0u);
    if (s_upool + bytes > s_uend) return -9;
    memset(t, 0, sizeof *t);
    t->lut = s_upool; t->tex = s_upool + 32u; t->blut = c >= 128u ? s_upool + bytes - 96u : 0;
    t->cap = (uint16_t)c; t->h = (uint16_t)h; t->w8 = 8;
    s_upool += bytes;
    return 0;
}
void om_v1_quad(int x0, int y0, int x1, int y1, uint16_t color, uint32_t gour, uint16_t pmod, int z)
{ (void)color; (void)gour; (void)pmod; add(x0, y0, x1, y1, z, B_QUAD, 0, 0); }
void om_v1_gouraud(uint32_t at, uint16_t a, uint16_t b, uint16_t c, uint16_t d) { (void)at; (void)a; (void)b; (void)c; (void)d; }
uint16_t om_v1_gour_delta(int dr, int dg, int db) { return (uint16_t)(dr + dg + db); }
uint16_t om_v2_bg_at(int x, int y) { (void)x; (void)y; return 0x1084u; }
uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t t) { (void)t; return (uint16_t)(a ^ b); }
void om_v1_line(int xa, int ya, int xb, int yb, uint16_t color, uint16_t pmod, int z)
{ (void)xa; (void)ya; (void)xb; (void)yb; (void)color; (void)pmod; (void)z; }
void om_istl_online_draw(const char *label, const char *line, uint32_t q12) { (void)label; (void)line; (void)q12; }
void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod,
                  int z)
{ (void)tex; (void)lut; (void)gour; (void)pmod; add(x0, y0, x1, y1, z, B_ART, w, h); }

/* the art the pipeline can hand the menu: none, the tall canvas, the square one */
enum { ART_NONE, ART_TALL, ART_SQUARE, ART_N };
static const char *const k_art[ART_N] = { "none", "tall", "square" };
static int s_art;
uint16_t om_art_want_lib, om_art_want_near[2];
uint8_t om_art_hold;
int om_art_shows(uint16_t idx) { (void)idx; return s_art != ART_NONE; }
int om_art_loading(void) { return 0; }
int om_art_hero(uint32_t *tex, int *w, int *h, int *tall)
{
    *tex = 0x10000u; *tall = s_art == ART_TALL;
    *w = s_art == ART_TALL ? 128 : 160; *h = s_art == ART_TALL ? 200 : 160;
    return s_art != ART_NONE;
}
int om_art_thumb(uint16_t idx, uint32_t *tex, int *tall) { (void)idx; *tex = 0x10000u; *tall = s_art == ART_TALL; return s_art != ART_NONE; }

static om_onui u;
static om_odlobby l;
static om_style sty;
static uint32_t s_f = 100;
static int s_bad;
static long s_draws;                                    /* every case's VDP1 draws: the cost, before and after a fix */

static int is_mask(const box_t *b) { return b->kind == B_QUAD && b->x0 == 201 && b->x1 == 307; }   /* the lists' masks */
static int small(const box_t *b) { return (b->x1 - b->x0 + 1) * (b->y1 - b->y0 + 1) <= 40; }
/* declared overlaps: a list's scroll thumb and a selection bar's accent edge (quads 2 px wide, drawn on the list's
 * edge by design: ondraw.c sbar, selbar); the name keyboard's focus ring (ondraw.c naming: a quad about one key's
 * glyph, which sits in its row's string) */
static int s_name;
static int declared(const box_t *b)
{
    if (b->kind == B_QUAD && b->x1 - b->x0 <= 1) return 1;
    return s_name && b->kind == B_QUAD && b->y0 >= 91 && b->y0 < 168 && b->x1 - b->x0 <= 16 && b->y1 - b->y0 <= 16;
}
static int nests(const box_t *a, const box_t *b) { return a->x0 >= b->x0 && a->x1 <= b->x1 && a->y0 >= b->y0 && a->y1 <= b->y1; }
static int meet(const box_t *a, const box_t *b) { return a->x0 <= b->x1 && b->x0 <= a->x1 && a->y0 <= b->y1 && b->y0 <= a->y1; }
static int layer(const box_t *b) { return b->z <= 135; }   /* a dialog's (s_zl 6) in front of the screen's (137..141) */
static int backdrop(const box_t *b) { return b->kind == B_QUAD && b->x1 - b->x0 >= 300; }   /* a full-width dim */
static int masked(const box_t *a, const box_t *b)
{
    int i, x0 = a->x0 > b->x0 ? a->x0 : b->x0, x1 = a->x1 < b->x1 ? a->x1 : b->x1, y0 = a->y0 > b->y0 ? a->y0 : b->y0,
        y1 = a->y1 < b->y1 ? a->y1 : b->y1;
    for (i = 0; i < s_nb; i++)
        if (is_mask(&s_b[i]) && x0 >= s_b[i].x0 && x1 <= s_b[i].x1 && y0 >= s_b[i].y0 && y1 <= s_b[i].y1) return 1;
    return 0;
}

static int clash(const box_t *a, const box_t *b)
{   /* the rules, by kind: panels nest or keep apart; words sit inside the quad they meet; art sits inside its panel and
     * never under a text's line (its ascent and descent, whatever the letters); two texts' ink never meets, but for
     * one word's glyph sprites on one baseline touching by up to 2 px (the name field's letters) */
    box_t ac = *a, bc = *b;
    if (a->kind == B_TEXT && b->kind == B_ART) { ac.y0 = a->cy0; ac.y1 = a->cy1; return meet(&ac, b); }
    if (b->kind == B_TEXT && a->kind == B_ART) { bc.y0 = b->cy0; bc.y1 = b->cy1; return meet(a, &bc); }
    if (!meet(a, b)) return 0;
    if (a->kind == B_GLYPH && b->kind == B_GLYPH) return !(a->y0 == b->y0 && a->y1 == b->y1);   /* one word's letters */
    if (a->kind == B_TEXT && b->kind == B_TEXT) {
        int ov = (a->x1 < b->x1 ? a->x1 : b->x1) - (a->x0 > b->x0 ? a->x0 : b->x0) + 1;
        return !(a->cy0 == b->cy0 && a->cy1 == b->cy1 && ov <= 2);
    }
    if (a->kind == B_TEXT) return !nests(a, b);
    if (b->kind == B_TEXT) return !nests(b, a);
    return !nests(a, b) && !nests(b, a);               /* quad/quad, art/quad, art/art */
}

static void dump(const char *name)
{
    const char *d = getenv("ONGEOM_DUMP");
    char p[256];
    FILE *f;
    int i;
    if (!d) return;
    snprintf(p, sizeof p, "%s/%s.csv", d, name);
    if (!(f = fopen(p, "w"))) return;
    for (i = 0; i < s_nb; i++) fprintf(f, "%d,%d,%d,%d,%d,%d\n", s_b[i].x0, s_b[i].y0, s_b[i].x1, s_b[i].y1, s_b[i].z, s_b[i].kind);
    fclose(f);
}

static const char *kn(int k) { return k == B_TEXT ? "text" : k == B_ART ? "art" : k == B_GLYPH ? "glyph" : "quad"; }
static void check(const char *name)
{
    int i, j, bad = 0;
    om_ondraw(&u, &l, &sty, 256, s_f++);               /* the text slots made */
    s_nb = 0;
    om_ondraw(&u, &l, &sty, 256, s_f++);
    dump(name);
    s_draws += s_nb;
    for (i = 0; i < s_nb; i++) {
        const box_t *a = &s_b[i];
        if (!backdrop(a) && (a->x0 < 8 || a->x1 > 311 || a->y0 < 8 || a->y1 > 215)) {
            bad++; printf("  %s: %s %d,%d..%d,%d outside the safe area\n", name, kn(a->kind), a->x0, a->y0, a->x1, a->y1);
        }
        if (a->kind == B_ART) {                         /* the canvas's shape: width = height * w / h, to a pixel */
            int w = a->x1 - a->x0 + 1, h = a->y1 - a->y0 + 1, want2 = 2 * h * a->aw / a->ah;
            if (2 * w < want2 - 2 || 2 * w > want2 + 2) {
                bad++; printf("  %s: art %dx%d for a %dx%d canvas (distorted)\n", name, w, h, a->aw, a->ah);
            }
        }
        if (small(a) || is_mask(a) || backdrop(a) || declared(a)) continue;
        for (j = i + 1; j < s_nb; j++) {
            const box_t *b = &s_b[j];
            if (small(b) || is_mask(b) || backdrop(b) || declared(b) || layer(a) != layer(b) || masked(a, b) || !clash(a, b)) continue;
            bad++;
            printf("  %s: %s %d,%d..%d,%d meets %s %d,%d..%d,%d\n", name, kn(a->kind), a->x0, a->y0, a->x1, a->y1,
                   kn(b->kind), b->x0, b->y0, b->x1, b->y1);
        }
    }
    s_bad += bad;
}

/* --- the cases ----------------------------------------------------------------------------------------------- */
static const char *const k_long[] = { "WWWWWWWWWWWW", "MMMMMMMMMMMM", "ALEXANDRIA12", "BARTHOLOMEW", "KONSTANTINE",
                                      "MAXIMILIANA", "WOLFGANGXX", "GWENDOLYNNE", "FREDERICKSO", "JACQUELINE" };
static const char *const k_s[] = { "RUDGER", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "DAN", "IVY", "OTTO" };
static int s_long;
static const char *title(void) { return s_long ? "Winter Heat 4P (USA) Extreme Edition Long Title" : "Bomberman"; }

static void member(const char *n, uint8_t seat, int wait)
{
    om_member *m = &u.room.m[u.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, n);
    m->role = seat ? OM_RM_PLAYER : OM_RM_WATCHER;
    m->seats = seat ? (uint16_t)(1u << (seat - 1u)) : 0;
    m->st = seat & 1u ? OM_ST_READY : OM_ST_NOT_READY;
    m->ping = (uint16_t)(u.room.n % 4 == 0 ? 0xFFFFu : 188u);
    if (wait) m->queue = ++u.room.qseq;
}
static void base_state(int sc)
{
    memset(&u, 0, sizeof u);
    memset(&l, 0, sizeof l);
    strcpy(u.me, s_long ? "WWWWWWWWWWWW" : "FARKUS");
    u.sc = (uint8_t)sc; u.sess.st = OM_SS_ONLINE;
    l.online = 16; l.bps = 14400; l.rtt = 9;
    om_art_want_lib = 1;
}
static void lobby_rows(int nr, int np)
{
    int i;
    l.nr = (uint8_t)nr;
    for (i = 0; i < nr; i++) {
        l.r[i].host = s_long ? k_long[i % 10] : k_s[i % 10]; l.r[i].game = title(); l.r[i].n = 5;
        l.r[i].seats = 10; l.r[i].taken = (uint8_t)(i % 11); l.r[i].lib = 1; l.r[i].ping = 188;
    }
    l.np = (uint8_t)np;
    for (i = 0; i < np; i++) {
        l.p[i].name = s_long ? k_long[i % 10] : k_s[i % 10]; l.p[i].what = title(); l.p[i].ping = 188;
        l.p[i].where = (uint8_t)(i % 3);
    }
}
static void room_state(int seats, int line, int watch)
{
    static om_game_rules g;
    int i;
    base_state(OM_SC_ROOM);
    g.seats = (uint8_t)seats; g.min_players = 2; g.per_saturn = 1;
    u.sess.in_room = 1;
    om_room_init(&u.room, k_s[0], &g, 0);
    u.room.n = 0;
    for (i = 0; i < seats; i++) member(s_long ? k_long[i] : k_s[i], (uint8_t)(i + 1), 0);
    for (i = 0; i < line; i++) member(s_long ? k_long[(i + 3) % 10] : k_s[(i + 3) % 10], 0, 1);
    for (i = 0; i < watch; i++) member(s_long ? k_long[(i + 6) % 10] : k_s[(i + 6) % 10], 0, 0);
    l.game = title();
}

int main(void)
{
    char n[80];
    int a, lg, sc, dl;
    om_ondraw_fps(0);                                   /* still lists: the same frame each time */
    for (lg = 0; lg < 2; lg++) {
        s_long = lg;
        for (a = 0; a < ART_N; a++) {
            s_art = a;
            /* the Lobby: no rooms, a few, a full list; the players beside */
            base_state(OM_SC_LOBBY); lobby_rows(0, 0); snprintf(n, sizeof n, "lobby_empty_%s_%d", k_art[a], lg); check(n);
            base_state(OM_SC_LOBBY); lobby_rows(3, 2); u.sel = 1; snprintf(n, sizeof n, "lobby_some_%s_%d", k_art[a], lg); check(n);
            base_state(OM_SC_LOBBY); lobby_rows(OM_OD_ROOMS, OM_OD_PEERS); u.sel = 4; snprintf(n, sizeof n, "lobby_full_%s_%d", k_art[a], lg); check(n);
            /* the room: small, full with lines, each on a seat */
            room_state(2, 1, 1); u.sel = 0; snprintf(n, sizeof n, "room_small_%s_%d", k_art[a], lg); check(n);
            room_state(10, 3, 3); u.sel = 11; snprintf(n, sizeof n, "room_full_%s_%d", k_art[a], lg); check(n);
            /* every dialog over the room and over the Lobby (the countdown, the invites among them) */
            for (dl = 1; dl <= OM_DL_LAST; dl++) {
                room_state(10, 3, 3); u.sel = 11;
                strcpy(u.inv, s_long ? "WWWWWWWWWWWW" : "RUDGER"); strcpy(u.edit, u.me); u.count = 10; u.n_acts = 2; u.acts[1] = 3;
                lobby_rows(3, 2);
                strcpy(u.rm, s_long ? "WWWWWWWWWWWW" : "BEN"); l.pick = title();   /* OM_DL_REMOVE's */
                u.dl = (uint8_t)dl; u.dl_title = s_long ? "WWWWWWWWWWWW ended the game - back to the" : "Title";
                u.dl_line = s_long ? "The start was cancelled: not everyone lo" : "A line";
                snprintf(n, sizeof n, "room_dialog%02d_%s_%d", dl, k_art[a], lg); check(n);
                u.sc = OM_SC_LOBBY; u.sess.in_room = 0;
                snprintf(n, sizeof n, "lobby_dialog%02d_%s_%d", dl, k_art[a], lg); check(n);
            }
        }
        s_art = ART_TALL;
        for (sc = OM_SC_CONNECT; sc <= OM_SC_TERMS; sc++) {   /* the other screens */
            if (sc == OM_SC_LOBBY || sc == OM_SC_ROOM) continue;
            base_state(sc); lobby_rows(3, OM_OD_PEERS); s_name = sc == OM_SC_NAME;
            if (sc == OM_SC_CONNECT) u.sess.st = OM_SS_CONNECTING;
            if (sc == OM_SC_NAME) { strcpy(u.edit, "WWWWWWWWWWWW"); u.cur = 6; }
            if (sc == OM_SC_PLAYER) { strcpy(u.card.name, u.me); u.card.kind = OM_HL_PEER; }
            snprintf(n, sizeof n, "screen%d_%d", sc, lg); check(n);
            s_name = 0;
        }
    }
    {   /* the room's cover: one left edge for every shape (and the stand-in) */
        int x[ART_N], i;
        for (a = 0; a < ART_N; a++) {
            s_art = a; s_long = 0; room_state(2, 1, 1);
            om_ondraw(&u, &l, &sty, 256, s_f++); s_nb = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
            x[a] = -1;
            for (i = 0; i < s_nb; i++)
                if (s_b[i].y0 >= 40 && s_b[i].y0 < 60 && s_b[i].x0 >= 8 && s_b[i].x1 <= 48 && s_b[i].kind != B_TEXT &&
                    (x[a] < 0 || s_b[i].x0 < x[a])) x[a] = s_b[i].x0;
        }
        printf("room cover left edges: none %d, tall %d, square %d\n", x[0], x[1], x[2]);
        CHECK(x[0] == x[1] && x[1] == x[2]);
    }
    {   /* the dialog's title for a card that is not answering (onui.h): every letter in the title face, and on one
         * line of the box (200 px, ondraw.c dialog) */
        const char *q;
        for (q = OM_ONUI_NO_CARD; *q; q++)
            CHECK(*q == ' ' || (*q > 0x20 && *q < 0x7F && om_face_title.g[*q - 0x20].w > 0));
        printf("DBG \"%s\": %d px of 200\n", OM_ONUI_NO_CARD, om_uf_width(&om_face_title, OM_ONUI_NO_CARD));
        CHECK(om_uf_width(&om_face_title, OM_ONUI_NO_CARD) <= 200);
    }
    {   /* ... and for a seat or a join refused over a disc (refusal 28) */
        const char *q;
        for (q = OM_ONUI_DISC; *q; q++)
            CHECK(*q == ' ' || (*q > 0x20 && *q < 0x7F && om_face_title.g[*q - 0x20].w > 0));
        printf("DBG \"%s\": %d px of 200\n", OM_ONUI_DISC, om_uf_width(&om_face_title, OM_ONUI_DISC));
        CHECK(om_uf_width(&om_face_title, OM_ONUI_DISC) <= 200);
    }
    {   /* the box for a Per player start refused over an out-of-date member (onui.h): the title on one line of the
         * box in the title face, its line within the 200 px the box clips it to */
        printf("DBG \"%s\": %d px of 200; \"%s\": %d px of 200\n", OM_ONUI_OLD_HELPER,
               om_uf_width(&om_face_title, OM_ONUI_OLD_HELPER), OM_ONUI_OLD_HELPER_2, om_uf_width(&om_face_small, OM_ONUI_OLD_HELPER_2));
        CHECK(om_uf_width(&om_face_title, OM_ONUI_OLD_HELPER) <= 200);
        CHECK(om_uf_width(&om_face_small, OM_ONUI_OLD_HELPER_2) <= 200);
    }
    {   /* the host's question for a game one player lacks (the user, 2026-12-23): "NAME doesn't have <title>" over
         * "Remove NAME and play it?", Remove and Cancel. The name is whole in both, however long the title: it comes
         * first, the title is what the box cuts. The lines are measured in the faces that draw them (200 px) */
        static char lead[64], line[64];
        s_long = 0; s_art = ART_TALL;
        room_state(2, 0, 0); lobby_rows(0, 0);
        u.is_host = 1; u.dl = OM_DL_REMOVE; u.dl_sel = 1; u.dl_title = u.dl_line = ""; strcpy(u.rm, "BEN");
        l.pick = "Bomberman";
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(strstr(s_said, "\nBEN doesn't have Bomberman\n") != NULL);
        CHECK(strstr(s_said, "\nRemove BEN and play it?\n") != NULL);
        CHECK(strstr(s_said, "\nRemove\n") != NULL); CHECK(strstr(s_said, "\nCancel\n") != NULL);
        l.pick = 0;                                                    /* its title not read (yet) */
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(strstr(s_said, "\nBEN doesn't have this game\n") != NULL);
        l.pick = "";
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(strstr(s_said, "\nBEN doesn't have this game\n") != NULL);
        strcpy(u.rm, k_long[0]);                                       /* 12 of the widest letter, a title past any line */
        l.pick = "Winter Heat 4P (USA) Extreme Edition Long Title And Then Some More Of It";
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        snprintf(lead, sizeof lead, "%s%s", k_long[0], OM_ONUI_LACKS);
        snprintf(line, sizeof line, "%s%s%s", OM_ONUI_REMOVE_1, k_long[0], OM_ONUI_REMOVE_2);
        printf("DBG \"%s\": %d px of 200 (small); \"%s\": %d px of 200 (small)\n", lead, om_uf_width(&om_face_small, lead),
               line, om_uf_width(&om_face_small, line));
        CHECK(om_uf_width(&om_face_small, lead) <= 200);               /* the name and its words: on the first line */
        CHECK(om_uf_width(&om_face_small, line) <= 200);               /* the question: whole */
        CHECK(strstr(s_said, "\nWWWWWWWWWWWW doesn't have") != NULL);
        CHECK(strstr(s_said, "\nRemove WWWWWWWWWWWW and play it?\n") != NULL);
        CHECK(strstr(s_said, "And Then Some More Of It") == NULL);    /* the title is what is cut */
        u.dl = OM_DL_NONE;
    }
    {   /* the join question's Play line (Rudger, 2026-12-23: the helper's ROOMS tells its own 12 places, not the
         * game's seats): a count only when the seats are known (onnet.c lobby_of, the helper's bit); else none */
        s_long = 0; s_art = ART_TALL;
        base_state(OM_SC_LOBBY); lobby_rows(2, 0);
        u.sel = 1; u.dl = OM_DL_JOINQ;
        l.r[0].seats = 4; l.r[0].taken = 3; l.r[0].flags = 0;
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(strstr(s_said, "\nTakes an open seat \xC2\xB7 1 free\n") != NULL);
        l.r[0].seats = 0; l.r[0].taken = 0;                            /* not known: no number, no promise */
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(strstr(s_said, "\n" OM_ONUI_PLAY_ANY "\n") != NULL);     /* RED before: "Joins the wait line..." */
        CHECK(strstr(s_said, " free\n") == NULL);
        printf("DBG \"%s\": %d px of 168 (small)\n", OM_ONUI_PLAY_ANY, om_uf_width(&om_face_small, OM_ONUI_PLAY_ANY));
        CHECK(om_uf_width(&om_face_small, OM_ONUI_PLAY_ANY) <= 168);
        l.r[0].seats = 4; l.r[0].taken = 4;                            /* known and full: the wait line, as before */
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        CHECK(strstr(s_said, "\nJoins the wait line for the next game\n") != NULL);
        u.dl = OM_DL_NONE;
    }
    {   /* a very long title and the longest name: what each line shows of them */
        static char big[200], want[200];
        int i;
        memset(big, 'W', sizeof big - 1);
        strcpy(big + 63, "\xC3\xA9 and so on, longer than any line that shows a title");
        s_long = 1; s_art = ART_TALL;
        base_state(OM_SC_PLAYERS); lobby_rows(3, 1);
        l.p[0].what = big; l.p[0].where = OM_ODP_PLAYING;
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        snprintf(want, sizeof want, "\nPlaying %.63s\n", big); CHECK(strstr(s_said, want) != NULL);
        base_state(OM_SC_PLAYER); lobby_rows(3, 1);
        u.sess.in_room = u.is_host = 1; u.back = OM_SC_LOBBY; strcpy(u.card.name, k_long[0]); u.card.kind = OM_HL_PEER;
        l.game = big;
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        snprintf(want, sizeof want, "\nInvite to my room (%.63s)\n", big); CHECK(strstr(s_said, want) != NULL);
        base_state(OM_SC_LOBBY); lobby_rows(3, 1);
        l.r[1].game = big; l.r[1].n = 255; strcpy(u.inv, l.r[1].host); u.dl = OM_DL_INVITE;
        s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
        snprintf(want, sizeof want, "\n%.63s \xC2\xB7 255 in room\n", big); CHECK(strstr(s_said, want) != NULL);
        room_state(10, 3, 3);
        for (i = 1; i <= u.room.n; i++) {
            u.mv = (uint8_t)i;
            s_said[0] = 0; om_ondraw(&u, &l, &sty, 256, s_f++);
            snprintf(want, sizeof want, "\nPick a seat for %s\n", u.room.m[i - 1].name); CHECK(strstr(s_said, want) != NULL);
        }
    }
    printf("ongeom: %d layout faults, %ld draws over every case\n", s_bad, s_draws);
    CHECK_INT(s_bad, 0);
    return th_done("test_ongeom");
}
