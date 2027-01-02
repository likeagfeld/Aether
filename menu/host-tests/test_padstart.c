/* menu/host-tests/test_padstart.c -- A+B+C+Start pressed unevenly on an Online screen is no Start; Start alone is one.
 * The real ui/pad.c, polled once a frame as views/gamelist.c does. BSD-3-Clause. */
#include "th.h"
#include "pad.h"

static PerDigital s_pad;
PerDigital *Smpc_Peripheral = &s_pad;
Uint8 Per_Connect1 = 1;
volatile uint32_t om_hang_beat;
volatile uint8_t om_hang_clr;
void om_hang_reclear(void) { }
uint32_t om_v2_vblanks(void) { return 0; }

#define ST PER_DGT_ST
static const Uint16 k_abc[3] = { PER_DGT_TA, PER_DGT_TB, PER_DGT_TC };
static const Uint16 k_combo[4] = { PER_DGT_ST, PER_DGT_TA, PER_DGT_TB, PER_DGT_TC };

static int s_starts, s_at, s_poll;                      /* Starts, the last one's poll; since `begin` */
static void begin(void) { s_starts = 0; s_at = -1; s_poll = 0; }
static void held(Uint16 pad) { s_pad.data = (Uint16)~pad; }

static Uint16 frame(Uint16 pad)
{
    Uint16 pressed;
    held(pad);
    pressed = om_pad_start_alone(om_pad_poll());
    if (pressed & ST) { s_starts++; s_at = s_poll; }
    s_poll++;
    return pressed;
}

static void frames(Uint16 pad, int n) { while (n--) frame(pad); }

static void start_works(void)
{
    begin();
    frames(ST, 6);
    frames(0, 8);
    CHECK_INT(s_starts, 1);
}

static void combo(const int on[4])
{
    int f, i;
    begin();
    for (f = 0; f < 30; f++) {
        Uint16 pad = 0;
        for (i = 0; i < 4; i++) if (f >= on[i] && f < 20 + on[3 - i]) pad |= k_combo[i];
        frame(pad);
    }
    CHECK_INT(s_starts, 0);
    if (s_starts) printf("  Start at %d, A at %d, B at %d, C at %d\n", on[0], on[1], on[2], on[3]);
}

int main(void)
{
    int i, n;
    held(0);
    om_pad_prime();
    for (i = 0; i < 256; i++) {                         /* each of the four 0 to 3 polls late */
        const int on[4] = { i & 3, i >> 2 & 3, i >> 4 & 3, i >> 6 & 3 };
        combo(on);
        start_works();
    }
    for (n = 1; n < 60; n++) {                          /* alone: once, as it comes up or 4 polls on */
        begin();
        frames(ST, n);
        frames(0, 10);
        CHECK_INT(s_starts, 1);
        CHECK_INT(s_at, n < 4 ? n : 4);
    }
    for (i = 0; i < 3; i++)
        for (n = 1; n < 12; n++) {                      /* beside a held A, B or C, which is then let go */
            CHECK_INT(frame(k_abc[i]), k_abc[i]);       /* they act at once */
            begin();
            frames(k_abc[i], 40);
            frames((Uint16)(k_abc[i] | ST), n);
            frames(ST, 10);
            frames(0, 10);
            CHECK_INT(s_starts, 0);
            start_works();
        }
    begin();                                            /* taps between two polls, seen by om_pad_peek */
    held(ST); om_pad_peek(); held(0); om_pad_peek();
    frames(0, 10);
    CHECK_INT(s_starts, 1);
    CHECK_INT(s_at, 0);
    begin();
    frame(ST);
    held(ST | PER_DGT_TA); om_pad_peek(); held(ST); om_pad_peek();
    frames(ST, 10);
    frames(0, 10);
    CHECK_INT(s_starts, 0);
    begin();                                            /* a launch polled for itself: the Start before it is gone */
    frame(ST);
    held(0);
    for (i = 0; i < 30; i++) om_pad_poll();
    frames(0, 10);
    CHECK_INT(s_starts, 0);
    start_works();
    begin();
    frame(ST);
    om_pad_prime();                                     /* a new screen */
    frames(ST, 10);
    frames(0, 10);
    CHECK_INT(s_starts, 0);
    start_works();
    return th_done("test_padstart");
}
