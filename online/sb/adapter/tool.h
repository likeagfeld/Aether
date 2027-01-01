/* adapter/tool.h - what the adapter's tool asks the WiFi adapter on controller port 2 and what the player reads (the command table:
 * AT%I?, AT%U?, AT%U=1, AT%U=R, AT%B?, AT%B=<i>, AT%BP?, AT%B=R). The adapter downloads, checks and writes; this only asks and shows.
 * tool_step once a field; tool_page says what is on the screen. The includer has g_frames, g_fps, before, link_close, nlc_drain and
 *   tool_open()    true: the adapter is on port 2 and the link to it is open
 *   tool_other()   true: port 2 has something else, a pad or an adapter that still runs BlueRetro */
#ifndef ADAPTER_TOOL_H
#define ADAPTER_TOOL_H

#define TL_ANSWER(fps)  ((fps) * 3u / 10u)      /* fields for an answer, and for more of it: 0.3 s */
#define TL_STILL_S      60u                     /* no progress, or not back: it failed */
#define TL_JOIN_S       90u                     /* the new version's time to get on the WiFi */
#define TL_GOOD_S       25u                     /* on the WiFi for so long: it has noted itself as good (after 20 s); before, switching off brings the old one back */
#define TL_LIST         12                      /* BlueRetro versions the page holds */
#define TL_LOST         3                       /* answers missed in a row: the adapter is gone */
#define TL_FIND_S       3u                      /* it may still be starting: "no adapter" is not said before */

enum { TK_UP = 1, TK_DOWN = 2, TK_YES = 4, TK_NO = 8 };
/* the pages */
enum { TP_FIND, TP_NONE, TP_OTHER, TP_MAIN, TP_TEXT, TP_OFFER, TP_RESTART, TP_BACK, TP_WARN, TP_GOES, TP_AWAY };
/* what an answer is waited for */
enum { TA_IDLE, TA_INFO, TA_UPDATE, TA_LIST, TA_ORDER, TA_PICK, TA_POLL, TA_RESET, TA_SWITCH, TA_CHECK, TA_VERSION };
enum { TR_WAIT, TR_OK, TR_ERROR, TR_SILENT };
enum { TW_NONE, TW_JOINS, TW_JOINED, TW_FAILED, TW_UNKNOWN };

static struct {
    uint8_t  page, asks, cur, lost, n, best;
    bool     back;                              /* what goes on is the way back to BlueRetro, not an update */
    bool     ran, ready, gone, leave;
    bool     fresh, joined;                     /* the new version answers; and is on the WiFi, since `good` */
    uint32_t good;
    uint32_t late, next, end, since;
    const char* text;
    char     line[48];
    /* AT%I? */
    bool     known, hw1;                        /* it answered; a board BlueRetro can go back on */
    char     layout, version[16];
    uint8_t  wifi;
    /* AT%U? */
    int8_t   upd, upd_n;                        /* -1: no such line */
    char     upd_version[16];
    /* AT%B? */
    int8_t   list;                              /* its state; -1: no such line */
    struct { char version[16]; uint8_t i; char kind; } v[TL_LIST], w[TL_LIST];       /* w: the answer that comes in, v's once it is whole */
    uint8_t  nv, nw, pick;
    int8_t   head;
    bool     heard;                             /* the answer had its line */
    /* AT%BP? */
    int8_t   prep;                              /* percent; -1 none, -2 ready, -3 failed */
} T;

static void tool_send(int asks, const char* line)
{
    nlc_drain();
    saturn_io_write_raw((const uint8_t*)line, (int)strlen(line));
    saturn_io_write_raw((const uint8_t*)"\r", 1);
    T.asks = (uint8_t)asks;
    T.n = 0;
    T.late = g_frames + TL_ANSWER(g_fps);
    T.heard = false;
    T.nw = 0;
    T.head = -1;
}

/* A number of at most three digits, then `end`; -1: none. */
static int tool_number(const char** s, char end)
{
    int v = 0, n = 0;
    while (**s >= '0' && **s <= '9' && n++ < 3) v = v * 10 + *(*s)++ - '0';
    if (!n || **s != end) return -1;
    if (end) ++*s;
    return v;
}

/* A version up to `end`: letters, digits, dots and dashes, at most 15. */
static bool tool_version(const char** s, char end, char out[16])
{
    int n = 0;
    for (; **s && **s != end; ++*s) {
        char c = **s;
        if (n == 15 || !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '.' || c == '-')) return false;
        out[n++] = c;
    }
    out[n] = '\0';
    if (!n || **s != end) return false;
    if (end) ++*s;
    return true;
}

static void tool_line(const char* l)
{
    char ver[16];
    int a, b;
    if (!strncmp(l, "%I:", 3)) {
        bool hw1 = !strncmp(l + 3, "hw1,", 4);
        const char* s = strchr(l, ',');
        char lay;
        if (!s || !(lay = s[1]) || s[2] != ',') return;
        s += 3;
        if (!tool_version(&s, ',', ver) || (a = tool_number(&s, '\0')) < 0) return;
        T.known = true;
        T.hw1 = hw1;
        T.layout = lay;
        T.wifi = (uint8_t)(a > TW_FAILED ? TW_UNKNOWN : a);
        strcpy(T.version, ver);
    } else if (!strncmp(l, "%U:", 3)) {
        const char* s = l + 3;
        if (!strcmp(s, "0")) { T.upd = 0; T.heard = true; return; }
        if ((a = tool_number(&s, ',')) < 1 || a > 4) return;
        if (a == 1 || a == 3) {
            if (!tool_version(&s, '\0', ver)) return;
            strcpy(T.upd_version, ver);
        } else {
            if ((b = tool_number(&s, '\0')) < 0) return;
            T.upd_n = (int8_t)(b > 99 ? 99 : b);
        }
        T.upd = (int8_t)a;
        T.heard = true;
    } else if (!strncmp(l, "%BP:", 4)) {
        const char* s = l + 4;
        if (!strcmp(s, "ready")) T.prep = -2;
        else if (!strncmp(s, "fail,", 5)) T.prep = -3;
        else if ((a = tool_number(&s, '\0')) >= 0) T.prep = (int8_t)(a > 99 ? 99 : a);
        else return;
        T.heard = true;
    } else if (!strncmp(l, "%B:", 3)) {
        const char* s = l + 3;
        if ((a = tool_number(&s, ',')) < 0) return;
        if (!s[0]) return;
        if (s[1] == '\0' && T.head < 0) {                    /* <n>,<state>: the list's head, once an answer */
            if (*s >= '0' && *s <= '3') T.head = (int8_t)(*s - '0');
            return;
        }
        if (T.head < 0 || T.nw == TL_LIST || !tool_version(&s, ',', ver) || (*s != 'K' && *s != 'D') || s[1]) return;
        T.w[T.nw].i = (uint8_t)a;
        T.w[T.nw].kind = *s;
        strcpy(T.w[T.nw++].version, ver);
    }
}

static int tool_answer(void)
{
    uint8_t c;
    while (saturn_io_read_raw(&c, 1) > 0) {
        T.late = g_frames + TL_ANSWER(g_fps);
        if (c != '\r' && c != '\n') {
            if (T.n < sizeof(T.line) - 1) T.line[T.n++] = (char)c;
            continue;
        }
        T.line[T.n] = '\0';
        T.n = 0;
        if (!strcmp(T.line, "OK")) return TR_OK;
        if (!strcmp(T.line, "ERROR")) return TR_ERROR;
        tool_line(T.line);
    }
    return before(T.late) ? TR_WAIT : TR_SILENT;
}

static void tool_turn(int page) { T.page = (uint8_t)page; T.cur = 0; T.since = g_frames; }
static void tool_say(const char* text) { T.text = text; T.asks = TA_IDLE; tool_turn(TP_TEXT); }

/* Can this adapter put BlueRetro back from here? It says so itself: beside BlueRetro (B), and its list is not "locked" (2). Only then is the
 * row there, so the same disc serves a firmware that hasn't learned it and one that has. */
static bool tool_can(void)
{
    return T.known && T.hw1 && T.layout == 'B' && (T.list == 1 || ((T.list == 0 || T.list == 3) && T.nv));
}

static void tool_find(void)
{
    link_close();
    memset(&T, 0, sizeof(T));
    T.wifi = TW_UNKNOWN;
    T.upd = T.list = T.prep = -1;
    T.next = g_frames;
    T.end = g_frames + TL_FIND_S * g_fps;
}

static void tool_still(void) { T.end = g_frames + TL_STILL_S * g_fps; }

static void tool_goes(bool back, int asks, const char* line)
{
    T.back = back;
    T.best = 0;
    T.ran = T.ready = T.gone = false;
    T.lost = 0;
    tool_turn(TP_GOES);
    tool_still();
    tool_send(asks, line);
}

static void tool_away(void)
{
    link_close();
    T.asks = TA_IDLE;
    T.gone = true;
    T.fresh = T.joined = false;
    if (T.page != TP_AWAY) tool_turn(TP_AWAY);
    T.next = g_frames + g_fps;
}

#define TX_NOTHING  "Nothing was changed."
static void tool_failed(void)
{
    link_close();
    tool_say(T.back ? "Going back to BlueRetro didn't work. Aether stays on the adapter."
                    : "The update didn't work. The adapter keeps its version.");
}

static void tool_reset(void)
{
    tool_turn(TP_AWAY);
    tool_still();
    tool_send(T.back ? TA_SWITCH : TA_RESET, T.back ? "AT%B=R" : "AT%U=R");
}

static void tool_progress(int percent)
{
    T.ran = true;
    if (percent > T.best) { T.best = (uint8_t)percent; tool_still(); }
}

/* An answer to a poll of what goes on. */
static void tool_polled(int r)
{
    int v = T.back ? T.prep : T.upd;
    if (r == TR_SILENT) {                                   /* the clock of tool_step ends it; a power cut needs a new link */
        if (++T.lost >= TL_LOST) link_close();
        return;
    }
    if (r == TR_ERROR) { tool_failed(); return; }
    if (T.back) {
        if (v == -2) { tool_reset(); return; }
        if (v < 0 || (T.ran && v < T.best)) { tool_failed(); return; }      /* it failed, or began anew: a restart lost it */
        tool_progress(v);
    } else {
        if (v == 3) { tool_reset(); return; }
        if (v == 4 || v < 0 || (T.ran && v < 2)) { tool_failed(); return; }
        if (v == 2) tool_progress(T.upd_n);
    }
}

static void tool_answered(int asks, int r)
{
    T.asks = TA_IDLE;
    T.next = g_frames + g_fps / 2u;
    if (r != TR_SILENT) {
        T.lost = 0;
        if (!T.heard && (asks == TA_UPDATE || asks == TA_CHECK || (asks == TA_POLL && !T.back))) T.upd = -1;
        if (!T.heard && asks == TA_POLL && T.back) T.prep = -1;
    }
    switch (asks) {
    case TA_INFO:
    case TA_UPDATE:
    case TA_LIST:
        if (r == TR_SILENT && ++T.lost >= TL_LOST) { tool_find(); return; }
        if (r == TR_SILENT) return;
        if (asks == TA_INFO) tool_send(TA_UPDATE, "AT%U?");
        else if (asks == TA_UPDATE) tool_send(TA_LIST, "AT%B?");
        else {
            T.list = T.head;                                /* whole now: a press in the middle of it leaves the last one */
            T.nv = T.nw;
            memcpy(T.v, T.w, sizeof(T.v));
            T.next = g_frames + 2u * g_fps;
            if (T.page == TP_FIND) tool_turn(TP_MAIN);
            if (T.page == TP_BACK && (!tool_can() || T.cur >= T.nv)) tool_turn(TP_MAIN);
            if (T.page == TP_MAIN && T.cur >= 2 + tool_can()) T.cur = 0;
        }
        return;
    case TA_ORDER:
    case TA_PICK:
        if (r == TR_ERROR) tool_say("The adapter can't do that now. " TX_NOTHING);
        return;
    case TA_POLL:
        tool_polled(r);
        return;
    case TA_RESET:
    case TA_SWITCH:
        if (r == TR_ERROR) tool_failed();
        else tool_away();
        return;
    case TA_CHECK:                                          /* it answers again after the restart */
        if (r == TR_SILENT) { if (!T.fresh || ++T.lost >= TL_LOST) tool_away(); return; }
        if (T.back) { tool_failed(); return; }
        if (T.upd == 3) { tool_away(); return; }            /* not down yet */
        T.version[0] = '\0';
        tool_send(TA_VERSION, "AT%I?");
        return;
    case TA_VERSION:                                        /* only the version says which one came back */
        if (r == TR_SILENT && T.fresh && ++T.lost < TL_LOST) return;
        if (!T.version[0]) { tool_away(); return; }
        if (strcmp(T.version, T.upd_version)) { tool_failed(); return; }
        if (!T.fresh) T.end = g_frames + TL_JOIN_S * g_fps;
        T.fresh = true;
        if (T.wifi != TW_JOINED) T.joined = false;
        else if (!T.joined) { T.joined = true; T.good = g_frames + TL_GOOD_S * g_fps; T.end = T.good + 10u * g_fps; }
        else if (!before(T.good)) tool_say("The adapter is up to date.");
        return;
    }
}

/* "Update Aether firmware" */
static void tool_update(void)
{
    if (T.upd == 1) tool_turn(TP_OFFER);
    else if (T.upd == 3) tool_turn(TP_RESTART);
    else if (T.upd == 2) { T.back = false; T.best = 0; T.ran = T.gone = false; tool_turn(TP_GOES); tool_still(); }
    else if (T.known && T.wifi != TW_JOINED) tool_turn(TP_TEXT), T.text = 0;
    else if (T.upd < 0) tool_say("This adapter's firmware is too old for this disc. See the setup guide on how to update it.");
    else tool_say("No new version found. The adapter looks for one by itself while it's on WiFi.");
}

static void tool_back(void)
{
    if (T.nv) tool_turn(TP_BACK);
    else if (T.wifi != TW_JOINED) tool_turn(TP_TEXT), T.text = 0;
    else tool_say("The adapter is still looking up the versions. Try again in a minute.");
}

static int tool_rows(void) { return T.page == TP_MAIN ? 2 + tool_can() : T.page == TP_BACK ? T.nv : T.page == TP_WARN ? 2 : 0; }

static void tool_keys(unsigned k)
{
    int n = tool_rows();
    if (n && k & TK_UP) T.cur = (uint8_t)(T.cur ? T.cur - 1 : n - 1);
    if (n && k & TK_DOWN) T.cur = (uint8_t)(T.cur + 1 < n ? T.cur + 1 : 0);
    if (!(k & (TK_YES | TK_NO))) return;
    bool yes = !(k & TK_NO);
    switch (T.page) {
    case TP_FIND: case TP_NONE: case TP_OTHER:
        if (yes) tool_find();
        else T.leave = true;
        return;
    case TP_MAIN:
        if (!yes) T.leave = true;
        else if (T.cur == 0) tool_update();
        else if (T.cur == 2) tool_back();
        else tool_turn(TP_TEXT), T.text = 0;
        return;
    case TP_TEXT:
        if (p2bus_on()) tool_turn(TP_MAIN);
        else tool_find();
        return;
    case TP_OFFER:
        if (yes) tool_goes(false, TA_ORDER, "AT%U=1");
        else tool_turn(TP_MAIN);
        return;
    case TP_RESTART:
        T.back = false;
        if (yes) tool_reset();
        else tool_turn(TP_MAIN);
        return;
    case TP_BACK:
        T.pick = T.cur;
        tool_turn(yes ? TP_WARN : TP_MAIN);
        return;
    case TP_WARN: {
        char line[12] = "AT%B=";
        unsigned i = T.v[T.pick].i, at = 5;
        if (!yes || T.cur != 1) { tool_turn(TP_BACK); return; }
        if (i >= 100) line[at++] = (char)('0' + i / 100u);
        if (i >= 10) line[at++] = (char)('0' + i / 10u % 10u);
        line[at++] = (char)('0' + i % 10u);
        line[at] = '\0';
        tool_goes(true, TA_PICK, line);
        return;
    }
    default:                                                /* nothing stops what the adapter writes */
        return;
    }
}

/* true: leave for the menu. */
static bool tool_step(unsigned keys)
{
    int r;
    if (T.asks != TA_IDLE) {
        int asks = T.asks, page = T.page;
        if ((r = tool_answer()) != TR_WAIT) tool_answered(asks, r);
        if (T.page == page && tool_rows() && keys & (TK_UP | TK_DOWN)) tool_keys(keys & (TK_UP | TK_DOWN));
        if (!tool_rows() || !(keys & (TK_YES | TK_NO)) || T.asks > TA_LIST) return T.leave;
        T.asks = TA_IDLE;                                   /* a question gives way to a press */
        keys &= TK_YES | TK_NO;
    }
    if (keys) tool_keys(keys);
    if (T.asks != TA_IDLE || T.leave) return T.leave;
    bool other = tool_other();                              /* tool_open() forgets it */
    switch (T.page) {
    case TP_FIND:
    case TP_NONE:
    case TP_OTHER:
        if (before(T.next)) break;
        T.next = g_frames + g_fps / 2u;
        if (p2bus_on() || tool_open()) tool_send(TA_INFO, "AT%I?");
        else if (!before(T.end)) T.page = other ? TP_OTHER : TP_NONE;
        if (T.asks == TA_INFO) T.page = TP_FIND;
        break;
    case TP_MAIN:
    case TP_BACK:                                           /* the versions to download come in while the original is there already */
        if (!before(T.next)) tool_send(TA_INFO, "AT%I?");
        break;
    case TP_GOES:
        if (!before(T.end)) tool_failed();
        else if (before(T.next)) break;
        else if (p2bus_on() || tool_open()) tool_send(TA_POLL, T.back ? "AT%BP?" : "AT%U?");
        else T.next = g_frames + g_fps / 2u;
        break;
    case TP_AWAY:
        if (T.back && tool_other() && !before(T.since + 2u * g_fps)) { tool_say("BlueRetro is back on the adapter. Pair your controller with it."); break; }
        if (!before(T.end)) {
            if (T.back) tool_say("The adapter doesn't answer. Switch the Saturn off and on, then look again.");
            else if (T.fresh) tool_say("The new version isn't on your WiFi. If you switch off now, the old version comes back.");
            else tool_failed();
        } else if (!before(T.next) && (p2bus_on() || tool_open())) tool_send(TA_CHECK, T.back ? "AT%I?" : "AT%U?");
        else if (!before(T.next)) T.next = g_frames + g_fps / 2u;
        break;
    }
    return T.leave;
}

/* A+B+C+Start: to the menu, but not while the adapter writes or restarts. */
static bool tool_may_leave(void) { return T.page != TP_GOES && T.page != TP_AWAY; }

/* ---- for the screen ---- */

#define TL_ROW 32
typedef struct {
    const char* title;                          /* rows: the window's */
    char        head[2][TL_ROW];                /* rows: the lines above */
    char        row[TL_LIST][TL_ROW];
    char        note[2][TL_ROW];                /* rows: the lines below */
    int         rows, cur, bar;                 /* no rows: a card with text; bar: its percent, -1 none */
    bool        busy;
    const char* text;
    const char* hint;
    char        buf[104];
} tool_page_t;

static void tool_join(char* out, const char* a, const char* b, const char* c)
{
    strcpy(out, a);
    strcat(out, b);
    strcat(out, c);
}

static void tool_page(tool_page_t* p)
{
    static const char* const wifi[] = { "not set up", "joining...", "joined", "couldn't join", "unknown" };
    memset(p, 0, sizeof(*p));
    p->bar = -1;
    p->rows = tool_rows();
    p->cur = T.cur;
    switch (T.page) {
    case TP_FIND:
        p->busy = true;
        p->text = "Looking for the adapter";
        break;
    case TP_NONE:
        p->text = "No adapter found. Plug the Aether WiFi adapter into controller port 2.";
        p->hint = "A: Look again   B: Leave";
        break;
    case TP_OTHER:
        p->text = "Port 2 has a controller, or an adapter with BlueRetro. That one needs the Bluetooth tool on your PC.";
        p->hint = "A: Look again   B: Leave";
        break;
    case TP_MAIN:
        p->title = "WiFi adapter";
        tool_join(p->head[0], "Aether firmware ", T.known ? T.version : "(older)", "");
        tool_join(p->head[1], "WiFi: ", wifi[T.wifi], "");
        tool_join(p->row[0], "Update Aether firmware", T.upd == 1 ? " (new)" : "", "");
        strcpy(p->row[1], "How to set up WiFi");
        if (tool_can()) strcpy(p->row[2], "Put BlueRetro back");
        else {
            bool usb = T.known && T.hw1 && T.layout == 'C', pc = T.known && T.hw1 && T.layout == 'B';
            strcpy(p->note[0], usb || pc ? "To go back to BlueRetro, use" : "See the setup guide on how to");
            strcpy(p->note[1], usb ? "the USB cable and your PC." : pc ? "the Card Manager on your PC." : "go back to BlueRetro.");
        }
        p->hint = "A: Select   B: Leave";
        break;
    case TP_TEXT:
        p->text = T.text ? T.text : "On your phone, join the WiFi network Aether-Setup. The page that opens asks for your WiFi.";
        p->hint = "B: Back";
        break;
    case TP_OFFER:
        tool_join(p->buf, "Aether firmware ", T.upd_version, " is ready.");
        p->text = p->buf;
        p->hint = "A: Update now   B: Back";
        break;
    case TP_RESTART:
        tool_join(p->buf, "Aether firmware ", T.upd_version, " is installed. It starts when the adapter restarts.");
        p->text = p->buf;
        p->hint = "A: Restart now   B: Back";
        break;
    case TP_BACK:
        p->title = "Put BlueRetro back";
        strcpy(p->head[0], T.list == 1 ? "Looking up more versions..." : T.list == 3 ? "Couldn't get other versions." : "Which version?");
        for (int i = 0; i < T.nv; i++) tool_join(p->row[i], T.v[i].version, T.v[i].kind == 'K' ? " (your original)" : " (download)", "");
        p->hint = "A: Select   B: Back";
        break;
    case TP_WARN:
        p->title = "Put BlueRetro back?";
        strcpy(p->head[0], "BlueRetro has no WiFi. To get");
        strcpy(p->head[1], "Aether back you need your PC.");
        strcpy(p->row[0], "No, keep Aether");
        tool_join(p->row[1], "Yes, BlueRetro ", T.v[T.pick].version, "");
        p->hint = "A: Select   B: Back";
        break;
    case TP_GOES:
        p->text = T.back ? "Getting BlueRetro ready. Don't switch off." : "Updating the adapter. Don't switch off.";
        p->bar = T.best;
        break;
    case TP_AWAY:
        p->busy = true;
        p->text = T.fresh ? "Checking the new version. Don't switch off." : "Restarting. Don't switch off.";
        break;
    }
}
#endif
