/* Marvel Super Heroes vs. Street Fighter (Japan) V1.000: 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))

/* 00LOAD.BIN, the first program: plays the opening, then loads SYS.BIN, which loads MM.BIN */
#define FIRST_ENTRY  0x060F0000
#define FIRST_MOVIE  0x060F0004         /* from here to 0x060F000F it loads and calls the opening */
#define SYS_ENTRY    0x0600BD68
#define MAILBOX      ((volatile unsigned long *)0x06003FF8)     /* [0] session seed, [1] START seed 4C53 <seats> 02 */
#define KEPT         0x002FE000         /* the mailbox and Aether's return code, until SYS.BIN lies over their places */

#define VBLANK_OUT   0x0600C1C4
#define COOK_PADS    0x0601A474         /* the loop's pad read, once a pass */
#define KINDS        0x06002DBC         /* .l a port: what pad is in it (2: a plain one) */
#define PORTS        0x06002DC4         /* .l a port: how many pads */
#define PADS         0x06002DCC         /* .l a port: R L D U St A C B | R X Y Z L, held = 1; 0 none */
#define LOADER       0x0603DB72         /* a piece of the files' loading; the loop calls it while it waits for the next field */
#define LOADED       0x0603FB14         /* 0: all files asked for are here; -1 */
#define LOAD_STATE   0x0603DB9C         /* 0: no file is being loaded ... */
#define LOAD_QUEUE   0x0603E8CC         /* ... and so many wait */
#define VOICE        0x0600E1F0         /* 0 or more: what the disc speaks is over */
#define SCENE        0x060F4904         /* .w: 0 title and menus, 4 select, 8 fight */
#define PICKING      0x060F4920         /* -1 until the stage is chosen */
#define MOVIE        0x06010516
#define MOVIE_ASKED  0x060178EC
#define CLEAR_VDP2   0x06010662
#define RANDOM       0x060F4800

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
#define LS_WAIT_SPIN() PLAIN(LOADER)    /* a wait for pads is time to load */
#define IGR_HOME   0x26002800           /* past the cache */
#define IGR_LONGS  0x152
#define IGR_SEAL   0xFFFFFFA5UL
extern unsigned long igr_copy[];
void igr_move(unsigned long *to, const unsigned long *from);
#define LS_GUARD_PREP() igr_move((unsigned long *)IGR_HOME, igr_copy)
unsigned long game_call(unsigned long routine, int pushed);
#define PUSHED(a) game_call(a, 1)
#define PLAIN(a)  game_call(a, 0)
#include "lsnet.h"

static struct {
    unsigned char rx;                   /* the step reads the FIFO itself */
    unsigned short own;
    unsigned char idle;                 /* the files asked for when nothing was left to load, modulo 3 */
    unsigned long voice_run, voice_asks;
    unsigned short bupcfg[6];           /* this console's devices, from the BIOS */
} G;
#define RX (*(volatile unsigned char *)&G.rx)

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

static unsigned long ls_hash(void)
{
    return ls_fold(L(RANDOM) ^ L(0x060F4900) ^ L(0x0601A3D0) ^ L(0x0601A3E0) << 1);
}

/* Calls one of the program's routines (pushed: its caller puts pr on the stack for it); returns its r0. */
__asm__(".text\n .align 2\n .global _game_call\n_game_call:\n"
        " mov.l r8,@-r15\n mov.l r9,@-r15\n mov.l r10,@-r15\n mov.l r11,@-r15\n mov.l r12,@-r15\n mov.l r13,@-r15\n"
        " mov.l r14,@-r15\n sts.l pr,@-r15\n stc.l gbr,@-r15\n sts.l mach,@-r15\n sts.l macl,@-r15\n"
        " tst r5,r5\n bt 1f\n jsr @r4\n sts.l pr,@-r15\n bra 2f\n nop\n"
        "1: jsr @r4\n nop\n"
        "2: lds.l @r15+,macl\n lds.l @r15+,mach\n ldc.l @r15+,gbr\n lds.l @r15+,pr\n mov.l @r15+,r14\n"
        " mov.l @r15+,r13\n mov.l @r15+,r12\n mov.l @r15+,r11\n mov.l @r15+,r10\n mov.l @r15+,r9\n rts\n mov.l @r15+,r8\n");

/* What this console's own drive has done goes up in the pad's low 3 bits: 1, + 1 the voice from the disc is over, + 2 x the count
   of files asked for (modulo 3) when all were here. 0: nobody there. */
unsigned long asked;

static unsigned short drive_bits(void)
{
    if (!L(LOAD_STATE) && !L(LOAD_QUEUE))
        G.idle = asked % 3;
    return 1 + ((long)PLAIN(VOICE) >= 0) + 2 * G.idle;
}

static int all_say(unsigned short mask, unsigned short what)    /* in this step's pads: S.run is the next one's already */
{
    int i;

    for (i = 0; i < PLAYERS; i++) {
        unsigned short b = S.q[(S.run - 1) % LS_QN][i];

        if (b != LS_PAD_ABSENT && b != LS_PAD_SYNC && (b & 7) && (((b & 7) - 1) & mask) != what)
            return 0;
    }
    return 1;
}

static unsigned long held(int seat)
{
    unsigned short b = ls_pad_of(seat);

    return b == LS_PAD_ABSENT || b == LS_PAD_SYNC || (b & LS_LEAVE) == LS_LEAVE ? 0 : b & 0xFFF8;   /* the game's own reset */
}

/* In place of the loop's pad read (pr is on the stack for it): a session's step. */
void step_pads(void)
{
    unsigned long sr;

    if (S.seats) {
        if (!S.armed)
            ls_arm();
        S.local = G.own | drive_bits();
        RX = 1;
        ls_next();
        RX = 0;
        LS_SNAP();
        sr = ls_mask_irq();             /* the next field's own pads come to the same place */
        L(PADS) = held(0);
        L(PADS + 4) = held(1);
        PUSHED(COOK_PADS);
        ls_unmask_irq(sr);
        S.run++;
    } else {
        PUSHED(COOK_PADS);
    }
}
void hook_pads(void);
__asm__(".text\n .align 2\n .global _hook_pads\n_hook_pads:\n mov.l 1f,r0\n jsr @r0\n nop\n lds.l @r15+,pr\n rts\n nop\n .align 2\n"
        "1: .long _step_pads\n");

/* In place of the V-BLANK-OUT handler. */
void hook_vblank_out(void)
{
    PLAIN(VBLANK_OUT);
    if (!S.seats)
        return;
    G.own = (unsigned short)(L(PORTS) ? L(PADS) : L(PADS + 4)) & 0xFFF8;
    if ((G.own & 0x3000) == 0x3000)     /* U and D together: never a pad the helper reserves */
        G.own &= ~0x2000;
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !RX) {
        ls_rx();
        ls_keepalive();
    }
}

/* In place of LOADED, for the arcade program's tasks: they ask once a step, and this console's drive must not decide at which
   step the answer changes. While somebody still picks, it changes when every seat has the files; else what is left loads right here. */
long all_loaded(void)
{
    long r;

    if (S.armed && W(SCENE) == 4 && B(PICKING) == 0xFF && !all_say(6, 2 * (asked % 3)))
        return -1;
    while ((r = PLAIN(LOADED)) == -1 && S.seats)
        PLAIN(LOADER);
    return r;
}

/* In place of VOICE, asked once a step: over when every seat says so, not before this step's pads can be newer than its start. */
long voice_over(void)
{
    if (!S.armed)
        return PLAIN(VOICE);
    if (S.run != G.voice_run + 1)
        G.voice_asks = 0;
    G.voice_run = S.run;
    return ++G.voice_asks > LS_QN && all_say(1, 1) ? 0 : -1;
}

/* Both keep r1-r7. The request of a file is counted. */
void hook_loaded(void), hook_voice(void), hook_request(void);
__asm__(".text\n .align 2\n .global _hook_loaded,_hook_voice,_hook_request\n"
        "_hook_voice:\n mov.l 2f,r0\n bra 3f\n sts.l pr,@-r15\n"
        "_hook_loaded:\n mov.l 1f,r0\n sts.l pr,@-r15\n"
        "3: mov.l r1,@-r15\n mov.l r2,@-r15\n mov.l r3,@-r15\n mov.l r4,@-r15\n mov.l r5,@-r15\n mov.l r6,@-r15\n"
        " jsr @r0\n mov.l r7,@-r15\n mov.l @r15+,r7\n mov.l @r15+,r6\n mov.l @r15+,r5\n mov.l @r15+,r4\n"
        " mov.l @r15+,r3\n mov.l @r15+,r2\n mov.l @r15+,r1\n lds.l @r15+,pr\n rts\n nop\n"
        "_hook_request:\n mov.l r1,@-r15\n mov.l 4f,r1\n mov.l @r1,r0\n add #1,r0\n mov.l r0,@r1\n mov.l 5f,r0\n"
        " jmp @r0\n mov.l @r15+,r1\n"
        " .align 2\n1: .long _all_loaded\n2: .long _voice_over\n4: .long _asked\n5: .long 0x0603DB30\n");

/* In place of the movie player inside the game: on as after the movie. */
void hook_movie(void)
{
    if (S.seats) {
        L(MOVIE_ASKED) = 0;
        PUSHED(CLEAR_VDP2);
    } else {
        PUSHED(MOVIE);
    }
}
void hook_movie_(void);
__asm__(".text\n .align 2\n .global _hook_movie_\n_hook_movie_:\n mov.l 1f,r0\n jsr @r0\n nop\n lds.l @r15+,pr\n rts\n nop\n .align 2\n"
        "1: .long _hook_movie\n");

static const unsigned long kinds[PLAYERS] = {2, 2}, ports[PLAYERS] = {1, 1};    /* a port with no pad pauses the game */
/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
#define LS_SAVE_AT   0x06009000
#define LS_SAVE_MAX  0x01E0
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)
#define LS_BUP_VERIFY
#include "bupfake.h"

extern unsigned long bss_start[], bss_end[];

/* In place of SYS.BIN's jump to its start, MM.BIN in RAM: hook_boot kept the mailbox at KEPT. */
void hook_main(void)
{
    unsigned long *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    if (ls_take_seed(L(KEPT + 4))) {
        L(0x06002D30) = (unsigned long)kinds;       /* the system calls for KINDS and PORTS */
        L(0x06002D3C) = (unsigned long)ports;
        igr_move(igr_copy, (const unsigned long *)(KEPT + 8));
    }
    hook_bup_tbl = BIOS_BUP_TBL;
    LS_SAVE->magic = 0;
    if (S.seats) {
        LS_SAVE->magic = LS_SAVE_MAGIC;
        LS_SAVE->len = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
    }
    L(KEPT + 4) = 0;
    LS_JMP(SYS_ENTRY);
}

/* In place of the IP's jump to 00LOAD.BIN: no opening in a session. */
__attribute__((section(".boot"))) void hook_boot(void)
{
    int i;

    L(KEPT) = MAILBOX[0];
    L(KEPT + 4) = MAILBOX[1];
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < IGR_LONGS; i++)
        L(KEPT + 8 + 4 * i) = L(IGR_HOME + 4 * i);
    if (L(KEPT + 4) >> 16 == LS_MAGIC)
        L(FIRST_MOVIE) = 0xA0040009;    /* bra 0x060F0010; nop */
    __asm__ volatile("mov #1,r0\n\tjmp @%0\n\tnop" : : "r"(FIRST_ENTRY) : "r0");
    __builtin_unreachable();
}
