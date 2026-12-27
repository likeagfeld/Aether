/* Elevator Action Returns (Japan) V1.002: 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06004000)
#define PADS       ((long (*)(unsigned long *, unsigned long *))0x0606F850)     /* SBL PER_GetPer: the pads' data, the ports, 0 done */
#define VBLANK_IN  ((void (*)(void))0x060082A0)
#define OPEN       ((long (*)(const char *, unsigned long, unsigned long))0x060504CC)      /* a file, read in the background */
#define SAVE_READ  ((long (*)(void))0x06050718)
#define SAVE_WRITE ((long (*)(void))0x060507B0)

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FILES      0x0609EAAC           /* .l: files asked for or on their way */
#define STOP       0x0609EAB4           /* .b: 1 closes them */
#define DRIVE      0x060C98FC           /* .b: the drive's state, read once a step */
#define SEEKS      4
#define RANDOM     0x060A5860           /* .l */
#define TASKS      0x060A53B0           /* .l: a bit for each of the game's tasks */
#define MODE       0x0609FD04           /* .w: 3 the first Elevator Action */
#define IN_GAME    0x0609FD08           /* .b: 0xFF from GAME START to the title */
#define MISSION    0x060A10F0           /* .w */
#define PLAYS      0x060A10DC
#define PLAYER1    0x060B05F8
#define PLAYER2    0x060B0EA0
#define OLD_STATE  0x060C5FD0           /* the first Elevator Action's */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_EARLY_WAIT                   /* hook_vsync waits before the step */
#ifdef HARNESS
#define LS_MB      0x260FFE60
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x060FFE60;
#endif
#define LS_DROP_RESETS                  /* a lost call: back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

#define TEXT2 __attribute__((section(".text2"), noinline))
#define NOT_YET 7                       /* a pad's low bits while the drive is asked: the number that is done here (1-6), or this */
#define GONE    120                     /* steps without either: that player has left */
enum { FILE_READ = 1, SEEK = 2 };

static struct {
    unsigned char ports[4], pads[PLAYERS][4];   /* what the game's own pad code reads: two plain pads, one a port */
    unsigned short bupcfg[6];
    unsigned short own;                 /* this console's pad */
    unsigned char rx, hold;             /* rx: the step reads the FIFO itself; hold: no pads and no leave in the vblank */
    unsigned char seq, busy, quiet[PLAYERS];
    unsigned char back[PLAYERS];        /* X+Y+Z+Start: 1 the game sees A+B+C, 2 START as well */
    unsigned char quietly;              /* fields since the last step */
    unsigned char loading, seek, stereo;        /* the game asks these in a session (SESSION) */
    unsigned long fields, still, began;
} G;
unsigned long vblank_stack[128];

static unsigned long ls_hash(void)
{
    static const unsigned long at[] = { PLAYS, PLAYER1, PLAYER1 + 0x20, PLAYER2, PLAYER2 + 0x20, OLD_STATE };
    unsigned long v = L(RANDOM) ^ L(TASKS);
    unsigned i, j;

    for (i = 0; i < sizeof at / sizeof *at; i++)
        for (j = 0; j < 0x20; j += 4)
            v = (v << 1 | v >> 31) + L(at[i] + j);
    return ls_fold(v);
}

/* This console's first pad -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short own(const unsigned char *p, const unsigned char *ports)
{
    unsigned short v;
    int n = ports[1] + ports[3];        /* a port's kind is F0 with a pad straight in it, too */

    for (; n > 0; n--, p += 4)
        if (p[0] == 0 || (p[0] & 0xF0) == 0x10) {
            v = (unsigned short)~(p[2] << 8 | p[3]) & 0xFFF8;
            if ((v & 0x3000) == 0x3000) /* U and D together: never a pad the helper reserves */
                v &= ~0x2000;
            return v;
        }
    return 0;
}

static TEXT2 void look(void)
{
    unsigned long data, ports;

    if (!PADS(&data, &ports))
        G.own = own((const unsigned char *)data, (const unsigned char *)ports);
}

/* The vblank-in handler. While the step waits for the others, and in a read that stands still, nobody else asks for the pads. */
TEXT2 void vblank(void)
{
    unsigned int *v;

    VBLANK_IN();
    G.fields++;
    if (!S.seats)
        return;
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
    if (G.still != S.run) {
        G.still = S.run;
        G.quietly = 0;
    } else if (++G.quietly > 60)
        G.quietly = 61;
    if (*(volatile unsigned char *)&G.hold)
        return;
    if (*(volatile unsigned char *)&G.rx || G.quietly > 4)
        look();
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    v = G.quietly > 60 && S.armed ? ls_stuck() : 0;
    if (v) {                            /* no pc, sr and pr here: the tasks, what is waited for, the mission */
        v[0] = (unsigned int)L(TASKS);
        v[1] = G.busy << 16 | G.seq << 8 | B(DRIVE);
        v[2] = (unsigned int)L(FILES);
        v[3] = (unsigned int)L(MISSION);
    }
}

/* The drive is asked for something, at the same step everywhere: the game goes on at the step whose pads all say it is done. */
static TEXT2 void begun(int what)
{
    if (!G.busy || G.began != S.run) {
        G.seq = G.seq >= 6 ? 1 : G.seq + 1;
        G.quiet[0] = G.quiet[1] = 0;
        G.began = S.run;
    }
    G.busy |= what;
}

/* One file of a list: the call for a read in the background. */
TEXT2 long hook_open(const char *name, unsigned long size, unsigned long to)
{
    long r = OPEN(name, size, to);

    if (S.seats) {
        G.loading = 1;
        begun(FILE_READ);
    }
    return r;
}

/* Start on the title: what is on its way is not wanted any more. */
TEXT2 void hook_stop(void)
{
    B(STOP) = 1;
    G.loading = 0;
    G.busy &= ~FILE_READ;
}

/* A session's: from hook_yield, a task waits while the drive seeks. */
TEXT2 void seeks(void)
{
    if (!(G.busy & SEEK))
        begun(SEEK);
}

static void gate(void)
{
    int i, all = 1;
    unsigned v;

    G.seek = SEEKS;                     /* at rest, too: a wait lasts one step at least */
    if (!G.busy)
        return;
    for (i = 0; i < S.seats; i++) {
        v = ls_pad_of(i) >= LS_PAD_ABSENT ? 0 : ls_pad_of(i) & 7;
        if (v == G.seq || G.quiet[i] >= GONE)
            continue;
        G.quiet[i] = v ? 0 : G.quiet[i] + 1;
        all = 0;
    }
    if (!all)
        return;
    if (G.busy & SEEK)
        G.seek = 0;
    G.busy = 0;
    G.loading = 0;
}

/* This console's pad for the step to come, and its answer while the drive is asked. */
static void sample(void)
{
    S.local = G.own;
    if (G.busy)
        S.local |= (G.busy & FILE_READ && L(FILES)) || (G.busy & SEEK && B(DRIVE) == SEEKS) ? NOT_YET : G.seq;
}

/* A player's pad as the game sees it. A+B+C+Start is ours; X+Y+Z+Start is the game's own way back to its title (Start with A, B
   and C held). On the title it would leave the disc: nothing there. */
static unsigned short seen(int i)
{
    unsigned short b = ls_pad_of(i);

    if (b >= LS_PAD_ABSENT || (b & LS_LEAVE) == LS_LEAVE)
        b = 0;
    if ((b & LS_XYZS) != LS_XYZS)
        G.back[i] = 0;
    else if (B(IN_GAME) != 0xFF && W(MODE) != 3)
        b = 0;
    else if (!G.back[i]++)
        b = 0x0700;
    else {
        G.back[i] = 2;
        b = 0x0F00;
    }
    return b;
}

/* Before the main loop waits for its vblank: the picture's scroll and colours are written right after it, so a late step is
   waited for here. */
void late(void)
{
    unsigned long now;

    if (!S.seats || !S.armed)
        return;
    *(volatile unsigned char *)&G.rx = 1;
    now = L(&G.fields);
    do
        ls_rx();
    while (!ls_have() && L(&G.fields) == now);
    if (!ls_have()) {
        sample();
        ls_wait();
    }
    *(volatile unsigned char *)&G.rx = 0;
}

/* In place of the main loop's PER_GetPer, once a pass: a session's step. */
long hook_pads(unsigned long *data, unsigned long *ports)
{
    unsigned long now;
    unsigned short b;
    int i;

    if (!S.seats)
        return PADS(data, ports);
    *(volatile unsigned char *)&G.hold = 1;
    look();
    *(volatile unsigned char *)&G.hold = 0;
    if (!S.armed)
        ls_arm();
    sample();
    now = L(&G.fields);
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    gate();
    for (i = 0; i < PLAYERS; i++) {
        b = seen(i);
        G.pads[i][0] = 0;
        G.pads[i][1] = 2;
        G.pads[i][2] = (unsigned char)(~b >> 8);
        G.pads[i][3] = (unsigned char)(~b | 7);
    }
    G.ports[1] = G.ports[3] = 1;
    *data = (unsigned long)G.pads;
    *ports = (unsigned long)G.ports;
#ifdef HARNESS
    LS_MBP[0x158] = G.busy;             /* rig/lsharness.py: a file is on its way */
#endif
    LS_SNAP();
    S.run++;
    if (L(&G.fields) != now)            /* the first step: the scroll registers are written in a vblank */
        for (now = L(&G.fields); L(&G.fields) == now; )
            ;
    return 0;
}

__asm__(".section .text2,\"ax\"\n .align 2\n"
        /* the handler on a stack of its own: a task of the game has 0x400 bytes */
        ".global _hook_vblank\n"
        "_hook_vblank: mov.l r14,@-r15\n sts.l pr,@-r15\n mov r15,r14\n mov.l 1f,r15\n mov.l 2f,r0\n jsr @r0\n nop\n"
        "  mov r14,r15\n lds.l @r15+,pr\n rts\n mov.l @r15+,r14\n"
        "  .align 2\n1: .long _vblank_stack+512\n2: .long _vblank\n"
        /* in place of the main loop's wait for the vblank */
        ".global _hook_vsync\n"
        "_hook_vsync: sts.l pr,@-r15\n mov.l 1f,r0\n jsr @r0\n nop\n lds.l @r15+,pr\n mov.l 2f,r0\n jmp @r0\n nop\n"
        "  .align 2\n1: .long _late\n2: .long 0x0600841C\n"
        /* a task's yield in the places that wait for a seek: every register is the task's own */
        ".global _hook_yield\n"
        "_hook_yield: sts.l pr,@-r15\n mov.l r0,@-r15\n mov.l r1,@-r15\n mov.l r2,@-r15\n mov.l r3,@-r15\n mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n mov.l r6,@-r15\n mov.l r7,@-r15\n mov.l 1f,r0\n jsr @r0\n nop\n"
        "  mov.l @r15+,r7\n mov.l @r15+,r6\n mov.l @r15+,r5\n mov.l @r15+,r4\n mov.l @r15+,r3\n mov.l @r15+,r2\n"
        "  mov.l @r15+,r1\n mov.l @r15+,r0\n lds.l @r15+,pr\n mov.l 2f,r13\n jmp @r13\n nop\n"
        "  .align 2\n1: .long _seeks\n2: .long 0x06008CBC\n");

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
static unsigned long save_at[(44 + 0xFC) / 4];
#define LS_SAVE_AT   save_at
#define LS_SAVE_MAX  0x00FC
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".section .text2,\"ax\"\n .align 2\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

unsigned long hook_bup_tbl;

/* BUP_Init: in a session the game sees the built-in device alone, whatever this console has. */
static TEXT2 void hook_bup_init(long lib, long work, long cfg)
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

/* The game's own calls round a save talk to the SMPC, and a write must not be cut short: the vblank keeps off meanwhile. */
TEXT2 long hook_save_read(void)
{
    long r;

    *(volatile unsigned char *)&G.hold = 1;
    r = SAVE_READ();
    *(volatile unsigned char *)&G.hold = 0;
    return r;
}

TEXT2 long hook_save_write(void)
{
    long r;

    *(volatile unsigned char *)&G.hold = 1;
    r = SAVE_WRITE();
    *(volatile unsigned char *)&G.hold = 0;
    return r;
}

extern unsigned long bss_start[], bss_end[], body_lma[], text2[], text2_end[], hook_end[];
void hook_yield(void);

#define BOOT __attribute__((section(".boot"), noinline))

static BOOT void clear(unsigned long a, unsigned long end)
{
    for (; a < end; a += 4)
        L(a) = 0;
}

static const struct { unsigned long at, ours; } SESSION[] = {
    { 0x06004A4C, (unsigned long)&G.loading }, { 0x06004EB8, (unsigned long)&G.loading }, { 0x06017704, (unsigned long)&G.loading },
    { 0x06018280, (unsigned long)&G.loading }, { 0x06018F00, (unsigned long)&G.loading }, { 0x060192C8, (unsigned long)&G.loading },
    { 0x06029408, (unsigned long)&G.loading },
    { 0x06027928, (unsigned long)&G.seek }, { 0x06028DA0, (unsigned long)&G.seek }, { 0x06028DEC, (unsigned long)&G.seek },
    { 0x0602792C, (unsigned long)hook_yield }, { 0x06028D9C, (unsigned long)hook_yield }, { 0x06028DE8, (unsigned long)hook_yield },
    { 0x06050E74, (unsigned long)&G.stereo },
};

/* In place of the IP's jump to the program. Its place is a mission's map later. Nothing of .text2 is there before the copy. */
BOOT void hook_boot(void)
{
    unsigned long *s = body_lma, *d = text2;
    unsigned i;

    while (d < text2_end)
        *d++ = *s++;
    clear((unsigned long)bss_start, (unsigned long)bss_end);
    if (ls_take_seed(MAILBOX[1])) {
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        else
            LS_SAVE->magic = LS_SAVE_MAGIC;
        clear(0x060F0CD4, 0x060F1200);
        clear((unsigned long)hook_end, 0x060FFE58);
        clear(0x00200000, 0x00300000);
        for (i = 0; i < sizeof SESSION / sizeof *SESSION; i++)
            L(SESSION[i].at) = SESSION[i].ours;
        L(RANDOM) = MAILBOX[0];
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
