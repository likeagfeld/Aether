/* ARCADE on the page COMPUTER CARS (NOTES.md): two or three people through the arcade race's courses. The clocks, what goes over to
 * the next course and who goes on are the arcade race's, for each player; the races are the battle's. */

#define CLOCK      0x534            /* a car's: seconds left << 8 | 0 to 29 steps, over at 28 */
#define RACE_TIME  0x50C            /* 0, minutes, seconds, hundredths, two decimal digits each */
#define LAP_TIME   0x510
#define THROUGH    8                /* +0xF5: 6 races, 8 through the goal, 10 the time was up and the car stands */
#define COMPUTERS  14               /* the arcade race's, over all courses */
#define OPT_LEVEL  0x060C4A3A       /* the options: difficulty, 1 or 3 laps a course */
#define OPT_LAPS   0x060C4A3B
#define EXTRA      0x002995C0       /* seconds by difficulty, lap, course: the start's or a lap's, then the checkpoints' */
#define COURSE     0x060AA87E
#define SCENE      0x060CA01C
#define LOAD_RACE  0x0601B14C
#define RESULT     0x0603E8F4       /* as many rows as laps; 0x060B00B6 is 1 when player 1 has won */
#define SHOWN_CLOCK 0x06017808      /* where the race's screen has its clock, from player 1's car on */
#define SCREEN     0x06017C88       /* the race's screen; 0x06019490 its end: YOU WIN, the fade */

static struct {
    unsigned char on;               /* this race is one of them */
    unsigned char leg;              /* 0 Desert to 3 Lakeside */
    unsigned char from;             /* the computer's cars ahead of the better player at the start */
    unsigned char lap[WITH_CARS];
    short part[WITH_CARS];            /* the furthest part of the lap reached, as the car had it a step ago */
    unsigned short left[WITH_CARS];   /* seconds kept from the last course */
    unsigned long time[WITH_CARS][4]; /* each course's, NO_TIME if the time was up */
} A;
#define T2_DATA __attribute__((section(".text2.data")))
#define NO_TIME 0x000CCCCC            /* dashes */

T2 static int state_of(int i)
{
    return B(CARS + CAR * i + 0xF5);
}

T2 static long extra(int lap, int what)
{
    return (long)B(L(L(EXTRA + 4 * B(OPT_LEVEL)) + 4 * lap) + 4 * A.leg + what) << 8;
}

/* The start of a course: the clocks, by what is left of the last one. */
T2 static void arcade_new(void)
{
    int i;

    W(0x060AA006) = 2 * B(OPT_LAPS) + 1;
    for (i = 0; i < C.racers; i++) {
        L(CARS + CAR * i + CLOCK) = (A.leg ? (long)A.left[i] << 8 : 0) + 29 + extra(0, 0);
        A.lap[i] = 0;
        A.part[i] = 0;
    }
}

/* Each racing player's clock (0x0601A254, 0x0601A158): a lap and a checkpoint add to it, at 0 the engine stops, and a car
   that still rolls over a checkpoint has it back. */
T2 static void arcade_clocks(void)
{
    int i;

    for (i = 0; i < C.racers; i++) {
        unsigned long c = CARS + CAR * i;
        long t = SL(c + CLOCK);

        if (state_of(i) != 6)
            continue;
        if (W(c + 0xC8) != A.lap[i]) {
            A.lap[i] = W(c + 0xC8);
            t += extra(A.lap[i], 0);
        }
        if (SW(c + 0xCC) != A.part[i]) {
            A.part[i] = SW(c + 0xCC);
            if (A.part[i] && SB(c + 0xC4) < 0)
                t += extra(A.lap[i], B(c + 0xC4) & 127);
        }
        if (t == 28)
            W(c + 0x0A) = 2;
        else {
            W(c + 0x0A) = 1;
            if ((--t & 127) == 127)
                t = (t & ~0xFFL) + 29;
        }
        L(c + CLOCK) = t;
    }
}

/* In place of the battle's one clock (0x0601A190), which player 1's step moves; ARCADE and more than two people have their own. */
unsigned char hook_own_clock;
__asm__(".section .text2,\"ax\"\n.global _hook_clock\n"
        "_hook_clock: mov.l 1f,r0\n  mov.b @r0,r0\n  tst r0,r0\n  bf 3f\n  mov.l 2f,r0\n  jmp @r0\n  nop\n3: rts\n  nop\n"
        "  .align 2\n1: .long _hook_own_clock\n2: .long 0x0601A190\n.text\n");

/* In place of the end's screen (0x06019490), which the first at the goal starts: here it waits for the other. */
static int many_waits(void);
static void own_word(int own);
T2 void hook_goal(void)
{
    int on = many_waits() || (A.on && (state_of(0) < THROUGH || state_of(1) < THROUGH));

    car_call(on ? SCREEN : 0x06019490, CARS, 0, 0);
    many_waits();                       /* the word it has just set */
    own_word(1);
}

/* A time of the game's (0, minutes, seconds, hundredths, two decimal digits each) in hundredths, and back. */
T2 static unsigned long hundredths(unsigned long t)
{
    T2_DATA static const unsigned short digit[] = {60000, 6000, 1000, 100, 10, 1};
    unsigned long n = 0;
    int k;

    for (k = 0; k < 6; k++, t <<= 4)
        n += (t >> 20 & 15) * digit[k];
    return n;
}
T2 static unsigned long game_time(unsigned long n)
{
    T2_DATA static const unsigned short digit[] = {60000, 6000, 1000, 100, 10, 1};
    unsigned long v = 0;
    int k;

    for (k = 0; k < 6; k++)
        for (v <<= 4; n >= digit[k]; n -= digit[k])
            v++;
    return v;
}

/* The sum of a player's courses; NO_TIME when one is missing. */
T2 static unsigned long time_sum(int i)
{
    unsigned long n = 0;
    int k;

    for (k = 0; k <= A.leg; k++) {
        if (A.time[i][k] == NO_TIME)
            return NO_TIME;
        n += hundredths(A.time[i][k]);
    }
    return game_time(n);
}

T2 static int courses(int i)
{
    int k, n = 0;

    for (k = 0; k <= A.leg; k++)
        n += A.time[i][k] != NO_TIME;
    return n;
}

/* After a race, in place of the battle's result (0x0603E8F4): one player through is enough for the next course, Lakeside
   after a first place in the Mountain. The result is the last thing: a course a row, the total of all. */
static void more_ends(void);
static void more_goes_on(void);
static void more_result(int i, int place);
static void more_page_over(void);
T2 void hook_next(void)
{
    int i, k, through = 0, from = COMPUTERS;

    if (A.on) {
        A.on = 0;
        for (i = 0; i < C.racers; i++) {
            unsigned long c = CARS + CAR * i;

            A.time[i][A.leg] = NO_TIME;
            A.left[i] = 0;
            if (state_of(i) != THROUGH)
                continue;
            through = 1;
            A.time[i][A.leg] = L(c + RACE_TIME);
            A.left[i] = W(c + CLOCK + 2) >> 8;
            if (C.ahead[i] < from)
                from = C.ahead[i];
        }
        if (through && A.leg < (from ? 2 : 3)) {
            A.from = from;
            W(COURSE) = ++A.leg;
            L(SCENE) = LOAD_RACE;
            more_goes_on();
            return;
        }
        if (through || A.leg) {
            unsigned long sum[WITH_CARS];

            for (i = 0; i < C.racers; i++) {
                sum[i] = time_sum(i);
                L(CARS + CAR * i + RACE_TIME) = sum[i];
                for (k = 0; k < 4; k++)
                    L(CARS + CAR * i + LAP_TIME + 4 * k) = k <= A.leg ? A.time[i][k] : NO_TIME;
                W(CARS + CAR * i + 0xC8) = 4;
            }
            W(0x060AA006) = A.leg == 3 ? 4 : 3;
            for (i = 0; i < C.racers; i++) {
                int place = 1, by;

                for (k = 0; k < C.racers; k++) {
                    by = courses(k) - courses(i);
                    place += k != i && (by > 0 || (!by && (sum[k] < sum[i] || (sum[k] == sum[i] && k < i))));
                }
                B(CARS + CAR * i + 0xB6) = place;
                more_result(i, place);
            }
        }
    }
    more_ends();
    car_call(RESULT, 0, 0, 0);
    more_page_over();
}
