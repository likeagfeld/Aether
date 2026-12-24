/* rsg_gate.h -- a scene that waits for the drive (0x06009184), decided by the bundle. While a scene asks, each console's
 * pad says in bits no button has whether its own drive stands still. The scene goes on at the run whose bundle has a seat
 * that says so and none that says it moves: a seat that left says neither (its pad reads 0), so it holds nobody.
 * STILL is 1 and 2 in turn, a gate each: what is still on its way when one opens does not open the next. */
#define GATE_MOVING 4
#define GATE_BITS   7
#define GATE_NOBODY 0xFFFE              /* from it on (LS_PAD_ABSENT, LS_PAD_SYNC): no pad at all */

struct gate {
    unsigned char ask, still, bits;     /* a scene asks; this gate's STILL, 1 or 2; this run's bundle, every seat's bits */
};

static unsigned gate_say(struct gate *g, int (*drive_still)(void))
{
    if (!g->ask)
        return 0;
    g->ask = 0;
    return drive_still() ? g->still : GATE_MOVING;
}

/* One seat's pad of this run's bundle: what it says goes into the gate, the rest is the game's. */
static unsigned gate_take(struct gate *g, unsigned b)
{
    if (b >= GATE_NOBODY)
        b = 0;
    g->bits |= b & GATE_BITS;
    return b & ~GATE_BITS;
}

static int gate_open(struct gate *g)
{
    if ((g->bits & (GATE_MOVING | g->still)) != g->still) {
        g->ask = 1;
        return 0;
    }
    g->still ^= 3;
    return 1;
}
