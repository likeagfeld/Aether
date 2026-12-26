/* Virtua Racing (USA): 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06010000)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FN(a) ((long (*)())(a))

#define VBLANK_IN  0x0601DEB0
#define READ_PADS  0x06022948           /* in VBLANK_IN: SMPC's data into PADS, then TAKE_PADS */
#define PARSE_PORT 0x06022A0E           /* (port, first record) */
#define TAKE_PADS  0x06022818           /* (record of player 1, of player 2): held, pressed, the ramps of wheel and throttle */
#define PRESSED    0x06074E74           /* 2 .l */
#define PADS       0x06075080           /* 30 of 112 bytes: +51 the type (0x13 a wheel, 0xFF none), +52 data, +54 the wheel */
#define PAD_LEN    112
#define PAD2       15                   /* the second port's first record */
#define WAITING    0x06074E96           /* .w: set by who waits for a vblank, which clears it */
#define CLOCK_ON   0x06074EE2           /* .w, signed: see clocks() */
#define FIELD      0x444                /* a 60th of a second */
#define FIELDS_A   0x0601D4BC           /* .l: vblanks */
#define FIELDS_B   0x0604F338           /* .l: vblanks since the race's last frame */
#define RANDOM     0x0602C82C           /* .l */
#define TWO        0x0601D06C           /* .w: a race for two */
#define ENTRY      0x0602F040           /* a player's 64 bytes: +0 .w the camera, +4 his car, +8 his view, +52 what he does */
#define CUR        0x06034398           /* .l: the one looked at */
#define LIST       0x0601D024           /* .l: where the scene's list ends; 0x06071CD4 how many, 0x06071D60 a gap due */
#define LIGHT      0x0601D030           /* 3 .l, by a view's pass */
#define SECOND     0x06034840           /* .l: 1 as the second view's part of the list begins */
#define TRAP_VEC   0x06000088           /* trapa #34 (mkvr.py WAITS) */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS    2
#define T2 __attribute__((section(".more")))    /* on the disc behind the program, copied to 0x06004000 (hook_boot) */
#define LS_SEATS   PLAYERS
#define LS_PADW    4
#define LS_READ2                        /* says LS_CAP_READ2: hook_vblank reads the FIFO at every one (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x2600F000
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x0600F000;
#endif
#define LS_NO_STUCK
#define LS_PLACE
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

#include "pads.h"

static struct {
    unsigned long seed, own, fields, last;      /* fields: vblanks; last: at the end of the step before */
    unsigned long keep[6];
    unsigned char rx, seen, seat;       /* rx: the step reads the FIFO itself; seen: a vblank came since WAITING was set */
} G;
#define NOW (*(volatile unsigned long *)&G.fields)
#define SEEN (*(volatile unsigned char *)&G.seen)

static unsigned long ls_hash(void)
{
    return ls_fold(L(RANDOM) + L(FIELDS_A) * 7 + L(0x06074EF0) + L(0x06074F7C));
}

/* In place of READ_PADS, in the vblank interrupt. */
T2 void hook_pads(void)
{
    const unsigned char *p = (const unsigned char *)PADS;
    int i;

    if (!S.seats) {
        FN(READ_PADS)();
        return;
    }
    B(0x06074F90) = 0;
    i = FN(PARSE_PORT)(0, 0) & 0xFF;
    B(0x06074F90)++;
    FN(PARSE_PORT)(1, i);
    for (i = 0; i < 30 && p[51] == 0xFF; i++)
        p += PAD_LEN;
    G.own = i < 30 ? pack(p + 51) : 0;
}

/* The times a vblank moves (VBLANK_IN), by n of them: in a session with the steps. */
static const unsigned long clock_at[4] = { 0x06074EF0, 0x06074F7C, 0x06074EE8, 0x06074EEC };
T2 static void clocks(int n)
{
    long on = (short)W(CLOCK_ON), d = n * FIELD;

    L(FIELDS_A) += n;
    L(FIELDS_B) += n;
    if (on > 0) {
        L(clock_at[0]) -= d;
        L(clock_at[1]) += d;
    }
    if (on) {
        L(clock_at[2]) += d;
        L(clock_at[3]) += d;
    }
}

/* In place of VBLANK_IN. */
T2 void hook_vblank(void)
{
    unsigned long t[4], a, b, r;
    unsigned short wait;
    int i;

    if (!S.seats) {
        FN(VBLANK_IN)();
        return;
    }
    for (i = 0; i < 4; i++)
        t[i] = L(clock_at[i]);
    a = L(FIELDS_A);
    b = L(FIELDS_B);
    r = L(RANDOM);
    wait = W(WAITING);
    FN(VBLANK_IN)();
    for (i = 0; i < 4; i++)
        L(clock_at[i]) = t[i];
    L(FIELDS_A) = a;
    L(FIELDS_B) = b;
    L(RANDOM) = r;
    if (wait) {
        W(WAITING) = wait;
        SEEN = 1;
    }
    NOW++;
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
}

/* A step of a session: everybody's pads, and as many vblanks as the slowest console's work took. */
static void step(int own)
{
    unsigned long v, sr, pad[PLAYERS];
    int i, n = 1;

    if (!S.armed)
        ls_arm();
    *(volatile unsigned char *)&G.rx = 1;
    S.local = G.own | (own > 7 ? 7 : own) << 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (S.place == 1 || S.place == 2)
        G.seat = S.place - 1;
    for (i = 0; i < PLAYERS; i++) {
        v = ls_pad_of(i);
        if (v >= LS_PAD_ABSENT)
            v = 0;
        if ((v & LS_ABCS) == LS_ABCS)   /* the leaving player's A+B+C+Start would reset every console's game */
            v &= ~LS_START;
        if ((int)(v >> 1 & 7) > n)
            n = v >> 1 & 7;
        pad[i] = v;
    }
    sr = ls_mask_irq();
    unpack((volatile unsigned char *)PADS + 51, pad[0]);
    unpack((volatile unsigned char *)PADS + PAD2 * PAD_LEN + 51, pad[1]);
    FN(TAKE_PADS)(0, PAD2);
    for (i = 0; i < 2; i++)
        pad[i] = L(PRESSED + 4 * i);
    for (i = 1; i < n; i++)
        FN(TAKE_PADS)(0, PAD2);
    for (i = 0; i < 2; i++)
        L(PRESSED + 4 * i) = pad[i];
    ls_unmask_irq(sr);
    clocks(n);
    LS_SNAP();
    S.run++;
    G.last = NOW;
}

/* Who waits for a vblank (mkvr.py WAITS): a step of one. */
void hook_wait(void)
{
    if (!S.seats) {
        while (W(WAITING))
            ;
        return;
    }
    while (!SEEN)
        ;
    step(1);
    SEEN = 0;
    W(WAITING) = 0;
}
__asm__(".text\n.global _hook_trap\n_hook_trap:\n  sts.l pr,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n"
        "  mov.l r0,@-r15\n  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n  mov.l r5,@-r15\n"
        "  mov.l r6,@-r15\n  mov.l r7,@-r15\n  mov.l 1f,r0\n  jsr @r0\n  nop\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n"
        "  mov.l @r15+,r5\n  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  mov.l @r15+,r0\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  lds.l @r15+,pr\n  rte\n  nop\n  .align 2\n1: .long _hook_wait\n");
extern void hook_trap(void);

/* In place of 0x0601D41C: until the count of vblanks, just set to 0, is over n. */
void hook_until(unsigned long n)
{
    unsigned long from = NOW;

    if (!S.seats) {
        FN(0x0601D41C)(n);
        return;
    }
    while (NOW - from <= n)
        ;
    L(FIELDS_A) = n + 1;
}

/* In place of 0x06012D9C, which shows a menu's frame: its step. */
void hook_swap(void)
{
    FN(0x06012D9C)();
    if (S.seats)
        step(NOW - G.last);
}

/* In place of 0x002169BC, at the top of a race's frame: its step. */
void hook_frame(void)
{
    if (S.seats)
        step(NOW - G.last);
    FN(0x002169BC)();
}

/* What draws a race and sets it up asks these for TWO in a session (views): one screen. The other player's pass is still
   run, as the game's own rules read what it leaves behind, and draws as little as a half did. */
volatile unsigned short hook_two, hook_pass;
#define P(a) (unsigned short)(((a) & 0xFFFFF) >> 2)
static const unsigned short two_hi[] = {
    P(0x06011DEC), P(0x060131BC), P(0x0601323C), P(0x0601814C), P(0x06018290), P(0x060189F0), P(0x06019290), P(0x060197D8),
    P(0x060199AC), P(0x06019D60), P(0x06019F30), P(0x0601A1E8), P(0x0601A4B8), P(0x0601BE24), P(0x0601DFB4), P(0x06021DD8),
    P(0x06022090), P(0x060221DC), P(0x060222D8), P(0x0602245C), P(0x060224E8), 0 };
static const unsigned short two_lo[] = {
    P(0x0021531C), P(0x0021544C), P(0x00215884), P(0x002159E0), P(0x00215D94), P(0x00215F90), P(0x00217480), P(0x00217640),
    P(0x00217B94), P(0x00218130), P(0x0021D1D8), 0 };

T2 static void views(unsigned long base, const unsigned short *p)
{
    for (; *p; p++)
        L(base + 4 * *p) = (unsigned long)&hook_two;
}

/* In place of 0x00216BFE, right after the second program is loaded. */
T2 long hook_loaded(void)
{
    if (S.seats) {
        views(0x06000000, two_hi);
        views(0x00200000, two_lo);
        L(0x0601B49C) = L(0x0601B624) = (unsigned long)&hook_pass;
    }
    return FN(0x00216BFE)();
}

static int view(void)
{
    return S.seats && W(TWO);
}

/* A player's camera (0x06018074). The one inside the car stands where his kind of car has it: one place for both. */
T2 long hook_camera(void)
{
    const long *from;
    int i;

    if (view()) {
        L(SECOND) = 0;
        from = (const long *)(0x0021D444 + 12 * W(L(L(CUR) + 4) + 104));
        for (i = 0; i < 3; i++)
            ((long *)0x0021D48C)[i] = from[i];
    }
    return FN(0x06018074)();
}

T2 static void keep(int back)
{
    static const unsigned long at[6] = { LIST, 0x06071CD4, 0x06071D60, LIGHT, LIGHT + 4, LIGHT + 8 };
    int i;

    for (i = 0; i < 6; i++) {
        if (back)
            L(at[i]) = G.keep[i];
        else
            G.keep[i] = L(at[i]);
    }
}

/* A player's pass over the scene (0x0601B124): the other one's leaves the list as it was. */
T2 long hook_scene(long a)
{
    long r;

    if (!view() || (L(CUR) != ENTRY) == G.seat)
        return FN(0x0601B124)(a);
    keep(0);
    hook_pass = 1;
    r = FN(0x0601B124)(a);
    hook_pass = 0;
    keep(1);
    return r;
}

T2 static void swap(unsigned long a, unsigned long b, int words)
{
    unsigned short t;

    for (; words; words--, a += 2, b += 2) {
        t = W(a);
        W(a) = W(b);
        W(b) = t;
    }
}

/* What is drawn over the scene for one player is player 1's: ours stands in his place meanwhile. */
T2 static long over(unsigned long f, long a)
{
    int own = view() && G.seat;
    long r;

    if (own)
        swap(ENTRY, ENTRY + 64, 32);
    r = FN(f)(a);
    if (own)
        swap(ENTRY, ENTRY + 64, 32);
    return r;
}

T2 long hook_go(long a)     { return over(0x0601A078, a); }
T2 long hook_radar(long a)  { return over(0x06019C5C, a); }
T2 long hook_radar2(long a) { return over(0x06019744, a); }
T2 long hook_revs(long a)   { return over(0x060190AC, a); }

/* The same for the texts (0x06021C10), with the times and laps they show. */
T2 static void times(void)
{
    static const unsigned short at[][3] = { {0x4EE8, 0x4EEC, 2}, {0x4ED4, 0x4ED6, 1}, {0x4ED8, 0x4EDC, 2}, {0x4F10, 0x4F14, 2},
        {0x4EF8, 0x4EFC, 2}, {0x4ED0, 0x4F6C, 1}, {0x4EF4, 0x4EE0, 1}, {0x4F60, 0x4F68, 1}, {0x4F70, 0x4F74, 2} };
    int i;

    swap(ENTRY, ENTRY + 64, 32);
    for (i = 0; i < 9; i++)
        swap(0x06070000 | at[i][0], 0x06070000 | at[i][1], at[i][2]);
}

T2 long hook_texts(void)
{
    int own = view() && G.seat, was = (short)W(0x06074F00);
    long r;

    if (own)
        times();
    r = FN(0x06021C10)();
    if (own) {
        times();
        if (!was && W(0x06074F00))              /* it ended the race: with player 1's lap */
            B(0x06074F78) = B(L(ENTRY + 4) + 103);
    }
    return r;
}

/* Messages of 0x06020DD8 (0x0021625C), player 1's in the upper half and 2's in the lower one; best laps of 0x060211E8. */
T2 long hook_says(long x, long y, long s, long font)
{
    if (view()) {
        if (y > 14)
            return 0;
        if (y < 5)
            y += 5;
    }
    return FN(0x0021625C)(x, y, s, font);
}

T2 long hook_best(long x, long y, long s, long font)
{
    if (view()) {
        if ((y > 14) != G.seat)
            return 0;
        y = 4;
    }
    return FN(0x002161BE)(x, y, s, font);
}

/* The lap's time, a line lower each lap: our own best is under it instead. */
T2 long hook_lap(long x, long y, long s, long font)
{
    return FN(0x002161BE)(x, view() && x == 30 ? 2 : y, s, font);
}

/* The sky (0x00215E60) turns with player 1's view. */
T2 long hook_sky(long a, long b)
{
    unsigned long tilt = L(0x0604F2BC);
    long r;

    if (!view() || !G.seat)
        return FN(0x00215E60)(a, b);
    L(0x0604F2BC) = L(0x0602EE4C);
    r = FN(0x00215E60)(b, b);
    L(0x0604F2BC) = tilt;
    return r;
}

extern unsigned long bss_start[], bss_end[], more[], more_end[];
#define MORE_AT ((unsigned long *)0x0602C830)   /* .more as loaded, behind the program (mkvr.py) */

/* In place of the IP's end. */
void hook_boot(void)
{
    unsigned long *from = MORE_AT, *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    for (p = more; p < more_end; from++) {
        *p++ = *from;
        *from = 0;
    }
    L(TRAP_VEC) = (unsigned long)hook_trap;
    if (ls_take_seed(MAILBOX[1]))
        G.seed = MAILBOX[0];
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
