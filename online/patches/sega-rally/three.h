/* A third complete car, for a session of three (NOTES.md). The game's view, screen and sound name two cars by their address,
 * so a console that shows the third has it in the second car's place while it draws; the race knows no swap. */

#define T3 __attribute__((section(".text3"), noinline))      /* over the program's own online result (hook.ld) */
#define T4 __attribute__((section(".text4"), noinline))
#define CAR3       (CARS + 2 * CAR)
#define THREE      3
#define UNCACHED   0x20000000
#define CAR2_LINES 0x060AA538       /* the second car's times at each line, 0x138 bytes; +0x548 to +0x56C point into them */
#define CAR2_TUNE  0x060A90D0       /* its engine, gears and tyres (0x0600EE80 picks them by the car's address) */
#define CAR2_PICK  0x060AA812       /* gears by hand, the car, tuned; at 0x060AA81C what they are set to */
#define GOAL_VIEW  0x060AA01E       /* the second place's camera: 0 racing, 2 and up at the goal */
#define RACES(c)   (B((c) + 0xF5) == 6)
#define IDLE       900              /* steps without a press after which the others' pads count for a player in a menu */
#define ENDING     0x060AA868       /* the end's words: 0x100 the first place wins, 0x200 the second, 0x300 time is up */

static struct {
    unsigned char on, swapped, joined;
    unsigned char state;                /* the third car's +0xF5, +0x0A, routine and drawing when it was put in the second place */
    unsigned short how;
    unsigned long run, draw;
    unsigned short last;                /* what its pad had pressed the step before (0x060AA00C) */
    unsigned long pad[5];               /* the game's record of its pad, as at PADS */
    unsigned char type, gear;           /* the third player's car, as the game counts them; 1 gears by hand */
    unsigned char pauser;               /* the third has paused: his pad is the second's meanwhile */
    unsigned char result;               /* the result page has a third column */
    unsigned char view, shown;          /* the third's camera (GOAL_VIEW), and whose car the camera was last set for */
    unsigned char place[THREE];         /* at the end */
    unsigned char through, done[THREE]; /* how many are through the goal, and which */
    unsigned short idle[THREE];
    unsigned char lines_passed[THREE];
    unsigned long lines[0x138 / 4], tune[0xD0 / 4];
} T;

T3 static int three(void)
{
    return T.on && W(MODE) == ONLINE;
}

T3 static void exchange(unsigned long a, unsigned long b, int n)
{
    unsigned long v;

    for (; n; n -= 4, a += 4, b += 4) {
        v = L(a | UNCACHED);
        L(a) = L(b | UNCACHED);
        L(b) = v;
    }
}

/* What the game's start, screen and end change in the second place is meant for the second car: its routine, whether it
   races, its state; a new drawing routine for both. The gap (+0x500, +0x528, +0x564) stays with the place. The slave has
   written there too: exchange() reads past the cache. */
T3 static void third_swap(void)
{
    static const unsigned short part[][2] = {{0, 0x500}, {0x504, 0x24}, {0x530, 0x34}, {0x568, 0x98}};
    unsigned long c = (CARS + CAR) | UNCACHED;
    int i;

    if (T.swapped) {
        unsigned long run = L(c), draw = L(c + 4);
        unsigned short how = W(c + 0x0A);
        unsigned char state = B(c + 0xF5);

        L(CARS + CAR) = T.run;
        W(CARS + CAR + 0x0A) = T.how;
        B(CARS + CAR + 0xF5) = T.state;
        if (run != T.run || how != T.how || state != T.state) {
            L(CAR3) = run;
            W(CAR3 + 0x0A) = how;
            B(CAR3 + 0xF5) = state;
        }
        if (draw != T.draw)
            L(CAR3 + 4) = draw;
    } else {
        T.run = L(CAR3);
        T.draw = L(CAR3 + 4);
        T.how = W(CAR3 + 0x0A);
        T.state = B(CAR3 + 0xF5);
    }
    for (i = 0; i < 4; i++)
        exchange(CARS + CAR + part[i][0], CAR3 + part[i][0], part[i][1]);
    T.swapped = !T.swapped;
}

/* At the start (hook_grid): the game sets up its second car once more, with the third player's choice; then each has his
   own block and settings. It stands behind the first two. */
T3 static void third_new(void)
{
    unsigned long p = L(0x060146E0 + 4 * W(0x060AA87E));
    unsigned char pick[9], net = B(NET);
    int i;

    T.on = S.seats == THREE && W(MODE) == ONLINE;
    if (!T.on)
        return;
    for (i = 0; i < CAR; i += 4)
        L(CAR3 + i) = L(CARS + CAR + i);
    for (i = 0; i < 0xD0 / 4; i++)
        T.tune[i] = L(CAR2_TUNE + 4 * i);
    for (i = 0; i < 9; i++)
        pick[i] = B(CAR2_PICK + (i < 4 ? i : i + 6));
    B(CAR2_PICK) = T.gear;
    B(CAR2_PICK + 1) = T.type;
    B(CAR2_PICK + 4) = 0;
    B(CAR2_PICK + 10) = B(0x060C4A39) + (T.type >> 1);
    B(NET) = net & ~2;                  /* no camera is set up for it */
    car_call(0x06009CB8, 0, 0, 0);
    car_call(0x0600F728, 0, 0, 0);
    for (i = 0; i < 2; i++)
        car_call(L(CARS + CAR) & ~1UL, CARS + CAR, 0, 0x060D1000);
    B(NET) = net;
    for (i = 0; i < 9; i++)
        B(CAR2_PICK + (i < 4 ? i : i + 6)) = pick[i];
    exchange(CARS + CAR, CAR3, CAR);
    exchange(CAR2_TUNE, (unsigned long)T.tune, 0xD0);

    for (i = 0x18; i <= 0x20; i += 8)
        SL(CAR3 + i) = ((SL(CARS + i) + SL(CARS + CAR + i)) >> 1) + SL(p + 16 * 298 + i - 0x18) - SL(p + i - 0x18);
    for (i = 0; i < 0x138 / 4; i++)
        T.lines[i] = L(CAR2_LINES + 4 * i);
    for (i = 0x548; i <= 0x56C; i += 4)
        if (L(CAR3 + i) - CAR2_LINES <= 0x138)
            L(CAR3 + i) += (unsigned long)T.lines - CAR2_LINES;
    B(CAR3 + 0xB6) = 3;
    B(CARS + CAR + 0xCE) = 0xFF;        /* show_car sets all three */
    T.swapped = T.joined = T.pauser = T.through = T.done[0] = T.done[1] = T.done[2] = 0;
    T.lines_passed[0] = T.lines_passed[1] = T.lines_passed[2] = 0;
    T.shown = G.seat;
}

/* Its step, after the two others': the second car's routine with its own settings. The marks it leaves for the second car's
   screen and camera are undone but on the console that shows it. */
T3 static void third_step(void)
{
    unsigned long marks = L(0x060AA304 & ~3UL), marks2 = L(0x060AA308), line = L(0x060AAAAC);
    unsigned char view = B(GOAL_VIEW);

    if (B(CAR3 + 0xF5) == 4 && (RACES(CARS) || RACES(CARS + CAR))) {
        L(CAR3) = 0x0600BD3C;
        B(CAR3 + 0xF5) = 6;
        W(CAR3 + 0x0A) = 1;
    }
    if (G.seat == 2)
        B(GOAL_VIEW) = T.view;          /* what the second car's own step has done to it is not for this view */
    exchange(CAR2_TUNE, (unsigned long)T.tune, 0xD0);
    car_call(L(CAR3) & ~1UL, CAR3, 0, 0x060D1000);
    exchange(CAR2_TUNE, (unsigned long)T.tune, 0xD0);
    L(0x060AA304 & ~3UL) = marks;
    L(0x060AA308) = marks2;
    if (G.seat != 2) {
        B(GOAL_VIEW) = view;
        L(0x060AAAAC) = line;
    }
    T.last = W((unsigned long)T.pad + 4);
    W((unsigned long)T.pad + 4) = 0;
}

/* In place of the race step's two waits for the slave (0x0601E830): the first is after the cars' steps, before the view. */
T3 long hook_joined(void)
{
    long r = ((long (*)(void))0x0601E830)();

    if (three() && !T.joined) {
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
    int swap = three() && G.seat == 2;

    T.joined = 0;
    if (swap) {
        T.view = B(GOAL_VIEW);
        third_swap();
    }
    car_call(0x06017A88, 0, 0, 0);
    if (swap)
        third_swap();
}

/* Two cars that touch push each other (0x060124F4), here for each pair of three; one at the goal is in nobody's way. */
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
            if (state_of(a) >= THROUGH || state_of(b) >= THROUGH)
                continue;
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

/* The race of three ends when two are through, or nobody races any more. */
T3 static int three_over(void)
{
    return T.through >= 2 || (state_of(0) >= THROUGH && state_of(1) >= THROUGH && state_of(2) >= THROUGH);
}

/* The battle's clock (0x0601A190), which the first car's step moves: a third of the race's steps, for all three. */
T3 static void three_clock(void)
{
    long t = SL(CARS + CLOCK);
    int i;

    for (i = 0; i < THREE && !RACES(CARS + CAR * i); i++)
        ;
    if (i < THREE && ++B(0x060AA30A) == 3) {
        B(0x060AA30A) = 0;
        if (t != 28) {
            t--;
            L(CARS + CLOCK) = (t & 127) == 127 ? (t & ~0xFFL) + 29 : t;
        }
    }
    if (SL(CARS + CLOCK) == 28 || three_over())
        for (i = 0; i < THREE; i++)
            if (RACES(CARS + CAR * i))
                W(CARS + CAR * i + 0x0A) = 2;
}

/* After all three are moved: the one in the third place is drawn here, the others the game's way. */
T3 static int third_meet(void)
{
    if (!three())
        return 0;
    car_call(0x060154AC, CAR3, 0, 0x060D1000);
    if (T.swapped) {
        ((void (*)(void))0x0601E830)();
        third_swap();
    }
    if (state_of(1) < THROUGH && state_of(2) < THROUGH)     /* the start changes the drawing of the one in its place */
        L((G.seat == 2 ? CARS + CAR : CAR3) + 4) = L((G.seat == 2 ? CAR3 : CARS + CAR) + 4);
    meet_three();
    three_clock();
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
    int i, k, n;

    if (!three()) {
        car_call(0x0600E1AC, 0, 0, 0);
        return;
    }
    for (i = 0; i < THREE; i++)
        if (state_of(i) == THROUGH && !T.done[i]) {
            T.done[i] = 1;
            B(CARS + CAR * i + 0xB6) = ++T.through;
        }
    for (i = 0; i < THREE; i++) {
        if (T.done[i])
            continue;
        for (k = 0, n = T.through + 1; k < THREE; k++)
            n += k != i && !T.done[k] && before(CARS + CAR * k, CARS + CAR * i);
        B(CARS + CAR * i + 0xB6) = n;
    }
    for (i = 0; i < THREE; i++)
        T.place[i] = B(CARS + CAR * i + 0xB6);
    position(T.place[G.seat], THREE, 0);
}

#define BOOST      0x060AA826       /* the menu's choice: 1 on */

/* SLOWER CAR BOOST, in place of 0x0600D6FC: everyone behind the first by how far behind he is. */
T3 void hook_boost(void)
{
    unsigned long base = L(0x060AA100), first = CARS;
    int i, d;

    if (!three()) {
        car_call(0x0600D6FC, 0, 0, 0);
        return;
    }
    if (!(B(BOOST) & 1))
        return;
    for (i = 0; i < THREE; i++)
        if (B(CARS + CAR * i + 0xB6) == 1)
            first = CARS + CAR * i;
    for (i = 0; i < THREE; i++) {
        unsigned long c = CARS + CAR * i;

        d = (SW(first + 0xCA) - SW(c + 0xCA)) * 256 + SW(first + 0x60) - SW(c + 0x60);
        d = c == first ? 0 : ((d < 38 ? d : 38) + 37) << 8;
        L(c + 0x378) = 0x30000 - d;
        L(c + 0x2AC) = base + (d << 10);
    }
}

/* YOU WIN or YOU LOSE: the end's screen names the first or the second place; here it is this console's own that counts. */
T3 static int three_waits(void)
{
    if (!three())
        return 0;
    if (!three_over())
        return 1;
    if (W(ENDING) == 0x100 || W(ENDING) == 0x200)
        W(ENDING) = ((T.shown != 0) ^ (B(CARS + CAR * T.shown + 0xB6) != 1)) ? 0x200 : 0x100;
    return 0;
}

/* The time to the car next to this console's own at a line, in place of the gap of the first two (0x0601AF54). A car's
   times at the lines passed so far lie from +0x56C to +0x548. */
T3 static void gap_shown(unsigned long own, unsigned long other)
{
    unsigned long c = CARS + (G.seat ? CAR : 0), a = hundredths(own), b = hundredths(other);

    L(c + 0x564) = a < b ? 0x80000000 | game_time(b - a) : game_time(a - b);
    B(c + 0x502) = 2;
}
T3 void hook_gap(void)
{
    unsigned long time[THREE], c, best;
    int n[THREE], i, k, who;

    if (!three()) {
        car_call(0x0601AF54, 0, 0, 0);
        return;
    }
    B(0x060AA307) = 0;
    for (i = 0; i < THREE; i++) {
        c = CARS + CAR * i;
        n[i] = (L(c + 0x548) - L(c + 0x56C)) >> 2;
    }
    for (i = 0; i < THREE; i++) {
        if (n[i] == T.lines_passed[i])
            continue;
        T.lines_passed[i] = n[i];
        if (!n[i])
            continue;
        for (k = 0, who = -1, best = 0; k < THREE; k++) {
            time[k] = n[k] >= n[i] ? L(L(CARS + CAR * k + 0x56C) + 4 * (n[i] - 1)) : 0;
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
T3 static void third_shown(void)
{
    if (!T.on)
        return;
    B(CAR3 + 0xCE) = G.seat != 2;
    if (T.shown != G.seat) {
        T.shown = G.seat;
        T.view = state_of(G.seat) == THROUGH ? 2 : 0;
        B(G.seat ? GOAL_VIEW : 0x060AA01A) = T.view;
    }
}

/* The third pad, and in the menus (a pause too) the others' for one who doesn't press: nobody has to be waited for. */
T3 static void third_pads(void)
{
    unsigned long at[THREE] = {PADS, PADS + 20, (unsigned long)T.pad};
    int i, k;

    unpack(&G.raw[2], ls_pad_of(2));
    game_pad(&G.raw[2], at[2]);
    if (three() && B(STATE) && T.pauser) {
        for (k = 0; k < 6; k += 2)
            W(at[1] + k) = W(at[2] + k);
        W(at[2] + 4) = 0;
    }
    for (i = 0; i < THREE; i++) {
        if (W(at[i]))
            T.idle[i] = 0;
        else if (T.idle[i] < IDLE)
            T.idle[i]++;
    }
    if (three() && !B(STATE))
        return;
    for (i = 0; i < THREE; i++)
        for (k = 0; T.idle[i] == IDLE && k < THREE; k++)
            if (T.idle[k] < IDLE) {
                W(at[i]) |= W(at[k]);
                W(at[i] + 2) |= W(at[k] + 2);
                W(at[i] + 4) |= W(at[k] + 2);
            }
}

/* The third's START pauses too; the pause is the second's then, with the third's pad. */
T3 static void third_pause(void)
{
    if (!three() || B(STATE))
        return;
    T.pauser = 0;
    if (W((unsigned long)T.pad + 4) & 0x0800) {
        T.pauser = 1;
        W(PADS + 24) |= 0x0800;
    }
}

/* The result of three: the page has two halves, the third's times stand between them, and everybody's place. */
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
    static const unsigned char first[THREE] = {3, 24, 13};
    int i, k, p, rows = W(0x060AA006), top = rows == 3 ? 10 : 8;

    for (i = 0; T.result && i < THREE; i++) {
        p = T.place[i];
        for (k = 0; k < 4; k++)
            cell2(first[i] + k, top, 0x206E + 8 * p + 2 * k, 0x2096 + 8 * p + 2 * k);
    }
    if (T.result) {
        for (k = 0; k < 7; k++) {
            cell2(12 + k, 8 - (rows != 3) * 2, 0x2000 | W(PLAYER_1 + 4 + 2 * k), 0x2000 | W(PLAYER_1 + 24 + 2 * k));
            cell2(18 + k, top, 0x205A + 2 * k, 0x2068 + 2 * k);
        }
        cell2(20, 8 - (rows != 3) * 2, 0x2008, 0x2022);
        for (k = 0; k < rows; k++) {
            unsigned long t = L(CAR3 + LAP_TIME + 4 * k);
            int row = top + 2 + 2 * k;

            digit(18, row, time_digit(t >> 16));
            digit(19, row, 10);
            digit(20, row, time_digit(t >> 12));
            digit(21, row, time_digit(t >> 8));
            digit(22, row, 11);
            digit(23, row, time_digit(t >> 4));
            digit(24, row, time_digit(t));
        }
    }
    car_call(0x0601D5C4, 0, 0, 0);
}

/* After a race of three (hook_next), before the result: the game counts a lap to those who are through and has their
   places as 1 and 2. */
T4 static void three_result(void)
{
    unsigned long c, first = 0;
    int i, k;

    for (i = 0; i < THREE; i++) {
        c = CARS + CAR * i;
        if (i == 2 && state_of(i) == THROUGH)
            W(c + 0xC8)++;
        if (T.place[i] == 1)
            first = c;
        for (k = W(c + 0xC8); k < 5; k++)
            L(c + LAP_TIME + 4 * k) = NO_TIME;
    }
    B(CARS + 0xB6) = first == CARS ? 1 : 2;
    if (first == CAR3) {
        L(CARS + CAR + RACE_TIME) = L(CAR3 + RACE_TIME);
        L(WINNERS) = LOSER_WORD;
    }
    T.result = 1;
}

T4 static void third_ends(void)
{
    if (T.on)
        three_result();
    T.on = 0;
}
T4 static void third_page_over(void)
{
    if (T.result)
        L(WINNERS) = 0x060506D8;
    T.result = 0;
}
