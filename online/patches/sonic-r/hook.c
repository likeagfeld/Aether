/* Sonic R (USA, Brazil) V1.000: 2 players online, 2 to 5 in the Grand Prix (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06004000)
#define READ_PADS  ((void (*)(void))0x0601E728)     /* every vblank-out: both ports into HELD, a stick as directions */
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define HELD       0x060389EC           /* player 1's buttons, active high; player 2's 4 bytes on */
#define THERE      0x0603C374           /* .l: player 1 has a pad; player 2's 4 bytes on */
#define RUNNER     0x0600BCE8           /* .l: player 1's record; player 2's 4 bytes on */
#define TWO        0x0600B174           /* .l: a race for two (06024A8C, at its start) */
#define CAMERA     0x0600C95C           /* view 1's: place, angles; view 2's 24 bytes on */
#define NODE       0x0600C398           /* .l: where on the course view 1 is; view 2's 4 bytes on */
#define SPRITES    0x0600C9D8           /* .l: the next VDP1 command, going up from LIST; at +4 the ones going down from it */
#define LIST       0x060EB1BC
#define LOOKED     0x0600C98C           /* where each view's last camera was, 16 bytes: two angles, then x, y, z */
#define SECOND     0x2600C900           /* .l: the second processor's work, 0 when done */
#define FN(a)      ((unsigned long (*)())(a))
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 5
#define RUNNERS 5
#define REC(i)     (0x0600B3D8 + 0x1D0 * (i))
#define TIMES(r)   ((r) + 0x50)         /* three lap times, then .w its place, .w its laps */
#define PLACE(r)   W((r) + 0x5C)
#define LAPS(r)    W((r) + 0x5E)
#define MODE       0x0600B178           /* .l: 0 the Grand Prix, 1 a race for two, 2 the time attack; a menu's from 100 on */
#define DEMO       0x0600B15C           /* .l: 1 the title's demo, 2 a replay */
#define CHOSEN     0x0600B1A0           /* .l: each runner's character */
#define RECORDS    0x0600B1C0           /* the save file in use, 112 bytes: 1 the open runners, 3 the courses won; more records up to 0x0600B27B */
#define STARTING   0x0600BDA4           /* .l: counts down to GO */
#define AFTER      0x0600BD70           /* .l: counts up once a race is over */
#define THROUGH    0x0600BD6C           /* .l: how many runners have done three laps */
#define SCREEN     0x0600D05C           /* .l: the menu's: 0 modes, 1 courses, 2 characters; at +0x14 the cursor */
#define LATE       (45 * 30)            /* steps the others have once the first person is through */
#define T2 __attribute__((section(".text2")))  /* on the disc behind the program, copied to 0x06002100 (hook_boot) */
#define T4 __attribute__((section(".more")))   /* the same, and stays there (0x0603C898) */
#define T3 __attribute__((section(".tail")))   /* the same, behind the hook's variables */

#ifdef HARNESS
#define T5                              /* the rig's step is longer: this goes to its .text */
#else
#define T5 T4
#endif

#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: hook_pads reads the FIFO at every vblank (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26002800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06002800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#define LS_PLACE
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned long seed;
    unsigned short bupcfg[6];
    unsigned short own, pad[PLAYERS];
    unsigned char rx, seat;             /* rx: the step reads the FIFO itself; seat: whose view, a watcher's the last */
    unsigned char here[PLAYERS], picker; /* here: 0 nobody in that seat, or a pad left alone for 510 steps of a race (the helper's
                                           for a player who left); picker: who chooses now */
    unsigned char prix, on, mine;       /* prix: the menu's cursor was on the Grand Prix; on: we are in one; mine: the results are our own */
    unsigned char pick[RUNNERS], won;
    unsigned short late, lean;
    unsigned long first[4];             /* runner 1's times, place and laps while the results show ours */
} G;

/* What the Grand Prix reads in place of the first runner's (mksonr.py): whose view; whose laps end the race; how many are
   through, four of whom end it too; the camera's height. */
unsigned long hook_me = REC(0), hook_ender = REC(0), hook_thru, hook_lean;
/* What the drawing and a race's set-up read in place of TWO (mksonr.py): a session's console shows one view, full screen. */
unsigned long hook_two;
/* The sky's camera (0x060274EC, 0x060275CC), our own view's: its two angles. */
unsigned short hook_tilt, hook_turn;

T4 static unsigned long ls_hash(void)
{
    unsigned long v = 0, p;
    int i, j;

    for (i = 0; i < RUNNERS; i++) {
        p = REC(i);
        for (j = 0; j < 60; j += 4)      /* on: where it is on the screen */
            v = (v << 1 | v >> 31) ^ L(p + j);
    }
    return ls_fold(v);
}

/* A Grand Prix of people: each seat has a runner, the computer the rest. */
T4 static int prix(void)
{
    return S.seats && G.on && !L(MODE);
}

T4 static int person(int i)
{
    return i < S.seats && G.here[i];
}

/* Which seat's pad drives that runner now: 1 and up, 0 none. */
T4 static int racing(unsigned long who)
{
    int i;

    for (i = 0; i < PLAYERS; i++)
        if (who == (unsigned long)REC(i))
            return prix() && person(i) && LAPS(who) <= 2 ? i + 1 : 0;
    return 0;
}

/* Which of the two views of a race for two is ours. */
T4 static int view(void)
{
    return S.seats && L(TWO) && G.seat == 1;
}

/* The end of a pass: who ends the race, and whose view this console shows: its own runner's, and once that one is through the
   next one's who is not. */
T4 static void follow(void)
{
    unsigned long r, me = REC(0), end = REC(0), next = 0, last = 0;
    int i;

    hook_thru = L(THROUGH);
    hook_lean = L(0x0600CC28);
    if (prix()) {
        end = 0;
        for (i = 0; i < S.seats; i++) {
            r = REC(i);
            if (i == G.seat)
                me = r;
            if (!person(i))
                continue;
            if (LAPS(r) > 2)
                last = r;
            else {
                if (!end)
                    end = r;
                if (i > G.seat && !next)
                    next = r;
            }
        }
        if (LAPS(me) > 2 && end && !L(AFTER))
            me = next ? next : end;
        if (last && !L(AFTER))
            G.late++;
        if (!end || G.late > LATE)
            end = last ? last : REC(0);
        hook_thru = 0;
        i = G.pad[G.seat];
        if (i & 0x50)
            G.lean = i & 0x40 ? 0 : 80;
        hook_lean = G.lean;
        if (me != hook_me && !L(STARTING) && !L(AFTER))
            FN(0x06019614)(me, CAMERA, NODE);
    }
    hook_me = me;
    hook_ender = end;
}

/* In place of the pad read at every vblank-out: a session's game sees the step's pads and both players there. */
T2 void hook_pads(void)
{
    unsigned short v;
    int i;

    READ_PADS();
    hook_two = S.seats ? 0 : L(TWO);
    hook_tilt = W(LOOKED + 16 * view());
    hook_turn = W(LOOKED + 2 + 16 * view());
    if (!S.seats)
        return;
    v = W(HELD) & 0xFFF8;
    if ((v & 0x3000) == 0x3000)         /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    G.own = v;
    for (i = 0; i < 2; i++) {
        W(HELD + 4 * i) = G.pad[i];
        L(THERE + 4 * i) = 1;
    }
    ls_leave_watch((v & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
}

/* The end of a pass of any of the game's loops (0x060184E4): a session's step. */
T4 void loop_step(void)
{
    unsigned short b;
    int i;

    follow();
    if (!S.seats)
        return;
    if (!S.armed)
        ls_arm();
    S.local = G.own;
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (S.place >= 1 && S.place <= PLAYERS)
        G.seat = S.place - 1;
    for (i = 0; i < PLAYERS; i++) {
        b = i < S.seats ? ls_pad_of(i) : LS_PAD_ABSENT;
        if (b >= LS_PAD_ABSENT) {       /* or LS_PAD_SYNC */
            if (b == LS_PAD_ABSENT)
                G.here[i] = 0;
            b = 0;
        } else if (b || !S.run)
            G.here[i] = 255;
        else if (S.run & 1 && !L(STARTING) && racing(REC(i)))
            G.here[i]--;
        if ((b & 0x0F00) == 0x0F00)     /* the leaving player's A+B+C+Start would reset every console's game */
            b &= ~0x0800;
        G.pad[i] = b;
        if (i < 2)
            W(HELD + 4 * i) = b;
    }
    LS_SNAP();
    S.run++;
}
/* In place of its first 12 bytes (mksonr.py), which come after the step. */
__asm__(".text\n.global _hook_loop\n_hook_loop:\n  sts.l pr,@-r15\n  mov.l 1f,r0\n  jsr @r0\n  nop\n  lds.l @r15+,pr\n"
        "  mov.l r14,@-r15\n  sts.l pr,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  mov r15,r14\n  mov.l 3f,r1\n  jmp @r1\n"
        "  and #32,r0\n  .align 2\n1: .long _loop_step\n2: .long 0x06036944\n3: .long 0x060184F0\n");

T2 static void second(unsigned long work)
{
    while (L(SECOND))
        ;
    L(SECOND) = work;
    W(0x21000000) = 0xFFFF;             /* wakes it */
}

T2 static void look(int view)
{
    FN(0x06018608)(0x0600BDD4, 0x0600BE04, 0x0600BE34, 0x0600BE64, CAMERA + 24 * view);
}

/* The view's height as 0x060234E0 sets it: whole for ours, half for the pass whose picture is dropped. */
T2 static void tall(int whole)
{
    L(0x0600C2B4) = whole ? 224 : 112;
    L(0x0600C2B8) = whole ? 0x00E00000 : 0x00700000;
    L(0x0600C9AC) = whole ? 0x100 : 0xA0;
}

/* A race's picture for two (0x06018AFC up to 0x06018D3C) with our own player's view alone, as the game draws one player's. The
   second view's pass stays, as the second processor takes the pads and moves the cameras in it; what it drew is dropped. */
T2 void draw(void)
{
    unsigned long up, down;
    int v = view();

    look(v);
    tall(1);
    L(NODE - 8) = L(NODE + 4 * v);
    L(NODE - 4) = L(NODE + 4 * !v);
    FN(0x06008ADC)();
    second(L(0x0600C904));
    if (L(0x0600B16C) <= 5)
        FN(0x06028A5C)();
    FN(0x060189F8)(0);
    FN(0x0602792C)();
    while (!W(0x2600C954))
        ;
    W(0x2600C954) = 0;
    L(SPRITES) = LIST;
    if (L(0x0600C36C))
        L(SPRITES) = FN(0x060040E4)(LIST, L(0x0600C370), 0);
    while (W(0x2600C8F4) == 32) {
        FN(0x06008B2A)();
        L(SPRITES) = FN(0x06004C5C)(L(SPRITES));
    }
    while (L(SECOND))
        ;
    FN(0x06008ADC)();
    up = L(SPRITES);
    down = L(SPRITES + 4);
    look(!v);
    tall(0);
    FN(0x06008ADC)();
    second(0x06020F5C);
    while (L(SECOND))
        ;
    FN(0x06008ADC)();
    tall(1);
    L(SPRITES) = up;
    L(SPRITES + 4) = down;
    FN(0x06008C04)(down - 0xC0, 0x06009888, 0xC0);      /* the list's first six commands, which that pass put before its own */
}
/* In place of the race's call of 0x06018AFC: its own start, then draw, and its end from 0x06018D3C. */
__asm__(".section .text2,\"ax\"\n.global _hook_draw\n_hook_draw:\n"
        "  mov.l 1f,r1\n  mov.l @r1,r1\n  tst r1,r1\n  bf 9f\n  mov.l 2f,r1\n  mov.l @r1,r1\n  tst r1,r1\n  bt 9f\n"
        "  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n  mov.l r12,@-r15\n  mov.l r14,@-r15\n"
        "  sts.l pr,@-r15\n  mov r15,r14\n  mov.l 3f,r0\n  jsr @r0\n  nop\n  mov.l 4f,r1\n  jmp @r1\n  nop\n"
        "9: mov.l 5f,r1\n  jmp @r1\n  nop\n"
        "  .align 2\n1: .long _hook_two\n2: .long 0x0600B174\n3: .long _draw\n4: .long 0x06018D3C\n5: .long 0x06018AFC\n");

/* After the background of both views (0x06020B5C, in place of its call of 0x0602BEE0): ours, as for one player (0x06020560). */
T2 unsigned long hook_back(void)
{
    unsigned long at = LOOKED + 16 * view();
    long depth = (long)L(0x0600C9C4) >> 4;

    if (S.seats) {
        L(0x0600CA28) = (L(0x0600C9C8) - ((long)L(at + 4) >> 4)) * depth;
        L(0x0600CA2C) = (((long)L(at + 12) >> 4) + L(0x0600C9CC)) * depth;
        L(0x0600CC24) = (L(at + 8) << 11) - (L(0x0600C9AC) << 16);
        FN(0x0602139C)(-(W(at) + 0x400) & 0xFFF, (long)(short)W(at + 2), 0);
    }
    return FN(0x0602BEE0)();
}

/* The background's table of lines for each view, before hook_back: none in a session, two of whole height run over. */
T2 void hook_lines(long x, long y, long view)
{
    if (!S.seats)
        FN(0x0602139C)(x, y, view);
}

/* The rings and times of one runner (0x060281F4): it counts in the runner's record, so both, ours last. */
T2 void hook_counts(long who, long line)
{
    if (prix())
        who = hook_me;
    else if (S.seats && L(TWO)) {
        FN(0x060281F4)(REC(!view()), line);
        who = REC(view());
    }
    FN(0x060281F4)(who, line);
}

/* A place in the list on the left (0x06008C28; at: 4 times the runner; how: 1 the one shown): a race for two has no others. */
T2 void hook_place(long at, long place, long who, long how)
{
    if (prix())
        how = (unsigned long)REC(at >> 2) == hook_me;
    if (at < 8 || !S.seats || !L(TWO))
        FN(0x06008C28)(at, place, who, how);
}

/* One player's display (0x060279F8), for two in a session: without the places of three to five and the coins; in the
   balloon game (0x0600B17C is 3) our own count. */
T2 void hook_shown(void)
{
    unsigned long t = L(0x0600C9B8), i, n;

    FN(0x060279F8)();
    if (!S.seats || !L(TWO))
        return;
    for (i = 0x2580; i < 0x2A00; i += 0x80)
        for (n = 6; n < 16; n += 2)
            W(t + i + n) = 0x0200;
    n = L(0x0600BD5C + 4 * view()) * 2;
    if (L(0x0600B17C) == 3) {
        L(t + 0x2C84) = 0xE25BE25C;
        L(t + 0x2D04) = 0xE25DE25E;
        W(t + 0x2C88) = 0xE22A + n;
        W(t + 0x2D08) = 0xE22B + n;
        return;
    }
    for (i = 0; i < 10; i += 2)
        W(t + 0x2C84 + i) = W(t + 0x2D04 + i) = 0x0200;
}

/* WIN and LOSE after a race for two (0x06028974), player 1's at the top left: ours alone, in the middle. */
T2 void hook_label(unsigned long at, long tile, long wide, long high)
{
    if (S.seats) {
        if ((at != 0x0600FC5E) != view())
            return;
        at = 0x0600FC74;
    }
    FN(0x06028974)(at, tile, wide, high);
}

/* The computer's two routines for runners 2 to 5 (0x06033798 where to, 0x06035274 how fast, both in the second's place) and
   the pad's for runner 1 (0x0602D5B8): a person's runner goes by its seat's pad until it is through, then the computer's way. */
T4 void hook_where(void)
{
}

T4 void hook_fast(unsigned long who)
{
    int i = racing(who);

    if (i)
        FN(0x0602D5B8)(who, G.pad[i - 1]);
    else {
        FN(0x06033798)(who);
        FN(0x06035274)(who);
    }
}

T4 void hook_first(unsigned long who, long pad)
{
    if (!prix() || L(STARTING))
        FN(0x0602D5B8)(who, pad);
    else
        hook_fast(who);
}

/* The other runners' step (0x0601F838), which does nothing before GO: the people's take their pads there as runner 1 does. */
T4 void hook_rest(void)
{
    int i;

    if (L(STARTING))
        for (i = 1; i < PLAYERS; i++)
            if (racing(REC(i))) {
                FN(0x0602D5B8)(REC(i), G.pad[i] & (L(STARTING) > 60 ? 0x0800 : 0x2900));
                FN(0x060310D4)(REC(i));
            }
    FN(0x0601F838)();
}

/* The dust behind runner 1 (0x0602A7F0) for everybody's: it draws from the game's one table of random numbers. */
T4 void hook_dust(unsigned long who)
{
    int i;

    if (!prix())
        FN(0x0602A7F0)(who);
    else
        for (i = 0; i < PLAYERS; i++)
            if (!i || person(i))
                FN(0x0602A7F0)(REC(i));
}

T4 static void copy(volatile unsigned long *to, const volatile unsigned long *from, int n)
{
    while (n--)
        *to++ = *from++;
}

/* Has one of the first n runners that character? */
T4 static int taken(unsigned c, int n)
{
    while (n--)
        if (G.pick[n] == c)
            return 1;
    return 0;
}

/* A race's start (0x06024A8C): everybody's character, and others for the computer's runners. */
void hook_race(void)
{
    int i, k = 0;

    hook_me = REC(0);
    G.late = G.lean = 0;
    G.on = !L(MODE) && !L(DEMO);
    if (prix()) {
        hook_me = REC(G.seat);
        for (i = 0; i < RUNNERS; i++) {
            if (i >= S.seats) {
                while (taken(k, i))
                    k++;
                G.pick[i] = k;
            }
            L(CHOSEN + 4 * i) = G.pick[i];
        }
    }
    FN(0x06024A8C)();
    if (prix()) {               /* what 0x06033220 prepares for the computer's runners alone: once through, runner 1 is one */
        copy((unsigned long *)(REC(0) + 0x100), (unsigned long *)(REC(1) + 0x100), 1);
        copy((unsigned long *)(REC(0) + 0x10C), (unsigned long *)(REC(1) + 0x10C), 42);
        copy((unsigned long *)(REC(0) + 0x1B8), (unsigned long *)(REC(1) + 0x1B8), 6);
    }
}

/* The finish (0x060221F0): our own runner again; it forgets the laps of runners 3 to 5 (in their pads' place). The duel after five coins (0x06022C94) knows runner 1 only. */
T4 void hook_finish(void)
{
    int i;

    if (prix())
        hook_me = REC(G.seat);
    for (i = 0; i < 3; i++)
        G.pad[2 + i] = LAPS(REC(2 + i));
    FN(0x060221F0)();
    for (i = 0; i < 3; i++)
        LAPS(REC(2 + i)) = G.pad[2 + i];
}

T2 void hook_duel(void)
{
    if (prix())
        hook_finish();
    else
        FN(0x06022C94)();
}

/* The page after a race (0x0601C93C): ours, with runner 1's times in the records. No replay: it has runner 1's pad alone. No
   credits either (0x06018130: runner 1 first on the fifth course), which end at the title. */
T3 long hook_results(long how)
{
    unsigned long mine = REC(G.seat), own = L(CHOSEN), r;

    if (!prix())
        return FN(0x0601C93C)(how);
    copy(G.first, (unsigned long *)TIMES(REC(0)), 4);
    copy((unsigned long *)TIMES(REC(0)), (unsigned long *)TIMES(mine), 4);
    L(CHOSEN) = L(CHOSEN + 4 * G.seat);
    G.won = B(RECORDS + 3);
    G.mine = 1;
    r = FN(0x0601C93C)(how);
    G.mine = 0;
    L(CHOSEN) = own;
    PLACE(REC(0)) = 2;
    return r ? r : 1;
}

/* Its times (0x0601C434), which it also takes into the records: once with runner 1's, then ours for the picture alone. */
T5 void hook_table(long how, unsigned long to)
{
    unsigned long own[4], keep[47], best[2], who;

    if (G.mine) {
        copy(own, (unsigned long *)TIMES(REC(0)), 4);
        who = L(CHOSEN);
        copy((unsigned long *)TIMES(REC(0)), G.first, 4);
        L(CHOSEN) = G.pick[0];
        B(RECORDS + 3) = G.won;
        FN(0x0601C434)(how, to);
        copy(keep, (unsigned long *)RECORDS, 47);
        copy(best, (unsigned long *)0x0600B164, 2);
        copy((unsigned long *)TIMES(REC(0)), own, 4);
        L(CHOSEN) = who;
    }
    FN(0x0601C434)(how, to);
    if (G.mine) {
        copy((unsigned long *)RECORDS, keep, 47);
        copy((unsigned long *)0x0600B164, best, 2);
    }
}

/* Every pass of that page (in place of 0x0602B400): its cursor starts on RETRY and stays off REPLAY. */
T2 void hook_page(long how)
{
    if (G.mine && L(SCREEN + 0x10) == 44)
        L(SCREEN) = L(SCREEN + 0x0C) = L(SCREEN + 0x10) = 140;
    FN(0x0602B400)(how);
}

/* Whose cursor it is: player 1's picture, or player 2's with our digit over its 2 (4 by 5 dots of 2 by 2 in VDP1 memory). */
T4 static void cursor(int who)
{
    static const unsigned short digit[] = {0xE2E8, 0xE262, 0xAAE2, 0xE8E2};     /* 2 to 5: rows 1-4, a bit a dot; row 5 below */
    unsigned long at = 0x25C70000 + 0x4A0 + 4 + 20, v;
    int x, y, m;

    W(0x06009ACE) = who ? 0xE090 : 0xE000;
    W(0x06009AD0) = who ? 0xE094 : 0xE004;
    m = digit[who ? who - 1 : 0];
    for (y = 0; y < 5; y++, at += 40) {
        if (y == 4)
            m = who == 3 ? 0x2000 : 0xE000;
        for (v = 0, x = 0; x < 4; x++, m <<= 1)
            v = v << 8 | (m & 0x8000 ? 0xDD : 0x11);
        L(at) = L(at + 20) = v;
    }
}

/* The menu's cursor (0x06019FAC, bit 0: it stands still). Characters for a Grand Prix: one seat after the other works player 1's
   cursor; one that is taken buzzes. B goes back to the one before. Who is gone, or presses
   nothing for 450 steps, gets the first one free; after 900 the game itself goes back to its title. */
long hook_cursor(void)
{
    unsigned short pad, was;
    int c, alone;
    long r;

    if (!S.seats)
        return FN(0x06019FAC)();
    if (L(SCREEN) != 2 || !G.prix) {
        if (!L(SCREEN))
            G.prix = !L(SCREEN + 0x14);
        G.picker = G.late = 0;
        cursor(0);
        return FN(0x06019FAC)();
    }
    pad = G.pad[G.picker];
    if (pad)
        G.late = 0;
    alone = G.picker && (!person(G.picker) || ++G.late > 450);
    if (alone)
        pad = 0x0400;
    if (alone)
        W(0x0600C9BE) = 0;
    was = W(0x0600C9BE);
    W(0x0600C9BC) = pad;
    r = FN(0x06019FAC)();
    cursor(G.picker);
    if (L(0x0600BD74) || L(0x0600BD34))
        return r;
    r |= alone;
    if (pad & ~was & 0x0100 && G.picker) {
        G.picker--;
        W(0x0600C9BC) = W(0x0600C9BE) = 0xFFFF;
    } else if (pad & ~was & 0x0E00 && r & 1) {
        c = L(SCREEN + 0x14);
        if (!c && B(RECORDS + 2) & 0x20)
            c = 9;                      /* Super Sonic stands in Sonic's place */
        if (alone)
            for (c = 0; taken(c, G.picker); c++)
                ;
        if (taken(c, G.picker)) {
            FN(0x0602A488)(25, 0, 0, 0);
            W(0x0600C9BE) = pad;
            return r;
        }
        G.pick[G.picker] = c;
        if (G.picker + 1 < S.seats) {
            G.picker++;
            G.late = 0;
            FN(0x0602A488)(2, 0, 0, 0);
            W(0x0600C9BC) = W(0x0600C9BE) = 0xFFFF;
        }
    }
    return r;
}

/* A fresh save, at the start and where a file is erased (06021B9C, 06021D48): the hidden runners and the fifth course open. */
T3 static void open_all(volatile unsigned char *save)
{
    save[1] = 0x3F;     /* runners: five hidden ones, Super Sonic */
    save[3] = 0x0F;     /* courses won: the first four open the fifth */
}

T3 void hook_fresh(void)
{
    FN(0x06021B9C)();
    open_all((volatile unsigned char *)0x0600B1C0);
}

T3 void hook_erase(unsigned char *save)
{
    FN(0x06021D48)(save);
    open_all(save);
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06002D48
#define LS_SAVE_MAX  0x0150
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#define LS_SAVE_ATTR T3
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".text\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

unsigned long hook_bup_tbl;

/* BUP_Init: in a session the game sees the built-in device alone, whatever this console has. */
T3 static void hook_bup_init(long lib, long work, long cfg)
{
    int i;

    BIOS_BUP_INIT(lib, work, LS_SAVE_ON() ? (long)G.bupcfg : cfg);
    hook_bup_tbl = BIOS_BUP_TBL;
    if (LS_SAVE_ON()) {
        hook_bup_tbl = (unsigned long)bup_fake;
        for (i = 0; i < 6; i++)
            ((volatile unsigned short *)cfg)[i] = i < 2;
    }
}
const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

extern unsigned long bss_start[], bss_end[], more_end[], text2[], text2_end[], tail[], tail_end[];

T4 static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* In place of the IP's end. */
void hook_boot(void)
{
    const unsigned long *from = more_end;       /* behind the program (mksonr.py): .more, .text2, .tail */
    unsigned long *p, sp;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    for (p = text2; p < text2_end; )
        *p++ = *from++;
    for (p = tail; p < tail_end; )
        *p++ = *from++;
#ifdef HARNESS
    zero((unsigned long *)0x06002800, (unsigned long *)0x06002A00, 0);
#endif
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        LS_SAVE->len = LS_SAVE->own = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        LS_SAVE->magic = LS_SAVE_MAGIC;
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    zero(more_end, (unsigned long *)0x06100000, sp);
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
