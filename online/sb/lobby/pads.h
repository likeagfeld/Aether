/* lobby/pads.h - the pad's presses, to the panel one at a time in the order they were made. A, B, C and Start wait a few
 * fields, for A+B+C+Start pressed unevenly is no press: until they come up or another button goes down, at most
 * HOLD_FIELDS. With the Satiator menu's d-pad repeat. Included by main.c once. */

#include "dirhold.h"

#define HOLD_FIELDS 4u
#define PRESSES     16                                /* kept while the program waits for the helper */

static uint16_t g_held, g_prev = 0xFFFF;              /* buttons held at boot are not presses */
static struct { uint16_t button; uint8_t go; uint32_t at; } g_press[PRESSES];     /* go: it waits no longer */
static int g_presses, g_repeat[4];
static const uint16_t k_dirs[4] = { PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT };

static void press_add(uint16_t button, int go)
{
    if (g_presses == PRESSES) return;
    g_press[g_presses].button = button;
    g_press[g_presses].go = (uint8_t)go;
    g_press[g_presses++].at = g_frames;
}

static void press_take(int i)
{
    memmove(&g_press[i], &g_press[i + 1], sizeof(g_press[0]) * (size_t)(--g_presses - i));
}

/* Every press up to the last one that need not wait goes; up: buttons that came up. */
static void presses_go(uint16_t up)
{
    int last = 0;
    for (int i = 0; i < g_presses; i++)
        if (g_press[i].go || (g_press[i].button & up) || g_frames - g_press[i].at >= HOLD_FIELDS) last = i + 1;
    for (int i = 0; i < last; i++) g_press[i].go = 1;
}

/* Every read of the pad. */
static void pad_seen(uint16_t now)
{
    static const uint16_t wait[4] = { PAD_A, PAD_B, PAD_C, PAD_START };
    static const uint16_t once[8] = { PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_X, PAD_Y, PAD_Z, PAD_L | PAD_R };
    uint16_t down = (uint16_t)(now & ~g_prev);
    presses_go((uint16_t)(g_prev & ~now));
    g_prev = g_held = now;
    dir_seen(now);
    for (int i = 0; i < 4; i++) if (down & wait[i]) press_add(wait[i], 0);
    if ((now & PAD_ABCS) == PAD_ABCS)
        for (int i = g_presses; i--;) if (!g_press[i].go) press_take(i);
    for (int i = 0; i < 8; i++) if (down & once[i]) press_add(once[i], 1);
    for (int i = 0; i < 4; i++) if (down & k_dirs[i]) g_repeat[i] = 1;
}

static uint16_t presses_waiting(void)
{
    uint16_t b = 0;
    for (int i = 0; i < g_presses; i++) b |= g_press[i].button;
    return b;
}

/* What was pressed on a card that is gone. */
static void pad_forget(void) { g_presses = 0; }

static int repeat(int* held)
{
    int v = (*held)++;
    if (!v) return 1;
    v -= 30;
    if (v < 0) return 0;
    return (v > 0x20 && !(v & 1)) || !(v & 3);
}

static unsigned panel_button(uint16_t b)
{
    static const uint16_t pad[10] = { PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_A, PAD_B, PAD_C, PAD_START, PAD_X, PAD_Y };
    static const uint16_t to[10] = { PANEL_UP, PANEL_DOWN, PANEL_LEFT, PANEL_RIGHT, PANEL_A, PANEL_B, PANEL_C, PANEL_START,
                                     PANEL_X, PANEL_Y };
    for (int i = 0; i < 10; i++) if (b == pad[i]) return to[i];
    return 0x100;                                     /* a touch for the idle timer only */
}

/* Once a turn of the main loop: the presses that are due, up to one with an event for the program. */
static int pad_turn(panel_t* p)
{
    unsigned again = 0;
    uint16_t old = dir_page(panel_page(p), g_held);
    for (int i = g_presses; i--;) if (g_press[i].button & old) press_take(i);
    int ev = PANEL_EV_NONE, any = g_presses;
    presses_go(0);
    while (ev == PANEL_EV_NONE && g_presses && g_press[0].go) {
        unsigned b = panel_button(g_press[0].button);
        press_take(0);
        ev = panel_input(p, b);
        (void)dir_page(panel_page(p), (uint16_t)(g_held & ~presses_waiting()));
    }
    for (int i = 0; i < 4; i++) {                     /* the repeat stands still while a press waits */
        if (!(g_held & k_dirs[i])) g_repeat[i] = 0;
        else if (!any && !(g_dir_wait & k_dirs[i]) && repeat(&g_repeat[i])) again |= panel_button(k_dirs[i]);
    }
    return again ? panel_input(p, again) : ev;
}
