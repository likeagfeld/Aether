/* X-Men vs. Street Fighter (Japan) (3M) V1.002: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))

#define BOOT_ENTRY   0x060084B4         /* the boot program "0": the opening movie, then the game's program */
#define BOOT_MOVIE   0x060084CC         /* bsr: from here to 0x060084E1 it loads and plays the movie */
#define BOOT_JUMP    0x06008530         /* the jump to the game's program */
#define GAME_ENTRY   0x06014000
#define MUSIC_ASK    0x06026BFE
#define NOTHING      0x0602D858         /* one of the program's routines that does nothing */
#define MAIN_LOOP    0x06037CB2         /* the main program's, behind the interrupts */
#define VBO_STOCK    0x06014970         /* its V-BLANK-OUT handler */
#define STACK_TOP    0x06008000         /* the program's stack; it was where the adapter's module goes */
#define IGR_COPY     0x0601E460         /* Aether's return code: the game's flags and tables lie over its place */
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
#define JOBS         0x0600206B         /* 64 slots of 32 bytes, a load or copy for the main program: -1 new, -2 in work */
#define JOB_NEXT     0x0600285C         /* .w: the next one's number, from 1 */
#define FIELD_WAIT   0x060148C4
#define FIELDS       0x060148C0
#define PORTS        0x0600A82C         /* .l a port: how many pads */
#define PADS         0x0600A834         /* .l a port: R L D U St A C B | R X Y Z L, held = 1; 0 none */
#define SCENE        0x060F5104         /* .w: 0 title and menus, 4 select, 8 fight */
#define PICKING      0x060F5120         /* -1 until the stage is chosen */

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
#define LS_MOVIE                        /* ls_ask() */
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
    unsigned char begun, loading;       /* this step: 1 our pad is sent, 2 all are here; a job is not done for everybody yet (-1) */
    unsigned short done;                /* the jobs done for everybody */
    unsigned char *flag[8];             /* by a job's number: the game's byte that is not 0 while it runs */
    unsigned long pads[PLAYERS];
    unsigned char never;
    unsigned short bupcfg[6];           /* this console's devices, from the BIOS */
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

    return b == LS_PAD_ABSENT || b == LS_PAD_SYNC || (b & LS_LEAVE) == LS_LEAVE ? 0 : b & 0xFFF8;    /* the game's own reset */
}

/* The main program saves, restarts or starts a movie behind the interrupts, at a moment of its own: no step until it is over. */
static int idle(void)
{
    if (!B(ARCADE)) {                   /* the jobs' numbers begin anew */
        G.done = 0;
        return 0;
    }
    return !(B(STAGE_LOAD) | B(MENU_LOAD) | B(RESTART) | B(MOVIE) | B(SAVE_JOB) | B(MUSIC_JOB));
}

/* Loads and copies go on behind the interrupts, at this console's own drive's speed. On the select screen, where one picks
   while the other's character loads, the steps go on beside them, and the game hears of one that is done at the step where
   every seat's pad says so (its low 3 bits: 1 + the count modulo 7; 0: nobody there). Anywhere else the next step waits. */
#define SELECTING (W(SCENE) == 4 && B(PICKING) == 0xFF)

static unsigned short made(void)
{
    return W(JOB_NEXT) - 1;
}

static unsigned short own_done(void)
{
    unsigned short n = made();
    int i;

    for (i = 0; i < 64; i++)
        n -= B(JOBS + 32 * i) >= 0xFE;
    return n;
}

static void agree(void)
{
    unsigned short n, more = made() - G.done;
    int i, seen = !SELECTING;

    for (i = 0; SELECTING && i < PLAYERS; i++) {
        unsigned short b = ls_pad_of(i);

        if (b == LS_PAD_ABSENT || b == LS_PAD_SYNC || !(b & 7))
            continue;
        n = ((b & 7) - 1 + 7 - G.done % 7) % 7;
        if (n < more)
            more = n;
        seen = 1;
    }
    for (; seen && more; more--) {
        unsigned char **f = &G.flag[++G.done & 7];

        if (*f)
            **f = 0;
        *f = 0;
    }
}

static unsigned short job_bits(void)
{
    unsigned short n = own_done();

    if ((unsigned short)(n - G.done) > 6)
        n = G.done + 6;
    return 1 + n % 7;
}

/* The game's two calls for jobs take and give registers of their own and find pr on the stack. */
#define JOB_MAKE  0x06015D52
#define JOB_COPY  0x06015E10
#define JOB_ASK   0x06015EB8
void hook_job_make(void), hook_job_copy(void), hook_job_ask(void);
__asm__(".text\n .align 2\n .global _hook_job_make,_hook_job_copy,_hook_job_ask\n"
        "_hook_job_copy:\n mov.l r14,@-r15\n mov.l 3f,r0\n bra 1f\n mov #0,r14\n"      /* it takes no flag */
        "_hook_job_make:\n mov.l r14,@-r15\n mov.l 2f,r0\n mov r5,r14\n"
        "1: mov #0,r5\n jsr @r0\n sts.l pr,@-r15\n"
        " mov.l r1,@-r15\n mov.l r2,@-r15\n mov.l r3,@-r15\n mov.l r4,@-r15\n mov.l r5,@-r15\n mov.l r6,@-r15\n"
        " mov.l r7,@-r15\n mov.l 4f,r0\n jsr @r0\n mov r14,r4\n mov.l @r15+,r7\n mov.l @r15+,r6\n mov.l @r15+,r5\n"
        " mov.l @r15+,r4\n mov.l @r15+,r3\n mov.l @r15+,r2\n mov.l @r15+,r1\n mov.l @r15+,r14\n lds.l @r15+,pr\n rts\n nop\n"
        "_hook_job_ask:\n mov.l r1,@-r15\n mov.l r3,@-r15\n mov.l r4,@-r15\n mov.l r5,@-r15\n mov.l r6,@-r15\n mov.l r7,@-r15\n"
        " mov.l 5f,r0\n jsr @r0\n mov r5,r4\n mov.l @r15+,r7\n mov.l @r15+,r6\n mov.l @r15+,r5\n mov.l @r15+,r4\n"
        " mov.l @r15+,r3\n mov.l @r15+,r1\n tst r0,r0\n bt 7f\n lds.l @r15+,pr\n rts\n mov #-1,r2\n"
        "7: mov.l 6f,r0\n jmp @r0\n nop\n"
        " .align 2\n2: .long 0x06015D52\n3: .long 0x06015E10\n4: .long _job_made\n5: .long _job_runs\n6: .long 0x06015EB8\n");

void job_made(unsigned char *flag, unsigned short number)
{
    G.flag[number & 7] = flag;
    if (flag)
        *flag = 0xFF;
}

int job_runs(unsigned short number)
{
    return (short)(number - G.done) > 0;
}

/* This step's pads. Waits for them, but not while this console loads: the main program works only behind the interrupt. */
static int have_pads(void)
{
    if (!G.begun) {
        S.local = G.own | job_bits();
        ls_poll();
        ls_offer();
        G.begun = 1;
    }
    if (G.begun == 1) {
        if (own_done() != made()) {
            if (!ls_ask(L(FIELDS)))
                return 0;
        } else if (!ls_have()) {
            ls_wait();
        }
        agree();
        G.pads[0] = held(0);
        G.pads[1] = held(1);
        G.begun = 2;
    }
    return 1;
}

/* What the stock handler does once a field, here once a step. 0: not yet, this console still loads what the others have. */
static int step(void)
{
    int have;

    RX = 1;
    have = have_pads();
    RX = 0;
    if (!have)
        return 0;
    if ((short)(own_done() - G.done) < 0)
        return 0;
    G.begun = 0;
    G.loading = made() == G.done ? 0 : 0xFF;
    PUSHED(0x06029F3A);                 /* five counters */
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
    return 1;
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
    PUSHED(0x06026F24);                 /* the music's volume, ... */
    PLAIN(0x06018844);                  /* ... the sound driver, ... */
    if (S.armed)
        PUSHED(MUSIC_ASK);              /* ... and what music the game asked for, which must go on while a step waits for it */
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
        if (!step()) {
            ls_keepalive();
            break;
        }
    } while (LATE && own_done() == made() && idle());
    BUSY = 0;
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
#define LS_SAVE_AT   0x06007240
#define LS_SAVE_MAX  0x03E0
#define LS_SAVE_ATTR __attribute__((section(".text2")))
#define LS_BUP_SECTION ".text2"
#define LS_BUP_ATTR  LS_SAVE_ATTR
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)
#define LS_BUP_VERIFY
#include "bupfake.h"

extern unsigned long bss_start[], bss_end[];

/* No movie in a session: on as after it, and no field may see a flag of it gone and the next one not yet set. */
void hook_movie(void)
{
    unsigned long sr;

    B(QUIET) = 0xFF;
    PUSHED(0x060261BC);                 /* as the player's end does: the flashes in a fight show a plane that this blanks */
    sr = ls_mask_irq();
    B(QUIET) = 0;
    B(MOVIE) = 0;
    B(ARCADE) = 0;
    B(RESTART) = 0xFF;
    B(0x060F255C) = 0;
    ls_unmask_irq(sr);
    LS_JMP(MAIN_LOOP);
}

static const struct { unsigned long at, was, is; } edits[] = {
    { 0x06014738, VBO_STOCK, (unsigned long)hook_vblank_out },
    { 0x060143F0, 0x06001800, STACK_TOP },
    { 0x0600A79C, 0x0600A824, (unsigned long)kinds },           /* the boot program's calls: what pad is in a port, ... */
    { 0x0600A7B4, PADS, (unsigned long)G.pads },                /* ... its buttons */
    { 0x06037E1C, 0x06060928, (unsigned long)hook_movie },      /* called before a movie, MOVIE still set */
    { 0x0601DC7C, JOB_MAKE, (unsigned long)hook_job_make }, { 0x06021CF4, JOB_MAKE, (unsigned long)hook_job_make },
    { 0x06023BA0, JOB_MAKE, (unsigned long)hook_job_make }, { 0x06027D98, JOB_MAKE, (unsigned long)hook_job_make },
    { 0x06023B7C, JOB_COPY, (unsigned long)hook_job_copy },
    { 0x06021D68, JOB_ASK, (unsigned long)hook_job_ask }, { 0x06023ADC, JOB_ASK, (unsigned long)hook_job_ask },
    { 0x06027DD0, JOB_ASK, (unsigned long)hook_job_ask }, { 0x0605C4BC, JOB_ASK, (unsigned long)hook_job_ask },
    { 0x06060208, JOB_ASK, (unsigned long)hook_job_ask }, { 0x0606A4AC, JOB_ASK, (unsigned long)hook_job_ask },
    { 0x06014AFC, MUSIC_ASK, NOTHING },
    { 0x06014D64, 0x0600285F, (unsigned long)&G.loading },      /* nothing loads: the arcade program may run 13 steps in one */
    { 0x0605F100, 0x06013B8C, (unsigned long)&G.never },        /* drop what still waits: how much that is differs */
};

/* In place of the boot program's jump to the game's program, in a session: that is in RAM now. */
void hook_main(void)
{
    unsigned i;

    for (i = 0; i < sizeof edits / sizeof *edits; i++)
        if (L(edits[i].at) != edits[i].was)
            S.seats = 0;
    for (i = 0; S.seats && i < sizeof edits / sizeof *edits; i++)
        L(edits[i].at) = edits[i].is;
    igr_move((unsigned long *)IGR_COPY, (const unsigned long *)IGR_HOME);
    LS_JMP(GAME_ENTRY);
}

/* In place of the jump into the boot program. */
void hook_boot(void)
{
    unsigned long *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    if (ls_take_seed(MAILBOX[1]) && L(BOOT_JUMP) == GAME_ENTRY) {
        L(BOOT_JUMP) = (unsigned long)hook_main;
        W(BOOT_MOVIE) = 0xA009;         /* bra 0x060084E2: no movie */
        L(0x06009848) = L(0x060099F0) = (unsigned long)&hook_bup_tbl;
        L(0x06009830) = (unsigned long)&hook_bup_init_ptr;
        LS_SAVE->magic = LS_SAVE_MAGIC;
        LS_SAVE->len = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    LS_JMP(BOOT_ENTRY);
}
