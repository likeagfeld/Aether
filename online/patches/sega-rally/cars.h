/* The computer's cars in the two player race (NOTES.md): the arcade race's own cars and step routine, in the memory the
 * arcade race uses, but from 0x060B0C00 on, past the second player's car. All here runs alike on every console. */

#define OPP(i)     (0x060B0C00 + 0x400 * (i))
#define OPP_MAX    6                /* 0x060B2600 is the menus' */
#define HUD_PLANE  0x25E3A000
#define HUD        (HUD_PLANE + 0x208)
#define BGON       0x25F80020
#define BGON_COPY  0x060AA8E6
#define TIME_LAG   0x060AA80E       /* that battle's menu ends before our page */
#define FAR_OFF    3                /* +102, +104: how finely a car is calculated, 0 near to 3 on its line */
#define PATH       0x060B02B8       /* the course's line, 300 points; the game's own words, in player 1's car */
#define SB(a)      (*(volatile signed char *)(a))
#define SW(a)      (*(volatile short *)(a))
#define SL(a)      (*(volatile long *)(a))

static struct {
    unsigned char want;             /* the menu's choice */
    unsigned char on;               /* this race has them */
    unsigned char n, base;          /* how many; the place of a player nobody is ahead of */
    long prog[PLAYERS];             /* each player's way so far, in sections (128 a lap) */
    unsigned char place[PLAYERS];
} C;

/* A routine of the game's cars: r14 and gbr the car, r12 the other car, r4 the matrices, r5 0 (a drawing's kind). */
void car_call(unsigned long fn, unsigned long car, unsigned long other, unsigned long mat);
__asm__(".section .text2,\"ax\"\n.global _car_call\n"
        "_car_call:\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n  mov.l r12,@-r15\n"
        "  mov.l r13,@-r15\n  mov.l r14,@-r15\n  sts.l pr,@-r15\n  sts.l macl,@-r15\n  sts.l mach,@-r15\n  stc.l gbr,@-r15\n"
        "  mov r4,r0\n  mov r5,r14\n  mov r6,r12\n  mov r7,r4\n  ldc r14,gbr\n  jsr @r0\n  mov #0,r5\n"
        "  ldc.l @r15+,gbr\n  lds.l @r15+,mach\n  lds.l @r15+,macl\n  lds.l @r15+,pr\n  mov.l @r15+,r14\n  mov.l @r15+,r13\n"
        "  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n  mov.l @r15+,r9\n  rts\n  mov.l @r15+,r8\n.text\n");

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

/* The arcade race's cars for this course and difficulty (0x06012530): those ahead of the line, then those behind it. */
T2 static void cars_new(void)
{
    int c = W(0x060AA87E), d = B(0x060AA808), hard = B(0x060AA80C) == 3, ahead, k;
    unsigned long t = L(0x060149EC + 4 * (d * 2 + hard)) + 8 * c;
    long gap = L(0x0601498C + 16 * (d + 3 * hard) + 4 * c), way;
    const short *e = (const short *)L(t), *b = (const short *)L(t + 4);

    C.n = 0;
    C.base = 1;
    L(PATH) = L(0x060146E0 + 4 * c);
    for (ahead = 0; ahead < OPP_MAX && e[2 * ahead] >= 0; ahead++)
        ;
    for (k = 0, way = gap; k < ahead; k++, way += gap)
        car_new(ahead - k, (way >> 16) + e[2 * k + 1], e[2 * k]);
    for (k = 0, way = -gap; C.n < OPP_MAX && b[2 * k] >= 0; k++, way -= gap)
        car_new(ahead + 1 + k, (way >> 16) + b[2 * k + 1], b[2 * k]);
    for (k = 0; k < PLAYERS; k++)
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

    for (i = 0; i < PLAYERS; i++) {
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
    unsigned long list[OPP_MAX + PLAYERS], o;
    int i, k, n = C.n + PLAYERS;

    for (i = 0; i < n; i++) {
        o = i < PLAYERS ? (unsigned long)(CARS + CAR * i) : (unsigned long)OPP(i - PLAYERS);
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

T2 static void cars_places(void)
{
    long at[OPP_MAX], d;
    int i, k, n;

    for (k = 0; k < C.n; k++)
        at[k] = SW(OPP(k) + 0xCA) * 128 + SB(OPP(k) + 0xF0);
    for (i = 0; i < PLAYERS; i++) {
        unsigned long c = CARS + CAR * i;

        d = SB(c + 0xF0) - SB(c + 0xB7);        /* across the line the part's number starts again */
        C.prog[i] += d > 64 ? -1 : d < -64 ? 1 : d;
        if (W(CARS + 0x0A) == 2 || W(CARS + CAR + 0x0A) == 2)
            continue;                           /* one is through or the time is up, the race is over: the places stay */
        for (k = 0, n = C.base; k < C.n; k++)
            n += at[k] > C.prog[i] || (at[k] == C.prog[i] && further(OPP(k), c));
        C.place[i] = n + (B(c + 0xB6) == 2);    /* the other player by the battle's own count */
    }
}

/* POSITION and the place of all who race, under the time, in the tiles of the arcade race's own (0x060174E8, 0x060171C8). */
T2 static void cars_hud(void)
{
    int i, place = C.place[G.seat] * 12, all = (C.n + PLAYERS) * 4;

    if (W(BGON_COPY) == 0x11) {         /* the race is over, the game has switched this plane off: ours alone on it */
        for (i = 0; i < 28 * 0x80; i += 4)
            L(HUD_PLANE + i) = 0;
        W(BGON_COPY) = W(BGON) = 0x15;
    }
    for (i = 0; i < 6; i++) {
        W(HUD + 2 * i) = 0x32F4 + 2 * i;
        W(HUD + 0x80 * (1 + i / 2) + 2 * (i & 1)) = 0x2002 + place + 2 * i;
    }
    for (i = 0; i < 3; i++)
        W(HUD + 0x84 + 0x80 * i) = 0x207A + 2 * i;
    W(HUD + 0x106) = 0x2090 + all;
    W(HUD + 0x186) = 0x2092 + all;
}

/* The race's start, in place of a routine all race types call there (0x0600ACF0) after the players' cars are set. */
T2 void hook_grid(long fade)
{
    unsigned long p;

    C.on = S.seats && W(MODE) == ONLINE && C.want && !B(TIME_LAG);
    if (C.on) {
        for (p = OPP(0); p < OPP(OPP_MAX); p += 4)
            L(p) = 0;
        cars_new();
        cars_step();
    }
    ((void (*)(long))0x0600ACF0)(fade);
}

/* In place of the two cars' collision (0x060124F4), after both have moved and are being drawn. */
T2 void hook_meet(void)
{
    int i, k;

    if (C.on) {
        cars_step();
        cars_draw();
    }
    car_call(0x060124F4, CARS, 0, 0);
    if (!C.on)
        return;
    for (k = 0; k < C.n; k++)
        W(OPP(k) + 0x104) = fine(OPP(k));
    cars_order();
    for (i = 0; i < PLAYERS; i++)
        for (k = 0; k < C.n; k++)
            if (near_by(CARS + CAR * i, OPP(k)))
                car_call(0x06012234, CARS + CAR * i, OPP(k), 0);    /* pushes the player's car alone, as in the arcade race */
    cars_places();
    cars_hud();
}
