/* adapter/tool.h against an adapter: every line of the command table, what the player reads for it, and what goes wrong on the way.
 * ADAPTER: the adapter's own command code in place of the stand-in here. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define FPS 60u
static int checks, fails;
static const char* name = "";
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d %s: ", __FILE__, __LINE__, name); printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- the console ---- */
static uint32_t g_frames, g_fps = FPS;
static bool before(uint32_t t) { return (int32_t)(g_frames - t) < 0; }
static bool link_up;                            /* tool.h has the adapter open */
static int opens;

/* ---- the adapter ---- */
enum { U_NONE, U_READY, U_RUNS, U_DONE, U_FAILED };
static struct {
    bool power, bluetooth, old, mute, none;     /* it runs BlueRetro; before AT%I?; its answers get lost; nothing in port 2 */
    const char *board, *lay, *ver, *head;       /* head: another %B: head */
    int wifi, upd, upd_n, state, kind_d, prep, prep_n, fails_at;
    bool call, still, dies, stays_old, never;   /* in a call; no progress; no power at 40; an update that does not take; not back */
    uint32_t tick, down_at, up_at;
    int restart;                                /* 1: Aether anew, 2: BlueRetro */
    bool going, refused, drops;                 /* from AT%B=R's OK on it answers no AT%I and no AT%B line; that was refused; AT%B=<i> gets OK and is forgotten */
    uint32_t go, refuse_at;                     /* fields from that OK to the restart; to a refusal instead */
    char line[80], out[1024], sent[4000];
    int back_upd, joins, falls;                 /* after an update that doesn't take: AT%U?'s state, -1 no line; s until the new one is on the WiFi; s until it gives up */
    bool no_u;                                  /* AT%U? gets OK alone */
    uint32_t joins_at, falls_at;
    int n, in, at, writes;                      /* writes: things begun that write */
} A;

static void put(const char* s) { while (*s && A.in < (int)sizeof(A.out) - 1) A.out[A.in++] = *s++; }
static void on(void)
{
    memset(&A, 0, sizeof(A));
    A.power = true;
    A.board = "hw1"; A.lay = "B"; A.ver = "0.1.1"; A.wifi = 2;
    A.prep = -1;
    A.go = 2u * FPS;
}
static void ad_line(void)
{
    char w[64];
    if ((A.old && strncmp(A.line, "AT%U", 4)) || (A.no_u && !strcmp(A.line, "AT%U?"))) { put("\r\nOK\r\n"); return; }
    if (A.going && (!strncmp(A.line, "AT%I", 4) || !strncmp(A.line, "AT%B", 4))) return;
    if (!strcmp(A.line, "AT%I?")) {
        snprintf(w, sizeof(w), "\r\n%%I:%s,%s,%s,%d\r\n", A.board, A.lay, A.ver, A.wifi);
        put(w);
    } else if (!strcmp(A.line, "AT%U?")) {
        if (A.upd == U_READY || A.upd == U_DONE) snprintf(w, sizeof(w), "\r\n%%U:%d,0.1.2\r\n", A.upd);
        else if (A.upd) snprintf(w, sizeof(w), "\r\n%%U:%d,%d\r\n", A.upd, A.upd_n);
        else strcpy(w, "\r\n%U:0\r\n");
        put(w);
    } else if (!strcmp(A.line, "AT%U=1")) {
        if (A.call || A.upd != U_READY) { put("\r\nERROR\r\n"); return; }
        A.upd = U_RUNS; A.upd_n = 0; A.writes++;
    } else if (!strcmp(A.line, "AT%U=R")) {
        if (A.call || A.upd != U_DONE) { put("\r\nERROR\r\n"); return; }
        A.restart = 1; A.down_at = g_frames + 30u;
    } else if (!strcmp(A.line, "AT%B?")) {
        if (A.head) put(A.head);
        else if (A.state) { snprintf(w, sizeof(w), "\r\n%%B:0,%d\r\n", A.state); put(w); }
        else put("\r\n%B:3,0\r\n%B:1,v25.04,K\r\n%B:12,v1.8.3,D\r\n%B:7,v25.10-beta,D\r\n");
    } else if (!strncmp(A.line, "AT%B=", 5) && A.line[5] != 'R') {
        if (A.call) { put("\r\nERROR\r\n"); return; }
        A.refused = false;
        if (A.drops) A.prep = -1;
        else if (!strcmp(A.line + 5, "1")) A.prep = 100;
        else if (!strcmp(A.line + 5, "12") || !strcmp(A.line + 5, "7")) { A.prep = 0; A.writes++; }
        else { put("\r\nERROR\r\n"); return; }
    } else if (!strcmp(A.line, "AT%BP?")) {
        if (A.refused || (A.fails_at && A.prep >= A.fails_at)) put("\r\n%BP:fail,3\r\n");
        else if (A.prep >= 100) put("\r\n%BP:ready\r\n");
        else { snprintf(w, sizeof(w), "\r\n%%BP:%d\r\n", A.prep < 0 ? 0 : A.prep); put(w); }     /* 0 too when nothing was chosen */
    } else if (!strcmp(A.line, "AT%B=R")) {
        if (A.call || A.prep < 100) { put("\r\nERROR\r\n"); return; }
        A.going = true;
        if (A.refuse_at) A.refuse_at += g_frames;
        else { A.restart = 2; A.down_at = g_frames + A.go; }
    }
    put("\r\nOK\r\n");
}
static void adapter(void)
{
    if (A.joins_at && g_frames == A.joins_at) A.wifi = 2;
    if (A.falls_at && g_frames == A.falls_at) { A.power = false; A.in = A.at = 0; A.ver = "0.1.1"; A.up_at = g_frames + 8u * FPS; }
    if (A.up_at && g_frames == A.up_at) { A.power = true; A.up_at = 0; }
    if (A.going && g_frames == A.refuse_at) { A.going = false; A.refused = true; A.prep = -1; A.refuse_at = 0; }
    if (A.restart && g_frames == A.down_at) {
        A.power = A.going = false;
        A.in = A.at = 0;
        if (A.restart == 1) {
            A.upd = A.stays_old && A.back_upd > 0 ? A.back_upd : U_NONE;
            A.no_u = A.stays_old && A.back_upd < 0;
            if (!A.stays_old) A.ver = "0.1.2";
            A.wifi = 1; A.joins_at = g_frames + (8u + (uint32_t)A.joins) * FPS;
            if (A.falls) A.falls_at = g_frames + (8u + (uint32_t)A.falls) * FPS;
        }
        else if (!A.stays_old) A.bluetooth = true;
        A.prep = -1;
        if (!A.never) A.up_at = g_frames + 8u * FPS;
        A.restart = 0;
    }
    if (!A.power || ++A.tick % 12u || A.still) return;
    if (A.upd == U_RUNS) {
        if (A.fails_at && A.upd_n >= A.fails_at) { A.upd = U_FAILED; A.upd_n = 5; }
        else if (++A.upd_n > 99) { A.upd = U_DONE; }
    }
    if (A.prep >= 0 && A.prep < 100) A.prep++;
    if (A.dies && (A.upd_n == 40 || A.prep == 40)) {        /* the power goes and comes back: what was begun is gone */
        A.dies = false; A.power = false; A.in = A.at = 0; A.upd = A.upd == U_RUNS ? U_READY : A.upd; A.upd_n = 0; A.prep = -1;
        A.up_at = g_frames + 5u * FPS;
    }
}
static bool talks(void) { return A.power && !A.bluetooth && !A.none && !A.mute; }

static bool p2bus_on(void) { return link_up; }
static void link_close(void) { link_up = false; }
static bool seen2;                              /* as main.c's g_port2: the last read of the pads; tool_open() forgets it */
static bool tool_open(void) { opens++; seen2 = false; link_up = talks(); return link_up; }
static bool tool_other(void) { return seen2; }
static int saturn_io_write_raw(const uint8_t* b, int n)
{
    CHECK(link_up, "written with no link");
    if (strlen(A.sent) + (size_t)n < sizeof(A.sent)) strncat(A.sent, (const char*)b, (size_t)n);
    for (int i = 0; i < n && talks(); i++) {
        put((char[]){ (char)b[i], 0 });                      /* its echo */
        if (b[i] != '\r') { if (A.n < 79) A.line[A.n++] = (char)b[i]; continue; }
        A.line[A.n] = '\0';
        A.n = 0;
        ad_line();
    }
    return n;
}
static int saturn_io_read_raw(uint8_t* b, int n)
{
    (void)n;
    if (!link_up || !talks() || A.at == A.in) { if (A.at == A.in) A.at = A.in = 0; return 0; }
    *b = (uint8_t)A.out[A.at++];
    return 1;
}
static void nlc_drain(void) { A.at = A.in = 0; }

#include "../tool.h"

static tool_page_t P;
static int last_bar, bars;
static void field(unsigned k)
{
    g_frames++;
    seen2 = !link_up && A.power && A.bluetooth;
    adapter();
    (void)tool_step(k);
    tool_page(&P);
    if (P.bar >= 0) { CHECK(P.bar >= last_bar, "the bar went back from %d to %d", last_bar, P.bar); bars += P.bar != last_bar; last_bar = P.bar; }
    if (P.text) CHECK(strlen(P.text) <= 103, "too long: %s", P.text);
    for (int i = 0; i < P.rows; i++) CHECK(strlen(P.row[i]) <= 31, "too wide: %s", P.row[i]);
}
static void run(uint32_t f) { while (f--) field(0); }
static bool until(int page, uint32_t s) { for (uint32_t f = s * FPS; f--; field(0)) if (T.page == page) return true; return T.page == page; }
static bool reads(const char* t) { return P.text && strstr(P.text, t); }
static void start(const char* n) { name = n; g_frames += 1000; last_bar = -1; bars = 0; link_up = false; on(); }
static void up(void) { tool_find(); CHECK(until(TP_MAIN, 5), "the main page never came (page %d)", T.page); run(120); }
static void pick(int row) { while (T.cur != row) field(TK_DOWN); field(TK_YES); run(1); }
static bool sent(const char* s) { return strstr(A.sent, s) != 0; }

int main(void)
{
    start("the main page"); up();
    CHECK(!strcmp(P.head[0], "Aether firmware 0.1.1"), "%s", P.head[0]);
    CHECK(!strcmp(P.head[1], "WiFi: joined"), "%s", P.head[1]);
    CHECK(P.rows == 3 && !strcmp(P.row[2], "Put BlueRetro back") && !P.note[0][0], "%d rows, %s", P.rows, P.note[0]);
    CHECK(sent("AT%I?\r") && sent("AT%U?\r") && sent("AT%B?\r"), "not asked: %s", A.sent);
    CHECK(!A.writes, "it began something");
    A.wifi = 0; run(200); CHECK(!strcmp(P.head[1], "WiFi: not set up"), "%s", P.head[1]);
    A.wifi = 1; run(200); CHECK(!strcmp(P.head[1], "WiFi: joining..."), "%s", P.head[1]);
    A.wifi = 3; run(200); CHECK(!strcmp(P.head[1], "WiFi: couldn't join"), "%s", P.head[1]);
    A.mute = true; run(12 * FPS); CHECK(T.page == TP_NONE && reads("No adapter found"), "lost: page %d", T.page);
    A.mute = false; run(2 * FPS); CHECK(T.page == TP_MAIN, "not found again: page %d", T.page);
    field(TK_NO); CHECK(T.leave, "B does not leave");

    start("nothing in port 2"); A.none = true; tool_find();
    CHECK(until(TP_NONE, 5) && reads("Plug the Aether WiFi adapter into controller port 2"), "page %d", T.page);
    CHECK(!A.sent[0], "sent %s", A.sent);
    start("BlueRetro in port 2"); A.bluetooth = true; tool_find();
    CHECK(until(TP_OTHER, 5) && reads("Bluetooth tool"), "page %d", T.page);
    CHECK(!A.sent[0], "sent %s", A.sent);

    start("old firmware"); A.old = true; up();
    CHECK(!strcmp(P.head[0], "Aether firmware (older)"), "%s", P.head[0]);
    CHECK(P.rows == 2 && strstr(P.note[1], "go back to BlueRetro."), "%d rows, %s", P.rows, P.note[1]);
    A.upd = U_READY; run(200); pick(0);
    CHECK(T.page == TP_OFFER, "an old one is not offered its update: %d", T.page);

    start("no update"); up(); pick(0); CHECK(reads("No new version found"), "%s", P.text ? P.text : "");
    start("no WiFi"); A.wifi = 0; up(); pick(0); CHECK(reads("Aether-Setup"), "%s", P.text ? P.text : "");
    field(TK_NO); CHECK(T.page == TP_MAIN, "B: page %d", T.page);
    pick(1); CHECK(reads("Aether-Setup"), "the help row");

    start("the update"); A.upd = U_READY; up();
    CHECK(strstr(P.row[0], "(new)") != 0, "%s", P.row[0]);
    pick(0); CHECK(reads("0.1.2 is ready"), "%s", P.text ? P.text : "");
    CHECK(!sent("AT%U=1"), "begun before the player said so");
    field(TK_NO); CHECK(T.page == TP_MAIN && !A.writes, "B begins it");
    run(60); pick(0); field(TK_YES); run(2);
    CHECK(sent("AT%U=1\r") && T.page == TP_GOES && reads("Don't switch off"), "page %d", T.page);
    CHECK(!tool_may_leave(), "A+B+C+Start leaves in the middle");
    field(TK_NO); run(5); CHECK(T.page == TP_GOES, "B stops it");
    CHECK(until(TP_AWAY, 40), "never done: %d", T.page);
    CHECK(bars > 20 && sent("AT%U=R\r"), "%d steps of the bar", bars);
    CHECK(until(TP_TEXT, 60) && reads("up to date"), "%s", P.text ? P.text : "");
    CHECK(g_frames - A.joins_at >= 24 * FPS, "it may still fall back: %u s after it joined", (unsigned)((g_frames - A.joins_at) / FPS));
    CHECK(A.writes == 1, "%d installs", A.writes);
    start("installed already"); A.upd = U_DONE; up(); pick(0);
    CHECK(T.page == TP_RESTART && !sent("AT%U=R"), "page %d", T.page);
    field(TK_YES); CHECK(until(TP_TEXT, 60) && reads("up to date") && !A.writes, "page %d", T.page);

    static const struct { const char* n; int fails_at; bool still, dies, stays, never, call; uint32_t least, most; const char* text; } bad[] = {
        { "the update fails",        30, 0, 0, 0, 0, 0,  0, 20, "The update didn't work" },
        { "no progress",              0, 1, 0, 0, 0, 0, 58, 65, "The update didn't work" },
        { "power lost at 40",         0, 0, 1, 0, 0, 0,  0, 25, "The update didn't work" },
        { "the old version is back",  0, 0, 0, 1, 0, 0,  0, 45, "The update didn't work" },
        { "it never comes back",      0, 0, 0, 0, 1, 0, 70, 90, "The update didn't work" },
        { "refused",                  0, 0, 0, 0, 0, 1,  0,  2, "can't do that now" },
    };
    for (unsigned i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
        start(bad[i].n); A.upd = U_READY; up();
        A.fails_at = bad[i].fails_at; A.still = bad[i].still; A.dies = bad[i].dies; A.stays_old = bad[i].stays; A.never = bad[i].never;
        A.call = bad[i].call; A.back_upd = U_READY;
        pick(0); field(TK_YES);
        uint32_t from = g_frames;
        CHECK(until(TP_TEXT, 200) && reads(bad[i].text), "page %d: %s", T.page, P.text ? P.text : "");
        from = (g_frames - from) / FPS;
        CHECK(from >= bad[i].least && from <= bad[i].most, "after %u s", from);
        A.never = false; A.power = true; field(TK_NO); CHECK(until(TP_MAIN, 6), "no way on: page %d", T.page);
    }
    /* what the adapter that restarted says: only the new version, and only once it can't fall back any more, is a success */
    static const struct { const char* n; bool stays; int upd, joins, falls; uint32_t least, most; const char* text; } after[] = {
        { "the old one, looked already",     1, U_READY,  2,  0,  8, 20, "The update didn't work" },
        { "the old one, not looked yet",     1, U_NONE,   2,  0,  8, 20, "The update didn't work" },
        { "the old one, no %U line",         1, -1,       2,  0,  8, 20, "The update didn't work" },
        { "the old one, its look failed",    1, U_FAILED, 2,  0,  8, 20, "The update didn't work" },
        { "the new one gives up after 10 s", 0, 0,        2, 10, 24, 40, "The update didn't work" },
        { "the new one gives up after 22 s", 0, 0,        2, 22, 36, 50, "The update didn't work" },
        { "on the WiFi after 70 s",          0, 0,       70,  0, 95, 125, "up to date" },
        { "never on the WiFi",               0, 0,      999,  0, 90, 110, "switch off now, the old version comes back" },
    };
    for (unsigned i = 0; i < sizeof(after) / sizeof(after[0]); i++) {
        start(after[i].n); A.upd = U_DONE; up();
        A.stays_old = after[i].stays; A.back_upd = after[i].upd; A.joins = after[i].joins; A.falls = after[i].falls;
        pick(0); field(TK_YES);
        uint32_t from = g_frames;
        CHECK(until(TP_TEXT, 200) && reads(after[i].text), "page %d: %s", T.page, P.text ? P.text : "");
        from = (g_frames - from) / FPS;
        CHECK(from >= after[i].least && from <= after[i].most, "after %u s", from);
        field(TK_NO); CHECK(until(TP_MAIN, 6), "no way on: page %d", T.page);
    }
    start("answers get lost while the new one is looked at"); A.upd = U_DONE; up(); A.joins = 2; pick(0); field(TK_YES);
    for (uint32_t f = 0; f < 60u * FPS && T.page != TP_TEXT; f++) { A.mute = f > 14u * FPS && f % 400u < 40u; field(0); }
    A.mute = false; CHECK(T.page == TP_TEXT && reads("up to date"), "page %d: %s", T.page, P.text ? P.text : "");
    start("the link is lost for good"); A.upd = U_READY; up(); pick(0); field(TK_YES); run(300); A.mute = true;
    CHECK(until(TP_TEXT, 70) && reads("The update didn't work"), "page %d", T.page);

    start("BlueRetro's list"); up(); pick(2);
    CHECK(T.page == TP_BACK && P.rows == 3, "page %d, %d rows", T.page, P.rows);
    CHECK(!strcmp(P.row[0], "v25.04 (your original)") && !strcmp(P.row[1], "v1.8.3 (download)") && !strcmp(P.row[2], "v25.10-beta (download)"),
          "%s / %s / %s", P.row[0], P.row[1], P.row[2]);
    pick(1);
    CHECK(T.page == TP_WARN && T.cur == 0 && strstr(P.head[0], "no WiFi"), "page %d row %d", T.page, T.cur);
    CHECK(!sent("AT%B="), "begun before the yes");
    field(TK_YES); CHECK(T.page == TP_BACK && !sent("AT%B="), "the row it opens on is a yes");
    pick(1); field(TK_NO); CHECK(T.page == TP_BACK && !sent("AT%B="), "B is a yes");
    pick(1); pick(1);
    CHECK(sent("AT%B=12\r"), "%s", A.sent);
    CHECK(T.page == TP_GOES && !tool_may_leave() && reads("Don't switch off"), "page %d", T.page);
    CHECK(until(TP_AWAY, 40) && sent("AT%B=R\r") && bars > 20, "page %d", T.page);
    CHECK(until(TP_TEXT, 20) && reads("BlueRetro is back"), "page %d: %s", T.page, P.text ? P.text : "");
    CHECK(!sent("AT%U=1"), "an update was begun");
    start("the original"); up(); pick(2); pick(0); pick(1);
    CHECK(until(TP_TEXT, 25) && reads("BlueRetro is back") && sent("AT%B=1\r") && !A.writes, "page %d", T.page);

    static const uint32_t gaps[] = { 1, 2, 7 };  /* s; 7: as long as it can take */
    for (unsigned i = 0; i < 3; i++) {
        start("silent until it restarts"); A.go = gaps[i] * FPS; up(); pick(2); pick(0); pick(1);
        CHECK(until(TP_AWAY, 5) && A.going, "page %d", T.page);
        uint32_t at = g_frames;
        int asked = opens;
        while (A.going && T.page == TP_AWAY) field(0);
        CHECK(!A.going && reads("Don't switch off") && !tool_may_leave(), "page %d after %u fields: %s", T.page, g_frames - at, P.text ? P.text : "");
        CHECK(!i || opens > asked, "never asked in the silence");
        CHECK(until(TP_TEXT, 20) && reads("BlueRetro is back"), "page %d: %s", T.page, P.text ? P.text : "");
    }
    start("refused after its OK"); A.refuse_at = 3u * FPS / 2u; up(); pick(2); pick(0); pick(1);
    CHECK(until(TP_AWAY, 5) && A.going, "page %d", T.page);
    while (A.going && T.page == TP_AWAY) field(0);
    CHECK(A.refused && T.page == TP_AWAY, "page %d before the refusal", T.page);
    CHECK(until(TP_TEXT, 4) && reads("Going back to BlueRetro didn't work. Aether stays"), "page %d: %s", T.page, P.text ? P.text : "");
    CHECK(A.power && !A.bluetooth && !A.restart && !A.writes, "something was begun");
    A.in = A.at = 0; memset(A.out, 0, sizeof(A.out)); strcpy(A.line, "AT%BP?"); ad_line();
    CHECK(strstr(A.out, "%BP:fail,"), "the next answer: %s", A.out);
    A.in = A.at = 0;
    field(TK_NO);
    bool main_page = until(TP_MAIN, 5);
    CHECK(main_page, "page %d", T.page);
    if (main_page) {
        run(120); pick(2); pick(0); pick(1);
        CHECK(until(TP_TEXT, 25) && reads("BlueRetro is back"), "a second try: page %d: %s", T.page, P.text ? P.text : "");
    }
    start("its OK, and nothing was chosen"); A.drops = true; up(); pick(2); pick(0); pick(1); run(50u * FPS);
    CHECK(T.page == TP_GOES, "page %d: %s", T.page, P.text ? P.text : "");
    CHECK(until(TP_TEXT, 15) && reads("Going back to BlueRetro didn't work") && !sent("AT%B=R") && !A.writes, "page %d: %s", T.page, P.text ? P.text : "");

    static const struct { const char* n; int fails_at; bool still, dies, stays, never, call; uint32_t least, most; const char* text; } worse[] = {
        { "the download fails",       30, 0, 0, 0, 0, 0,  0, 20, "Going back to BlueRetro didn't work" },
        { "no download",               0, 1, 0, 0, 0, 0, 58, 65, "Going back to BlueRetro didn't work" },
        { "power lost at 40, back",    0, 0, 1, 0, 0, 0,  0, 25, "Going back to BlueRetro didn't work" },
        { "Aether is still there",     0, 0, 0, 1, 0, 0,  0, 45, "Going back to BlueRetro didn't work" },
        { "nothing comes back",        0, 0, 0, 0, 1, 0, 70, 90, "doesn't answer. Switch the Saturn off and on" },
        { "refused, back",             0, 0, 0, 0, 0, 1,  0,  2, "can't do that now" },
    };
    for (unsigned i = 0; i < sizeof(worse) / sizeof(worse[0]); i++) {
        start(worse[i].n); up();
        A.fails_at = worse[i].fails_at; A.still = worse[i].still; A.dies = worse[i].dies; A.stays_old = worse[i].stays;
        A.never = worse[i].never; A.call = worse[i].call;
        pick(2); pick(1); pick(1);
        uint32_t from = g_frames;
        CHECK(until(TP_TEXT, 200) && reads(worse[i].text), "page %d: %s", T.page, P.text ? P.text : "");
        from = (g_frames - from) / FPS;
        CHECK(from >= worse[i].least && from <= worse[i].most, "after %u s", from);
    }

    /* the row only when the adapter says that it can; else where it is done instead. note 0: the row is there, and text is what a press says */
    static const struct { const char *n, *board, *lay, *head; int state, wifi; const char *note, *text; } no[] = {
        { "by cable",             "hw1", "C", 0, 2, 2, "USB cable", 0 },
        { "by cable, a list",     "hw1", "C", 0, 0, 2, "USB cable", 0 },
        { "beside, locked",       "hw1", "B", 0, 2, 2, "Card Manager", 0 },
        { "layout unknown",       "hw1", "?", 0, 0, 2, "go back to BlueRetro.", 0 },
        { "layout unknown, locked", "hw1", "?", 0, 2, 2, "go back to BlueRetro.", 0 },
        { "a layout to come",     "hw1", "D", 0, 0, 2, "go back to BlueRetro.", 0 },
        { "board unknown",        "hw2", "B", 0, 0, 2, "go back to BlueRetro.", 0 },
        { "an empty list",        "hw1", "B", "\r\n%B:0,0\r\n", 0, 2, "Card Manager", 0 },
        { "no list to be had, no original", "hw1", "B", "\r\n%B:0,3\r\n", 0, 2, "Card Manager", 0 },
        { "a list of nonsense",   "hw1", "B", "\r\n%B:2,0\r\n%B:1,v 1,K\r\n%B:2,v1.8.3,X\r\n%B:3,0123456789012345,D\r\n%B:,v1,D\r\n", 0, 2, "Card Manager", 0 },
        { "a wrong head",         "hw1", "B", "\r\n%B:1,9\r\n%B:1,v1.8.3,D\r\n", 0, 2, "Card Manager", 0 },
        { "not looked up yet",    "hw1", "B", 0, 1, 2, 0, "still looking up" },
        { "not looked up, no WiFi", "hw1", "B", 0, 1, 0, 0, "Aether-Setup" },
    };
    for (unsigned i = 0; i < sizeof(no) / sizeof(no[0]); i++) {
        start(no[i].n); A.board = no[i].board; A.lay = no[i].lay; A.head = no[i].head; A.state = no[i].state; A.wifi = no[i].wifi;
        up();
        if (no[i].note) {
            CHECK(P.rows == 2 && strstr(P.note[1], no[i].note), "%d rows, %s", P.rows, P.note[1]);
            for (int k = 0; k < 2; k++) CHECK(!strstr(P.row[k], "BlueRetro"), "row %s", P.row[k]);
            field(TK_DOWN); field(TK_DOWN); CHECK(T.cur == 0, "the cursor stands on row %d", T.cur);
            field(TK_UP); field(TK_YES); run(1); CHECK(T.page == TP_TEXT && reads("Aether-Setup"), "page %d", T.page);
        } else {
            CHECK(P.rows == 3 && !P.note[0][0], "%d rows, %s", P.rows, P.note[0]);
            pick(2); CHECK(T.page == TP_TEXT && reads(no[i].text), "page %d: %s", T.page, P.text ? P.text : "");
        }
        CHECK(!sent("AT%B=") && !A.writes, "something was begun");
    }
    start("no press is lost beside an answer"); up();
    for (int i = 0, at; i < 260; i++) { at = T.cur; field(TK_DOWN); CHECK(T.cur == (at + 1) % 3, "field %d: row %d after %d", i, T.cur, at); field(0); }
    start("it learns the way, and loses it"); A.lay = "?"; A.state = 2; up(); CHECK(P.rows == 2, "%d rows", P.rows);
    A.lay = "B"; A.state = 0; run(300); CHECK(P.rows == 3, "%d rows", P.rows);
    field(TK_UP); CHECK(T.cur == 2, "row %d", T.cur);
    A.state = 2; run(300); CHECK(P.rows == 2 && T.cur < 2, "%d rows, row %d", P.rows, T.cur);
    A.state = 0; run(300); pick(2); CHECK(T.page == TP_BACK, "page %d", T.page);
    A.state = 2; run(300); CHECK(T.page == TP_MAIN, "the list of a way that is gone: page %d", T.page);
    start("the original first, the others later"); A.head = "\r\n%B:1,1\r\n%B:1,v25.04,K\r\n"; A.wifi = 0; up(); pick(2);
    CHECK(P.rows == 1 && reads("") == 0 && !strcmp(P.head[0], "Looking up more versions..."), "%d rows, %s", P.rows, P.head[0]);
    A.head = 0; A.wifi = 2; run(200); CHECK(T.page == TP_BACK && P.rows == 3 && !strcmp(P.head[0], "Which version?"), "%d rows, %s", P.rows, P.head[0]);
    A.head = "\r\n%B:1,3\r\n%B:1,v25.04,K\r\n"; run(200);
    CHECK(P.rows == 1 && !strcmp(P.head[0], "Couldn't get other versions."), "%d rows, %s", P.rows, P.head[0]);
    pick(0); pick(1); CHECK(sent("AT%B=1\r"), "%s", A.sent);
    start("more than the page holds");
    static char many[600] = "\r\n%B:21,0\r\n";
    for (int i = 1; i <= 21; i++) sprintf(many + strlen(many), "%%B:%d,v1.%d,%c\r\n", i, i, i > 1 ? 'D' : 'K');
    A.head = many; up(); pick(2); CHECK(P.rows == TL_LIST && !strcmp(P.row[11], "v1.12 (download)"), "%d rows", P.rows);

    printf("test_tool: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
