/* lobby/pads.h - presses from the pad's reads, with the Satiator menu's d-pad repeat. A, B, C and Start act a few fields
 * after they go down, or as they come up, so that A+B+C+Start pressed unevenly is no press. Included by main.c once. */

#define HOLD_FIELDS 4u

static uint16_t g_held, g_prev = 0xFFFF, g_edges;     /* buttons held at boot are not presses */
static uint32_t g_down_at[4];                         /* when PAD_B, _C, _A, _START (bits 0-3) last went down */

/* Every read of the pad. */
static void pad_seen(uint16_t now)
{
    uint16_t down = (uint16_t)(now & ~g_prev);
    for (int i = 0; i < 4; i++) if (down & (1u << i)) g_down_at[i] = g_frames;
    g_edges |= down;
    g_prev = g_held = now;
    if ((now & PAD_ABCS) == PAD_ABCS) g_edges &= (uint16_t)~PAD_ABCS;
}

static int repeat(int* held)
{
    int v = (*held)++;
    if (!v) return 1;
    v -= 30;
    if (v < 0) return 0;
    return (v > 0x20 && !(v & 1)) || !(v & 3);
}

static unsigned pad_presses(void)
{
    static const uint16_t dirs[4] = { PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT };
    static const unsigned to[4] = { PANEL_UP, PANEL_DOWN, PANEL_LEFT, PANEL_RIGHT };
    static int held[4];
    uint16_t wait = 0, once;
    for (int i = 0; i < 4; i++)
        if ((g_held & (1u << i)) && g_frames - g_down_at[i] < HOLD_FIELDS) wait |= (uint16_t)(1u << i);
    once = (uint16_t)(g_edges & ~wait);
    g_edges &= wait;
    unsigned out = 0;
    for (int i = 0; i < 4; i++) {
        if (once & dirs[i]) { held[i] = 1; out |= to[i]; }
        else if (g_held & dirs[i]) { if (repeat(&held[i])) out |= to[i]; }
        else held[i] = 0;
    }
    if (once & PAD_A) out |= PANEL_A;
    if (once & PAD_B) out |= PANEL_B;
    if (once & PAD_C) out |= PANEL_C;
    if (once & PAD_START) out |= PANEL_START;
    if (once & PAD_X) out |= PANEL_X;
    if (once & PAD_Y) out |= PANEL_Y;
    if (once & (PAD_Z | PAD_L | PAD_R)) out |= 0x100;    /* a touch for the idle timer only */
    return out;
}
