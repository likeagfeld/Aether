/* The computer's cars in the battle of two or three (NOTES.md): the arcade race's own cars and step routine, in the memory
 * the arcade race uses, but past the last player's car. All here runs alike on every console. */

#define OPP(i)     ((unsigned long)CARS + CAR * C.racers + 0x400 * (i))
#define OPP_MAX    (8 - C.racers)   /* six with two, five with three: 0x060B2600 is the menus' */
#define HUD_PLANE  0x25E3A000
#define HUD        (HUD_PLANE + 0x208)
#define LAPS_OF    (HUD_PLANE + 0x450)
#define BGON       0x25F80020
#define BGON_COPY  0x060AA8E6
#define TIME_LAG   0x060AA80E       /* that battle's menu ends before our page */
#define FAR_OFF    3                /* +102, +104: how finely a car is calculated, 0 near to 3 on its line */
#define PATH       0x060B02B8       /* the course's line, 300 points; the game's own words, in player 1's car */
#define SB(a)      (*(volatile signed char *)(a))
#define SW(a)      (*(volatile short *)(a))
#define SL(a)      (*(volatile long *)(a))

#define WITH_CARS  3                /* so many people at most with the computer's cars: four leave no room for them */

static struct {
    unsigned char want;             /* the menu's choice: 0 none, 1 the cars, 2 the arcade race's courses */
    unsigned char on;               /* this race has them */
    unsigned char n, base;          /* how many; the place of a player nobody is ahead of */
    unsigned char racers;           /* the people in this race */
    long prog[WITH_CARS];           /* each player's way so far, in sections (128 a lap) */
    unsigned char place[WITH_CARS], ahead[WITH_CARS];   /* ahead: the computer's cars alone */
} C;

/* A routine of the game's cars: r14 and gbr the car, r12 the other car, r4 the matrices, r5 0 (a drawing's kind), r2 0. */
void car_call(unsigned long fn, unsigned long car, unsigned long other, unsigned long mat);
__asm__(".section .text2,\"ax\"\n.global _car_call\n"
        "_car_call:\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n  mov.l r12,@-r15\n"
        "  mov.l r13,@-r15\n  mov.l r14,@-r15\n  sts.l pr,@-r15\n  sts.l macl,@-r15\n  sts.l mach,@-r15\n  stc.l gbr,@-r15\n"
        "  mov r4,r0\n  mov r5,r14\n  mov r6,r12\n  mov r7,r4\n  ldc r14,gbr\n  mov #0,r2\n  jsr @r0\n  mov #0,r5\n"
        "  ldc.l @r15+,gbr\n  lds.l @r15+,mach\n  lds.l @r15+,macl\n  lds.l @r15+,pr\n  mov.l @r15+,r14\n  mov.l @r15+,r13\n"
        "  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n  mov.l @r15+,r9\n  rts\n  mov.l @r15+,r8\n.text\n");

#include "arcade.h"

/* The game's normalised vector (r4 its address: r0, r1, r2). */
void vec_unit(long *v);
__asm__(".section .text2,\"ax\"\n.global _vec_unit\n"
        "_vec_unit: sts.l pr,@-r15\n  sts.l macl,@-r15\n  mov.l r4,@-r15\n  mov.l 1f,r0\n  jsr @r0\n  nop\n  mov.l @r15+,r4\n"
        "  mov.l r0,@r4\n  mov.l r1,@(4,r4)\n  mov.l r2,@(8,r4)\n  lds.l @r15+,macl\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long 0x06011FE4\n.text\n");
#define SQRT ((long (*)(unsigned long))0x06022A18)

T2 static unsigned long mul16(long a, long b)
{
    return (unsigned long)((long long)a * b >> 16);
}

/* One car on the course's line (0x06012656): its number, how far from the start, its speed. */
T2 static void car_new(int number, long at, long speed)
{
    unsigned long o = OPP(C.n++), p;
    int i, type = SB(0x060146F0 + number);

    if (!type && !B(CARS + 0x5C))   /* the first rival's is the car player 1 doesn't have */
        type = 1;
    if (at < 0) {
        at += 300;
        SW(o + 0xCA) = -1;
    }
    p = L(PATH) + at * 16;
    B(o + 0x5C) = type;
    W(o + 0x10A) = at;
    L(o + 0x18) = L(p);
    L(o + 0x1C) = L(p + 4) + 0x4CCC;
    L(o + 0x20) = L(p + 8);
    W(o + 0x102) = W(o + 0x104) = FAR_OFF;
    for (i = 0; i < 8; i++)         /* a lap's speed each */
        L(o + 0x170 + 4 * i) = speed << 16;
    L(o + 0x154) = L(o + 0x158) = CARS;
    L(o + 0x190) = 0x06014AD8;
    L(o) = 0x06012824;
}

T2 static long player_at(int i)
{
    unsigned long c = CARS + CAR * i;

    return SW(c + 0xCA) * 128 + SB(c + 0xF0);
}

/* The arcade race's cars for this course (0x06012530): those ahead of the line, then those behind it. from: how many there
   are ahead in all, the rest further than this course goes; -1 no more than these. */
T2 static void cars_new(int d, int hard, int from)
{
    int c = W(0x060AA87E), ahead, k;
    unsigned long t = L(0x060149EC + 4 * (d * 2 + hard)) + 8 * c;
    long gap = L(0x0601498C + 16 * (d + 3 * hard) + 4 * c), way;
    const short *e = (const short *)L(t), *b = (const short *)L(t + 4);

    C.n = 0;
    L(PATH) = L(0x060146E0 + 4 * c);
    for (ahead = 0; ahead < OPP_MAX && e[2 * ahead] >= 0; ahead++)
        ;
    if (from < 0)
        from = ahead;
    else if (ahead > from)
        ahead = from;
    C.base = from - ahead + 1;
    for (k = 0, way = gap; k < ahead; k++, way += gap)
        car_new(from - k, (way >> 16) + e[2 * k + 1], e[2 * k]);
    for (k = 0, way = -gap; C.n < OPP_MAX && from + k < COMPUTERS && b[2 * k] >= 0; k++, way -= gap)
        car_new(from + 1 + k, (way >> 16) + b[2 * k + 1], b[2 * k]);
    for (k = 0; k < C.racers; k++)
        C.prog[k] = player_at(k);
}

T2 static void cars_step(void)
{
    int i;

    for (i = 0; i < C.n; i++)
        car_call(L(OPP(i)), OPP(i), 0, 0x060D1000);
}

/* Drawn where this console's view has their part of the course: nothing here may count for the race. */
T2 static void cars_draw(void)
{
    int i, k;

    for (i = 0; i < C.n; i++)
        for (k = 0; k < W(0x060AA002); k++)
            if (B(0x060AA140 + k) == B(OPP(i) + 0xF0)) {
                car_call(0x060154AC, OPP(i), 0, 0x060D1000);
                break;
            }
}

/* How finely a car is calculated (0x0600DF78, 0x06012A4E), by the player nearest to it: the parts from 2 behind to 7 ahead. */
T2 static int fine(unsigned long o)
{
    int i, d, best = FAR_OFF;

    for (i = 0; i < C.racers; i++) {
        d = (B(o + 0xF0) - B(CARS + CAR * i + 0xF0)) & 127;
        d = d <= 2 || d >= 126 ? 0 : d <= 5 ? 1 : d <= 7 ? 2 : FAR_OFF;
        if (d < best)
            best = d;
    }
    return best;
}

T2 static int near_by(unsigned long a, unsigned long b)
{
    int d = SB(a + 0xF0) - SB(b + 0xF0);

    return d >= -2 && d <= 2;
}

/* Everyone in the order of the course (0x06012BEC): each car knows the ones before and behind it, and two of the
   computer's that touch are pushed apart (0x0601241C). */
T2 static void cars_order(void)
{
    unsigned long list[8], o;
    int i, k, n = C.n + C.racers;

    for (i = 0; i < n; i++) {
        o = i < C.racers ? (unsigned long)(CARS + CAR * i) : (unsigned long)OPP(i - C.racers);
        for (k = i; k && SB(list[k - 1] + 0xF0) < SB(o + 0xF0); k--)
            list[k] = list[k - 1];
        list[k] = o;
    }
    for (i = 0; i < n; i++) {
        long v[3], push;
        unsigned long a = list[i], b = list[i + 1 < n ? i + 1 : 0];
        unsigned long long d;

        if (a < OPP(0))
            continue;
        L(a + 0x154) = list[i ? i - 1 : n - 1];
        L(a + 0x158) = b;
        if (b < OPP(0) || W(a + 0x102) == FAR_OFF || !near_by(a, b))
            continue;
        for (k = 0, d = 0; k < 3; k++) {
            v[k] = SL(a + 0x18 + 4 * k) - SL(b + 0x18 + 4 * k);
            d += (long long)v[k] * v[k];
        }
        if (d >> 32 >= 4)
            continue;
        push = (0x20000 - SQRT((unsigned long)(d >> 16))) >> 1;
        vec_unit(v);
        for (k = 0; k < 3; k++)
            L(a + 0x64 + 4 * k) += mul16(push, v[k]);
    }
}

/* Is a further than b, both in the same part of the course (0x06012BC4)? */
T2 static int further(unsigned long a, unsigned long b)
{
    long long d = (long long)(SL(a + 0x18) - SL(b + 0x18)) * SL(b + 0xB8)
                + (long long)(SL(a + 0x20) - SL(b + 0x20)) * SL(b + 0xBC);

    return d >= 0;
}

static int other_people_ahead(int i);
T2 static void cars_places(void)
{
    long at[6], d;
    int i, k, n;

    for (k = 0; k < C.n; k++)
        at[k] = SW(OPP(k) + 0xCA) * 128 + SB(OPP(k) + 0xF0);
    for (i = 0; i < C.racers; i++) {
        unsigned long c = CARS + CAR * i;

        d = SB(c + 0xF0) - SB(c + 0xB7);        /* across the line the part's number starts again */
        C.prog[i] += d > 64 ? -1 : d < -64 ? 1 : d;
        if (A.on || C.racers > PLAYERS ? state_of(i) >= THROUGH || (!A.on && W(c + 0x0A) == 2)
                                       : W(CARS + 0x0A) == 2 || W(CARS + CAR + 0x0A) == 2)
            continue;                           /* through or the time is up, for one or in the battle for both: it stays */
        for (k = 0, n = C.base; k < C.n; k++)
            n += at[k] > C.prog[i] || (at[k] == C.prog[i] && further(OPP(k), c));
        C.ahead[i] = n - 1;
        C.place[i] = n + other_people_ahead(i);
    }
}

/* POSITION and the place of all who race, under the time, in the tiles of the arcade race's own (0x060174E8, 0x060171C8).
   wide: there is room for two digits each. */
T2 static void position(int n, int of, int wide)
{
    int i, at = HUD;

    if (W(BGON_COPY) == 0x11) {         /* the race is over, the game has switched this plane off: ours alone on it */
        for (i = 0; i < 28 * 0x80; i += 4)
            L(HUD_PLANE + i) = 0;
        W(BGON_COPY) = W(BGON) = 0x15;
    }
    if (wide) {                         /* 16 or 17 race */
        W(HUD + 0x10A) = 0x2094;
        W(HUD + 0x18A) = 0x2096;
        for (i = 0; i < 6; i++)
            W(HUD + 0x80 * (1 + i / 2) + 2 * (i & 1)) = n < 10 ? 0 : 0x200E + 2 * i;
        at += 4;
        n -= n < 10 ? 0 : 10;
        of -= 10;
    }
    for (i = 0; i < 6; i++) {
        W(HUD + 2 * i) = 0x32F4 + 2 * i;
        W(at + 0x80 * (1 + i / 2) + 2 * (i & 1)) = 0x2002 + n * 12 + 2 * i;
    }
    for (i = 0; i < 3; i++)
        W(at + 0x84 + 0x80 * i) = 0x207A + 2 * i;
    at += wide * 2;
    W(at + 0x106) = 0x2090 + of * 4;
    W(at + 0x186) = 0x2092 + of * 4;
}

T2 static void cars_hud(void)
{
    position(C.place[G.seat], (A.on ? COMPUTERS : C.n) + C.racers, A.on);
    if (A.on && !B(OPT_LAPS) && W(BGON_COPY) != 0x15)   /* the game has a 3 or a 5 for the laps, not a 1 */
        W(LAPS_OF) = 0x2094, W(LAPS_OF + 0x80) = 0x2096;
}

static void words_drawn(void);
static void more_new(void);
static int more_meet(void);

/* The race's start, in place of a routine all race types call there (0x0600ACF0) after the players' cars are set. */
T2 void hook_grid(long fade)
{
    unsigned long p;

    C.racers = S.seats > PLAYERS ? S.seats : PLAYERS;
    words_drawn();
    more_new();
    C.on = S.seats >= PLAYERS && S.seats <= WITH_CARS && W(MODE) == ONLINE && C.want && !B(TIME_LAG);
    A.on = C.on && C.want == 2;
    L(SHOWN_CLOCK) = 0x500;
    if (C.on) {
        for (p = OPP(0); p < OPP(OPP_MAX); p += 4)
            L(p) = 0;
        if (A.on) {
            arcade_new();
            cars_new(B(OPT_LEVEL), B(OPT_LAPS), A.from);
        } else
            cars_new(B(0x060AA808), B(0x060AA80C) == 3, -1);
        cars_step();
    }
    hook_own_clock = A.on || S.seats > PLAYERS;
    ((void (*)(long))0x0600ACF0)(fade);
}

/* In place of the two cars' collision (0x060124F4), after both have moved and are being drawn. */
T2 void hook_meet(void)
{
    int i, k, more = more_meet();

    if (C.on) {
        cars_step();
        cars_draw();
    }
    if (!more && (!A.on || (state_of(0) < THROUGH && state_of(1) < THROUGH)))
        car_call(0x060124F4, CARS, 0, 0);
    if (!C.on)
        return;
    if (A.on) {
        arcade_clocks();
        L(SHOWN_CLOCK) = 0x500 + !!G.seat * CAR;
    }
    for (k = 0; k < C.n; k++)
        W(OPP(k) + 0x104) = fine(OPP(k));
    cars_order();
    for (i = 0; i < C.racers; i++)
        for (k = 0; k < C.n; k++)
            if (near_by(CARS + CAR * i, OPP(k)) && !((A.on || more) && state_of(i) >= THROUGH))
                car_call(0x06012234, CARS + CAR * i, OPP(k), 0);    /* pushes the player's car alone, as in the arcade race */
    cars_places();
    cars_hud();
}
