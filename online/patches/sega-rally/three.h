/* A third complete car, for a session of three (a try, NOTES.md). The game's view, screen and sound name two cars by their
 * address, so a console that shows the third has it in the second car's place while it draws; the race knows no swap. */

#define T3 __attribute__((section(".text3")))      /* over the program's own online result (hook.ld) */
#define CAR3       (CARS + 2 * CAR)
#define LINES      0x060AA538       /* the second car's checkpoint times, 0x138 bytes, at which +0x548 to +0x56C point */
#define UNCACHED   0x20000000

static struct {
    unsigned char on, swapped, joined;
    unsigned char state;                /* the third car's +0xF5, +0x0A and routine when it was put in the second place */
    unsigned short how;
    unsigned long run;
    unsigned short last;                /* what its pad had pressed the step before (0x060AA00C) */
    unsigned long pad[5];               /* the game's record of its pad, as at PADS */
    unsigned long lines[0x138 / 4];
} T;

/* What the game's start, screen and end change in the second place is meant for the second car: its routine, whether it
   races, its state. The place's drawing routine (+4) and
   the gap between the first two (+0x500, +0x528, +0x564) stay. The slave has written there too: read past the cache. */
T3 static void third_swap(void)
{
    unsigned long *a = (unsigned long *)(CARS + CAR), v;
    int i;

    if (T.swapped) {
        v = (CARS + CAR) | UNCACHED;
        if (L(v) != T.run || W(v + 0x0A) != T.how || B(v + 0xF5) != T.state) {
            L(CAR3) = L(v);
            W(CAR3 + 0x0A) = W(v + 0x0A);
            B(CAR3 + 0xF5) = B(v + 0xF5);
            L(CARS + CAR) = T.run;
            W(CARS + CAR + 0x0A) = T.how;
            B(CARS + CAR + 0xF5) = T.state;
        }
    } else {
        T.run = L(CAR3);
        T.how = W(CAR3 + 0x0A);
        T.state = B(CAR3 + 0xF5);
    }
    for (i = 0; i < CAR / 4; i++) {
        if (i == 1 || i == 0x500 / 4 || i == 0x528 / 4 || i == 0x52C / 4 || i == 0x564 / 4)
            continue;
        v = L((unsigned long)&a[i] | UNCACHED);
        a[i] = L((unsigned long)&a[i + CAR / 4] | UNCACHED);
        a[i + CAR / 4] = v;
    }
    T.swapped = !T.swapped;
}

/* At the start (hook_grid): a copy of the second car, behind the first two. */
T3 static void third_new(void)
{
    unsigned long p = L(0x060146E0 + 4 * W(0x060AA87E));
    int i;

    T.on = S.seats == 3 && W(MODE) == ONLINE;
    if (!T.on)
        return;
    for (i = 0; i < CAR; i += 4)
        L(CAR3 + i) = L(CARS + CAR + i);
    for (i = 0x18; i <= 0x20; i += 8)
        SL(CAR3 + i) = ((SL(CARS + i) + SL(CARS + CAR + i)) >> 1) + SL(p + 16 * 298 + i - 0x18) - SL(p + i - 0x18);
    for (i = 0; i < 0x138 / 4; i++)
        T.lines[i] = L(LINES + 4 * i);
    for (i = 0x548; i <= 0x56C; i += 4)
        if (L(CAR3 + i) - LINES <= 0x138)
            L(CAR3 + i) += (unsigned long)T.lines - LINES;
    B(CAR3 + 0xB6) = 3;
    T.swapped = T.joined = 0;
}

/* Its step, after the two others': the second car's routine; the marks it leaves for the second car's screen are undone. */
T3 static void third_step(void)
{
    unsigned char m[4];
    int i;

    for (i = 0; i < 4; i++)
        m[i] = B(0x060AA304 + i);
    if (B(CAR3 + 0xF5) == 4 && B(CARS + CAR + 0xF5) == 6) {
        L(CAR3) = L(CARS + CAR);
        B(CAR3 + 0xF5) = 6;
        W(CAR3 + 0x0A) = 1;
    }
    car_call(L(CAR3) & ~1UL, CAR3, 0, 0x060D1000);
    for (i = 0; i < 4; i++)
        B(0x060AA304 + i) = m[i];
    T.last = W((unsigned long)T.pad + 4);
    W((unsigned long)T.pad + 4) = 0;
}

/* In place of the race step's two waits for the slave (0x0601E830): the first is after the cars' steps, before the view. */
T3 long hook_joined(void)
{
    long r = ((long (*)(void))0x0601E830)();

    if (T.on && W(MODE) == ONLINE && !T.joined) {
        T.joined = 1;
        third_step();
        if (G.seat == 2)
            third_swap();
    }
    return r;
}

/* The race's screen (0x06017A88), drawn at the start of a step. */
T3 void hook_screen(void)
{
    T.joined = 0;
    if (T.on && G.seat == 2 && W(MODE) == ONLINE) {
        third_swap();
        car_call(0x06017A88, 0, 0, 0);
        third_swap();
    } else
        car_call(0x06017A88, 0, 0, 0);
}

/* Two cars that touch push each other (0x060124F4), here for each pair of three. */
T3 static void meet_three(void)
{
    long push[3][3], v;
    int a, b, k;

    for (a = 0; a < 3; a++)
        for (k = 0; k < 3; k++)
            push[a][k] = 0;
    for (a = 0; a < 2; a++)
        for (b = a + 1; b < 3; b++) {
            unsigned long c = CARS + CAR * a + 0x64;

            for (k = 0; k < 3; k++)
                L(c + 4 * k) = 0;
            car_call(0x06012064, CARS + CAR * a, CARS + CAR * b, 0);
            for (k = 0; k < 3; k++) {
                v = SL(c + 4 * k) >> 1;
                push[a][k] += v;
                push[b][k] -= v;
            }
        }
    for (a = 0; a < 3; a++)
        for (k = 0; k < 3; k++)
            L(CARS + CAR * a + 0x64 + 4 * k) = push[a][k];
}

/* After all three are moved: the one in the third place is drawn here, the others the game's way. */
T3 static int third_meet(void)
{
    if (!T.on || W(MODE) != ONLINE)
        return 0;
    car_call(0x060154AC, CAR3, 0, 0x060D1000);
    if (T.swapped) {
        ((void (*)(void))0x0601E830)();
        third_swap();
    }
    meet_three();
    return 1;
}
