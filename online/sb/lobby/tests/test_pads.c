/* lobby/pads.h on scripted pads, a read a field as main.c's loop makes them. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "panel.h"
#include "smpcpad.h"

static uint32_t g_frames = 1000;
#include "../pads.h"

static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static unsigned field(uint16_t now) { g_frames++; pad_seen(now); return pad_presses(); }
static void idle(void) { for (int i = 0; i < 10; i++) (void)field(0); }

/* Buttons 0-3 held from field `on` to field `off`: what acted, and when the first did. */
static unsigned play(const int on[4], const int off[4], int* first)
{
    unsigned out = 0;
    idle();
    *first = -1;
    for (int f = 0; f < 40; f++) {
        uint16_t now = 0;
        for (int i = 0; i < 4; i++) if (f >= on[i] && f < off[i]) now |= (uint16_t)(1u << i);
        unsigned got = field(now);
        if (got && *first < 0) *first = f;
        out |= got;
    }
    return out;
}

int main(void)
{
    static const uint16_t pad[4] = { PAD_B, PAD_C, PAD_A, PAD_START };
    static const unsigned to[4] = { PANEL_B, PANEL_C, PANEL_A, PANEL_START };
    static const uint16_t dir[4] = { PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT };
    static const unsigned dto[4] = { PANEL_UP, PANEL_DOWN, PANEL_LEFT, PANEL_RIGHT };
    int first;
    CHECK(!field(PAD_ABCS) && !field(PAD_A) && !field(0), "buttons held at boot are not presses");
    for (int late = 0; late < 256; late++) {         /* each button 0 to 3 fields after the first, held 20 */
        int on[4], off[4];
        for (int i = 0; i < 4; i++) { on[i] = late >> (2 * i) & 3; off[i] = 20 + on[i] % 3; }
        unsigned got = play(on, off, &first);
        CHECK(!got, "the combination %d %d %d %d fields apart: %X acted", on[0], on[1], on[2], on[3], got);
    }
    for (int i = 0; i < 4; i++) {
        for (int len = 1; len < 9; len++) {          /* a press alone acts once, as it comes up or after 4 fields */
            int n = 0, at = -1;
            idle();
            for (int f = 0; f < 60; f++) {
                unsigned got = field(f < len ? pad[i] : 0);
                if (got) { n++; at = f; CHECK(got == to[i], "button %d: %X", i, got); }
            }
            CHECK(n == 1 && at == (len < 4 ? len : 4), "button %d down %d fields: %d presses, at field %d", i, len, n, at);
        }
        idle();
        CHECK(field(dir[i]) == dto[i], "a direction acts at once");
        CHECK(!field(dir[i]), "and once");
        idle();
        CHECK(field((uint16_t)(dir[i] | PAD_A)) == dto[i], "beside a button that waits");
        CHECK(!field(PAD_A) && !field(PAD_A) && !field(PAD_A) && field(PAD_A) == PANEL_A, "which then acts");
    }
    idle();
    CHECK(field(PAD_X) == PANEL_X && field(PAD_X | PAD_Y) == PANEL_Y, "X and Y act at once");
    {   /* three of the four are three presses; one that leaves before the last comes acts */
        static const int on[4] = { 0, 0, 0, 50 }, off[4] = { 9, 9, 9, 51 }, on2[4] = { 2, 2, 0, 2 }, off2[4] = { 9, 9, 1, 9 };
        CHECK(play(on, off, &first) == (PANEL_A | PANEL_B | PANEL_C) && first == 4, "A, B and C: at %d", first);
        CHECK((play(on2, off2, &first) & PANEL_A) && first == 1, "A let go first: at %d", first);
    }
    {   /* pressed and let go while the program waited for the helper: a press; the combination is none */
        idle();
        g_frames++; pad_seen(PAD_A); g_frames++; pad_seen(0); g_frames += 9;
        CHECK(pad_presses() == PANEL_A, "a press while it was busy");
        idle();
        g_frames++; pad_seen(PAD_A); g_frames += 2; pad_seen(PAD_ABCS); g_frames += 9; pad_seen(0);
        CHECK(!pad_presses(), "the combination while it was busy");
    }
    printf("test_pads: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
