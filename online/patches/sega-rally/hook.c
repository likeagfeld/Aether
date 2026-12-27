/* Sega Rally Championship Plus, NetLink Edition (USA) V1.001: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)
#define GAME_ENTRY ((void (*)(void))0x06009000)
#define READ_PADS  ((void (*)(long, long))0x06042210)       /* the pad library: record pointer and counts */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define PADS       0x060AA990       /* two pads of 20 bytes: held, pressed, pressed so far, id, analog; then the counts */
#define PAD_REC    0x060AA988       /* where the library puts its record's address (8 bytes a pad: id, data, analog) */
#define PAD_CNT    0x060AA98C
#define NET        0x060AAB1C       /* 0x01 not a network game, 0x02 this console is player 2, 0x10 cars take no pad themselves */
#define MODE       0x060AA860       /* 10 split screen, 12 each console its own car */
#define CARS       0x060B0000
#define CAR        0x600
#define SPLIT      10
#define ONLINE     12
#define STATE      0x060AA807       /* the race's: 0 it runs, 2 to 10 its pause menu */
#define VB_IN      0x060AA800       /* the interrupts' states, 0 when done; 0x060AA806 bit 0 the race frame's end */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS 2
#define T2 __attribute__((section(".text2")))  /* put before the race program on the disc (mkra.py) */

#define LS_SEATS   4                    /* past PLAYERS, the cars the game has: more.h */
#define LS_PADW    4
#ifdef HARNESS
#define LS_MB      0x26003E00
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06003E00;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room: this game's own way on needs a partner */
#define LS_PLACE
#define LS_VIEW                         /* a watcher's L and R go through the cars */
/* The Lite path's reboot: the game runs at the 352 clock, so the 320 clock first, as Aether's launcher does. */
#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)
#ifndef HARNESS
#define LS_IGR_DIAG                 /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

#include "pads.h"

static struct {
    unsigned long seed;
    unsigned long any;                  /* our pad's buttons at every field since the last step */
    struct rec raw[LS_SEATS], own;
    unsigned char rx;                   /* the main program reads the UART */
    unsigned short bupcfg[6];           /* this console's backup devices, in a session */
    unsigned char seat;                 /* whose car this console shows: its own, a watcher's the one it showed last */
} G;

void game_pad(const struct rec *r, long pad);
#include "cars.h"
#include "more.h"
#include "page.h"

static unsigned long ls_hash(void)
{
    const unsigned long *p = (const unsigned long *)CARS, *q = (const unsigned long *)(CARS + CAR);
    unsigned long v = L(0x060AA168) ^ L(PADS) ^ L(PADS + 20);
    int i;

    for (i = 0; i < 0xA8 / 4; i++)      /* the cars up to +AC, the first word that differs by whose view it is */
        v = (v << 1 | v >> 31) + (p[i] ^ q[i] << 1);
    for (p = (const unsigned long *)CARN(2); W(MODE) == ONLINE && p < (const unsigned long *)CARN(T.n); p += CAR / 4)
        for (i = 0; i < 0xA8 / 4; i++)
            v = (v << 1 | v >> 31) + p[i];
    if (C.on)
        for (i = 0; i < C.n; i++)
            v = (v << 1 | v >> 31) + (L(OPP(i) + 0x18) ^ L(OPP(i) + 0x20) << 1);
    if (C.on && A.on)
        v += L(CARS + CLOCK) ^ L(CARS + CAR + CLOCK) << 1;
    return ls_fold(v);
}

/* The game's own record routine (0x0600AFB8: r8 the library's record, r1 the game's pad). */
__asm__(".text\n.global _game_pad\n"
        "_game_pad: mov.l r8,@-r15\n  sts.l pr,@-r15\n  mov.l 1f,r0\n  mov r4,r8\n  jsr @r0\n  mov r5,r1\n"
        "  lds.l @r15+,pr\n  rts\n  mov.l @r15+,r8\n  .align 2\n1: .long 0x0600AFB8\n");

/* The main program's UART read; the vblank's keeps off it. */
static void rx(void)
{
    *(volatile unsigned char *)&G.rx = 1;
    ls_rx();
    *(volatile unsigned char *)&G.rx = 0;
}

/* In place of the game's pad read at every vblank-out: in a session only our own pad is taken, for the step. */
void hook_pads(void)
{
    const struct rec *r;

    if (!S.seats) {
        ((void (*)(void))0x0600AF08)();
        return;
    }
    READ_PADS(PAD_REC, PAD_CNT);
    r = (const struct rec *)L(PAD_REC);
    if (!(L(L(PAD_CNT)) >> 16 & 0xFF) || (r->id != 0x0002 && r->id != 0x1006)) {     /* also the first reads, all 0 */
        G.own.id = 0x000F;
        G.own.data = 0xFFFF;
    } else {
        G.own.id = r->id;
        G.own.data = r->data;
        G.own.x = r->x;
        G.own.y = r->y;
        G.own.r = r->r;
        G.own.l = r->l;
        G.any |= (unsigned short)~r->data;
    }
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();                        /* a race's step is two fields, the FIFO holds 16 bytes: read in each */
    ls_leave_watch((pack(&G.own) & LS_LEAVE) == LS_LEAVE);
}

/* The online race draws the car NET bit 1 names; the car's mark +CE says it is the other one. */
T3 static void show_car(void)
{
    more_shown();
    if (((B(NET) >> 1) & 1) == !!G.seat && B(CARS + CAR + 0xCE) == (G.seat != 1))
        return;
    B(NET) = (unsigned char)(0x11 | !!G.seat << 1);
    B(CARS + 0xCE) = G.seat != 0;
    B(CARS + CAR + 0xCE) = G.seat != 1;
}

/* The split screen race's pause, which the online type leaves out: START of either player while both cars race. The
   game's own handler (0x060167EC) takes player 1's once bit 6 is up; player 2's only in the split screen's mode. */
T3 static void pause(void)
{
    int k, racing = 0;

    for (k = 0; k < PLAYERS || k < T.n; k++)
        racing += RACES(CARN(k));
    if (racing < (A.on || T.n ? 1 : 2))
        return;
    more_pause();
    B(0x060AA803) |= 0x40;
    if (!B(STATE) && !(W(PADS + 4) & 0x0800) && W(PADS + 24) & 0x0800) {
        B(STATE) = 2;
        B(0x060AA829) = 1;              /* whose pad moves the menu */
        W(PADS + 4) = W(PADS + 24) = 0;
    }
}

static void step(void)
{
    int i;

    if (!S.seats)
        return;
    if (!S.armed) {
        ls_arm();
    }
    S.local = pack(&G.own);
    S.local |= ((G.any & ~(S.up_pad >> 16)) & 0x0700) << 16;    /* a button pressed and let go since the last step */
    G.any = 0;
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (!S.seats)
        return;
    G.seat = ls_view(G.seat, S.local >> 16);
    for (i = 0; i < PLAYERS; i++) {
        unpack(&G.raw[i], ls_pad_of(i));
        game_pad(&G.raw[i], PADS + 20 * i);
    }
    L(PADS + 40) = 0x00010001;
    if (S.seats > PLAYERS)
        more_pads();
    if (W(MODE) == ONLINE) {
        for (i = 0; A.on && state_of(G.seat) == 10 && i < C.racers; i++)
            if (state_of(i) == 6)
                G.seat = i;             /* his time was up: he sees another drive on */
        show_car();
        pause();
    }
    LS_SNAP();
    S.run++;
}

/* The game's three frame waits (mkra.py WAITS), a step before each. how: the state the vblank is asked for, or -1 for the
   race frame's end. */
void wait_frame(long state, volatile unsigned char *at, long kind)
{
    step();
    if (kind == 2) {
        B(0x060AA806) |= 1;
        while (B(0x060AA806) & 1)
            rx();
        return;
    }
    if (kind == 1)
        while (*at)
            rx();
    *at = (unsigned char)state;
    if (!kind)
        __asm__ volatile("ldc %0,sr" : : "r"(0));
    while (*at)
        rx();
}

/* Every register is the caller's (the game is assembler): all are kept but r0 and r8, which the waits set. */
#define WAIT_ENTRY(name, kind, at) \
    __asm__(".text\n.global _" name "\n_" name ":\n" at \
            "  mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n  mov.l r5,@-r15\n  mov.l r6,@-r15\n" \
            "  mov.l r7,@-r15\n  sts.l pr,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n  stc.l gbr,@-r15\n" \
            "  mov r8,r5\n  mov.l 1f,r0\n  jsr @r0\n  mov #" kind ",r6\n" \
            "  ldc.l @r15+,gbr\n  lds.l @r15+,macl\n  lds.l @r15+,mach\n  lds.l @r15+,pr\n" \
            "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n  mov.l @r15+,r3\n  mov.l @r15+,r2\n" \
            "  mov.l @r15+,r1\n  rts\n  mov #0,r0\n  .align 2\n1: .long _wait_frame\n2: .long 0x060AA800\n3: .long 0x060AA806\n")
WAIT_ENTRY("hook_wait", "0", "");
WAIT_ENTRY("hook_wait2", "1", "  mov.l 2f,r8\n");
WAIT_ENTRY("hook_frame", "2", "  mov.l 3f,r8\n");

/* A session's two player race runs as the race type where each console shows its own car, with the game's own exchange
   routines off (NET bit 0): from the scene that loads it (0x0601B14C) or its start (0x0601631C, a restart) to its end
   (0x060165CE), so the menus and the result are the normal game's. */
T2 void race_in(void)
{
    if (S.seats && W(MODE) == SPLIT) {
        W(MODE) = ONLINE;
        B(NET) = (unsigned char)(0x11 | !!G.seat << 1);
    }
}
T2 void race_out(void)
{
    if (W(MODE) == ONLINE) {            /* also when the session ended in the race: type 12's own end is gone */
        W(MODE) = SPLIT;
        B(NET) = 0x01;
        C.on = 0;                       /* the menus use the memory again */
        own_word(0);                    /* the result reads the winner there */
        L(SHOWN_CLOCK) = 0x500;
    }
}
#define RACE_IN(name, on) \
    __asm__(".text\n.global _" name "\n_" name ": sts.l pr,@-r15\n  mov.l 1f,r0\n  jsr @r0\n  nop\n" \
            "  mov #-16,r0\n  ldc r0,sr\n  mov.l 2f,r0\n  jsr @r0\n  nop\n  mov.l 3f,r0\n  jmp @r0\n  nop\n" \
            "  .align 2\n1: .long _race_in\n2: .long 0x0600A9BC\n3: .long " on "\n")
RACE_IN("hook_load", "0x0601B158");
RACE_IN("hook_race", "0x06016328");
__asm__(".text\n.global _hook_over\n_hook_over: mov.l 1f,r0\n  jsr @r0\n  nop\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  mov.l 3f,r8\n  mov.l 4f,r1\n  jmp @r1\n  mov.b @r8,r0\n"
        "  .align 2\n1: .long 0x0601D0A0\n2: .long _race_out\n3: .long 0x060AA803\n4: .long 0x060165D8\n");

/* The title's demo asks once a step whether the drive has paused (1), the game's only step that waits on it: a session
   waits here instead, so every console goes on at the same step. */
T2 long hook_drive(void)
{
    long (*const status)(void) = (long (*)(void))0x0601E51C;
    int n;

    if (!S.seats)
        return status();
    for (n = 0; n < 20000 && status() != 1; n++)
        rx();
    return 1;
}

/* In place of the race loops' exchange: both cars' pad words from the step's pads, by the game's own routine
   (0x0600E320: gbr the car, r13 held, r12 the pad before, r11 the button layout, r10 analog). */
long car_word(long car, long pad, long last, long layout);
__asm__(".text\n.global _car_word\n"
        "_car_word:\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n"
        "  sts.l pr,@-r15\n  stc.l gbr,@-r15\n  mov r4,r14\n  ldc r4,gbr\n  mov.w @r5,r13\n  mov.l @(8,r5),r10\n"
        "  mov.w @r6,r12\n  mov.l 1f,r0\n  jsr @r0\n  mov.b @r7,r11\n"
        "  ldc.l @r15+,gbr\n  lds.l @r15+,pr\n  mov.l @r15+,r14\n  mov.l @r15+,r13\n  mov.l @r15+,r12\n  mov.l @r15+,r11\n"
        "  rts\n  mov.l @r15+,r10\n  .align 2\n1: .long 0x0600E320\n");
T2 void hook_exchange(void)
{
    int k;

    if (!S.seats || W(MODE) != ONLINE)
        return;
    L(0x060B0114) = car_word(0x060B0000, PADS, 0x060AA00A, 0x060AA80F);
    L(0x060B0714) = car_word(0x060B0600, PADS + 20, 0x060AA00C, 0x060AA814);
    for (k = 2; k < T.n; k++)
        L(CARN(k) + 0x114) = car_word(CARN(k), PAD(k), (long)&T.last[k - 2], 0x060AA814);
}

/* The session's save (patches/common/lssave.h): the switchboard stages the host's at SAVE_STAGE, hook_boot moves it here,
   and the game's BUP calls reach ls_bup through bup_fake. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06005C00
#define LS_SAVE_MAX  0x13C0
#define LS_SAVE_ATTR T2
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".section .text2,\"ax\"\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n"
        ".text\n");

unsigned long hook_bup_tbl;

/* BUP_Init: in a session the game sees the built-in device alone, whatever this console has. */
T2 static void hook_bup_init(long lib, long work, long cfg)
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

extern unsigned long bss_start[], bss_end[];

T2 static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* In place of the IP's jump to the race program. */
T2 void hook_boot(void)
{
    unsigned long sp;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    W(0x25890008) = (unsigned short)~0x0020;    /* HIRQ: our loader leaves "disc changed" up; the game would exit */
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        zero((unsigned long *)0x0604A200, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003DFC;     /* mkra.py --plain: RALLY/, which our launcher names */
#endif
    GAME_ENTRY();
}
