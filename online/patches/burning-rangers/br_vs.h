/* Burning Rangers' online Versus, shared by hook.c and host_vs.c (the user's, 2026-12-16): every hit counts for the
   other seat; the first to land 3 wins; the winner is declared for 3 s on both consoles, then both go to the game's MODE
   SELECT (the user's, 2026-12-18: the session goes on; A+B+C+Start is the only leave).
   Both reaching 3 on one step goes on to the next hit, so there is always one winner. Simulation state: both consoles
   step it from the same hits. */

#ifndef BR_STEPS_PER_S
#error "BR_STEPS_PER_S: the game's steps per second in a mission (NOTES.md)"
#endif

#define BR_VS_TO_WIN     3
#define BR_VS_SHOW_STEPS (3 * BR_STEPS_PER_S)
#define BR_VS_PLAYING    (-2)
#define BR_VS_SHOWING    (-1)
#define BR_VS_MENU       2      /* the step both consoles go to MODE SELECT: once a match */
#define BR_VS_LEFT       3      /* after it, until the arena is gone */

typedef struct {
    unsigned short hits[2];             /* hits each seat landed */
    signed char winner;                 /* -1 until decided */
    unsigned short shown;               /* steps the winner has been on screen */
} br_vs;

static void br_vs_new(br_vs *m)
{
    m->hits[0] = m->hits[1] = 0;
    m->winner = -1;
    m->shown = 0;
}

static int br_vs_winner(const br_vs *m)
{
    return m->winner;
}

/* One step: hit0/hit1 say seat 0/1 was hit. BR_VS_PLAYING, BR_VS_SHOWING (the winner on screen), BR_VS_MENU (once)
   or BR_VS_LEFT. */
static int br_vs_step(br_vs *m, int hit0, int hit1)
{
    if (m->winner >= 0) {
        if (m->shown >= BR_VS_SHOW_STEPS)
            return BR_VS_LEFT;
        return ++m->shown >= BR_VS_SHOW_STEPS ? BR_VS_MENU : BR_VS_SHOWING;
    }
    if (hit1 && m->hits[0] < 0xFFFF)
        m->hits[0]++;
    if (hit0 && m->hits[1] < 0xFFFF)
        m->hits[1]++;
    if (m->hits[0] >= BR_VS_TO_WIN && m->hits[0] > m->hits[1])
        m->winner = 0;
    else if (m->hits[1] >= BR_VS_TO_WIN && m->hits[1] > m->hits[0])
        m->winner = 1;
    return m->winner >= 0 ? BR_VS_SHOWING : BR_VS_PLAYING;
}

/* MODE SELECT's VS MODE row (PRGTTL's task 0x06079F80) for the cursor cap its init sets: 1 with MAIL closed, 2 with
   MAIL open, 3 with SUB-GAME open. VS MODE is the row after the last open one, so with MAIL closed it takes MAIL's
   row (its scene and art) and no closed row is shown; -1 for a menu the hook does not know. */
static int br_vs_row(int cap)
{
    return cap >= 1 && cap <= 3 ? cap + 1 : -1;
}

/* The arena's play camera (each console's own, Bo's smooth camera: Up looks up 45 degrees) kept inside the map, one
   cell from each side and the floor: below the map the camera's free-spot search has no cells and leaves it under the
   floor, where nothing is drawn. p: x, y, z in 16.16; the map is w x h x d cells of 64 units from x 0x1000 and y, z
   0x7000 downward (the cell query 0x0603D43E). */
#define BR_VS_CELL   0x400000L
#define BR_VS_MARGIN BR_VS_CELL

static long br_vs_clamp(long v, long lo, long hi)
{
    return v < lo ? lo : v > hi ? hi : v;
}

static void br_vs_box(long *p, int w, int h, int d)
{
    p[0] = br_vs_clamp(p[0], 0x10000000L + BR_VS_MARGIN, 0x10000000L + ((long)w << 22) - BR_VS_MARGIN);
    p[1] = br_vs_clamp(p[1], 0x70000000L - ((long)h << 22) + BR_VS_MARGIN, 0x70000000L - BR_VS_MARGIN);
    p[2] = br_vs_clamp(p[2], 0x70000000L - ((long)d << 22) + BR_VS_MARGIN, 0x70000000L - BR_VS_MARGIN);
}
