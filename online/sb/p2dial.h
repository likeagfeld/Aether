/* p2dial.h - a lobby program's dial while an adapter that stood still at the first knocks may come back (make P2LINK=1).
 * It is asked again, once a field, while the NetLink dials: for 2.5 s and before its carrier. By a modem's defaults the number is not
 * out by then, a courtesy to the DreamPi: ended later, the dial is clean too. The includer has g_frames, g_fps, before, tick_quiet and
 * link_close, and calls p2dial_begin before saturn_io_connect, p2dial_field in every field of it, p2dial_ms for its clock and
 * p2dial_end after it. */
#ifndef P2DIAL_H
#define P2DIAL_H
#ifdef SB_P2LINK

static struct { uint32_t knocks; bool drop, once; } g_p2d;

/* No modem and no adapter: it may just be busy, or starting. It is asked for 3 s more; true: it is there. With a modem nobody waits. */
static bool p2dial_late(void)
{
    for (uint32_t end = g_frames + 3u * g_fps; !p2bus_force && !p2bus_on() && before(end);) {
        for (uint32_t f = g_frames; f == g_frames;) tick_quiet();
        if (p2bus_choose()) return true;
    }
    return false;
}

static void p2dial_begin(void)
{
    g_p2d.knocks = g_p2d.once ? 0 : g_fps * 5u / 2u;    /* once a call: an adapter lost again leaves it to the NetLink */
}

static void p2dial_field(void)
{
    if (!g_p2d.knocks) return;
    if (!--g_p2d.knocks || saturn_io_modem_dcd() == 1) g_p2d.knocks = 0;
    else if (p2bus_knock()) { g_p2d.knocks = 0; g_p2d.drop = true; }
}

static uint32_t p2dial_ms(uint32_t ms)
{
    static uint32_t gone;               /* each of the library's waits is over as soon as it is asked: it ends the dial */
    if (g_p2d.drop) return ms + (gone += 60000u);
    gone = 0;
    return ms;
}

/* true: the dial just begun is ended (any byte does it), the modem is on hook again and the adapter was asked for up to 3 s: call again,
 * then p2dial_again(false). */
static bool p2dial_end(bool connected)
{
    bool drop = g_p2d.drop && !connected;
    g_p2d.knocks = 0;
    g_p2d.drop = false;
    if (!drop) return false;
    g_p2d.once = true;
    saturn_io_write_raw((const uint8_t*)"\r", 1);
    for (uint32_t end = g_frames + g_fps / 4u; before(end);) tick_quiet();
    nlc_drain();
    for (int i = 0; i < 3 && nlc_cmd("ATH0", 0, 0) != NLC_OK; i++) {}
    link_close();
    (void)p2dial_late();
    return true;
}

static void p2dial_again(bool on) { g_p2d.once = on; }

#else
#define p2dial_late() false
#define p2dial_begin() ((void)0)
#define p2dial_field() ((void)0)
#define p2dial_ms(ms) (ms)
#define p2dial_end(connected) false
#define p2dial_again(on) ((void)0)
#endif
#endif
