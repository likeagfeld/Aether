/* p2hook_host.c - ../p2hook.h on the host: fields, V-blank and a masked wait, against the adapter model.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 *   cc -O1 -Wall -Wextra -o p2hook_host p2hook_host.c && ./p2hook_host     (test_p2link.py does both)
 * Prints "name value" lines and "ok" last; any failed check prints "FAIL ..." and exits 1. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define P2_HOST
#define LS_FN static __attribute__((unused))
static unsigned short tvstat;
static unsigned long ist;
static int vb_ends_after;                       /* > 0: V-blank ends when this many frames have started in it */
static unsigned short beam(void);
#define LS_P2_TVSTAT beam()
static unsigned beam_line;                      /* the beam's, in the picture */
static long line_reads;
static int dark;                                /* the display is off: TVSTAT says V-blank at every line */
static int padw, poll_every;
/* The time in a field, us from V-BLANK-IN, when a test asks for it: V-blank lasts 2415, a line 63.5. */
static int timed;
static double us, ack_us, ack_at;
static int clocked(int wr, int edge);
#define P2_CLOCK clocked
static int until = 100, chunk = 16;              /* p2m_par's */
#define LS_P2_UNTIL until
static int film_now;
#define LS_P2_FILM film_now
#define P2_CHUNK chunk
static unsigned line_now(void) { return us < 2415 ? 224 + (unsigned)(us / 63.5) : (unsigned)((us - 2415) / 63.5); }
static int last_line;                           /* V-blank is in its last line: the counter says 1FF */
static int dense;                               /* double density: the line counter runs twice as high; and a picture of 240 lines */
#define LS_P2_DENSE 1
#define LS_P2_TVMD (dense ? 0x80D0 : 0x8000)
#define LS_P2_RAW() (int)((line_reads++, timed ? line_now() : (tvstat & 8) && !dark ? (last_line ? 0x1FFu >> dense : 230u + 20 * dense) : beam_line) << dense)
#define LS_P2_PADW padw
#define LS_P2_POLL poll_every
static unsigned long idle_at, idle_span, pc;     /* the game's own idle code; what V-BLANK-IN interrupts */
#define LS_P2_IDLE idle_at
#define LS_P2_SPAN idle_span
#define LS_P2_WAITS held_back
static int clear_at;                            /* no exchange a packet adds begins in V-blank from this line on */
#define LS_P2_CLEAR clear_at
static int brief;                               /* LS_P2_BRIEF; locked says whether the caller is masked itself */
#define LS_P2_BRIEF brief
#define P2_SHUT(sr) ((sr) != 0)
#define LS_P2_FREE (held_back || keeps_free)
static int held_back, keeps_free;
#define LS_P2_SEEN (&picture_due)
static unsigned short picture_due;
#define LS_P2_SEEN_BITS due_bits
static unsigned short due_bits = 0xFFFF;
#define LS_P2_LETS lets
#define LS_P2_FULL full_asks
static int full_asks = 1;                       /* a full frame may not be all the adapter holds: one more at once */
#define LS_P2_AFTER after
#define LS_P2_TURNS turns
#define LS_P2_ENDS ends
#define LS_P2_TICK() (us += 3, hblank())
static void hblank(void);
static int ends;                                /* the hook's one look at the status is the end of the pass */
static int turns;                              /* fields of visits in turns, after a step that lasted too long */
static int after;                               /* V-BLANK-IN's visit comes behind the game's V-BLANK-OUT routine */
static int lets;                                /* a visit lets in what the program under it let in */
static unsigned long asks;                      /* the long in the game's pad routine */
static int sf_left, sf_reads;                   /* the SMPC is at work for that many reads of SF */
#define LS_P2_ASK (&asks)
#define LS_P2_ASK_WAS 0xE10A2210ul
#define LS_P2_ASK_NEW 0xE1082210ul
#define LS_P2_SF() (sf_reads++, sf_left ? sf_left--, 1 : 0)
static long nest_in;                            /* > 0: at this many port writes or P2_POINTs from now an interrupt comes in */
static int locked;                              /* it is masked: it comes in when that ends */
static void nested(void);
static void nest(void)
{
    if (nest_in > 1)
        nest_in--;
    else if (nest_in && !locked)
        nest_in = 0, nested();
}
static unsigned long mask(void) { return (unsigned long)locked++; }
static void unmask(unsigned long sr) { locked = (int)sr; if (nest_in == 1) nest(); }
#define p2_mask mask
#define P2_UNMASK(sr) unmask(sr)
#define P2_NEST nest
#define P2_POINT nest
static void (*volatile vec[2])(void);           /* the V-blank vectors */
#define LS_P2_SLOT(k) vec[k]
#define LS_P2_SLOT_W(k, f) (vec[k] = (f))
#include "../p2hook.h"
#include "p2_adapter_model.h"

static long field_starts;                       /* A.starts when this V-blank began */

/* What a port access takes: 27 us a bit with the longest wait after each, 18.6 with the shortest (as logged), and what the acknowledge adds. */
/* A game that counts the picture's lines with the H-BLANK interrupt: one a line, 6 us, and the SCU keeps no second one while the first is held up. */
static int counts_lines, hb_line, hb_due, hb_taken, hb_lost;
static void hblank(void)
{
    if (!counts_lines)
        return;
    for (; hb_line < (int)line_now(); hb_line++) {
        hb_lost += hb_due;
        hb_due = 1;
    }
    if (hb_due && !locked)
        hb_due = 0, hb_taken++, us += 6;
}
static int tight;                               /* the cable is bad at the short waits */
static int clocked(int wr, int edge)
{
    if (tight)
        A.noise = P2.hold < P2_CALM ? 20 : 0;
    if (wr) {
        us += edge ? 8 + (P2_DATA + P2.hold) * 0.14 : 1;
        if (edge)
            ack_at = us + ack_us;
        hblank();
        return 0;
    }
    us += 0.8;
    hblank();
    return us < ack_at;
}

static unsigned short beam(void)
{
    if (timed)
        tvstat = us < 2415 ? 8 : 0;
    if (vb_ends_after && A.starts - field_starts >= vb_ends_after)
        tvstat = 0;
    return tvstat;
}

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL %s:%d: ", __func__, __LINE__); printf(__VA_ARGS__); printf("\n"); \
                                         fails++; } } while (0)

static long outside, in_field, most, fields;    /* frames that began in the picture; in this field; the most in one */

/* After anything that may visit: where its frames began. */
static void seen(void)
{
    static long last;
    long n = A.starts - last;

    if (A.starts < last)
        n = A.starts;
    last = A.starts;
    if (!(tvstat & 8) && !vb_ends_after)
        outside += n;
    in_field += n;
    if (in_field > most)
        most = in_field;
}

static unsigned char status(void)
{
    unsigned char v;

    ls_p2_look();
    v = p2_rd(5);
    seen();
    return v;
}

/* p2m_wr_c */
static void hook_wr(unsigned char v)
{
    p2_wr(v);
    ls_p2_flush(ls_p2_whole(v));
}

static void fresh(int present, unsigned seed);
/* The module's stubs. The interrupts of the other tests do not come through the vector. */
static int deep, stubs[2];
static void stub(int k)
{
    stubs[k]++;
    if (++deep < 20 && ls_p2_v[k].game)
        ls_p2_v[k].game();
}
void ls_p2_isr(void) { stub(0); }
void ls_p2_out(void) { stub(1); }

/* A hook with a chain of its own (ls_vbl.h), and what it finds in its literal pools: the module's stub (tools/adapterfile.py). */
static int gamed, cored;
static void (*volatile hook_orig)(void);
static void (*hook_says)(void);
static void the_games(void) { gamed++; }
static void another(void) { gamed += 100; }
static void hook_isr(void)
{
    cored++;
    if (++deep < 20 && hook_orig)
        hook_orig();
}
static void hook_chain(int k)
{
    if (vec[k] != hook_says)
        hook_orig = vec[k], vec[k] = hook_says;
}
static void field(int k, int own, int want, const char *when, int round)
{
    deep = gamed = cored = stubs[0] = stubs[1] = 0;
    vec[k]();
    CHECK(gamed == want && cored == own && stubs[k] == 1 && deep < 20, "vector %d, %s, round %d: the game's ran %d, the hook's %d, ours %d", k,
          when, round, gamed, cored, stubs[k]);
}
static void two_in_front_of_one_vector(void)
{
    int k, order, i;

    for (k = 0; k < 2; k++)
        for (order = 0; order < 4; order++) {           /* bit 0: the module comes first; bit 1: no chain */
            int own = !(order & 2);

            fresh(1, 71);
            memset((void *)ls_p2_v, 0, sizeof ls_p2_v);
            vec[0] = vec[1] = the_games, hook_orig = 0;
            hook_says = k ? ls_p2_out : ls_p2_isr;
            if (own)
                ls_p2_v[k].game = hook_isr, ls_p2_v[k].chain = &hook_orig;
            for (i = 0; i < 6; i++) {
                if (i == 3)
                    vec[k] = another;                   /* the game sets it again */
                if (order & 1)
                    ls_p2_vec(1);
                if (own)
                    hook_chain(k);
                ls_p2_vec(1);
                field(k, own, i < 3 ? 1 : 100, "both", i);
            }
            ls_p2_vec(0);
            deep = gamed = cored = 0, vec[k]();
            CHECK(gamed == 100 && cored == own, "vector %d after the end: %d %d", k, gamed, cored);
            for (i = 0; own && i < 3; i++)
                hook_chain(k), field(k, 1, 100, "after the end", i);
            CHECK(vec[!k] == the_games, "the other vector is not the game's after the end");
        }
    memset((void *)ls_p2_v, 0, sizeof ls_p2_v);
}

/* A pad request that is not time-optimised: another number in the game's code, once, and no frame before the read under way is over. */
static void the_games_pad_request(void)
{
    static const unsigned long there[] = { LS_P2_ASK_WAS, LS_P2_ASK_NEW, 0x12345678 };
    int i, busy;

    for (i = 0; i < 3; i++)
        for (busy = 0; busy <= 1000000; busy += busy ? 999950 : 50) {
            fresh(1, 71);
            asks = there[i], sf_left = busy, sf_reads = 0;
            ls_p2_begin();
            CHECK(asks == (i < 2 ? LS_P2_ASK_NEW : there[2]), "the game's request is %lX", asks);
            CHECK(i || busy > 50 || (!sf_left && sf_reads == busy + 1), "a pad read under way was not waited for: %d of %d", sf_left, busy);
            CHECK(!i || !sf_reads, "it waits though nothing was changed");
            CHECK(sf_reads <= 0x4000, "it waits for ever: %d", sf_reads);
        }
    asks = 0;
    memset((void *)ls_p2_v, 0, sizeof ls_p2_v);
}

static void (*games)(void);                     /* the game's own V-BLANK-IN routine, with the hook in it */
static void interrupt(void)
{
    ist &= ~1ul;
    ls_p2_v[0].pc = pc, ls_p2_v[0].low = 0, ls_p2_v[0].came = tvstat | 0x80;    /* ls_p2_isr, before the game's routine */
    if (games)
        games();
    ls_p2_field();
    seen();
}

static void vblank(int masked)
{
    fields++;
    in_field = 0;
    tvstat = 8;
    field_starts = A.starts;
    ist |= 1;
    if (!masked)
        interrupt();
}

static void fresh(int present, unsigned seed)
{
    memset(&A, 0, sizeof A);
    A.present = present, A.clk = A.dat = A.ret = A.ack = 1, A.seq = A.seen = 0x80, A.rnd = seed, A.cd = 1;
    memset(&P2, 0xA7, sizeof P2);
    memset(&P2H, 0xA7, sizeof P2H);
    ls_p2_v[0].low = 0xA7;
    seen();
    tvstat = 0, ist = 0, outside = most = fields = in_field = vb_ends_after = 0;
    ls_p2_on = LS_P2_NEW;
    beam_line = 0, line_reads = 0, dark = padw = poll_every = 0, idle_at = idle_span = pc = 0, games = 0, ls_p2_v[0].came = ls_p2_v[1].came = 0;
}

/* A game whose idle code is known: V-BLANK-IN takes no time from its work, but for every 4th field, and a wait of the hook's visits. */
static int visits_of(unsigned long at, int looks)
{
    long was = A.starts;

    tvstat = 0;
    while (looks--)
        (void)status();
    was = A.starts, pc = at;
    vblank(0);
    return A.starts > was;
}
/* A whole packet of the hook's: A5 and A6 five bytes, A4 one more, A3 eleven; one byte of pad. */
static void packet_of(unsigned char sync, unsigned char info)
{
    int i, n = sync == 0xA3 ? 11 : sync == 0xA4 ? 6 : 5;

    for (i = 0; i < n; i++) {
        unsigned char v = i == 0 ? sync : i == 3 ? info : 0x80;

        p2_wr(v);
        ls_p2_flush(ls_p2_whole(v));
    }
}
/* A packet waits for V-BLANK-IN, which visits whatever it interrupts; one that ends a wait does not wait. */
static void a_packet_that_waits(void)
{
    int i, n;

    if (!LS_P2_LATE)
        return;
    fresh(1, 71);
    poll_every = 100, idle_at = idle_span = 0, held_back = 1, padw = 1;
    ls_p2_begin();
    for (i = 0; i < 20; i++) {
        beam_line = 0;
        seen();
        n = (int)A.starts;
        packet_of(0xA6, 0x00);
        CHECK(A.starts == n && p2_left(), "step %d: the packet has a visit of its own", i);
        n = (int)A.fromn;
        CHECK(visits_of(i % 3 ? 0x06003C44 : 0x06001000, 2) == 1, "no visit in field %d", i);
        CHECK(A.fromn > n && !p2_left(), "step %d: the packet did not leave", i);
    }
    CHECK(visits_of(0x06003C44, 2) == 1, "no visit without a packet");
    packet_of(0xA6, 0x80);
    n = (int)A.starts;
    packet_of(0xA4, 0x01);
    CHECK(A.starts > n && !p2_left(), "the packet that ends the wait waits");
    held_back = 0;
}

/* The game's V-BLANK-IN routine sets a word, its V-BLANK-OUT routine clears it, and the main program has to see it in between, or it waits for
 * ever: such a field has no visit, however many there are in a row and whatever is due. The next one without it has. */
static void a_word_for_one_vblank(void)
{
    int i;

    if (!LS_P2_LATE)
        return;
    fresh(1, 71);
    poll_every = 100, idle_at = idle_span = 0, held_back = 1, padw = 1;
    ls_p2_begin();
    for (i = 0; i < 40; i++) {
        if (i == 25)
            packet_of(0xA6, 0x00);
        picture_due = i % 20 < 15;
        CHECK(visits_of(0x06003C44, 2) == !picture_due, "field %d, the word %d", i, picture_due);
    }
    for (due_bits = 0x80, i = 0; i < 12; i++) {     /* one bit of a word that is never 0: a countdown that has gone below 0 */
        if (i == 6)
            packet_of(0xA6, 0x00);
        picture_due = i % 3 == 2 ? 0x02FF : 0x0201 - i % 3;
        CHECK(visits_of(0x06003C44, 2) == (i % 3 != 2), "field %d, the countdown %04X", i, picture_due);
    }
    held_back = picture_due = 0, due_bits = 0xFFFF;
}

/* A step a field, its packet written in V-blank before the main program writes the scroll: the ring has to have room then, or the hook waits
 * and the scroll comes late. OUT: the line where the game's V-BLANK-OUT routine ends, 0: the game keeps it shut; PASS: where its main program is
 * through with its work and the hook looks at the status, once; below 0: so many lines before the picture. LOST: one field in so many has no visit, 0: none. QUEUED: bytes at the start.
 * Back: the most bytes that wait at a V-BLANK-IN after the first WITHIN fields; held_steps counts the steps that found no room. */
static int held_steps, held_last, low_in;
static int ring_of_steps(int out, int pass, int lost, int queued, int pad, int within)
{
    int i, k, n, most_q = 0;

    fresh(1, 73);
    poll_every = 100, idle_at = idle_span = 0, held_back = 1, padw = pad, after = 1;
    ls_p2_begin();
    for (i = 0; i < 4; i++)
        vblank(0), tvstat = 0, beam_line = 0, (void)status(), ls_p2_after();
    timed = 1, ack_us = 5.5, P2.hold = P2_LEAST;
    held_steps = 0, held_last = -1, low_in = -1, hb_taken = hb_lost = 0;
    for (i = 0; i < queued; i++)
        p2_wr((unsigned char)i), A.to[A.tot++] = (unsigned char)i;
    for (i = 0; i < 200; i++) {
        us = 120, ack_at = 0, tvstat = 8, ist |= 1, pc = 0x06003C44;
        n = P2_USED(P2.th, P2.tt);
        if (i >= within && n > most_q)
            most_q = n;
        if (low_in < 0 && n <= pad + 5)
            low_in = i;
        interrupt();
        if (!(status() & 0x20)) {
            held_steps++, held_last = i;
            for (k = 0; k < 4000 && !(status() & 0x20); k++)
                us += 3;
        }
        for (k = 0; k < pad + 5; k++) {
            unsigned char v = k == 0 ? 0xA4 : k == pad + 2 ? 0x01 : 0x80;

            A.to[A.tot++] = v;
            hook_wr(v);
        }
        if (out && us < 2415 + out * 63.5)
            us = 2415 + out * 63.5;
        if (out && !(lost && i % lost == lost - 1))
            tvstat = 0, ls_p2_after();
        if (us < 2415 + pass * 63.5)
            us = 2415 + pass * 63.5;
        tvstat = pass < 0 ? 8 : 0;
        if (out || !(lost && i % lost == lost - 1)) {
            counts_lines = !out, hb_line = (int)line_now(), hb_due = 0;
            n = (int)A.starts, k = hb_taken - hb_line;
            (void)status();
            CHECK(out || held_last == i || (ends ? (int)A.starts > n && (int)A.starts <= n + 3 : (int)A.starts - n == 1), "field %d: %d visits at the end of the pass", i, (int)A.starts - n);
            CHECK(!ends || line_now() < 160, "field %d: the last visit ends in line %d", i, (int)line_now());
            CHECK(out || hb_line - hb_due + k == hb_taken, "field %d: %d lines have gone by, %d are counted", i, hb_line + k, hb_taken);
            counts_lines = 0;
        }
    }
    CHECK(!hb_lost && (out || pass < 0 || hb_taken > 5000), "a visit at the end of the pass: the game counts %d lines and misses %d", hb_taken, hb_lost);
    timed = 0, tvstat = 0, after = held_back = 0;
    return most_q;
}
static void the_ring_empties(void)
{
    static const struct { int out, pass, lost, queued, pad, ends, most; } T[] = {
        { 1, 150, 0, 0, 2, 0, 46 }, { 45, 150, 0, 0, 2, 0, 46 }, { 45, 150, 0, 46, 2, 0, 46 }, { 45, 150, 10, 46, 2, 0, 46 }, { 0, 90, 0, 0, 2, 0, 46 }, { 0, 90, 10, 46, 2, 0, 46 },
        { 45, 150, 10, 46, 4, 0, 46 },
        { 0, -3, 0, 46, 2, 1, 14 }, { 0, -8, 0, 0, 2, 1, 14 }, { 0, 49, 10, 46, 2, 1, 14 }, { 0, 65, 3, 46, 2, 1, 21 } };   /* Elevator Action Returns: its opening, and in play */
    int i, was_until = until, was_chunk = chunk;

    if (!LS_P2_LATE)
        return;
    until = 130, chunk = 8;
    for (i = 0; i < (int)(sizeof T / sizeof *T); i++) {
        int q = (ends = T[i].ends, until = ends ? 159 : 130, ring_of_steps(T[i].out, T[i].pass, T[i].lost, T[i].queued, T[i].pad, 60)), most = T[i].most;

        /* 46 bytes and a packet at the start: with one visit the next step waits once, for the visit's bytes stay till the adapter has them */
        CHECK(q <= most && held_last <= 1 && low_in >= 0, "routine to line %d, pass to %d, one visit in %d lost, %d bytes at the start, pad of %d: %d bytes wait "
              "after 60 fields, %d steps found no room, the last in field %d; down to a packet in field %d", T[i].out, T[i].pass, T[i].lost, T[i].queued, T[i].pad,
              q, held_steps, held_last, low_in);
    }
    until = was_until, chunk = was_chunk, ends = 0;
}

/* A game at 60 steps a second whose every other step is long: with a visit in it, it lasts two fields. The visits have to come to lie on the short ones. */
static int long_steps(int fields, int calm)
{
    int i, step = 0, late = 0, lost = 0;

    fresh(1, 73);
    poll_every = 100, idle_at = 0x06006000, idle_span = 0x40, held_back = 1, padw = 1, after = 1;
    ls_p2_begin();
    for (i = 0; i < fields; i++) {
        int n;

        beam_line = 0;
        if (!late)
            for (n = 0; n < 7; n++)         /* a packet of two pads: a field without a visit and a long step make three */
                p2_wr((unsigned char)n);
        n = (int)A.starts;
        (void)visits_of(late ? 0x06007000 : 0x06006000, 2);
        tvstat = 0, beam_line = 0x1FF >> dense;
        ls_p2_after();
        n = (int)A.starts - n;
        if (late) {
            late = 0, step++, lost++;
            continue;
        }
        if (n && !(step & 1) && i >= calm)
            late = 1;
        else
            step++;
    }
    beam_line = 0;
    CHECK(P2_USED(P2.th, P2.tt) <= 24, "%d bytes wait at the end", P2_USED(P2.th, P2.tt));
    return lost;
}
static void visits_in_turns(void)
{
    int n;

    if (!LS_P2_LATE)
        return;
    turns = 0, n = long_steps(60, 0);
    CHECK(n > 15, "%d steps of 60 fields too long without the turns", n);
    turns = 30, n = long_steps(200, 0);
    CHECK(n >= 1 && n <= 8, "%d steps of 200 fields too long", n);
    n = long_steps(60, 60);
    CHECK(!n && A.starts >= 58, "%d fields lost, %ld visits in 60 fields of a game that keeps time", n, A.starts);
    (void)long_steps(21, 0);                /* in the middle of the turns the hook begins to wait: every field has its visit again */
    held_back = 0;
    packet_of(0xA6, 0x80);
    for (n = 0; n < 6; n++) {
        long was = A.starts;

        beam_line = 0;
        (void)visits_of(0x06006000, 2);
        tvstat = 0, beam_line = 0x1FF >> dense;
        ls_p2_after();
        CHECK(A.starts > was, "field %d of a wait has no visit", n);
    }
    held_back = 1;
    (void)long_steps(21, 0);                /* three packets wait: one exchange all the same, the rest with the next visit */
    for (n = 0; n < 21; n++)
        p2_wr((unsigned char)n);
    for (n = 0; n < 4; n++) {
        long was = A.starts;

        beam_line = 0;
        (void)visits_of(0x06006000, 2);
        tvstat = 0, beam_line = 0x1FF >> dense;
        ls_p2_after();
        CHECK(P2H.turns && A.starts - was <= 1, "field %d: %ld exchanges in one visit", n, A.starts - was);
    }
    CHECK(!p2_left(), "%d bytes wait after two visits", p2_left());
    beam_line = 0;
    (void)long_steps(21, 0);                /* it keeps time from here on: the turns end */
    for (n = 0; n < 60; n++) {
        long was = A.starts;

        beam_line = 0;
        (void)visits_of(0x06006000, 2);
        tvstat = 0, beam_line = 0x1FF >> dense;
        ls_p2_after();
        CHECK(n < 40 || A.starts > was, "field %d: still in turns", n);
    }
    beam_line = 0;
    turns = held_back = after = 0, idle_at = idle_span = 0;
}
/* A game whose main program writes the picture's scroll right after its wait for V-blank: no visit begins before V-blank is over and the game's
 * V-BLANK-OUT routine has run, not for a packet either. Then one, with what V-BLANK-IN would have carried. None where V-BLANK-IN would have made none. */
static void behind_vblank_out(void)
{
    int i, k, n;

    if (!LS_P2_LATE)
        return;
    fresh(1, 71);
    poll_every = 100, idle_at = idle_span = 0, held_back = 1, padw = 1, after = 1;
    ls_p2_begin();
    for (i = 0; i < 40; i++) {
        beam_line = 0;
        seen();
        picture_due = i % 5 == 4;
        n = (int)A.starts;
        CHECK(visits_of(0x06003C44, 2) == 0, "field %d: a visit in V-BLANK-IN", i);
        if (i % 3 == 0) {                   /* V-BLANK-OUT did not come: the first status read in the picture has the visit, one, and the next field's is still made */
            tvstat = 0;
            ls_p2_v[1].came = 1, (void)status(), ls_p2_v[1].came = 0;
            CHECK(A.starts == n, "field %d: a visit in the game's V-BLANK-OUT routine", i);
            beam_line = i % 2 ? 200 : 0, (void)status();
            CHECK((A.starts > n) == !(picture_due || i % 2), "field %d: V-BLANK-OUT is shut: %d visits at the first status read in line %d", i,
                  (int)A.starts - n, (int)beam_line);
            beam_line = 0;
            n = (int)A.starts, (void)status();
            CHECK(A.starts == n, "field %d: two visits in the picture", i);
            CHECK(visits_of(0x06003C44, 2) == 0, "field %d: a visit in the next V-BLANK-IN", i);
            n = (int)A.starts;
        }
        packet_of(0xA6, 0x80);
        packet_of(0xA4, 0x01);              /* it ends a wait: at once, but for this */
        CHECK(A.starts == n && p2_left(), "field %d: a visit before the main program's work in V-blank", i);
        tvstat = i & 1 ? 8 : 0;             /* V-BLANK-OUT comes a line before the picture: the flag may be up still, and the counter is at 1FF */
        beam_line = i % 4 ? 0x1FF >> dense : 0;
        if (i % 7 == 6) {                   /* the game's routine lasted till the pads are near */
            tvstat = 0, beam_line = 200;
            ls_p2_after();
            CHECK(A.starts == n, "field %d: a visit where the pads are read", i);
            continue;
        }
        ls_p2_after();
        CHECK((A.starts > n) == !picture_due, "field %d: %d visits behind V-BLANK-OUT", i, (int)A.starts - n);
        n = (int)A.starts;
        ls_p2_after();
        CHECK(A.starts == n, "field %d: a second visit without a V-BLANK-IN", i);
    }
    picture_due = 0;
    for (i = 0; i < 4; i++) {               /* V-BLANK-IN comes while a status read of a wait has the interrupts masked for a moment */
        beam_line = 100, tvstat = 0;
        (void)status();
        n = (int)A.starts;
        tvstat = 8, beam_line = LS_P2_TOP, ist |= 1;
        (void)status();
        CHECK(A.starts == n, "wait %d: a masked status read visits in V-blank", i);
        CHECK(visits_of(0x06003C44, 2) == 0, "wait %d: a visit in V-BLANK-IN", i);
        tvstat = 0, beam_line = 0x1FF >> dense;
        ls_p2_after();
        CHECK(A.starts > n, "wait %d: no visit behind V-BLANK-OUT", i);
    }
    for (i = 0; i < 4; i++) {               /* a wait with interrupts masked all the time: its reads in the picture visit, those in V-blank do not */
        n = (int)A.starts;
        tvstat = 8, beam_line = LS_P2_TOP;
        for (k = 0; k < 300; k++)
            (void)status();
        CHECK(A.starts == n, "masked field %d: a visit in V-blank", i);
        tvstat = 0, beam_line = 20;
        for (k = 0; k < 300; k++)
            (void)status();
        CHECK(A.starts > n, "masked field %d: no visit in the picture", i);
    }
    ist = 0;
    visits_of(0x06003C44, 2);               /* the call is over before V-BLANK-OUT */
    ls_p2_end();
    n = (int)A.starts, tvstat = 0, beam_line = 0;
    ls_p2_after();
    CHECK(A.starts == n, "a visit after the end");
    fresh(1, 71);                           /* a load: the fields without a visit are counted from the last one */
    held_back = 0, padw = 1, idle_at = 0x06006000, idle_span = 0x40;
    ls_p2_begin();
    for (i = 0; i < 24; i++) {
        beam_line = 0;
        (void)visits_of(i < 8 ? 0x06006000 : 0x06005FFE, 2);
        tvstat = 0, beam_line = 0, n = (int)A.starts;
        ls_p2_after();
        CHECK((A.starts > n) == (i < 8 || i % 4 == 3), "field %d: %d visits", i, (int)A.starts - n);
    }
    held_back = 1, idle_at = idle_span = 0;
    held_back = after = 0;
}

/* A game that looks for V-blank itself, while a visit in V-BLANK-IN lasts longer than a short one (240 lines: 1.46 ms), would never see it and stand
 * still for ever: the 4th such field in a row without a packet has no visit. One that ends just inside V-blank may hide it as well: the 13th. A game that steps keeps them all. */
static void a_hidden_vblank(void)
{
    int i, n, k;

    if (!LS_P2_LATE)
        return;
    for (k = 0; k < 4; k++) {                    /* 2, 3: a game without packets to be known */
        fresh(1, 71);
        poll_every = 100, idle_at = idle_span = 0, held_back = k < 2, keeps_free = k > 1, padw = k < 2;
        ls_p2_begin();
        for (i = n = 0; i < 40; i++) {
            long was = A.starts;

            vb_ends_after = k & 1 ? 0 : 1;          /* it ends during the visit; or it lasts */
            vblank(0);
            CHECK(A.starts - was <= 1, "%ld visits in field %d", A.starts - was, i);
            if (A.starts == was) {
                n++;
                CHECK(LS_P2_VBLANK(), "field %d has no visit and still no V-blank", i);
            }
            vb_ends_after = 0;
        }
        CHECK(k & 1 ? n == 3 : n == 10, "V-blank %s: %d of 40 fields without a visit", k & 1 ? "to be seen" : "hidden", n);
    }
    fresh(1, 71);
    poll_every = 100, idle_at = idle_span = 0, held_back = 1, padw = 1;
    ls_p2_begin();
    for (i = 0; i < 40; i++) {                  /* a step every 3rd field */
        long was = A.starts;

        if (i % 3 == 0)
            packet_of(0xA6, 0x00);
        vb_ends_after = 1, vblank(0), vb_ends_after = 0;
        keeps_free = 0;
        CHECK(A.starts - was >= 1, "a game that steps has %ld visits in field %d", A.starts - was, i);
    }
    held_back = 0;
}

static void a_game_at_work(void)
{
    int i, n;

    if (!LS_P2_LATE)
        return;
    fresh(1, 67);
    poll_every = 100, idle_at = 0x06006000, idle_span = 0x40;
    ls_p2_begin();
    for (i = 0; i < 10; i++)
        CHECK(visits_of(i & 1 ? 0x06006000 : 0x0600603E, 2), "no visit in field %d of an idle game", i);
    for (i = n = 0; i < 12; i++) {
        int v = visits_of(i & 1 ? 0x06006040 : 0x06005FFE, 2);

        n += v;
        CHECK(v == (i % 4 == 3), "field %d of a load: %d", i, v);
    }
    CHECK(n == 3, "%d visits in 12 fields of a load", n);
    padw = 1;
    packet_of(0xA6, 0x00);
    CHECK(!visits_of(0x06003C44, 2), "a step's packet is taken for a wait");
    packet_of(0xA6, 0x80);                      /* the hook waits: at 150, below the last line for a visit of the wait's own */
    beam_line = 150;
    for (i = 0; i < 6; i++)
        CHECK(visits_of(0x06003C44, 2), "no visit in field %d of a wait", i);
    beam_line = 0;
    seen();
    n = (int)A.starts;
    packet_of(0xA5, 0x80);
    CHECK(A.starts == n, "a second packet of the wait has a visit of its own");
    packet_of(0xA3, 0x00);
    CHECK(A.starts == n, "a packet of the other kind is taken for the wait's end");
    packet_of(0xA4, 0x01);
    CHECK(A.starts > n && !p2_left(), "the packet that ends the wait has none");
    n = (int)A.starts;
    packet_of(0xA4, 0x01);
    CHECK(A.starts == n, "the packet after it has one");
    CHECK(visits_of(0x06006010, 2), "it does not leave when the game idles");
    for (i = 0; i < 3; i++)
        CHECK(!visits_of(0x06001000, 2), "the wait does not end");
    CHECK(visits_of(0x06006010, 2), "no visit when it idles again");
    for (i = 0; i < 3; i++)
        CHECK(!visits_of(0x06001000, 2), "the count does not begin again");
    CHECK(visits_of(0x06001000, 2), "a 4th field without a visit");
}

/* The game waits in its own V-BLANK-IN routine, on into the next fields: their interrupts cannot come, so the looks visit. */
static int long_wait;
static void waits_in_there(void)
{
    int i;

    long_wait = A.starts;
    (void)status();
    CHECK(A.starts == long_wait, "a look in V-BLANK-IN's routine visits in the field it came in");
    for (i = 1; i <= 3; i++) {
        tvstat = 0, (void)status();
        tvstat = 8, ist |= 1, (void)status();
        CHECK(A.starts >= long_wait + i, "no visit in field %d of a wait in V-BLANK-IN's routine", i);
    }
}
static void a_wait_in_the_games_interrupt(void)
{
    fresh(1, 61);
    ls_p2_begin();
    vblank(0), tvstat = 0, (void)status();
    games = waits_in_there;
    vblank(0);
    games = 0;
}

/* A visit from V-BLANK-IN is over at a fixed line, whatever is to go, comes down or fails: at 100 before the pads are read, at 24 where a game
 * at work clears a flag and then waits for the draw end to set it. Saturn Bomberman's movie: the draw end is 4,792 us after V-BLANK-IN; two
 * consoles hung after a visit of 16 bytes, 4,983 us. */
static double a_timed_field(unsigned long at)
{
    double end;

    timed = 1, us = 120, tvstat = 8, ist |= 1, pc = at;
    ack_at = 0;
    interrupt();
    end = us;
    timed = 0, tvstat = 0;
    (void)status();
    return end;
}
/* Over at line 24, with bytes both ways that ask for more than one frame: the adapter is not left in the middle of one. */
static void no_frame_left_open(void)
{
    int i, h, open = 0, begun = 0;

    if (!LS_P2_LATE)
        return;
    for (h = P2_LEAST; h <= 100; h += h < P2_CALM ? P2_CALM - P2_LEAST : 60) {
        fresh(1, 29);
        until = 24, chunk = 8;
        ls_p2_begin();
        for (i = 0; i < 4; i++)
            vblank(0), tvstat = 0, (void)status();
        P2.hold = (unsigned char)h, ack_us = 0;
        for (i = 0; i < 40; i++)
            p2_wr((unsigned char)i), A.to[A.tot++] = (unsigned char)i;
        for (i = 0; i < 12; i++) {
            long was = A.starts;

            (void)a_timed_field(0x06006010);
            open += P2.busy != 0, begun += A.starts > was;
            while (p2_rd(5) & 1)
                (void)p2_rd(0);
        }
    }
    CHECK(begun == 36 && !open, "over at line 24: %d fields with a visit, %d left a frame open", begun, open);
    until = 100, chunk = 16;
}
static double worst;
static int longest, stopped, stops;
/* gone: 0 nothing fails, 1 a frame is sent again, 2 not plugged in, else the adapter stands still after gone - 3 bits */
static void one_case(int late, int hold, double ack, int up, int down, int gone)
{
    unsigned char got[64];
    int i, f, n = 0, whole = gone < 2 && ack <= 5;

    fresh(1, 73);
    idle_at = 0x06006000, idle_span = 0x40, poll_every = 100, padw = 1, until = late, chunk = late == 24 ? 8 : 16;
    ls_p2_begin();
    for (i = 0; i < 4; i++)
        vblank(0), tvstat = 0, (void)status();
    P2.hold = (unsigned char)hold;
    for (i = 0; i < up; i++)
        p2_wr((unsigned char)(i + 1));
    for (i = 0; i < down; i++)
        A.to[A.tot++] = (unsigned char)(i + 101);
    A.fromn = 0, ack_us = ack;
    A.deaf = gone == 1, A.present = gone != 2, A.gone = gone > 2 ? gone - 1 : 0;
    for (f = 0; f < 60; f++) {
        double end;

        if (!whole && f == (gone > 2 ? 1 + gone % 3 : 12))      /* it is back, in the middle of the frame it was left in */
            stops += gone > 2, stopped += A.gone == 1, ack_us = 0, A.gone = 0, A.present = 1;
        end = a_timed_field(gone > 2 ? 0x06006010 : 0x06001000);     /* a visit in every field, or the adapter is back before the first */

        if (end > worst)
            worst = end;
        while (p2_rd(5) & 1)
            got[n++ & 63] = p2_rd(0);
        if (n == down && A.fromn == up && P2_USED(P2.th, P2.tt) == 0)
            break;
    }
    if (whole && f > longest)
        longest = f;
    CHECK(n == down && A.fromn == up, "up %d of %d, down %d of %d after %d fields (until %d, hold %d, acknowledge %.0f us, case %d)",
          (int)A.fromn, up, n, down, f, late, hold, ack, gone);
    for (i = 0; i < up && i < A.fromn; i++)
        CHECK(A.from[i] == i + 1, "byte %d up is %d", i, A.from[i]);
    for (i = 0; i < down && i < n; i++)
        CHECK(got[i] == i + 101, "byte %d down is %d", i, got[i]);
}
static void over_at_its_line(void)
{
    static const int bytes[] = { 0, 6, 16, 40 };
    static const double acks[] = { 0, 5, 20, 100, 400, 1100 };
    static const struct { int line; double by; } t[] = { { 100, 9100 }, { 24, 4500 } };   /* 9215 with a wait for the first bit that does not look at the line */
    int k, h, a, u, d, g;

    if (!LS_P2_LATE)
        return;
    for (k = 0; k < 2; k++) {
        worst = 0, longest = 0;
        for (h = P2_LEAST; h <= 100; h += h < P2_CALM ? P2_CALM - P2_LEAST : 60)
            for (u = 0; u < 4; u++)
                for (d = 0; d < 4; d++) {
                    for (a = 0; a < 6; a++)
                        for (g = 0; g < 3; g++)
                            one_case(t[k].line, h, acks[a], bytes[u], bytes[d], g);
                    for (g = 3; g < 3 + 22 * 8; g++)        /* at every bit of the longest frame */
                        one_case(t[k].line, h, 0, bytes[u], bytes[d], g);
                }
        for (a = 2; a < 5; a++)
            for (g = 3 + 44 * 8 - 70; g < 3 + 44 * 8 + 4; g++)  /* in the second frame, and as the third begins */
                one_case(t[k].line, 40, a, 40, 0, g);
        printf("stops %d, in a visit %d\n", stops, stopped);
        CHECK(stopped > stops / 10 * 9, "only %d of %d stops came in a visit", stopped, stops);
        printf("until_%d_us %.0f\nuntil_%d_fields %d\n", t[k].line, worst, t[k].line, longest);
        CHECK(worst < t[k].by, "a visit that is over at line %d ends %.0f us after V-BLANK-IN", t[k].line, worst);
    }
    /* An adapter that is too slow for good: no visit ends by itself. The speed stays as it was, and the call is lost in the end. */
    one_case(100, P2_CALM, 0, 0, 0, 0);
    ack_us = 900;
    g = (int)A.starts;
    (void)a_timed_field(0x06006010);
    CHECK(A.starts - g == 1, "%ld frames in a field whose visit was cut off", A.starts - g);
    for (d = 1; d < 5; d++)
        (void)a_timed_field(0x06006010);
    CHECK(P2.hold == P2_CALM, "a visit that was cut off makes the next ones slower: %d", P2.hold);
    for (; d < 1000 && (p2_rd(6) & 0x80); d++)
        (void)a_timed_field(0x06006010);
    CHECK(d > 100 && d < 1000, "too slow for good: the call is lost after %d fields", d);
    printf("too_slow_fields %d\n", d);
    ack_us = 0, until = 100, chunk = 16;
}

/* An adapter whose every frame is too slow for 5.5 s: a modem's call lives through it (the helper waits 6 s for a hook that says it waits), so
 * this one does too, in the game's steps and in a wait, where a field has more visits than one. For good, it is lost. */
static void a_slow_spell(void)
{
    int f, w, left;

    for (w = 0; w < 2; w++) {
        fresh(1, 74);
        idle_at = 0x06006000, idle_span = 0x40, poll_every = 100, padw = 1, until = 100, chunk = 16;
        ls_p2_begin();
        for (f = 0; f < 10; f++)
            (void)a_timed_field(0x06006010);
        ack_us = 900, left = 0;
        for (f = 0; f < 1000; f++) {
            (void)a_timed_field(0x06006010);
            timed = 1, tvstat = 0;
            if (us < 3700)
                us = 3700;
            if (f % (w ? 30 : 1) == 0)
                packet_of(0xA6, w ? 0x80 : 0);
            for (; w && us < 13500; us += 5)
                (void)status();
            timed = 0;
            if (!left && f == 330)
                left = p2_rd(6) & 0x80;
            if (!(p2_rd(6) & 0x80))
                break;
        }
        printf("slow_%s_fields %d\n", w ? "wait" : "play", f);
        CHECK(left && f < 420, "%s: the call is lost after %d fields", w ? "a wait" : "steps", f);
    }
    ack_us = 0;
}

/* Frames follow each other while bytes are left, three in a field; what is left then goes in the next one, though the game is at work. */
static void more_at_once(void)
{
    static const struct { int up, down, frames, came, went; } t[] = {
        { 0, 0, 1, 0, 0 }, { 16, 15, 1, 15, 16 }, { 17, 0, 2, 0, 17 }, { 40, 0, 3, 0, 40 }, { 60, 0, 3, 0, 48 }, { 0, 40, 3, 32, 0 } };
    int i, k, n;

    for (k = 0; k < (int)(sizeof t / sizeof *t); k++) {
        fresh(1, 79);
        poll_every = 100, padw = 1, idle_at = 0x06006000, idle_span = 0x40;
        ls_p2_begin();
        for (i = 0; i < 6; i++)
            (void)visits_of(0x06006010, 1);
        for (i = 0; i < t[k].up; i++)
            p2_wr((unsigned char)i);
        for (i = 0; i < t[k].down; i++)
            A.to[A.tot++] = (unsigned char)i;
        A.fromn = 0, n = (int)A.starts;
        (void)visits_of(0x06006010, 1);
        n = (int)A.starts - n;
        for (i = 0; p2_rd(5) & 1; i++)
            (void)p2_rd(0);
        CHECK(n == t[k].frames && i == t[k].came && A.fromn == t[k].went, "%d up, %d down: %d frames brought %d, took %ld",
              t[k].up, t[k].down, n, i, A.fromn);
        if (t[k].up == 60) {
            CHECK(visits_of(0x06001000, 1) && A.fromn == 60, "the rest does not go in the next field: %ld of 60", A.fromn);
            CHECK(!visits_of(0x06001000, 1), "and then another visit while the game is at work");
        }
    }
    for (k = 0; k < 2; k++) {                   /* a step's packet: one frame of its own only if the next one could not hold it all */
        fresh(1, 80);
        poll_every = 100, padw = 1, idle_at = 0x06006000, idle_span = 0x40;
        ls_p2_begin();
        for (i = 0; i < 6; i++)
            (void)visits_of(0x06006010, 1);
        for (i = 0; i < (k ? 25 : 11); i++)
            p2_wr((unsigned char)i);
        n = (int)A.starts;
        packet_of(0xA6, 0);
        CHECK(A.starts - n == k, "%ld frames after a packet with %d bytes before it", A.starts - n, k ? 25 : 11);
    }
}

/* LS_P2_FULL 0. The other console's input is 16 bytes a step, two fields of the game's: one full frame, and the adapter has no more. A second one brings
 * the same bytes again and a third begins too late to end. 17 bytes up still take two at once. What a wait or a load leaves standing goes down by 8 bytes
 * a step, though this adapter sends every full frame twice; one that sends the next bytes ahead of the receipt takes 16. */
static void a_full_frame_is_all(void)
{
    int i, k, n, got, step, most_left = 0;

    fresh(1, 81);
    full_asks = 0, poll_every = 100, padw = 12, held_back = 1, until = 100, chunk = 16;
    ls_p2_begin();
    for (i = 0; i < 6; i++)
        (void)visits_of(0x06001000, 1);
    for (step = got = 0; step < 40; step++) {
        for (i = 0; i < (step == 20 ? 80 : 16); i++)        /* five steps' at once */
            A.to[A.tot++] = (unsigned char)i;
        n = (int)A.starts;
        (void)visits_of(0x06001000, 1);
        CHECK(A.starts - n == 1, "step %d: %ld frames for one full one", step, A.starts - n);
        for (P2H.none = 0, i = 0; i < 17; i++)              /* as after a packet of the hook's */
            p2_wr((unsigned char)i);
        k = (int)A.fromn, n = (int)A.starts;
        (void)visits_of(0x06001000, 1);
        CHECK(A.fromn - k == 17 && A.starts - n == 2, "step %d: %ld of 17 bytes left in %ld frames", step, A.fromn - k, A.starts - n);
        for (; p2_rd(5) & 1; got++)
            (void)p2_rd(0);
        if (A.tot - got > most_left)
            most_left = (int)(A.tot - got);
        CHECK((step >= 20 && step < 28) || A.tot - got <= 16, "step %d: %ld bytes wait at the adapter", step, A.tot - got);
    }
    printf("full_frame_left %d\n", most_left);
    full_asks = 1, held_back = 0;
}

static void packet_of_seven(void)               /* A4 with two bytes of pad; its info byte is 0 */
{
    static const unsigned char b[7] = { 0xA4, 0x80, 0x80, 0x80, 0, 0x80, 0x80 };
    int i;

    for (i = 0; i < 7; i++)
        hook_wr(b[i]);
}

/* LS_P2_CLEAR: a game that asks for its frame change in V-BLANK-OUT. Behind a full frame its packet adds an exchange: not at line 258, where
 * it would keep that interrupt out, but at 228, in the picture, and when the packet ends a wait. */
static void a_packet_close_to_the_picture(void)
{
    static const struct { int line, ends, frames; } at[] = { { 228, 0, 1 }, { 232, 0, 1 }, { 233, 0, 0 }, { 258, 0, 0 }, { 261, 0, 0 }, { 30, 0, 1 }, { 258, 1, 1 } };
    int i, k, n, got, most_up, across, back;

    if (!LS_P2_LATE)
        return;
    for (i = 0; i < (int)(sizeof at / sizeof *at); i++) {
        fresh(1, 83);
        poll_every = 100, held_back = 1, padw = 2, until = 24, chunk = 8, clear_at = 233;
        ls_p2_begin();
        for (k = 0; k < 4; k++)
            vblank(0);
        timed = 1, ack_us = 5.5, P2.hold = P2_LEAST, ack_at = 0;
        us = at[i].line >= 224 ? (at[i].line - 224) * 63.5 + 10 : 2415 + at[i].line * 63.5 + 10;
        tvstat = us < 2415 ? 8 : 0;
        P2.full = 1, P2H.wait = at[i].ends ? 0x80 : 0;
        n = (int)A.starts;
        packet_of_seven();
        CHECK(at[i].frames ? A.starts > n : A.starts == n, "line %d, the end of a wait %d: %ld exchanges behind the packet", at[i].line, at[i].ends, A.starts - n);
        timed = 0;
    }
    /* 400 steps of a field, the packet at line 257, a bundle of 4 bytes down each. Every 40th field the line stood still: what it owed comes at once,
     * 2, 3, 4 or 24 bundles. How long a byte waits at the adapter, with the switch and without */
    for (k = 0; k < 8; k++) {
        static const int late[] = { 2, 3, 4, 24 };
        static int came[4000];

        fresh(1, 83);
        poll_every = 100, held_back = 1, padw = 2, until = 24, chunk = 8, clear_at = k & 1 ? 233 : 0;
        ls_p2_begin();
        for (i = 0; i < 4; i++)
            vblank(0);
        timed = 1, ack_us = 5.5, P2.hold = P2_LEAST;
        A.ahead = 1;
        for (got = most_up = across = back = i = 0; i < 400; i++) {
            int owed = i % 40 > 40 - late[k / 2] ? 0 : i >= 40 && i % 40 == 0 ? 4 * late[k / 2] : 4;

            us = 120, ack_at = 0, tvstat = 8, ist |= 1;
            for (n = 0; n < owed; n++)
                came[A.tot] = i, A.to[A.tot++] = (unsigned char)n;
            if (P2_USED(P2.th, P2.tt) > most_up)
                most_up = P2_USED(P2.th, P2.tt);
            interrupt();
            if (us < 33 * 63.5 + 10)
                us = 33 * 63.5 + 10;
            tvstat = 8;
            n = (int)A.starts;
            packet_of_seven();
            across += A.starts != n;
            for (; p2_rd(5) & 1; got++) {
                (void)p2_rd(0);
                if (i - came[got] > back)
                    back = i - came[got];
            }
        }
        timed = 0;
        printf("clear_%d_late_%d across %d, most up %d, a byte waits %d fields at most\n", clear_at, late[k / 2], across, most_up, back);
        CHECK(k & 1 ? !across : across > 0, "%d exchanges across V-BLANK-OUT", across);
        CHECK(most_up <= 14, "%d bytes wait for the adapter", most_up);
        CHECK(back <= (late[k / 2] + 1) / 2, "%d bundles at once: a byte waits %d fields", late[k / 2], back);
        CHECK(A.tot - got <= 4, "%ld bytes stay at the adapter", A.tot - got);
    }
    clear_at = held_back = 0, until = 100, chunk = 16, tvstat = 0;
}

/* A movie: a visit at V-BLANK-IN in every field, though the game is at work, but none while it waits for its frame change. */
static void a_movie(void)
{
    int i, n;

    fresh(1, 71);
    poll_every = 100, padw = 1, idle_at = 0x06006000, idle_span = held_back ? 0 : 0x40;
    ls_p2_begin();
    for (i = 0; i < 6; i++)
        vblank(0), tvstat = 0;
    for (film_now = 1, i = n = 0; i < 8; i++)
        n += visits_of(0x0609438A, 0) != 0;
    CHECK(n >= (held_back ? 6 : 8), "%d of 8 fields of a movie have a visit", n);     /* the one kept free for the game (a_hidden_vblank) */
    packet_of(0xA6, 0x80);                      /* a wait does not change that, nor do bytes left */
    for (i = 0; i < 40; i++)
        p2_wr((unsigned char)i);
    for (film_now = 2, i = 0; i < 20; i++)
        CHECK(!visits_of(i & 1 ? 0x0609DA44 : 0x06006010, 0), "a visit in field %d of the wait for a frame change", i);
    film_now = 1;
    CHECK(visits_of(0x0609438A, 0) || (held_back && visits_of(0x0609438A, 0)), "none after it");
    film_now = 0;
}

static void an_end_before_it_began(void)
{
    fresh(1, 1);
    vblank(0);
    ls_p2_end();
    CHECK(A.writes == 0 && A.reads == 0, "port 2 was touched before the link began");
    CHECK(ls_p2_on == LS_P2_OVER, "an end before the first access is not kept");
}

/* Steps, now and then a wait of some fields with interrupts masked, both directions full. */
static void both_ways(int noise)
{
    static unsigned char tx[20000], got[20000];
    long n = 20000, sent = 0, gotn = 0, i, f;

    fresh(1, 7);
    for (i = 0; i < n; i++)
        tx[i] = (unsigned char)rnd(256), A.to[A.tot++] = (unsigned char)(tx[i] ^ 0x55);
    ls_p2_begin();
    A.noise = noise;
    for (f = 0; f < 40000 && (gotn < n || A.fromn < n); f++) {
        int masked = rnd(4) == 0;

        vblank(masked);
        for (i = rnd(4); i >= 0; i--)
            (void)status();                     /* the masked wait's polls; more of them than one visit's worth */
        if (masked && rnd(2))
            interrupt();                        /* let in while V-blank still lasts */
        tvstat = 0;
        if (masked && (ist & 1))
            interrupt();                        /* let in late */
        for (i = 0; i < 48 && (status() & 1) && gotn < n; i++)
            got[gotn++] = p2_rd(0);
        if (sent < n && (status() & 0x20)) {
            int k = 1 + rnd(16);

            while (k-- && sent < n)
                p2_wr(tx[sent++]);
        }
        if (rnd(5) == 0)                        /* nobody reads for a while: the ring fills */
            for (i = 0; i < 12; i++)
                vblank(0), tvstat = 0;
    }
    CHECK(gotn == n && A.fromn == n, "%ld of %ld received, %ld arrived", gotn, n, A.fromn);
    for (i = 0; i < gotn && got[i] == (tx[i] ^ 0x55); i++)
        ;
    CHECK(i == n, "byte %ld to the Saturn differs", i);
    CHECK(!memcmp(A.from, tx, (size_t)n), "the bytes from the Saturn differ");
    CHECK(noise || A.carried <= n + P2_MAX, "%ld bytes carried for %ld", A.carried, n);  /* the receipt's frame holds none */
    CHECK(outside == 0, "%ld frames began in the picture", outside);
    CHECK(most == P2_VISITS, "%ld frames in one field", most);
    CHECK(A.justs == 0 && A.hangups == 0 && A.down0 == 0, "just started %ld, hang-ups %ld", A.justs, A.hangups);
    CHECK(p2_rd(6) & 0x80, "no carrier");
    CHECK(noise || P2.hold == P2_LEAST, "the wait after each bit is %d", P2.hold);
    printf("both_ways_%d_fields %ld\n", noise, fields);
}

/* A cable that needs the longer waits: the short ones are given up at the first bad frame and tried again every 64 visits; nothing is lost. */
static void a_worse_cable(void)
{
    int i, n = 0, calm = 0;

    fresh(1, 5);
    tight = 1;
    ls_p2_begin();
    CHECK(P2_DATA < P2_SETUP && P2.hold == P2_LEAST, "a game does not begin with the short waits");
    for (i = 0; i < 1000; i++) {
        p2_wr((unsigned char)i), A.to[A.tot++] = (unsigned char)i;
        vblank(0), tvstat = 0;
        for (; status() & 1; n++)
            CHECK(p2_rd(0) == (unsigned char)n, "byte %d to the Saturn differs", n);
        calm += P2.hold == P2_CALM && P2_DATA == P2_SETUP;
    }
    CHECK(calm > 950, "the old waits in %d of 1000 fields", calm);
    CHECK(P2.fails + 1 >= P2.visits / 64 && P2.fails <= P2.visits / 64 + 1, "%lu bad frames in %lu visits", P2.fails, P2.visits);
    CHECK(n > 990 && A.fromn > 990, "%d down and %ld up of 1000", n, A.fromn);
    A.noise = tight = 0;
    P2.hold = P2_CALM;                  /* a single one on a good cable */
    for (i = 0; i < 70 && P2.hold != P2_LEAST; i++)
        vblank(0), tvstat = 0, (void)status();
    CHECK(i > 1 && i < 66, "fast again after %d fields", i);
}

/* LS_P2_BRIEF. V-BLANK-IN comes while a status read masks it for a moment: it comes in right after, with the game's work first and then the visit. A wait
 * that is masked itself has its visit from the read, and that interrupt, when it comes at last, none. */
static void a_brief_mask(void)
{
    int i;
    long n;

    brief = 1;
    fresh(1, 71);
    ls_p2_begin();
    for (i = 0; i < 10; i++) {
        tvstat = 0;
        (void)status();
        n = A.starts;
        vblank(1);
        (void)status();
        CHECK(A.starts == n, "field %d: the read visits, and V-BLANK-IN waits for it", i);
        interrupt();
        CHECK(A.starts > n, "field %d: no visit behind V-BLANK-IN", i);
    }
    for (i = 0; i < 10; i++) {
        tvstat = 0, locked = 1;
        (void)status();
        n = A.starts;
        vblank(1);
        (void)status();
        CHECK(A.starts > n, "masked field %d: no visit", i);
        CHECK(locked == 1, "masked field %d: let in", i);
        n = A.starts, locked = 0;
        interrupt();
        CHECK(A.starts == n, "masked field %d: a second visit when the interrupt comes", i);
    }
    brief = 0;
}

/* A long wait with interrupts masked: only its own status reads can visit. */
static void masked_wait(void)
{
    int i, k, got = 0;

    fresh(1, 11);
    ls_p2_begin();
    A.to[A.tot++] = 0x77;
    (void)status();
    for (i = 0; i < 10; i++) {
        vblank(1);
        for (k = 0; k < 5; k++)
            got |= status() & 1;
        tvstat = 0;
        (void)status();
    }
    CHECK(got && p2_rd(0) == 0x77, "a masked wait got nothing");
    CHECK(A.starts == 10 * P2_VISITS && outside == 0, "%ld frames in 10 masked fields, %ld in the picture", A.starts, outside);
}

/* More to send than the link carries: each packet waits for THRE and none loses a byte. */
static void crowded(void)
{
    long i, k, sent = 0;

    fresh(1, 13);
    ls_p2_begin();
    for (i = 0; i < 400; i++) {
        vblank(0), tvstat = 0;
        for (k = 0; k < 4; k++)
            if (status() & 0x20) {
                int b = 16;

                while (b--)
                    p2_wr((unsigned char)sent++);
            }
    }
    for (i = 0; i < 40; i++)
        vblank(0), tvstat = 0;
    for (i = 0; i < A.fromn && A.from[i] == (unsigned char)i; i++)
        ;
    CHECK(A.fromn == sent && i == sent, "%ld of %ld arrived, byte %ld differs", A.fromn, sent, i);
}

/* V-BLANK-OUT comes during a visit and the game's step in it waits for bytes that only a visit brings. */
static int nests, ending, stalls, waits = 1;    /* waits: how many V-blanks the step inside sees begin */
static int vbi, step;                           /* it is V-BLANK-IN; it is V-BLANK-OUT's step, which writes a packet */
static int packet(unsigned char sync, int bytes);

static void nested(void)
{
    int i;

    nests++;
    if (ending) {
        ending = 0;
        ls_p2_end();
        return;
    }
    if (vbi) {
        if (step)                               /* and before it one more packet, from V-BLANK-OUT's handler */
            ls_p2_v[1].came = 0x80, tvstat = 0, packet(0xA6, 6), ls_p2_v[1].came = 0;
        vblank(0), tvstat = 0;
        return;
    }
    if (step) {
        long was = A.starts;
        int busy = P2.busy;                     /* 0: that visit has done its work */

        tvstat = 0;
        ls_p2_v[1].came = 0x80;
        packet(0xA6, 6);
        ls_p2_v[1].came = 0;
        CHECK(!busy || A.starts == was, "a visit began in the middle of another one");
        return;
    }
    if (stalls) {                               /* it waits for nothing, but so long that the adapter closes its frame */
        if (A.open)
            shut();
        return;
    }
    for (i = 0; i < waits; i++) {
        tvstat = 0;
        (void)status();
        (void)status();
        tvstat = 8, ist |= 1;                   /* it waits with interrupts masked: V-BLANK-IN is due */
        (void)status();
    }
    tvstat = 0;
    (void)status();
    if (ist & 1)
        interrupt();
}

/* New bytes in every field's one visit: the receipt of the last ones comes in the same frame. */
static void a_chunk_a_field(void)
{
    int f, i;

    fresh(1, 53);
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    for (f = 1; f <= 60; f++) {
        for (i = 0; i < 20 && !(p2_rd(5) & 0x20); i++)  /* after the loss, with a small ring */
            vblank(0), tvstat = 0;
        for (i = 0; i < 16; i++)
            p2_wr((unsigned char)(f + i));
        if (f == 30)
            A.deaf = 1;                         /* what was lost, and what came along with the word of it, go again */
        vblank(0), tvstat = 0;
        i = 16 * (f < 30 ? f : f - 2);
        CHECK(A.fromn >= i, "%ld of %d have left after field %d", A.fromn, i, f);
    }
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    for (f = i = 0; i < A.fromn; i++)
        f += A.from[i] != (unsigned char)(i / 16 + 1 + i % 16);
    CHECK(f == 0 && A.fromn == 960, "%ld of 960 arrived, %d wrong", A.fromn, f);
}

/* 12 bytes, the helper's three RESETs in one go, both ways, and an interrupt at every place in the visit that has them (up 2: in the
 * one after it, which has new bytes and waits for the receipt too): with 1, 2 or 3 visits of its own. The visit cut off has never happened: every byte comes, once. */
static void cut_anywhere(void)
{
    int w, up, i, last;
    long at, n, places = 0;

    for (w = 1; w <= 3; w++)
        for (up = 0; up < 3; up++)
            for (at = 1, last = 0; !last; at++) {
                fresh(1, 23);
                ls_p2_begin();
                vblank(0), tvstat = 0, vblank(0), tvstat = 0;       /* the continue is answered */
                for (i = 0; i < 40; i++)
                    if (up)
                        p2_wr((unsigned char)(i + 1));
                    else
                        A.to[A.tot++] = (unsigned char)(i + 1);
                if (up == 2)
                    vblank(0), tvstat = 0;
                waits = w, nest_in = at;
                vblank(0), tvstat = 0;
                last = nest_in != 0, nest_in = 0, waits = 1;
                CHECK(!A.open, "%s, place %ld: the adapter is left in the middle of a frame", up ? "up" : "down", at);
                for (i = 0; i < 12; i++)
                    vblank(0), tvstat = 0;
                for (n = 0; !up && status() & 1; n++)
                    if (p2_rd(0) != (unsigned char)(n + 1))
                        break;
                for (; up && n < A.fromn && A.from[n] == (unsigned char)(n + 1); n++)
                    ;
                CHECK(n == 40 && (up ? A.fromn == 40 : P2.rh == P2.rt), "%s, %d visits inside, place %ld: %ld of 40 right",
                      up ? "up" : "down", w, at, n);
                CHECK(P2.fails == 0, "%s, place %ld: counted as failed", up ? "up" : "down", at);
                places++;
            }
    printf("cut_places %ld\n", places);
}

/* One of the hook's packets, with bytes in it that look like a sync. */
static int packet(unsigned char sync, int bytes)
{
    int i;
    long looks = line_reads;

    for (i = 0; i < 20 && !(p2_rd(5) & 0x20); i++)  /* THRE, as ls_send waits for it */
        vblank(0), tvstat = 0;
    line_reads = looks;                         /* the visits' own looks are not the writes' */
    for (i = 0; i < bytes; i++)
        hook_wr(i ? (unsigned char)(0xA3 + i % 4) : sync);
    seen();
    return bytes;
}

/* A packet leaves as its last byte is written, also with the receipt of the one before it still to come; not below LS_P2_LAST, and
 * never on a disc without it. Other bytes between two packets do not shift the count. */
static void a_packet_leaves_at_once(void)
{
    static const struct { unsigned char sync; int padw, bytes; } t[] = {
        { 0xA5, 1, 5 }, { 0xA4, 1, 6 }, { 0xA6, 2, 6 }, { 0xA4, 2, 7 }, { 0xA3, 2, 11 }, { 0xA4, 4, 9 }, { 0xA6, 12, 16 }, { 0xA4, 12, 17 } };
    unsigned k;
    int i;
    long n, was;

    for (k = 0; k < sizeof t / sizeof *t; k++) {
        fresh(1, 37);
        ls_p2_begin();
        vblank(0), tvstat = 0, vblank(0), tvstat = 0;
        padw = t[k].padw, beam_line = 60;
        for (n = 0, i = 0; i < 6; i++) {
            if (i == 3)
                hook_wr(0x31), hook_wr(0x32), n += 2;
            n += packet(t[k].sync, t[k].bytes);
            CHECK(!LS_P2_LATE || A.fromn == n, "%02X, pad %d: %ld of %ld have left after packet %d", t[k].sync, padw, A.fromn, n, i);
            CHECK(P2H.left == 0, "%02X, pad %d: %d bytes still to come", t[k].sync, padw, P2H.left);
            if (i % 2)
                vblank(0), tvstat = 0;
        }
        for (i = 0; i < 8; i++)
            vblank(0), tvstat = 0;
        beam_line = LS_P2_LAST, was = A.starts;
        n += packet(t[k].sync, t[k].bytes);
        CHECK(A.starts == was, "%ld frames began where the pads are read", A.starts - was);
        for (i = 0; i < 8; i++)                 /* without LATE a new chunk goes every second field */
            vblank(0), tvstat = 0;
        CHECK(A.fromn == n, "%ld of %ld arrived", A.fromn, n);
        CHECK(LS_P2_LATE || outside == 0, "%ld frames in the picture without LATE", outside);
    }
    fresh(1, 59);                               /* written in V-blank before its visit: it goes with that one, and nobody runs after the receipt */
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    padw = 2, beam_line = 60;
    for (i = 0; i < 6; i++)
        p2_wr((unsigned char)i);
    was = A.starts;
    vblank(0), tvstat = 0;
    CHECK(A.starts == was + P2_VISITS && A.fromn == 6, "%ld frames for one that carries all", A.starts - was);
    fresh(1, 41);
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    for (i = 0; i < 6; i++) {                   /* more than the field's visits carry */
        was = line_reads;
        packet(0xA4, 7), packet(0xA4, 7), packet(0xA4, 7);
        CHECK(!LS_P2_LATE || line_reads == was, "without it a write looks at the beam %ld times", line_reads - was);
        vblank(0), tvstat = 0, (void)status();
    }
    CHECK(outside == 0 && most == (LS_P2_LATE ? 2 : P2_VISITS), "without it: %ld frames in the picture, %ld in a field", outside, most);
}

/* A game that steps every field pays for one visit a field, the one after its packet; without a packet V-BLANK-IN makes it. */
static void one_visit_a_field(void)
{
    int f;
    long was, n = 0;

    if (!LS_P2_LATE)
        return;
    fresh(1, 61);
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    padw = 2, beam_line = 10;
    packet(0xA6, 6), n = 6;
    for (f = 0; f < 40; f++) {
        A.to[A.tot++] = (unsigned char)f;
        was = A.starts;
        vblank(0), tvstat = 0;
        n += packet(0xA6, 6);
        CHECK(A.starts == was + 1 && A.fromn == n, "field %d: %ld visits, %ld of %ld have left", f, A.starts - was, A.fromn, n);
    }
    for (f = 0; status() & 1; f++)
        (void)p2_rd(0);
    CHECK(f >= 38, "%d of 40 bytes came", f);
    vblank(0), tvstat = 0;                      /* a load: no packets */
    for (f = 0; f < 5; f++) {
        was = A.starts;
        vblank(0), tvstat = 0;
        CHECK(A.starts == was + 1, "%ld visits in a field without a packet", A.starts - was);
    }
    packet(0xA6, 6), n += 6;                    /* and one too late for a visit of its own: that goes at V-BLANK-IN */
    beam_line = LS_P2_LAST;
    packet(0xA6, 6), n += 6;
    vblank(0), tvstat = 0;
    CHECK(A.fromn == n, "%ld of %ld have left at V-BLANK-IN", A.fromn, n);
}

/* What the hook does inside the game's own interrupt work must not hold that up: the main program and the game's other handlers wait for
 * its end (Saturn Bomberman's movie player cleared the draw-end flag after the draw end then, and hung). */
static long during;                             /* frames that began inside the game's V-BLANK-IN routine */
static void looks(void)  { long was = A.starts; (void)status(); during += A.starts - was; }
static void sends(void)  { long was = A.starts; packet(0xA6, 6); during += A.starts - was; }
static void both(void)   { looks(), sends(), looks(); }

static void the_games_interrupts_come_first(void)
{
    static void (*const what[])(void) = { looks, sends, both };
    int f, k;
    long was, n;

    if (!LS_P2_LATE)
        return;
    fresh(1, 67);                               /* V-BLANK-OUT's: the packet goes with the next V-BLANK-IN */
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    padw = 2, beam_line = 1, poll_every = 50;
    for (f = 1; f <= 20; f++) {
        ls_p2_v[1].came = 0x80, was = A.starts;
        (void)status(), packet(0xA6, 6), (void)status();
        CHECK(A.starts == was, "field %d: %ld frames began in V-BLANK-OUT's handler", f, A.starts - was);
        ls_p2_v[1].came = 0;
        vblank(0), tvstat = 0;
        CHECK(A.starts == was + 1 && A.fromn == 6 * f, "field %d: %ld visits, %ld of %d have left", f, A.starts - was, A.fromn, 6 * f);
    }
    for (k = 0; k < 3; k++) {                   /* V-BLANK-IN's: it goes in the same field, after the routine */
        fresh(1, 71);
        ls_p2_begin();
        vblank(0), tvstat = 0, vblank(0), tvstat = 0;
        padw = 2, beam_line = 1, poll_every = 50, games = what[k], during = 0;
        for (f = 1; f <= 20; f++) {
            if (f % 3)
                (void)status();                 /* a look in the picture, or none */
            was = A.starts;
            vblank(0), tvstat = 0;
            n = k ? 6 * f : 0;
            CHECK(during == 0, "%d, field %d: %ld frames began before the game's routine was done", k, f, during);
            CHECK(A.starts == was + 1 && A.fromn == n, "%d, field %d: %ld visits, %ld of %ld have left", k, f, A.starts - was, A.fromn, n);
        }
    }
    fresh(1, 73);                               /* looks that are no wait, a few in each field, never add up to one */
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    poll_every = 50, beam_line = 1, was = A.starts;
    for (f = 0; f < 60; f++) {
        for (k = 0; k < 6; k++)
            (void)status();
        vblank(0), tvstat = 0;
    }
    CHECK(A.starts == was + 60, "%ld visits in 60 fields without a wait", A.starts - was);
}

/* A wait's own visits, every so many status reads, not below LS_P2_LAST; what came is there for the same read. */
static void a_wait_looks_again(void)
{
    int i;
    long was;

    if (!LS_P2_LATE)
        return;
    fresh(1, 43);
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    poll_every = 50, beam_line = 60, was = A.starts;
    A.to[A.tot++] = 0x42;
    for (i = 0; i < 49; i++)
        CHECK(!(status() & 1), "a byte at read %d", i);
    CHECK(A.starts == was, "a visit before its time");
    CHECK(status() & 1 && p2_rd(0) == 0x42, "the byte is not there at read 50");
    beam_line = LS_P2_LAST, was = A.starts;
    for (i = 0; i < 500; i++)
        (void)status();
    CHECK(A.starts == was, "%ld frames began where the pads are read", A.starts - was);
}

/* The game has the display off: V-blank by TVSTAT all the time. The pads are read as ever, so no visit below LS_P2_LAST. */
static void the_display_is_off_at(unsigned line)
{
    int i;
    long was;

    if (!LS_P2_LATE)
        return;
    fresh(1, 43);
    ls_p2_begin();
    vblank(0), tvstat = 0, vblank(0), tvstat = 0;
    padw = 2, poll_every = 50, dark = 1, beam_line = line, was = A.starts;
    (void)status();                             /* in the picture; then the game turns it off */
    tvstat = 8;
    for (i = 0; i < 500; i++)
        (void)status();
    CHECK(A.starts == was, "a wait: %ld frames began where the pads are read", A.starts - was);
    packet(0xA6, 6);
    CHECK(A.starts == was, "a packet: %ld frames began where the pads are read", A.starts - was);
    beam_line = 60;
    packet(0xA6, 6);
    CHECK(A.starts > was && A.fromn == 12, "above it they leave: %ld of 12 bytes", A.fromn);
}

static void the_display_is_off(void)
{
    the_display_is_off_at(LS_P2_LAST);
}

/* The same in double density, from the picture's middle on: the counter says 224 and more there too. Of 240 lines the last 16 are no V-blank. */
static void the_display_is_off_in_double_density(void)
{
    dense = 1;
    the_display_is_off_at(130);
    the_display_is_off_at(230);
    dense = 0;
}

/* A visit in the picture (after a packet: how 0; a wait's: 1) and V-BLANK-IN at every place of it, and a packet written in V-BLANK-OUT
 * at every place of V-BLANK-IN's visit (2: that one has three frames at most), and both of them at every place of a packet's (3): each byte comes once, each way, and the last packet has left by
 * the next field. */
static void cut_in_the_picture(void)
{
    int how, i, last, n;
    long at, was, places = 0;

    if (!LS_P2_LATE)
        return;
    for (how = 0; how < 4; how++)
        for (at = 1, last = 0; !last; at++) {
            fresh(1, 47);
            ls_p2_begin();
            vblank(0), tvstat = 0, vblank(0), tvstat = 0;
            padw = 2, beam_line = 60, poll_every = how == 1 ? 3 : 0;
            for (i = 0; i < 20; i++)
                A.to[A.tot++] = (unsigned char)(i + 1);
            vbi = how != 2, step = how >= 2, nest_in = at, was = A.starts;
            if (how == 0 || how == 3)
                packet(0xA6, 6);
            else if (how == 1)
                for (i = 0; i < 3; i++)
                    (void)status();
            else
                vblank(0), tvstat = 0;
            last = nest_in != 0, nest_in = 0, vbi = step = 0;
            CHECK(!A.open, "%d, place %ld: the adapter is left in the middle of a frame", how, at);
            CHECK(how != 2 || A.starts <= was + 3, "place %ld: %ld visits, more than a field has", at, A.starts - was);
            vblank(0), tvstat = 0;
            n = how == 1 || (how == 2 && last) ? 0 : how == 3 && !last ? 12 : 6;
            CHECK(A.fromn == n, "%d, place %ld: %ld of %d bytes have left", how, at, A.fromn, n);
            packet(0xA6, 6);
            for (i = 0; i < 6; i++)
                vblank(0), tvstat = 0;
            n += 6;
            for (i = 0; i < A.fromn && A.from[i] == (i % 6 ? 0xA3 + i % 6 % 4 : 0xA6); i++)
                ;
            CHECK(A.fromn == n && i == n, "%d, place %ld: %ld arrived for %d, byte %d differs", how, at, A.fromn, n, i);
            for (i = 0; status() & 1; i++)
                if (p2_rd(0) != (unsigned char)(i + 1))
                    break;
            CHECK(i == 20, "%d, place %ld: byte %d of 20 to the Saturn", how, at, i);
            CHECK(P2.fails == 0, "%d, place %ld: counted as failed", how, at);
            places++;
        }
    printf("picture_places %ld\n", places);
}

/* The leave at every place of a visit: the adapter's frame is closed, the port the SMPC's, and the next program is answered. */
static void leave_anywhere(void)
{
    long at;
    int i, last, queued;

    for (queued = 0; queued < 2; queued++)
        for (at = 1, last = 0; !last; at++) {
            fresh(1, 29);
            ls_p2_begin();
            vblank(0), tvstat = 0, vblank(0), tvstat = 0;
            A.to[A.tot++] = 9;
            if (queued)
                p2_wr(5);
            nest_in = at, ending = 1;
            vblank(0), tvstat = 0;
            last = nest_in != 0, nest_in = 0;
            if (last) {
                ending = 0;
                break;
            }
            CHECK(!A.open, "place %ld: the adapter is left in the middle of a frame", at);
            CHECK(A.ddr == 0 && A.iosel == 0, "place %ld: DDR2 %02X IOSEL %02X", at, A.ddr, A.iosel);
            CHECK(!queued || (A.fromn == 1 && A.from[0] == 5), "place %ld: what was written did not leave", at);
            CHECK(A.cd && !A.hangups && !A.justs, "place %ld: the call did not stay", at);
        }
    if (!LS_P2_LATE)
        return;
    for (at = 1, last = 0, after = 1; !last; at++) {            /* and in a visit behind V-BLANK-OUT */
        fresh(1, 29);
        ls_p2_begin();
        for (queued = 0; queued < 3; queued++) {
            seen(), vblank(0), tvstat = 0, beam_line = 0;
            if (queued == 2) {
                for (i = 0; i < 40; i++)        /* more than one exchange carries: another would follow */
                    p2_wr((unsigned char)i);
                nest_in = at, ending = 1;
            }
            ls_p2_after();
        }
        last = nest_in != 0, nest_in = 0, ending = 0;
        if (!last)
            CHECK(!A.open && A.ddr == 0 && A.iosel == 0, "behind V-BLANK-OUT, place %ld: DDR2 %02X IOSEL %02X", at, A.ddr, A.iosel);
    }
    CHECK(at > 100, "a visit behind V-BLANK-OUT has %ld places", at);
    after = 0;
}

/* V-BLANK-OUT lasts at the same place of the visit in every field, so long that the adapter gives the frame up. */
static void cut_at_one_place(void)
{
    int i, up;

    if (!LS_P2_LATE)
        return;
    for (up = 0; up <= 16; up += 16) {          /* 0: no byte of ours asks for another visit */
        fresh(1, 31);
        ls_p2_begin();
        vblank(0), tvstat = 0, vblank(0), tvstat = 0;
        for (i = 0; i < 16; i++)
            A.to[A.tot++] = (unsigned char)i;
        for (i = 0; i < up; i++)
            p2_wr((unsigned char)i);
        stalls = 1;
        for (i = 0; i < 20; i++)
            nest_in = 200, vblank(0), tvstat = 0;
        stalls = 0, nest_in = 0;
        CHECK(A.fromn == up && P2_USED(P2.rh, P2.rt) == 16, "after 20 fields %ld of %d bytes have left and %d come", A.fromn, up,
              P2_USED(P2.rh, P2.rt));
    }
}

static void a_wait_inside_a_visit(void)
{
    long i, n = 3000, sent = 0, got = 0, wrong = 0;

    fresh(1, 17);
    ls_p2_begin();
    for (i = 0; i < n; i++)
        A.to[A.tot++] = (unsigned char)(i * 7);
    for (i = 0; i < 6000 && (got < n || A.fromn < sent || sent < n); i++) {
        nest_in = i % 3 ? 0 : 1 + rand() % 900;
        vblank(0), tvstat = 0;
        nest_in = 0;
        while (status() & 1)
            wrong += p2_rd(0) != (unsigned char)(got++ * 7);
        if (sent < n && status() & 0x20)
            p2_wr((unsigned char)sent++);
    }
    CHECK(nests > 100 && got == n && !wrong, "%ld of %ld received, %ld wrong, %d waits", got, n, wrong, nests);
    for (i = 0; i < A.fromn && A.from[i] == (unsigned char)i; i++)
        ;
    CHECK(A.fromn == sent && i == sent, "%ld of %ld arrived, byte %ld differs", A.fromn, sent, i);
    CHECK(P2.fails == 0 && P2.hold == P2_LEAST, "%ld visits that were cut off counted as failed", (long)P2.fails);
    vblank(0), tvstat = 0;
    nest_in = 40;                               /* the leave in the middle of a visit: the port stays the SMPC's */
    ending = 1;
    vblank(0);
    CHECK(!ending && A.ddr == 0 && A.iosel == 0, "a visit went on after the end: DDR2 %02X IOSEL %02X", A.ddr, A.iosel);
}

/* The game kept interrupts out until late in the picture: the SMPC, asked by the game's routine a moment ago, reads the pads now. */
static void held_up(void)
{
    fresh(1, 19);
    ls_p2_begin();
    vblank(1);
    tvstat = 0;
    interrupt();
    CHECK(A.starts == 0, "%ld frames after an interrupt that came in the picture", A.starts);
    vblank(0), tvstat = 0;
    CHECK(A.starts > 0, "no visit in the field after it");
    if (!LS_P2_LATE) {                          /* in time, but the game's own routine lasted into the picture */
        long was = A.starts;

        ls_p2_v[0].came = 8;
        ls_p2_field();
        CHECK(A.starts == was, "a visit after a routine that lasted into the picture");
    } else if (LS_P2_DENSE) {             /* the same, and how far: no visit where the pads are read, one before */
        long was = A.starts;

        ls_p2_v[0].came = 8, beam_line = 205;
        ls_p2_field();
        CHECK(A.starts == was, "a visit at line 205, after a routine that lasted into the picture");
        ls_p2_v[0].came = 8, beam_line = 60;
        ls_p2_field();
        CHECK(A.starts > was, "no visit at line 60");
        beam_line = 0;
    }
}

/* The visits stop when V-blank ends between two. */
static void the_mask(void)
{
    unsigned long level;

    for (level = 0; level < 16; level++) {
        lets = 0;
        CHECK(LS_P2_MASK(0x700000F1ul, level << 4 | 1) == 0x700000D1ul, "level %lu under a visit: %08lX", level, (unsigned long)LS_P2_MASK(0x700000F1ul, level << 4 | 1));
        lets = 1;
        CHECK(LS_P2_MASK(0x700000F1ul, level << 4) == (0x70000001ul | level << 4), "level %lu let in: %08lX", level, (unsigned long)LS_P2_MASK(0x700000F1ul, level << 4));
    }
    lets = 0;
}

static void short_vblank(void)
{
    int i;

    fresh(1, 3);
    ls_p2_begin();
    vb_ends_after = 1;
    for (i = 0; i < 50; i++)
        vblank(0), tvstat = 0;
    CHECK(most == 1, "%ld frames in one field", most);
}

static void the_end(void)
{
    int i;

    fresh(1, 5);
    ls_p2_begin();
    for (i = 0; i < 4; i++)
        vblank(0), tvstat = 0;
    for (i = 0; i < P2_RING - 1; i++)
        p2_wr((unsigned char)i);
    ls_p2_end();
    CHECK(A.fromn == P2_RING - 1, "%ld of %d bytes had left", A.fromn, P2_RING - 1);
    CHECK(A.ddr == 0 && A.iosel == 0, "port 2 is not the SMPC's: DDR2 %02X IOSEL %02X", A.ddr, A.iosel);
    CHECK(A.cd && !A.hangups && !A.justs, "the call did not stay");
    i = (int)A.writes;
    vblank(0), tvstat = 0;
    ls_p2_end();
    CHECK(A.writes == i, "the port was touched after the end");
}

#ifdef LS_P2_HANG
/* The game hangs up with everything masked: the adapter has heard it when the call is over, and the port is the game's. */
static void a_hang_up(void)
{
    int i, bad;

    for (bad = 0; bad < 2; bad++) {
        fresh(1, 6);
        p2_hung = 0;
        ls_p2_begin();
        for (i = 0; i < 4; i++)
            vblank(0), tvstat = 0;
        for (i = 0; i < 9; i++)
            p2_wr((unsigned char)i);
        A.drop = bad ? 3 : 0;
        ls_p2_hang();
        CHECK(A.hangups == 1 && !A.cd, "%d hang-ups, carrier %d", (int)A.hangups, A.cd);
        CHECK(A.ddr == 0 && A.iosel == 0, "port 2 is not the SMPC's: DDR2 %02X IOSEL %02X", A.ddr, A.iosel);
        CHECK(ls_p2_on == LS_P2_OVER, "it is not over");
    }
    p2_hung = 0;
}
#endif

static void unplugged(void)
{
    int i;

    fresh(1, 9);
    ls_p2_begin();
    for (i = 0; i < 4; i++)
        vblank(0), tvstat = 0;
    A.present = 0;
    for (i = 0; i < 500 && (p2_rd(6) & 0x80); i++)
        vblank(0), tvstat = 0, p2_wr(1);
    CHECK(i > 200 / P2_VISITS / 2 && i < 500, "the carrier went low after %d fields", i);
    CHECK((status() & 0x61) == 0x60, "a dead link still waits");
    i = (int)A.reads;
    vblank(0), ls_p2_end();
    CHECK(A.ddr == 0 && A.iosel == 0 && A.reads == i, "a dead link was visited at the end");
}

/* One and two wrong bits in the header that brings a receipt, every one of them, each way: it is acted on before the CRC, so its own
 * check must see them. */
static void wrong_bits(void)
{
    int way, i, j, k, took = 0;

    for (way = 0; way < 2; way++)
        for (i = 0; i < 24; i++)
            for (j = i; j < 24; j++) {
                unsigned m = 1u << i | 1u << j;
                int tt, tseq, rseq;
                long good;

                fresh(1, 3);
                ls_p2_begin();
                for (k = 0; k < 3; k++)
                    (void)p2_visit(P2_EVER);
                p2_wr(0x24), p2_wr(0x25);
                if (i & 1)
                    A.deaf = 1;                     /* the adapter does not have them: nor is there a receipt */
                (void)p2_visit(P2_EVER);
                A.hurt = 1, A.hurt_down = way ? 0 : m, A.hurt_up = way ? m : 0;
                good = A.frames, tt = P2.tt, tseq = P2.tseq, rseq = P2.rseq;
                (void)p2_visit(P2_EVER);
                took += way ? A.frames != good : P2.tt != tt || P2.tseq != tseq || P2.rseq != rseq;
                A.hurt = 0;
            }
    CHECK(!took, "%d headers with one or two wrong bits were taken", took);
}

int main(void)
{
    two_in_front_of_one_vector();
    the_games_pad_request();
    a_game_at_work();
    a_packet_that_waits();
    a_brief_mask();
    a_word_for_one_vblank();
    behind_vblank_out();
    the_ring_empties();
    visits_in_turns();
    a_hidden_vblank();
    for (last_line = 1; last_line >= 0; last_line--)
        a_packet_leaves_at_once(), one_visit_a_field(), the_games_interrupts_come_first(), a_wait_looks_again(), held_up(), behind_vblank_out(), visits_in_turns(), a_hidden_vblank();
    last_line = 0;
    no_frame_left_open();
    over_at_its_line();
    if (LS_P2_LATE)
        a_slow_spell(), a_movie(), held_back = 1, a_movie(), held_back = 0, more_at_once(), a_full_frame_is_all(), a_packet_close_to_the_picture();
    a_wait_in_the_games_interrupt();
    an_end_before_it_began();
    held_up();
    wrong_bits();
    the_mask();
    if (!LS_P2_LATE) {
        both_ways(0);
        both_ways(400);
        a_worse_cable();
        masked_wait();
        crowded();
        short_vblank();
    }
    a_chunk_a_field();
    a_wait_inside_a_visit();
    if (LS_P2_LATE)
        cut_anywhere(), leave_anywhere(), cut_at_one_place();
    a_packet_leaves_at_once();
    one_visit_a_field();
    the_games_interrupts_come_first();
    a_wait_looks_again();
    the_display_is_off();
    the_display_is_off_in_double_density();
    cut_in_the_picture();
    the_end();
#ifdef LS_P2_HANG
    a_hang_up();
#endif
    unplugged();
    if (fails)
        return 1;
    printf("ok\n");
    return 0;
}
