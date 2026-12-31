/* p2upd.h - is there an update for what this console is connected with, and how does it go (make P2LINK=1). A lobby program asks before
 * its dial and shows what upd_look and upd_text say; what is sent, and to whom, stays in here. Only an adapter on controller
 * port 2 has an answer: a modem is not asked, sent nothing and waited for by nobody.
 * upd_begin, then upd_step once a field until it says UPD_CALL. The includer has g_frames, g_fps, before, link_close and
 * upd_open (true: the adapter is there and the link to it is open). An update never takes the call with it: whatever goes wrong,
 * the player reads it for UPD_SORRY_S and the call is made. */
#ifndef P2UPD_H
#define P2UPD_H

#define UPD_ANSWER(fps) ((fps) * 3u / 10u)      /* fields for an answer: 0.3 s */
#define UPD_STILL_S 60u                         /* no progress, or not back: it failed */
#define UPD_SORRY_S 4u

enum { UPD_YES = 1, UPD_NO = 2 };
enum { UPD_NOTHING, UPD_OFFER, UPD_GOES, UPD_RESTARTS, UPD_SORRY };         /* upd_look */
/* what is waited for: the call; the player; time; the adapter's way back; from UPD_ASKED on, the answer to a line */
enum { UPD_CALL, UPD_PLAYER, UPD_PAUSE, UPD_GONE, UPD_SAID, UPD_ASKED, UPD_LATER, UPD_ORDER, UPD_POLL, UPD_RESET, UPD_CHECK };
enum { UPD_A_WAIT = -1, UPD_A_NONE, UPD_A_READY, UPD_A_RUNS, UPD_A_DONE, UPD_A_FAILED, UPD_A_ERROR, UPD_A_SILENT };

static struct {
    uint8_t  at, is, n, best;
    bool     shown, restart, ran;
    uint32_t late, next, end;
    char     line[24], version[16];
} g_upd;

static void upd_send(int at, const char* line)
{
    nlc_drain();
    saturn_io_write_raw((const uint8_t*)line, (int)strlen(line));
    saturn_io_write_raw((const uint8_t*)"\r", 1);
    g_upd.at = (uint8_t)at;
    g_upd.is = UPD_A_NONE;
    g_upd.n = 0;
    g_upd.late = g_frames + UPD_ANSWER(g_fps);
}

/* "%U:<n>,<text>": what it says of the update; anything else is not about it. */
static void upd_line(const char* l)
{
    const char* t = l + 5;
    unsigned v = 0, i = 0;
    if (strncmp(l, "%U:", 3) || l[3] < '1' || l[3] > '4' || l[4] != ',') return;
    if (l[3] == '1' || l[3] == '3') {
        while (i < sizeof(g_upd.version) - 1 && ((t[i] >= '0' && t[i] <= '9') || t[i] == '.')) { g_upd.version[i] = t[i]; i++; }
        g_upd.version[i] = '\0';
        if (!i || t[i]) return;
    } else {
        while (*t >= '0' && *t <= '9' && v < 100) v = v * 10 + (unsigned)(*t++ - '0');
        if (l[3] == '2' && v < 100 && v > g_upd.best) { g_upd.best = (uint8_t)v; g_upd.end = g_frames + UPD_STILL_S * g_fps; }
    }
    g_upd.is = (uint8_t)(l[3] - '0');
}

static int upd_answer(void)
{
    uint8_t c;
    while (saturn_io_read_raw(&c, 1) > 0) {
        if (c != '\r' && c != '\n') {
            if (g_upd.n < sizeof(g_upd.line) - 1) g_upd.line[g_upd.n++] = (char)c;
            continue;
        }
        g_upd.line[g_upd.n] = '\0';
        g_upd.n = 0;
        if (!strcmp(g_upd.line, "OK")) return g_upd.is;
        if (!strcmp(g_upd.line, "ERROR")) return UPD_A_ERROR;
        upd_line(g_upd.line);
    }
    return before(g_upd.late) ? UPD_A_WAIT : UPD_A_SILENT;
}

static void upd_sorry(void)
{
    link_close();                       /* the dial looks for an adapter and a modem anew */
    g_upd.at = UPD_SAID;
    g_upd.end = g_frames + UPD_SORRY_S * g_fps;
}

static void upd_away(void)
{
    link_close();
    g_upd.at = UPD_GONE;
    g_upd.next = g_frames + g_fps;
}

static void upd_begin(void)
{
    g_upd.at = UPD_CALL;
    if (!g_upd.shown && p2bus_on()) upd_send(UPD_ASKED, "AT%U?");
}

static void upd_answered(int a)
{
    switch (g_upd.at) {
    case UPD_ASKED:
        g_upd.shown = a == UPD_A_READY || a == UPD_A_DONE;      /* once: the player has answered for this program */
        g_upd.restart = a == UPD_A_DONE;
        g_upd.at = g_upd.shown ? UPD_PLAYER : UPD_CALL;
        return;
    case UPD_ORDER:
        if (a == UPD_A_ERROR) { upd_sorry(); return; }
        break;
    case UPD_POLL:
        if (a == UPD_A_DONE) {
            upd_send(UPD_RESET, "AT%U=R");
            g_upd.end = g_frames + UPD_STILL_S * g_fps;
            return;
        }
        g_upd.ran |= a == UPD_A_RUNS;
        if (a == UPD_A_FAILED || a == UPD_A_ERROR || (g_upd.ran && a < UPD_A_RUNS)) { upd_sorry(); return; }     /* < : it began anew */
        break;
    case UPD_RESET:
        if (a == UPD_A_ERROR) upd_sorry();
        else upd_away();
        return;
    case UPD_CHECK:
        if (a == UPD_A_SILENT || a == UPD_A_DONE) upd_away();   /* not down yet */
        else if (a == UPD_A_READY || a == UPD_A_FAILED) upd_sorry();         /* the old version is back */
        else g_upd.at = UPD_CALL;
        return;
    default:
        g_upd.at = UPD_CALL;
        return;
    }
    g_upd.at = UPD_PAUSE;
    g_upd.next = g_frames + g_fps / 2u;
}

/* keys: UPD_YES, UPD_NO, which only an offer hears. UPD_CALL: call. */
static int upd_step(unsigned keys)
{
    int a;
    switch (g_upd.at) {
    case UPD_CALL:
        break;
    case UPD_PLAYER:
        if (!(keys & (UPD_YES | UPD_NO))) break;
        g_upd.end = g_frames + UPD_STILL_S * g_fps;
        g_upd.best = 0;
        g_upd.ran = false;
        if (keys & UPD_NO) upd_send(UPD_LATER, "AT%U=L");
        else if (g_upd.restart) upd_send(UPD_RESET, "AT%U=R");
        else upd_send(UPD_ORDER, "AT%U=1");
        break;
    case UPD_SAID:
        if (!before(g_upd.end)) g_upd.at = UPD_CALL;
        break;
    case UPD_PAUSE:
        if (!before(g_upd.end)) upd_sorry();
        else if (!before(g_upd.next)) upd_send(UPD_POLL, "AT%U?");
        break;
    case UPD_GONE:
        if (!before(g_upd.end)) upd_sorry();
        else if (!before(g_upd.next) && upd_open()) upd_send(UPD_CHECK, "AT%U?");
        break;
    default:
        if ((a = upd_answer()) != UPD_A_WAIT) upd_answered(a);
    }
    return g_upd.at;
}

/* ---- for the screen ---- */

static int upd_look(void)
{
    static const uint8_t look[] = { UPD_NOTHING, UPD_OFFER, UPD_GOES, UPD_RESTARTS, UPD_SORRY, UPD_NOTHING, UPD_NOTHING, UPD_GOES,
                                    UPD_GOES, UPD_RESTARTS, UPD_RESTARTS };
    return look[g_upd.at];
}

static int upd_percent(void) { return g_upd.best; }

static const char* upd_text(char buf[48])
{
    switch (upd_look()) {
    case UPD_OFFER:
        strcpy(buf, "Adapter update ");
        strcat(buf, g_upd.version);
        return strcat(buf, " is ready.");
    case UPD_GOES:     return "Updating the adapter. Don't switch off.";
    case UPD_RESTARTS: return "Restarting the adapter";
    default:           return "The update didn't work. Going online with the current version.";
    }
}
#endif
