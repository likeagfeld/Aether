/* p2upd.h and its box (aether/updbox.h) against an adapter: every answer it has, and what the player reads until the call is made.
 * ADAPTER: the adapter's own command code (aw_modem.c, with its folder in the include path) in place of the stand-in here; OLD: one
 * from before the offer, which says OK to every line it does not know. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "panel.h"

#define FPS 60u
#define NEVER 0xFFFFFFFFu
#define IGNORE(x) do { if (x) {} } while (0)
static int checks, fails;
static const char* name = "";
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d %s: ", __FILE__, __LINE__, name); printf(__VA_ARGS__); printf("\n"); } } while (0)

enum { NONE, READY, RUNS, DONE, FAILED };

/* ---- the adapter ---- */
#ifdef ADAPTER
#include ADAPTER
static aw_modem_t M;
static void ad_init(void) { aw_modem_init(&M); }
static void ad_rx(uint32_t ms, uint8_t c) { aw_modem_rx(&M, ms, c); }
static int ad_take(uint8_t* c) { return (int)aw_modem_take(&M, c, 1); }
#else
static struct { uint8_t upd, upd_n, upd_ask, upd_later; char upd_ver[20]; char line[81]; int n; char out[512]; int in, at; } M;
static void ad_init(void) { memset(&M, 0, sizeof(M)); }
static void put(const char* s) { while (*s) M.out[M.in++ % 512] = *s++; }
static void ad_rx(uint32_t ms, uint8_t c)
{
    char w[40];
    (void)ms;
    put((char[]){ (char)c, 0 });
    if (c != '\r') { if (M.n < 80) M.line[M.n++] = (char)c; return; }
    M.line[M.n] = 0;
    M.n = 0;
#ifndef OLD
    int is = M.upd_later ? NONE : M.upd_ask == 1 ? RUNS : M.upd;
    if (!strcmp(M.line, "AT%U?")) {
        if (is == READY || is == DONE) snprintf(w, sizeof(w), "\r\n%%U:%d,%s\r\n", is, M.upd_ver);
        else if (is) snprintf(w, sizeof(w), "\r\n%%U:%d,%d\r\n", is, is == RUNS && M.upd != RUNS ? 0 : M.upd_n);
        else strcpy(w, "\r\n%U:0\r\n");
        put(w);
    } else if (!strcmp(M.line, "AT%U=1")) {
        if (M.upd != READY && M.upd != RUNS && M.upd != FAILED) { put("\r\nERROR\r\n"); return; }
        M.upd_ask = 1;
    } else if (!strcmp(M.line, "AT%U=R")) {
        if (M.upd != DONE) { put("\r\nERROR\r\n"); return; }
        M.upd_ask = 2;
    } else if (!strcmp(M.line, "AT%U=L")) M.upd_later = 1;
#else
    (void)w;
#endif
    put("\r\nOK\r\n");
}
static int ad_take(uint8_t* c) { if (M.at == M.in) return 0; *c = (uint8_t)M.out[M.at++ % 512]; return 1; }
#endif

/* ---- the console around p2upd.h ---- */
static uint32_t g_frames, g_fps = FPS;
static bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }
static bool modem, dead, open_, raw;            /* a modem is chosen; the adapter has no power; the link; its lines as set by `says` */
static const char* says;
static char sent[4000];
static int closes, knocks;
static uint32_t dead_at, back_at, stop_at;      /* fields: power lost; power back; its progress stands still */
static uint8_t up_to, fails_with;               /* the percent it gets to; the reason it gives then */
static bool refuses, hangs, stays;              /* AT%U=R: comes back with the old version; never comes back; takes its time */
static uint32_t began, restarted;
static char ver[20];

static int p2bus_on(void) { return !modem && open_; }
static void link_close(void) { open_ = false; closes++; }
static bool upd_open(void) { knocks++; return open_ = !dead; }
static int saturn_io_write_raw(const uint8_t* b, int n)
{
    if (strlen(sent) + (size_t)n < sizeof(sent)) strncat(sent, (const char*)b, (size_t)n);
    for (int i = 0; i < n && !dead && open_; i++) ad_rx(g_frames * 1000u / FPS, b[i]);
    return n;
}
static int saturn_io_read_raw(uint8_t* b, int n)
{
    (void)n;
    if (dead || !open_) return 0;
    if (raw) {
        if (!says || !strchr(sent, '\r')) return 0;
        if (!*says) { says = 0; return 0; }
        *b = (uint8_t)*says++;
        return 1;
    }
    return ad_take(b);
}
static void nlc_drain(void) { uint8_t c; if (!raw) while (saturn_io_read_raw(&c, 1) > 0) {} }

/* the adapter's network side, a field at a time (aw_offer.h) */
static void adapter(void)
{
#ifndef OLD
    if (g_frames == dead_at) dead = true;
    if (g_frames == back_at) { dead = false; ad_init(); }
    if (dead) return;
    if (M.upd_ask == 1) { M.upd_ask = 0; M.upd = RUNS; M.upd_n = 0; began = g_frames; }
    if (M.upd_ask == 2 && !restarted) restarted = g_frames;
    if (restarted && g_frames == restarted + (stays ? 150u : 30u)) { dead = true; back_at = hangs ? NEVER : g_frames + 8u * FPS; }
    if (restarted && !dead && g_frames >= back_at && refuses) { M.upd = READY; strcpy(M.upd_ver, ver); }
    if (M.upd == RUNS && !before(began + 30u) && (stop_at == NEVER || before(stop_at))) {
        began = g_frames;
        if (M.upd_n < up_to) M.upd_n++;
        else if (fails_with) { M.upd = FAILED; M.upd_n = fails_with; }
        else if (up_to == 99) { M.upd = DONE; strcpy(M.upd_ver, ver); }
    }
#endif
}

static struct { uint32_t at; unsigned b; } press[8];     /* fields after the box came up */
static int n_press;
static unsigned pressed_by_now;
static void tick_quiet(void)
{
    g_frames++;
    if (g_frames == 60u * 60u * FPS) {          /* a box nobody answers waits for ever: an hour is no play of these */
        printf("%s: still in the box after an hour\ntest_update: %d checks, %d failed\n", name, checks, fails + 1);
        exit(1);
    }
    adapter();
}

/* ---- the screen ---- */
static struct { char text[80], hint[40]; int bar, kind; uint32_t at; } card[300];
static int n_card, cards_open, bar_now;
static uint32_t box_at;
static void d_begin(void* u) { IGNORE(u); cards_open++; bar_now = -1; }
static void d_end(void* u) { IGNORE(u); cards_open--; }
static void screen_bar(int p) { CHECK(cards_open == 1, "the bar outside a card"); bar_now = p; }
static void d_card(void* u, const panel_card_t* c)
{
    IGNORE(u);
    if (n_card == 300) return;
    if (!n_card) box_at = g_frames;
    snprintf(card[n_card].text, 80, "%s", c->status);
    snprintf(card[n_card].hint, 40, "%s", c->hint ? c->hint : "");
    card[n_card].bar = bar_now;
    card[n_card].kind = c->kind;
    card[n_card++].at = g_frames;
}
static const panel_draw_t ops = { .begin = d_begin, .card = d_card, .end = d_end };

#include "p2upd.h"
#include "aether/updbox.h"

static unsigned pressed(void)
{
    unsigned b = 0;
    for (int i = 0; i < n_press; i++) if (press[i].at + box_at == g_frames) b |= press[i].b;
    pressed_by_now |= b;
    return b;
}

#define GOES  "Updating the adapter. Don't switch off."
#define SORRY "The update didn't work. Going online with the current version."
#define AGAIN "Restarting the adapter"

static void fresh(const char* what)             /* power on, a program loaded */
{
    name = what;
    memset(&g_upd, 0, sizeof(g_upd));
    ad_init();
    modem = dead = raw = refuses = hangs = stays = false;
    dead_at = back_at = stop_at = NEVER;
    up_to = 99, fails_with = 0;
    began = restarted = 0;
    n_press = 0;
    strcpy(ver, "0.1.1");
    g_frames = 1000;
}
static void has(int st, int n)
{
#ifndef OLD
    M.upd = (uint8_t)st; M.upd_n = (uint8_t)n; strcpy(M.upd_ver, ver);
#else
    (void)st; (void)n;
#endif
}
static void at(uint32_t f, unsigned b) { press[n_press].at = f; press[n_press++].b = b; }
static uint32_t offered(void)                   /* the fields until the call is made */
{
    uint32_t t = g_frames;
    open_ = true;
    sent[0] = '\0';
    closes = knocks = n_card = 0;
    upd_box(&ops, pressed);
    CHECK(!cards_open, "a card left open");
    return g_frames - t;
}
static bool saw(const char* t) { for (int i = 0; i < n_card; i++) if (!strcmp(card[i].text, t)) return true; return false; }
static bool last(const char* t) { return n_card && !strcmp(card[n_card - 1].text, t); }
static uint32_t stood(uint32_t end) { return end - card[n_card - 1].at; }

#ifndef OLD
/* power or WiFi lost in the middle: what the player reads, then the call */
static void test_lost(void)
{
    uint32_t t;
    fresh("WiFi gone at 40 %");
    has(READY, 0); at(30, PANEL_A);
    stop_at = g_frames + 1230;                  /* half a second a percent */
    t = offered();
    CHECK(last(SORRY) && stood(g_frames) >= 3 * FPS && stood(g_frames) <= 5 * FPS, "'%s' for %u fields", n_card ? card[n_card - 1].text : "", n_card ? (unsigned)stood(g_frames) : 0);
    CHECK(n_card > 3 && !strcmp(card[n_card - 2].text, GOES) && card[n_card - 2].bar >= 35 && card[n_card - 2].bar <= 41, "the bar stood at %d", n_card > 3 ? card[n_card - 2].bar : -1);
    CHECK(card[n_card - 1].at - card[n_card - 2].at >= 60 * FPS - 60 && card[n_card - 1].at - card[n_card - 2].at < 62 * FPS, "said so after %u fields", (unsigned)(card[n_card - 1].at - card[n_card - 2].at));
    CHECK(closes == 1 && !open_ && t < 100 * FPS, "the dial starts from a link let go: %d", closes);
    CHECK(!strstr(sent, "=R"), "restarted: %s", sent);

    fresh("power gone at 40 %, for good");
    has(READY, 0); at(30, PANEL_A);
    dead_at = g_frames + 1230;
    (void)offered();
    CHECK(last(SORRY) && !open_ && n_card > 3 && card[n_card - 1].at - card[n_card - 2].at < 62 * FPS, "a dead adapter: '%s'", n_card ? card[n_card - 1].text : "");

    fresh("power gone at 40 %, back with the old version");
    has(READY, 0); at(30, PANEL_A);
    dead_at = g_frames + 1230, back_at = dead_at + 5 * FPS;
    (void)offered();
    CHECK(last(SORRY) && !open_ && card[n_card - 1].at < back_at + 2 * FPS, "said %d fields after it was back", (int)(card[n_card - 1].at - back_at));
    CHECK(!g_upd.restart && g_upd.shown, "offered again");
    open_ = true, sent[0] = '\0', n_card = 0;
    has(READY, 0);
    CHECK(offered() == 0 && !sent[0] && !n_card, "the same program asks again");

    for (int why = 1; why < 100; why += 49) {
        fresh("it says why it failed");
        has(READY, 0); at(30, PANEL_A);
        up_to = 12, fails_with = (uint8_t)why;
        (void)offered();
        CHECK(last(SORRY) && !open_ && g_frames < 1000 + 20 * FPS, "%d: '%s' at %u", why, n_card ? card[n_card - 1].text : "", (unsigned)g_frames);
    }
}

static void test_update(void)
{
    static const char* const v[] = { "0.1.1", "0", "10.20.30.405.60" };
    for (int i = 0; i < 3; i++) {
        char want[60];
        fresh("the whole way");
        strcpy(ver, v[i]);
        has(READY, 0); at(200, PANEL_A);
        stays = i == 1;
        (void)offered();
        snprintf(want, sizeof(want), "Adapter update %s is ready.", v[i]);
        CHECK(n_card && !strcmp(card[0].text, want) && !strcmp(card[0].hint, "A: Update now   B: Later") && card[0].bar == -1 && card[0].kind == PANEL_CARD_MESSAGE, "'%s' '%s'", card[0].text, card[0].hint);
        CHECK(card[0].at <= 1002 && card[1].at - card[0].at >= 200 && card[1].at - card[0].at < 220, "the box at %u, the bar %u later", (unsigned)card[0].at, (unsigned)(card[1].at - card[0].at));
        int up = 1;
        for (int k = 1; k < n_card - 1; k++) up &= !strcmp(card[k].text, GOES) && !card[k].hint[0] && card[k].bar >= (k > 1 ? card[k - 1].bar + 1 : 0) && card[k].bar < 100;
        CHECK(up && n_card > 40, "the bar, %d cards", n_card);
        CHECK(last(AGAIN) && card[n_card - 1].kind == PANEL_CARD_BUSY && card[n_card - 1].bar == -1, "'%s'", card[n_card - 1].text);
        CHECK(!saw(SORRY) && open_ && g_frames - back_at < FPS, "called %d fields after it was back", (int)(g_frames - back_at));
        CHECK(strstr(sent, "AT%U?\rAT%U=1\rAT%U?\r") == sent && strstr(sent, "AT%U=R\rAT%U?\r") && !strstr(sent, "=L"), "sent %.60s", sent);
        if (!stays) CHECK(!strcmp(strstr(sent, "=R"), "=R\rAT%U?\r"), "after the restart: %s", strstr(sent, "=R"));
    }
    fresh("installed already");
    has(DONE, 0); at(30, PANEL_A);
    (void)offered();
    CHECK(!strcmp(card[0].text, "Adapter update 0.1.1 is ready.") && !strcmp(card[0].hint, "A: Restart now   B: Later") && n_card == 2 && last(AGAIN), "'%s' '%s', %d cards", card[0].text, card[0].hint, n_card);
    CHECK(!strcmp(sent, "AT%U?\rAT%U=R\rAT%U?\r"), "sent %s", sent);

    fresh("not back");
    has(DONE, 0); at(30, PANEL_A);
    hangs = true;
    (void)offered();
    CHECK(last(SORRY) && card[2].at - card[1].at >= 59 * FPS && card[2].at - card[1].at <= 61 * FPS && !open_, "'%s'", card[n_card - 1].text);

    fresh("back with the old version");
    has(DONE, 0); at(30, PANEL_A);
    refuses = true;
    (void)offered();
    CHECK(last(SORRY) && card[2].at - card[1].at < 12 * FPS && !open_, "'%s'", card[n_card - 1].text);
}

static void test_later(void)
{
    static const unsigned no[] = { PANEL_B, PANEL_B | PANEL_QUIT };
    for (int i = 0; i < 2; i++) for (int st = READY; st <= DONE; st += 2) {
        fresh("Later");
        has(st, 0); at(100, no[i]);
        uint32_t t = offered();
        CHECK(n_card == 1 && t < 110 && open_ && !closes, "%d cards, %u fields", n_card, (unsigned)t);
        CHECK(!strcmp(sent, "AT%U?\rAT%U=L\r"), "sent %s", sent);
        CHECK(offered() == 0 && !sent[0] && !n_card, "asked again");
        memset(&g_upd, 0, sizeof(g_upd));       /* the next program */
        CHECK(offered() <= 2 && !strcmp(sent, "AT%U?\r") && !n_card, "the next program asks the player again");
    }
    fresh("nobody presses");
    has(READY, 0); at(3000, PANEL_B); at(2000, PANEL_START); at(1500, PANEL_C); at(1000, PANEL_UP);
    CHECK(offered() >= 3000 && n_card == 1 && !strstr(sent, "=1"), "%d cards, sent %s", n_card, sent);

    fresh("A+B+C+Start, A first");
    has(READY, 0); at(50, PANEL_A); at(52, PANEL_START | PANEL_C); at(54, PANEL_B | PANEL_QUIT);
    (void)offered();
    CHECK(!strstr(sent, "=1") && strstr(sent, "=L"), "sent %s", sent);

    fresh("a press for the page before it");
    has(READY, 0); at(1, PANEL_A); at(60, PANEL_B);
    (void)offered();
    CHECK(!strstr(sent, "=1") && strstr(sent, "=L"), "sent %s", sent);
}

static void test_nothing(void)
{
    static const struct { int st, n; } t[] = { { NONE, 0 }, { RUNS, 0 }, { RUNS, 55 }, { FAILED, 7 } };
    for (int i = 0; i < 4; i++) {
        fresh("nothing to offer");
        has(t[i].st, t[i].n); at(5, PANEL_A);
        CHECK(offered() <= 2 && !n_card && !strcmp(sent, "AT%U?\r") && open_ && !closes, "%d: %d cards, sent %s", t[i].st, n_card, sent);
    }
    fresh("it changed its mind");
    has(READY, 0); at(60, PANEL_A);
    dead_at = NEVER;
    raw = true;
    says = "\r\n%U:1,0.1.1\r\nOK\r\n\r\nERROR\r\n";
    (void)offered();
    CHECK(last(SORRY) && !strcmp(sent, "AT%U?\rAT%U=1\r"), "'%s' sent %s", n_card ? card[n_card - 1].text : "", sent);
}
#endif

static void test_words(void)
{   /* the text of an answer; none of these is an offer, and none waits longer than 0.3 s */
    static const struct { const char* s; uint32_t most; } t[] = {
        { "\r\nOK\r\n", 2 }, { "AT%U?\r\r\nOK\r\n", 2 }, { "\r\nERROR\r\n", 2 }, { "", 19 }, { "\r\n%U:1,0.1.1\r\n", 19 },
        { "\r\n%U:1\r\nOK\r\n", 2 }, { "\r\n%U:1,\r\nOK\r\n", 2 }, { "\r\n%U:1,0.1.1x\r\nOK\r\n", 2 }, { "\r\n%U:1,1234567890123456\r\nOK\r\n", 2 },
        { "\r\n%U:9,1\r\nOK\r\n", 2 }, { "\r\n%U:5,1\r\nOK\r\n", 2 }, { "\r\nX%U:1,0.1.1\r\nOK\r\n", 2 }, { "\r\n%U:1,0.1.1 OK\r\n", 19 },
        { "\r\nNO CARRIER\r\nOK\r\n", 2 }, { "\r\n%U:4,300\r\nOK\r\n", 2 }, { "\r\n%U:2,\r\nOK\r\n", 2 } };
    for (unsigned i = 0; i < sizeof(t) / sizeof(t[0]); i++) {
        fresh("words");
        raw = true;
        says = t[i].s;
        uint32_t f = offered();
        CHECK(!n_card && f <= t[i].most && open_, "%u: %d cards, %u fields", i, n_card, (unsigned)f);
    }
    fresh("a real modem");
    modem = true;
    has(READY, 0);
    CHECK(offered() == 0 && !sent[0] && !n_card && !closes, "a modem was asked: %s", sent);
}

#ifdef OLD
static void test_old(void)
{
    fresh("an adapter from before the offer");
    CHECK(offered() <= 2 && !n_card && !strcmp(sent, "AT%U?\r") && open_ && !closes, "%d cards, sent %s", n_card, sent);
}
#endif

int main(void)
{
#ifndef OLD
    test_lost();
    test_update();
    test_later();
    test_nothing();
#else
    IGNORE(began + restarted + stop_at + up_to + fails_with + refuses + hangs + stays);
    IGNORE(saw("") || last("") || stood(0));
    at(0, 0);
    test_old();
#endif
    test_words();
#ifdef ADAPTER
    printf("test_update with the adapter's own code: %d checks, %d failed\n", checks, fails);
#else
    printf("test_update: %d checks, %d failed\n", checks, fails);
#endif
    return fails != 0;
}
