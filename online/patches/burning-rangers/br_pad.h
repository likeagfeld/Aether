/* Burning Rangers' pads in a session, shared by hook.c and host_pad.c: the wire's pad (lsnet LS_PADW 4, active high:
   R L D U St A C B | R X Y Z L 0 0 0 | X | Y, the stick a 3D pad's in analog mode, else 0) and the game's word (the parser 0x060071CC: bit 0 Up, 1 Down, 2 Left, 3 Right, 4 B, 5 C,
   6 A, 7 Start, 8 Z, 9 Y, 10 X, 11 R, 12 L), the teleport combo (L+R held BR_TELEPORT_STEPS steps; the game never
   sees L or R while both are down) and the seat probe (each console finds its own seat from the first bundles). */

#ifndef BR_STEPS_PER_S
#error "BR_STEPS_PER_S: the game's steps per second in a mission (NOTES.md)"
#endif

#define BR_START  0x0080            /* game word */
#define BR_ABC    0x0070
#ifdef LS_LEAVE_XYZ
#define BR_LEAVE  0x0780            /* X Y Z Start */
#else
#define BR_LEAVE  (BR_ABC | BR_START)
#endif
#define BR_LR     0x1800
#define BR_TELEPORT_STEPS (3 * BR_STEPS_PER_S / 2)
#define BR_WIRE_SYNC   0xFFFFFFFFu  /* lsnet LS_PAD_SYNC, LS_PAD_ABSENT */
#define BR_WIRE_ABSENT 0xFFFFFFFEu
#define BR_WIRE_LEAVE  0x0F000000u  /* Start A C B on the wire: the player leaves (the helper idles the seat) */
#define BR_PROBE_RUNS  32           /* the first runs of a session (past any helper delay): each console's probe goes up, the game sees 0 */
#define BR_VOICE_BITS  0x0003       /* the wire's spare bits (no button): this console's voice line ended, and which line */
#define BR_VOICE_ANY   0xFF         /* a seat with no pad (left): never holds a voice wait */

/* The game's word as this console's pad goes up. */
static unsigned short br_wire(unsigned int g)
{
    return (unsigned short)((g & 0x000F) << 12 | (g & 0x00F0) << 4 | (g & 0x0F00) >> 4 | (g & 0x1000) >> 9);
}

/* The 4-byte pad that goes up: the button word, then the stick. */
static unsigned int br_up(unsigned int wire, unsigned int stick)
{
    return (wire & 0xFFFF) << 16 | (stick & 0xFFFF);
}

/* The stick that goes up for this console's pad of type t (the parser's 7: a 3D pad in analog mode, its stick at x,
   y; 0x80 centred): each axis without its low 2 bits (a stick at rest would change the pad every frame otherwise), Y
   bit 0 set for a stick; 0 for a pad with none. */
static unsigned int br_stick(unsigned int t, unsigned int x, unsigned int y)
{
    return t == 7 ? (x & 0xFC) << 8 | (y & 0xFC) | 1 : 0;
}

/* A seat's stick from the run's pad w: 1 and its X, Y for a pad with a stick (the game's type 7), else 0 and the
   centre (type 3; SYNC, ABSENT and the helper's idle pad 0 have none). */
static int br_axes(unsigned int w, unsigned char *x, unsigned char *y)
{
    if (w >= BR_WIRE_ABSENT || !(w & 1)) {
        *x = *y = 0x80;
        return 0;
    }
    *x = (unsigned char)(w >> 8 & 0xFC);
    *y = (unsigned char)(w & 0xFC);
    return 1;
}

/* A seat's pad as the game reads it (its button word): none for SYNC or ABSENT; A+B+C+Start (a leaving player)
   without Start, so the game's own reset (A+B+C+Start) never fires from a bundle and nobody is paused. */
static unsigned short br_game(unsigned int w)
{
    unsigned short g;

    if (w == BR_WIRE_SYNC || w == BR_WIRE_ABSENT)
        return 0;
    w >>= 16;
    g = (unsigned short)((w & 0xF000) >> 12 | (w & 0x0F00) >> 4 | (w & 0x00F0) << 4 | (w & 0x0008) << 9);
    if ((g & (BR_ABC | BR_START)) == (BR_ABC | BR_START))
        g &= (unsigned short)~BR_START;
    return g;
}

typedef struct {
    unsigned short held[2];         /* each seat's game word at the last step (for the edge) */
    unsigned char lr[2];            /* steps L+R has been held, saturating past the teleport */
} br_pads;

/* One step of a seat's word: the game's held word (L and R hidden while both are down), its edge word, and 1 on the
   step L+R has been held BR_TELEPORT_STEPS steps (once per hold). */
static int br_pad_step(br_pads *p, int seat, unsigned int g, unsigned short *held, unsigned short *edge)
{
    int fire = 0;

    if ((g & BR_LR) == BR_LR) {
        g &= (unsigned short)~BR_LR;
        if (p->lr[seat] < BR_TELEPORT_STEPS + 1 && ++p->lr[seat] == BR_TELEPORT_STEPS)
            fire = 1;
    } else {
        p->lr[seat] = 0;
    }
    *held = (unsigned short)g;
    *edge = (unsigned short)(g & ~p->held[seat]);
    p->held[seat] = (unsigned short)g;
    return fire;
}

/* A probe value for this console: never SYNC, ABSENT or a leave, never 0 (an idle pad). */
static unsigned short br_nonce(unsigned long r)
{
    unsigned short n = (unsigned short)(r ^ r >> 16);

    n &= (unsigned short)~0x0100;           /* B up: never all of Start A C B */
    return n ? n : 0x0001;
}

/* A probe run's bundle: this console's seat, or -1 if its nonce (in the button word, no stick) is in no seat or in
   both (try the next run). */
static int br_probe_seat(unsigned short nonce, unsigned int s0, unsigned int s1)
{
    unsigned int n = br_up(nonce, 0);

    if (s0 == n && s1 != n)
        return 0;
    if (s1 == n && s0 != n)
        return 1;
    return -1;
}

/* The voice bits a console sends: its own line has ended (0x0001), and the line's parity (0x0002), so a bundle from
   before the line started never counts. */
static unsigned short br_voice_bits(unsigned int lines, int ended)
{
    return (unsigned short)((lines & 1) << 1 | (ended ? 1 : 0));
}

/* The voice wait ends on every console at once: when every seat's bits say the current line has ended. */
static int br_voice_done(unsigned int lines, unsigned int f0, unsigned int f1)
{
    unsigned int want = br_voice_bits(lines, 1);

    return (f0 == BR_VOICE_ANY || f0 == want) && (f1 == BR_VOICE_ANY || f1 == want);
}

/* The voice line's position poll (0x0604BE0C, "has the line passed this point?": it starts the next line): bit 2 says
   this console's line has passed it; with the line's parity it counts only for the current line. */
#define BR_VOICE_POS   0x0004

static int br_voice_pos_done(unsigned int lines, unsigned int p0, unsigned int p1)
{
    unsigned int want = (lines & 1) << 1 | BR_VOICE_POS;

    return (p0 == BR_VOICE_ANY || (p0 & 6) == want) && (p1 == BR_VOICE_ANY || (p1 & 6) == want);
}

/* The team's one crystal pool against the game's two counts (each player's stats block +0x18; the game credits every
   pickup to P1's): a rise on a seat is that seat's pickup (br_collect), both risen to the same count is one rise
   (the game sets both); a fall on either (a hit drops them) is the team's loss. Returns the pool both counts are then set to. */
static unsigned int br_pool_sync(unsigned int pool, unsigned int c0, unsigned int c1, unsigned int *g0,
                                 unsigned int *g1)
{
    unsigned int base = pool;

    *g0 = c0 > pool ? c0 - pool : 0;
    *g1 = c1 > pool && c1 != c0 ? c1 - pool : 0;  /* both risen alike: the game set both (a round's start), once */
    if (c0 < pool || c1 < pool)
        base = c0 < c1 ? c0 : c1;
    return base + *g0 + *g1;
}

/* A player's state byte (its update's block +1): 0x1D waits for the round's intro, which moves P1 alone (the round
   program sets 0x0B, the drop-in, then 0x0C, 0x0D, 0x00: PRG11 0x0607AC66 in Mission 1); P2 is left waiting (Bo's
   co-op joins it by the debug teleport). P1 has landed once it is past the wait and the drop-in. */
#define BR_ST_WAIT 0x1D
static int br_p1_landed(unsigned int st)
{
    return st != BR_ST_WAIT && st != 0x0B && st != 0x0C && st != 0x0D;
}

/* A movie run's word for the game, P1's (the movie's skip test 0x060781E8 reads P1's words only): Start alone, from
   either seat's new press, so either player skips on every console at the same run; nothing else reaches it (its
   A+B+C+Start exit never fires from a bundle: A+B+C+Start leaves through lsnet). */
static unsigned short br_movie_word(unsigned int e0, unsigned int e1)
{
    return (unsigned short)((e0 | e1) & BR_START);
}

/* A movie is over for everyone at the run whose bundle has every seat's movie over (SYNC) or the seat gone (ABSENT). */
static int br_movie_over(unsigned int w0, unsigned int w1)
{
    return w0 >= BR_WIRE_ABSENT && w1 >= BR_WIRE_ABSENT;
}
