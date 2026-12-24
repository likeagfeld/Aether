/* ast_gate.h -- the game's questions to its own drive and sound (NOTES.md, The waits), answered at one run on every
 * console. A pass asks; each console's pad then says, in bits no button has, whether its own answer is yes. The question
 * opens at the run whose bundle has a seat that says yes and none that says not yet. A seat that says nothing of it for
 * GATE_QUIET runs has left and holds nobody. One question at a time: the lowest asked. TURN counts them by three, so what
 * is still on its way when one opens says nothing of the next. */
#define GATE_BITS    7                      /* a pad's: 0, or 1 + 2 * turn + yes */
#define GATE_NOBODY  0xFFFE                 /* from it on (LS_PAD_ABSENT, LS_PAD_SYNC): no pad at all */
#define GATE_QUIET   120
#define GATE_GRACE   64                     /* a question not asked for that many runs is dropped */
#define GATE_SEATS   2

enum { Q_LOAD, Q_SCENE, Q_VOICE, Q_PAUSE, Q_IDLE, Q_COUNT };

struct gate {
    unsigned char now, open, turn;          /* the question + 1 (0: none); it has opened; 0-2 */
    unsigned char age[Q_COUNT];             /* runs since it was asked + 1 (0: not asked) */
    unsigned char yes[Q_COUNT];             /* this console's own answer when last asked */
    unsigned char quiet[GATE_SEATS];
};

static void gate_next(struct gate *g)
{
    int i;

    g->turn = g->turn == 2 ? 0 : g->turn + 1;
    g->now = g->open = 0;
    for (i = 0; i < GATE_SEATS; i++)
        g->quiet[i] = 0;
}

/* The game asks q, whose answer here is yes (1) or not yet: 1 once every console's is. */
static int gate_ask(struct gate *g, int q, int yes)
{
    if (g->now == q + 1 && g->open) {
        g->age[q] = 0;
        gate_next(g);
        return 1;
    }
    g->age[q] = 1;
    g->yes[q] = (unsigned char)yes;
    return 0;
}

/* Before a run's exchange: the bits this console's pad carries. */
static unsigned gate_say(struct gate *g)
{
    int i;

    for (i = 0; i < Q_COUNT; i++)
        if (g->age[i] && ++g->age[i] > GATE_GRACE + 1) {
            g->age[i] = 0;
            if (g->now == i + 1)
                gate_next(g);
        }
    for (i = 0; !g->now && i < Q_COUNT; i++)
        if (g->age[i])
            g->now = (unsigned char)(i + 1);
    return g->now ? 1u + 2u * g->turn + g->yes[g->now - 1] : 0;
}

/* The run's bundle: every seat's pad. */
static void gate_take(struct gate *g, const unsigned short *pad, int seats)
{
    unsigned v, not_yet = 1u + 2u * g->turn;
    int i, yes = 0, hold = 0;

    if (!g->now)
        return;
    for (i = 0; i < seats; i++) {
        v = pad[i] < GATE_NOBODY ? pad[i] & GATE_BITS : 0;
        if (v == not_yet || v == not_yet + 1) {
            g->quiet[i] = 0;
            yes |= v != not_yet;
            hold |= v == not_yet;
        } else if (g->quiet[i] < GATE_QUIET) {
            g->quiet[i]++;
            hold = 1;
        }
    }
    g->open = yes && !hold;
}
