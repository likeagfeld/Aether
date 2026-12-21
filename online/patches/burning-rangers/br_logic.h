/* Burning Rangers' team rules, shared by hook.c and host_test.c (the user's, 2026-12-16): a seat that goes down comes
   back at its partner after 3 s for 10 crystals; a down the pool cannot pay (0 crystals, the user's, 2026-12-18) and
   both down at once are game over; one team pool and rescue count, with each seat's part kept for the results.
   Simulation state: both consoles step it from the same pads. */

#ifndef BR_STEPS_PER_S
#error "BR_STEPS_PER_S: the game's steps per second in a mission (NOTES.md)"
#endif

#define BR_SEATS         2
#define BR_RESPAWN_STEPS (3 * BR_STEPS_PER_S)
#define BR_PENALTY       10
#define BR_OVER          (-1)

_Static_assert(BR_RESPAWN_STEPS < 0x10000, "down_steps is 16 bits");

typedef struct {
    unsigned short pool, rescues;
    unsigned short got[BR_SEATS], saved[BR_SEATS];      /* each seat's part, for the results */
    unsigned short down_steps[BR_SEATS];
} br_team;

static unsigned short br_add(unsigned short a, unsigned int n)
{
    return (unsigned short)(a + n > 0xFFFF ? 0xFFFF : a + n);
}

/* One step: BR_OVER when both seats are down, else the mask of seats that respawn at their partner this step. */
static int br_step(br_team *t, int down0, int down1)
{
    const int down[BR_SEATS] = {down0, down1};
    int s, mask = 0;

    if (down0 && down1)
        return BR_OVER;
    for (s = 0; s < BR_SEATS; s++) {
        if (!down[s]) {
            t->down_steps[s] = 0;
            continue;
        }
        if (++t->down_steps[s] < BR_RESPAWN_STEPS)
            continue;
        t->down_steps[s] = 0;
        t->pool = t->pool > BR_PENALTY ? (unsigned short)(t->pool - BR_PENALTY) : 0;
        mask |= 1 << s;
    }
    return mask;
}

/* A seat goes down (a hit with no crystals, a fall): 1 when that ends the run with the game's own game over, as a hit
   with no crystals does offline: the team cannot pay the respawn (pool 0) or the partner is already down. */
static int br_down_ends(const br_team *t, int partner_down)
{
    return t->pool == 0 || partner_down;
}

static void br_collect(br_team *t, int seat, unsigned int n)
{
    t->pool = br_add(t->pool, n);
    t->got[seat] = br_add(t->got[seat], n);
}

static void br_rescue(br_team *t, int seat)
{
    t->rescues = br_add(t->rescues, 1);
    t->saved[seat] = br_add(t->saved[seat], 1);
}

/* The seat this console's camera, HUD and navigation follow: its own, written after the step, never read by it. */
static int br_view_seat(int local_seat)
{
    return local_seat;
}
