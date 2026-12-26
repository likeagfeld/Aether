/* Up to four people in the plain battle (NOTES.md): complete cars after the game's two, each 0x600 bytes, the third at
 * 0x060B0C00. The game's view, screen and sound name two cars by their address, so a console that shows another one has it in
 * the second car's place while it draws; the race knows no swap. Everything here goes over T.n cars. */

#define T3 __attribute__((section(".text3"), noinline))      /* over the program's own online result (hook.ld) */
#define T4 __attribute__((section(".text4"), noinline))
#define CARN(i)    (CARS + CAR * (i))
#define MOST       LS_SEATS
#define UNCACHED   0x20000000
#define CAR2_TUNE  0x060A90D0       /* the second car's engine, gears and tyres, 0xD0 bytes; more_tune gives each car its own */
#define TUNE(i)    (0x060A9000 + 0xD0 * (i))
#define CAR2_LINES 0x060AA538       /* its times at each line, 0x138 bytes; +0x548 to +0x56C point into them */
#define LINES(i)   (0x060A9340 + 0x138 * ((i) - 2))          /* 0x060A91A0 to 0x060A9BFF is used by nobody (NOTES.md) */
#define CAR2_PICK  0x060AA812       /* gears by hand, the car, tuned; at 0x060AA81C what they are set to */
#define GOAL_VIEW  0x060AA01E       /* the second place's camera: 0 racing, 2 and up at the goal */
#define RACES(c)   (B((c) + 0xF5) == 6)
#define IDLE       900              /* steps without a press after which the others' pads count for a player in a menu */
#define ENDING     0x060AA868       /* the end's words: 0x100 the first place wins, 0x200 the second, 0x300 time is up */
#define WINNER_IS  0x060AA30B       /* 1 or 2, set with ENDING */
#define PAD(i)     pad_of(i)        /* a player's pad as the game keeps it */

static struct {
    unsigned char n;                    /* how many race, more than two; 0 the game's own race */
    unsigned char swapped;              /* the car in the second place, 0 none */
    unsigned char joined;
    unsigned char state;                /* that car's +0xF5, +0x0A, routine and drawing when it was put there */
    unsigned short how;
    unsigned long run, draw;
    unsigned short last[MOST - 2];      /* what their pads had pressed the step before (0x060AA00C) */
    unsigned long pad[MOST - 2][5];     /* the game's records of their pads, as at PADS */
    unsigned char type[MOST - 2], gear[MOST - 2];       /* their cars, as the game counts them; 1 gears by hand */
    unsigned char pauser;               /* who has paused: his pad is the second's meanwhile; 0 the first or the second */
    unsigned char result;               /* the result page shows so many */
    unsigned char words;                /* YOU WIN and YOU LOSE were drawn at the start for: 0 the first place, 1 the second */
    unsigned char view, shown;          /* the own camera (GOAL_VIEW), and whose car the camera was last set for */
    unsigned char place[MOST];
    unsigned char through, done[MOST];  /* how many are through the goal, and which */
    unsigned short idle[MOST];
    unsigned char lines_passed[MOST];
} T;

T3 static unsigned long pad_of(int i)
{
    return i < 2 ? (unsigned long)(PADS + 20 * i) : (unsigned long)T.pad[i - 2];
}

/* How many cars race here when it is more than two. */
T3 static int many(void)
{
    return W(MODE) == ONLINE ? T.n : 0;
}

/* In the car's step (0x0600EEAA), in place of "the second car's is 0xD0 further": r0 a table of the first car's, r14 the car. */
__asm__(".section .text3,\"ax\"\n.align 2\n.global _more_tune\n"
        "_more_tune: mov.l r2,@-r15\n  mov.l 3f,r1\n  mov.w 4f,r2\n"
        "1: cmp/hs r14,r1\n  bt 2f\n  add r2,r0\n  mov.w 5f,r2\n  add r2,r1\n  mov.w 4f,r2\n  bra 1b\n  nop\n"
        "2: sts pr,r1\n  add #4,r1\n  jmp @r1\n  mov.l @r15+,r2\n"
        "4: .word 0xD0\n5: .word 0x600\n  .align 2\n3: .long 0x060B0000\n.text\n");

/* Two blocks change places. The caches hold nothing older than this: exchange_new() first where the slave has written. */
T3 static void exchange(unsigned long a, unsigned long b, int n)
{
    unsigned long *p = (unsigned long *)a, *q = (unsigned long *)b, u, v;

    if (n & 4) {
        u = *p;
        *p++ = *q;
        *q++ = u;
        n -= 4;
    }
    for (; n; n -= 8, p += 2, q += 2) {
        u = p[0];
        v = q[0];
        q[0] = u;
        p[0] = v;
        u = p[1];
        v = q[1];
        q[1] = u;
        p[1] = v;
    }
}
#define exchange_new() (B(0xFFFFFE92) = 0x11)

/* What the game's start, screen and end change in the second place is meant for the second car: its routine, whether it
   races, its state; a new drawing routine for both. The gap (+0x500, +0x528, +0x564) stays with the place. The slave has
   written there too: exchange() reads past the cache. */
T3 static void place2(int car)
{
    static const unsigned short part[][2] = {{0, 0x500}, {0x504, 0x24}, {0x530, 0x34}, {0x568, 0x98}};
    unsigned long c = CARN(1), o = CARN(car);
    int i;

    exchange_new();
    if (T.swapped) {
        unsigned long run = L(c), draw = L(c + 4);
        unsigned short how = W(c + 0x0A);
        unsigned char state = B(c + 0xF5);

        L(c) = T.run;
        W(c + 0x0A) = T.how;
        B(c + 0xF5) = T.state;
        if (run != T.run)
            L(o) = run;
        if (how != T.how)
            W(o + 0x0A) = how;
        if (state != T.state)
            B(o + 0xF5) = state;
        if (draw != T.draw)
            L(o + 4) = draw;
    } else {
        T.run = L(o);
        T.draw = L(o + 4);
        T.how = W(o + 0x0A);
        T.state = B(o + 0xF5);
    }
    for (i = 0; i < 4; i++)
        exchange(c + part[i][0], o + part[i][0], part[i][1]);
    T.swapped = T.swapped ? 0 : car;
}

/* At the start (hook_grid): the game sets up its second car once more for each further player, with his choice; then each
   has his own block and settings. They stand in rows of two, a single last one in the middle. */
T3 static void more_new(void)
{
    unsigned long p = L(0x060146E0 + 4 * W(0x060AA87E)), c;
    unsigned char pick[9], net = B(NET);
    int i, k;

    T.n = S.seats > PLAYERS && W(MODE) == ONLINE ? S.seats : 0;
    if (!T.n)
        return;
    for (i = 0; i < 9; i++)
        pick[i] = B(CAR2_PICK + (i < 4 ? i : i + 6));
    B(NET) = net & ~2;                  /* no camera is set up for them */
    for (k = 2; k < T.n; k++) {
        c = CARN(k);
        for (i = 0; i < CAR; i += 4)
            L(c + i) = L(CARN(1) + i);
        for (i = 0; i < 0xD0; i += 4)
            L(TUNE(k) + i) = L(CAR2_TUNE + i);
        B(CAR2_PICK) = T.gear[k - 2];
        B(CAR2_PICK + 1) = T.type[k - 2];
        B(CAR2_PICK + 4) = 0;
        B(CAR2_PICK + 10) = B(0x060C4A39) + (T.type[k - 2] >> 1);
        car_call(0x06009CB8, 0, 0, 0);
        car_call(0x0600F728, 0, 0, 0);
        for (i = 0; i < 2; i++)
            car_call(L(CARN(1)) & ~1UL, CARN(1), 0, 0x060D1000);
        exchange(CARN(1), c, CAR);
        exchange(CAR2_TUNE, TUNE(k), 0xD0);
        for (i = 0x18; i <= 0x20; i += 8) {
            long a = SL(CARN(0) + i), b = SL(CARN(1) + i);

            SL(c + i) = (k == 3 ? b : T.n == 3 ? (a + b) >> 1 : a) + SL(p + 16 * 298 + i - 0x18) - SL(p + i - 0x18);
        }
        for (i = 0; i < 0x138; i += 4)
            L(LINES(k) + i) = L(CAR2_LINES + i);
        for (i = 0x548; i <= 0x56C; i += 4)
            if (L(c + i) - CAR2_LINES <= 0x138)
                L(c + i) += LINES(k) - CAR2_LINES;
        B(c + 0xB6) = k + 1;
    }
    B(NET) = net;
    for (i = 0; i < 9; i++)
        B(CAR2_PICK + (i < 4 ? i : i + 6)) = pick[i];
    B(CARN(1) + 0xCE) = 0xFF;           /* show_car sets all */
    T.swapped = T.joined = T.pauser = T.through = 0;
    for (i = 0; i < MOST; i++)
        T.done[i] = T.lines_passed[i] = T.place[i] = 0;
    T.shown = G.seat;
}

/* A further car's step, after the two others': the second car's routine. The marks it leaves for the second car's screen
   and camera are undone but on the console that shows it. */
T3 static void more_step(int k)
{
    unsigned long marks = L(0x060AA304), marks2 = L(0x060AA308), line = L(0x060AAAAC), c = CARN(k);
    unsigned char view = B(GOAL_VIEW);

    if (B(c + 0xF5) == 4 && (RACES(CARN(0)) || RACES(CARN(1)))) {
        L(c) = 0x0600BD3C;
        B(c + 0xF5) = 6;
        W(c + 0x0A) = 1;
    }
    if (G.seat == k)
        B(GOAL_VIEW) = T.view;          /* what the second car's own step has done to it is not for this view */
    car_call(L(c) & ~1UL, c, 0, 0x060D1000);
    L(0x060AA304) = marks;
    L(0x060AA308) = marks2;
    if (G.seat != k) {
        B(GOAL_VIEW) = view;
        L(0x060AAAAC) = line;
    }
    T.last[k - 2] = W(PAD(k) + 4);
    W(PAD(k) + 4) = 0;
}

/* In place of the race step's two waits for the slave (0x0601E830): the first is after the cars' steps, before the view. */
T3 long hook_joined(void)
{
    long r = ((long (*)(void))0x0601E830)();
    int k;

    if (many() && !T.joined) {
        T.joined = 1;
        for (k = 2; k < T.n; k++)
            more_step(k);
        if (G.seat >= 2)
            place2(G.seat);
    }
    return r;
}

/* The race's screen (0x06017A88), drawn at the start of a step. */
T3 void hook_screen(void)
{
    int car = many() && G.seat >= 2 ? G.seat : 0;

    T.joined = 0;
    if (car) {
        T.view = B(GOAL_VIEW);
        place2(car);
    }
    car_call(0x06017A88, 0, 0, 0);
    if (car)
        place2(car);
}

/* Two cars that touch push each other (0x060124F4), here for each pair; one at the goal is in nobody's way. */
T3 static void meet_many(void)
{
    long push[MOST][3], v;
    int a, b, k;

    for (a = 0; a < T.n; a++)
        for (k = 0; k < 3; k++)
            push[a][k] = 0;
    for (a = 0; a < T.n - 1; a++)
        for (b = a + 1; b < T.n; b++) {
            unsigned long c = CARN(a) + 0x64;

            for (k = 0; k < 3; k++)
                L(c + 4 * k) = 0;
            if (state_of(a) >= THROUGH || state_of(b) >= THROUGH)
                continue;
            car_call(0x06012064, CARN(a), CARN(b), 0);
            for (k = 0; k < 3; k++) {
                v = SL(c + 4 * k) >> 1;
                push[a][k] += v;
                push[b][k] -= v;
            }
        }
    for (a = 0; a < T.n; a++)
        for (k = 0; k < 3; k++)
            L(CARN(a) + 0x64 + 4 * k) = push[a][k];
}

/* The race ends when all but one are through, or nobody races any more; one of ARCADE's only then: each has his time. */
T3 static int many_over(void)
{
    int i;

    for (i = 0; (A.on || T.through < T.n - 1) && i < T.n; i++)
        if (state_of(i) < THROUGH)
            return 0;
    return 1;
}

/* The battle's clock (0x0601A190), which the first car's step moves: a third of the race's steps, for all. */
T3 static void many_clock(void)
{
    long t = SL(CARS + CLOCK);
    int i;

    for (i = 0; i < T.n && !RACES(CARN(i)); i++)
        ;
    if (i < T.n && ++B(0x060AA30A) == 3) {
        B(0x060AA30A) = 0;
        if (t != 28) {
            t--;
            L(CARS + CLOCK) = (t & 127) == 127 ? (t & ~0xFFL) + 29 : t;
        }
    }
}

/* After all are moved: the first and the second place are drawn the game's way, the others here. */
T3 static int more_meet(void)
{
    int k;

    if (!many())
        return 0;
    for (k = 2; k < T.n; k++)
        car_call(0x060154AC, CARN(k), 0, 0x060D1000);
    if (T.swapped) {
        ((void (*)(void))0x0601E830)();
        place2(T.swapped);
    }
    for (k = 2; k < T.n; k++)           /* the second place's drawing also runs the start: when that is over it is for all */
        if (state_of(1) < THROUGH && state_of(k) < THROUGH)
            L(CARN(k) + 4) = L(CARN(1) + 4);
    meet_many();
    if (!A.on)
        many_clock();
    return 1;
}

/* Is a before b on the course (0x0600E1AC)? */
T3 static int before(unsigned long a, unsigned long b)
{
    int d = SW(a + 0xCA) - SW(b + 0xCA);

    if (!d)
        d = SW(a + 0x60) - SW(b + 0x60);
    return d > 0 || (!d && further(a, b));
}

/* The places, in place of 0x0600E1AC: who is through keeps the one he came in at. */
T3 void hook_places(void)
{
    int i, k, n, over;

    if (!many()) {
        car_call(0x0600E1AC, 0, 0, 0);
        return;
    }
    for (i = 0; i < T.n; i++)
        if (state_of(i) == THROUGH && !T.done[i]) {
            T.done[i] = 1;
            T.place[i] = ++T.through;
        }
    over = !A.on && (SL(CARS + CLOCK) == 28 || many_over());
    for (i = 0; i < T.n; i++) {
        if (!T.done[i]) {
            for (k = 0, n = T.through + 1; k < T.n; k++)
                n += k != i && !T.done[k] && before(CARN(k), CARN(i));
            T.place[i] = n;
        }
        B(CARN(i) + 0xB6) = T.place[i];
        if (over && RACES(CARN(i)))     /* the end's screen would stop them, but on each console another car */
            W(CARN(i) + 0x0A) = 2;
    }
    if (!C.on)
        position(T.place[G.seat], T.n, 0);
}

#define BOOST      0x060AA826       /* the menu's choice: 1 on */

/* SLOWER CAR BOOST, in place of 0x0600D6FC: everyone behind the first by how far behind he is. */
T3 void hook_boost(void)
{
    unsigned long base = L(0x060AA100), first = CARS, c;
    int i, d;

    if (!many()) {
        car_call(0x0600D6FC, 0, 0, 0);
        return;
    }
    if (!(B(BOOST) & 1))
        return;
    for (i = 0; i < T.n; i++)
        if (T.place[i] == 1)
            first = CARN(i);
    for (i = 0; i < T.n; i++) {
        c = CARN(i);
        d = (SW(first + 0xCA) - SW(c + 0xCA)) * 256 + SW(first + 0x60) - SW(c + 0x60);
        d = c == first ? 0 : ((d < 38 ? d : 38) + 37) << 8;
        L(c + 0x378) = 0x30000 - d;
        L(c + 0x2AC) = base + (d << 10);
    }
}

/* YOU WIN or YOU LOSE: the end's screen names the first or the second place; here it is this console's own that counts. */
T3 static int many_waits(void)
{
    if (!many())
        return 0;
    if (!many_over())
        return 1;
    if (W(ENDING) == 0x100 || W(ENDING) == 0x200)
        W(ENDING) = T.words ^ (T.place[T.shown] != 1) ? 0x200 : 0x100;
    return 0;
}

/* The time to the car next to this console's own at a line, in place of the gap of the first two (0x0601AF54). A car's
   times at the lines passed so far lie from +0x56C to +0x548. */
T4 static void gap_shown(unsigned long own, unsigned long other)
{
    unsigned long c = CARS + (G.seat ? CAR : 0), a = hundredths(own), b = hundredths(other);

    L(c + 0x564) = a < b ? 0x80000000 | game_time(b - a) : game_time(a - b);
    B(c + 0x502) = 2;
}
T4 void hook_gap(void)
{
    unsigned long time[MOST], c, best;
    int n[MOST], i, k, who;

    if (!many()) {
        car_call(0x0601AF54, 0, 0, 0);
        return;
    }
    B(0x060AA307) = 0;
    for (i = 0; i < T.n; i++) {
        c = CARN(i);
        n[i] = (L(c + 0x548) - L(c + 0x56C)) >> 2;
    }
    for (i = 0; i < T.n; i++) {
        if (n[i] == T.lines_passed[i])
            continue;
        T.lines_passed[i] = n[i];
        if (!n[i])
            continue;
        for (k = 0, who = -1, best = 0; k < T.n; k++) {
            time[k] = n[k] >= n[i] ? L(L(CARN(k) + 0x56C) + 4 * (n[i] - 1)) : 0;
            if (k != i && time[k] && time[k] >= best) {
                best = time[k];
                who = k;
            }
        }
        if (who >= 0 && (i == G.seat || who == G.seat))
            gap_shown(i == G.seat ? time[i] : best, i == G.seat ? best : time[i]);
    }
}

/* Whose car this console shows (step): the marks, and the camera of one who is at the goal already. */
T4 static void more_shown(void)
{
    int k;

    if (!T.n)
        return;
    for (k = 2; k < T.n; k++)
        B(CARN(k) + 0xCE) = G.seat != k;
    if (T.shown != G.seat) {
        T.shown = G.seat;
        T.view = state_of(G.seat) == THROUGH ? 2 : 0;
        B(G.seat ? GOAL_VIEW : 0x060AA01A) = T.view;
    }
}

/* The further pads, and in the menus (a pause too) the others' for one who doesn't press: nobody has to be waited for. */
T4 static void more_pads(void)
{
    int i, k, n = S.seats;

    for (i = 2; i < n; i++) {
        unpack(&G.raw[i], ls_pad_of(i));
        game_pad(&G.raw[i], PAD(i));
    }
    if (many() && B(STATE) && T.pauser)
        for (k = 0; k < 6; k += 2)
            W(PAD(1) + k) = W(PAD(T.pauser) + k);
    if (B(STATE) || !many())
        for (i = 2; i < n; i++)
            W(PAD(i) + 4) = 0;
    for (i = 0; i < n; i++) {
        if (W(PAD(i)))
            T.idle[i] = 0;
        else if (T.idle[i] < IDLE)
            T.idle[i]++;
    }
    if (many() && !B(STATE))
        return;
    for (i = 0; i < n; i++)
        for (k = 0; T.idle[i] == IDLE && k < n; k++)
            if (T.idle[k] < IDLE) {
                W(PAD(i)) |= W(PAD(k));
                W(PAD(i) + 2) |= W(PAD(k) + 2);
                W(PAD(i) + 4) |= W(PAD(k) + 2);
            }
}

/* START of a further player pauses too; the pause is the second's then, with that player's pad. */
T4 static void more_pause(void)
{
    int k;

    if (!many() || B(STATE))
        return;
    T.pauser = 0;
    for (k = 2; k < T.n; k++)
        if (W(PAD(k) + 4) & 0x0800) {
            T.pauser = k;
            W(PADS + 24) |= 0x0800;
            W(PAD(k) + 4) = 0;
            return;
        }
}

/* The result of more than two: the page has two halves, the third's and the fourth's times stand beside them, and
   everybody's place. */
#define RESULT_MAP 0x25E38000       /* 64 cells a row */
#define WINNERS    0x0603E8A8       /* what the page draws as WINNER and as LOSER */
#define LOSER_WORD 0x06050710
#define PLAYER_1   0x002A81C8       /* the menu's word, eight cells of ten; its characters are loaded here too */

T4 static void cell2(int col, int row, int up, int down)
{
    W(RESULT_MAP + 128 * row + 2 * col) = up;
    W(RESULT_MAP + 128 * (row + 1) + 2 * col) = down;
}
T4 static void digit(int col, int row, int d)
{
    cell2(col, row, 0x3002 + 2 * d, 0x301C + 2 * d);    /* 10 ', 11 ", 12 - */
}
T4 static int time_digit(unsigned long t)
{
    return (t & 15) == 12 ? 12 : t & 15;
}

/* In place of a call in the page's loop (0x0601D5C4). */
T4 void hook_result(void)
{
    static const unsigned char first[MOST] = {8, 29, 17, 37};
    int i, k, x, rows = W(0x060AA006), top = rows == 3 ? 10 : 8;

    for (i = 0; i < T.result; i++) {
        x = first[i];
        for (k = 0; k < 7; k++)         /* 1st to 4th in place of "lap time" */
            cell2(x + k, top, k < 1 || k > 4 ? 0 : 0x206C + 8 * T.place[i] + 2 * k,
                  k < 1 || k > 4 ? 0 : 0x2094 + 8 * T.place[i] + 2 * k);
        if (i < 2)
            continue;
        for (k = 0; k < 8; k++)
            cell2(x - 4 + (i == 3) + k, top - 2, 0x2000 | W(PLAYER_1 + 4 + 2 * k), 0x2000 | W(PLAYER_1 + 24 + 2 * k));
        digit(x + 4 + (i == 3), top - 2, i + 1);
        for (k = 0; k < rows; k++) {
            unsigned long t = L(CARN(i) + LAP_TIME + 4 * k);
            int row = top + 2 + 2 * k;

            digit(x, row, time_digit(t >> 16));
            digit(x + 1, row, 10);
            digit(x + 2, row, time_digit(t >> 12));
            digit(x + 3, row, time_digit(t >> 8));
            digit(x + 4, row, 11);
            digit(x + 5, row, time_digit(t >> 4));
            digit(x + 6, row, time_digit(t));
        }
    }
    car_call(0x0601D5C4, 0, 0, 0);
}

/* After a race of more than two (hook_next), before the result: the game counts a lap to the first two who are through and
   has their places as 1 and 2. */
T4 static void more_ends(void)
{
    unsigned long c, first = CARS;
    int i, k;

    for (i = 0; i < T.n; i++) {
        c = CARN(i);
        if (i >= 2 && state_of(i) == THROUGH)
            W(c + 0xC8)++;
        if (T.place[i] == 1)
            first = c;
        for (k = W(c + 0xC8); k < 5; k++)
            L(c + LAP_TIME + 4 * k) = NO_TIME;
    }
    T.result = T.n;
    T.n = 0;
    if (!T.result)
        return;
    B(CARS + 0xB6) = first == CARS ? 1 : 2;
    if (first >= CARN(2)) {
        L(CARN(1) + RACE_TIME) = L(first + RACE_TIME);
        L(WINNERS) = LOSER_WORD;
    }
}
T4 static void more_page_over(void)
{
    if (T.result)
        L(WINNERS) = 0x060506D8;
    T.result = 0;
}

/* ARCADE of three (hook_next): on to the next course, and who came in where over all of them. */
T4 static void more_goes_on(void)
{
    T.n = 0;
}
T4 static void more_result(int i, int place)
{
    T.place[i] = place;
}

/* The people ahead of a player, by the last step's places (cars_places). */
T4 static int other_people_ahead(int i)
{
    return T.n ? T.place[i] - !!T.place[i] : B(CARN(i) + 0xB6) == 2;
}

/* At the start of any race, before its screen is drawn. */
T4 static void words_drawn(void)
{
    T.words = B(NET) >> 1 & 1;
}

/* Two people: WINNER_IS says who has won; the word is picked by it and by the seat whose words were drawn at the start, so
   after a live swap in the race it is the other one. own 0: as the game had it. */
T4 static void own_word(int own)
{
    if (!T.n && (W(ENDING) == 0x100 || W(ENDING) == 0x200))
        W(ENDING) = (B(WINNER_IS) == 1) ^ (own && T.words != !!G.seat) ? 0x100 : 0x200;
}
