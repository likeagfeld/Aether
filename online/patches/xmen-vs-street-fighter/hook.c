/* X-Men vs. Street Fighter (Japan) (3M) V1.002: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))

#define BOOT_ENTRY   0x060084B4         /* the boot program "0": the opening movie, then the game's program */
#define BOOT_MOVIE   0x060084CC         /* bsr: from here to 0x060084E1 it loads and plays the movie */
#define BOOT_JUMP    0x06008530         /* the jump to the game's program */
#define GAME_ENTRY   0x06014000
#define VBO_VECTOR   0x06014738         /* the program's table of interrupt handlers, V-BLANK-OUT */
#define VBO_STOCK    0x06014970
#define MOVIE_LIT    0x06037E1C         /* called before a movie, MOVIE still set */
#define MOVIE_STOCK  0x06060928
#define MAIN_LOOP    0x06037CB2
#define KINDS_LIT    0x0600A79C         /* the boot program's calls: what pad is in a port (2: a plain one), ... */
#define KINDS        0x0600A824
#define PADS_LIT     0x0600A7B4         /* ... and its buttons */
#define STACK_LIT    0x060143F0         /* the program's stack, from 0x06001800 down, moves: the adapter's module is there */
#define STACK_STOCK  0x06001800
#define STACK_TOP    0x06008000
#define IGR_COPY     0x06007240         /* Aether's return code: the game's flags and tables lie over its place */
#define MAILBOX      ((volatile unsigned long *)0x06003FF8)     /* [0] session seed, [1] START seed 4C53 <seats> 02 */

/* The game's flags */
#define NO_TASKS     0x06009AE0
#define QUIET        0x06002009
#define RUNNING      0x0600200E
#define ARCADE       0x06002011         /* the arcade program's own start is done */
#define BLANK        0x06002026
#define STAGE_LOAD   0x06002012
#define MENU_LOAD    0x06002013
#define RESTART      0x06002034         /* the arcade program starts anew */
#define MOVIE        0x06002036
#define SAVE_JOB     0x06028969
#define MUSIC_JOB    0x060AC488
#define JOBS         0x0600206B         /* 64 slots of 32 bytes: a load for the main program: -1 new, -2 in work */
#define FIELD_WAIT   0x060148C4
#define PORTS        0x0600A82C         /* .l a port: how many pads */
#define PADS         0x0600A834         /* .l a port: R L D U St A C B | R X Y Z L, held = 1; 0 none */
#define ARCADE_RAM   0x060F0000

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2
#ifdef HARNESS
extern unsigned char mb_harness[];
#define LS_MB      ((unsigned long)mb_harness + 0x20000000UL)
#define LS_PADLOG
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS
#define LS_KEEPALIVE
#define IGR_HOME   0x26002800           /* past the cache */
#define IGR_LONGS  0x152
#define IGR_SEAL   0xFFFFFFA5UL
void igr_move(unsigned long *to, const unsigned long *from);
#define LS_GUARD_PREP() igr_move((unsigned long *)IGR_HOME, (const unsigned long *)IGR_COPY)
#include "lsnet.h"


/* Copies Aether's return code if it is whole. */
void igr_move(unsigned long *to, const unsigned long *from)
{
    unsigned long sum = 0;
    int i;

    for (i = 0; i < IGR_LONGS; i++)
        sum += from[i];
    if (sum == IGR_SEAL)
        for (i = 0; i < IGR_LONGS; i++)
            to[i] = from[i];
}

static struct {
    unsigned char busy, late, rx;       /* a step runs; a field began meanwhile; the step reads the FIFO itself */
    unsigned short own;
    unsigned long pads[PLAYERS];
} G;
static const unsigned long kinds[PLAYERS] = {2, 2};
#define BUSY (*(volatile unsigned char *)&G.busy)
#define LATE (*(volatile unsigned char *)&G.late)
#define RX   (*(volatile unsigned char *)&G.rx)

static unsigned long ls_hash(void)
{
    return ls_fold(L(0x060F5100) ^ G.pads[0] ^ G.pads[1] << 1);
}

/* Calls one of the program's routines (pushed: its caller puts pr on the stack for it); returns its r1. */
unsigned long game_call(unsigned long routine, int pushed);
__asm__(".text\n .align 2\n .global _game_call\n_game_call:\n"
        " mov.l r8,@-r15\n mov.l r9,@-r15\n mov.l r10,@-r15\n mov.l r11,@-r15\n mov.l r12,@-r15\n mov.l r13,@-r15\n"
        " mov.l r14,@-r15\n sts.l pr,@-r15\n stc.l gbr,@-r15\n sts.l mach,@-r15\n sts.l macl,@-r15\n"
        " tst r5,r5\n bt 1f\n jsr @r4\n sts.l pr,@-r15\n bra 2f\n nop\n"
        "1: jsr @r4\n nop\n"
        "2: mov r1,r0\n lds.l @r15+,macl\n lds.l @r15+,mach\n ldc.l @r15+,gbr\n lds.l @r15+,pr\n mov.l @r15+,r14\n"
        " mov.l @r15+,r13\n mov.l @r15+,r12\n mov.l @r15+,r11\n mov.l @r15+,r10\n mov.l @r15+,r9\n rts\n mov.l @r15+,r8\n");
#define PUSHED(a) game_call(a, 1)
#define PLAIN(a)  game_call(a, 0)
#define READ_PADS() __asm__ volatile("trapa #48\n .word 0x0040" : : : "r0", "memory")

static unsigned long held(int seat)
{
    unsigned short b = ls_pad_of(seat);

    return b == LS_PAD_ABSENT || b == LS_PAD_SYNC || (b & LS_LEAVE) == LS_LEAVE ? 0 : b;    /* the game's own reset */
}

/* Nothing is under way in the main program, which works behind the interrupts at its own drive's speed. */
static int idle(void)
{
    int i;

    if (!B(ARCADE) || B(STAGE_LOAD) || B(MENU_LOAD) || B(RESTART) || B(MOVIE) || B(SAVE_JOB) || L(MUSIC_JOB))
        return 0;
    for (i = 0; i < 64; i++)
        if (B(JOBS + 32 * i) >= 0xFE)
            return 0;
    return 1;
}

/* What the stock handler does once a field, here once a step. */
static void step(void)
{
    S.local = G.own;
    RX = 1;
    ls_next();
    RX = 0;
    PUSHED(0x06026F24);                 /* the music's volume */
    PUSHED(0x06029F3A);                 /* five counters */
    G.pads[0] = held(0);
    G.pads[1] = held(1);
    PUSHED(0x06025CC4);
    PUSHED(0x0605F5F8);
    if (PUSHED(0x06014AAC)) {           /* paused */
        PUSHED(0x060240B8);
    } else {
        PUSHED(0x06014CDC);             /* the arcade program's tasks */
        PUSHED(0x06024118);
        PLAIN(0x0609A620);
        PUSHED(0x06021A94);             /* one job of the queue: loads, music */
        PUSHED(0x06014CB8);
    }
    LS_SNAP();
    S.run++;
}

/* In place of the V-BLANK-OUT handler. It comes again while a step runs: that field takes no step. */
void hook_vblank_out(void)
{
    unsigned long p;

    if (!S.seats || (!S.armed && !B(ARCADE))) {
        PLAIN(VBO_STOCK);
        return;
    }
    if (B(NO_TASKS) || B(QUIET)) {
        PLAIN(VBO_STOCK);
    } else {
        if (B(BLANK))
            L(0x25C00040) = 0x80000000;
        L(FIELD_WAIT) = 0;
        PUSHED(0x060241BC);             /* the sprites' next list */
        READ_PADS();
        PUSHED(0x060153C8);             /* wakes the second processor */
    }
    p = L(PORTS) ? L(PADS) : L(PADS + 4);
    G.own = (unsigned short)p & 0xFFF8;
    if ((G.own & 0x3000) == 0x3000)     /* U and D together: never a pad the helper reserves */
        G.own &= ~0x2000;
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !RX)
        ls_rx();
    if (B(NO_TASKS) || B(QUIET) || !B(RUNNING))
        return;
    PLAIN(0x06018844);                  /* the sound driver */
    if (BUSY) {
        LATE = 1;
        return;
    }
    if (!idle()) {                      /* no step until it is done: every console's next one finds it so */
        if (S.armed)
            ls_keepalive();
        return;
    }
    BUSY = 1;
    if (!S.armed)
        ls_arm();
    do {
        LATE = 0;
        step();
    } while (LATE && idle());
    BUSY = 0;
}

extern unsigned long bss_start[], bss_end[];

/* No movie in a session: on as after it, and no field may see a flag of it gone and the next one not yet set. */
void hook_movie(void)
{
    unsigned long sr = ls_mask_irq();

    B(MOVIE) = 0;
    B(ARCADE) = 0;
    B(RESTART) = 0xFF;
    B(0x060F255C) = 0;
    ls_unmask_irq(sr);
    LS_JMP(MAIN_LOOP);
}

/* In place of the boot program's jump to the game's program, in a session: that is in RAM now. */
void hook_main(void)
{
    if (L(VBO_VECTOR) == VBO_STOCK && L(MOVIE_LIT) == MOVIE_STOCK && L(KINDS_LIT) == KINDS && L(PADS_LIT) == PADS &&
        L(STACK_LIT) == STACK_STOCK) {
        L(STACK_LIT) = STACK_TOP;
        L(KINDS_LIT) = (unsigned long)kinds;
        L(PADS_LIT) = (unsigned long)G.pads;
        L(VBO_VECTOR) = (unsigned long)hook_vblank_out;
        L(MOVIE_LIT) = (unsigned long)hook_movie;
    } else {
        S.seats = 0;
    }
    LS_JMP(GAME_ENTRY);
}

/* In place of the jump into the boot program. */
void hook_boot(void)
{
    unsigned long *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    if (ls_take_seed(MAILBOX[1]) && L(BOOT_JUMP) == GAME_ENTRY) {
        igr_move((unsigned long *)IGR_COPY, (const unsigned long *)IGR_HOME);
        L(BOOT_JUMP) = (unsigned long)hook_main;
        W(BOOT_MOVIE) = 0xA009;         /* bra 0x060084E2: no movie */
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    LS_JMP(BOOT_ENTRY);
}
