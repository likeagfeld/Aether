/* Manx TT SuperBike (USA): 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06010000)
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FN(a) ((long (*)())(a))

#define READ_PADS  0x060472BC           /* every step: the ports' records into PADS */
#define VBLANK_OUT 0x06046D70           /* every picture: SMPC's data into the ports' records */
#define PORTS      0x06088AB4           /* .l: its two ports, 8 bytes each: status, pads, .w, .l the pads (8 bytes: id, data, analog) */
#define PADS       0x06089B90           /* 12 of 24 bytes: held, X, Y, R, L */
#define PAD_KIND   0x06080B38           /* 12 .l: 0 a digital pad, 6 a 3D pad, 8FFF none */
#define PAD_COUNT  0x06085E5C           /* .l */
#define PAD_THERE  0x060892D8           /* .l */
#define STEPS      0x0606FFD4           /* .l */
#define FIELDS     0x0606FFD8           /* .l: vblanks */
#define PACE       0x0607169E           /* .w: vblanks a step takes at least */
#define MODE       0x0607FD44           /* .b: 0 arcade, 1 Saturn, 2 time trial, 3 two players */
#define VIEWS      0x0606F2B8           /* .l: how many players, and views */
#define COURSE     0x06089510           /* .b: 1 the TT course, 2 mirrored */
#define PLACE_SHOWN 0x0607C540   /* for a player: steps left in which his place is drawn, 30 when it changes */
#define RIDERS     0x0606F39C           /* 76 bytes each: x, y, z, the turn ... */
#define STATE      0x06088A74           /* .l: the race's; 6 and 7 its end */
#define RACE       0x06088C74           /* the race task's own memory: 0x0C, 0x10, 0x14 its viewports, 0x134 its sprites */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS    2
#define T2 __attribute__((section(".more")))    /* on the disc in the program, copied to 0x06004000 (hook_boot) */
#define LS_SEATS   PLAYERS
#define LS_PADW    4
#define LS_READ2                        /* says LS_CAP_READ2: hook_vblank reads the FIFO at every one (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x2600F000
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x0600F000;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#define LS_PLACE
#define LS_SENDS_SYNC                   /* a console whose movie is over says so with LS_PAD_SYNC */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

#include "pads.h"

static struct {
    unsigned long seed, own, pad[PLAYERS];
    unsigned char view;                 /* this race shows one player, full screen */
    unsigned short bupcfg[6];
    unsigned char rx, seat;             /* rx: the step reads the FIFO itself */
    unsigned char over, all;            /* our movie is over; everybody's is */
    unsigned long still;                /* the run from which the next movie can be over */
} G;

/* What the game counts time by where it isn't the picture's own business (mkmanx.py): in a session, by steps. */
volatile unsigned long hook_fields;

static unsigned long ls_hash(void)
{
    const unsigned long *r = (const unsigned long *)RIDERS;
    unsigned long v = L(0x0606FFDC) + L(STEPS);     /* the random number */
    int i;

    for (i = 0; i < 2 * 19; i++)
        v = (v << 1 | v >> 31) ^ r[i];
    return ls_fold(v);
}

/* What the drawing and a race's set-up read in place of VIEWS and MODE (mkmanx.py). */
volatile unsigned long hook_views;
volatile unsigned char hook_mode;
/* The text plane's picture and its parts: HUD_2's, or HUD_1's for one player's screen. */
char hook_vri[44], hook_rbh[44];

T2 static void name(char *to, const char *from)
{
    while ((*to++ = *from++))
        ;
}

T2 static void follow(void)
{
    hook_views = G.view ? 1 : L(VIEWS);
    hook_mode = G.view ? 1 : B(MODE);
}

/* A race's set-up once it knows its players (in place of 0x060195A0). It asks VIEWS itself for the course's art: one player's,
   up to hook_art or hook_rect. */
T2 long hook_setup(void)
{
    G.view = S.seats && L(VIEWS) == 2;
    follow();
    name(hook_vri, (const char *)(G.view ? 0x06027304 : 0x06027474));
    name(hook_rbh, (const char *)(G.view ? 0x0602732C : 0x0602749C));
    if (G.view)
        L(VIEWS) = 1;
    return FN(0x060195A0)();
}

T2 long hook_art(long views, long task)
{
    if (G.view)
        views = L(VIEWS) = 2;
    return FN(0x060274C4)(views, task);
}

T2 long hook_rect(long to, long x, long y, long w, long h)
{
    if (G.view)
        L(VIEWS) = 2;
    return FN(0x060412E8)(to, x, y, w, h);
}

/* The set-up for two views, each of them given the whole screen as one player's has it: what a player's pass finds in view is
   part of the game. */
T2 long hook_half(long to, long x, long y, long w, long h)
{
    if (G.view)
        y = 0, h = 240;
    return FN(0x060412E8)(to, x, y, w, h);
}

T2 long hook_port(long layer, long rect, long depth, long first, long flag)
{
    if (G.view)
        depth = 2000, first = 1000;
    return FN(0x06040C28)(layer, rect, depth, first, flag);
}

T2 long hook_centre(long vp, long x, long y)
{
    return FN(0x06040E24)(vp, x, G.view ? 120 : y);
}

T2 long hook_lens(long vp, long task, long wide)
{
    return FN(0x0604D660)(vp, task, G.view ? 232 : wide);
}

T2 long hook_near(long l, long t, long r, long b)
{
    if (G.view) {
        l = t = -0x19B;
        r = b = 0x19B;
    }
    return FN(0x06046070)(l, t, r, b);
}

T2 long hook_far(long l, long t, long r, long b)
{
    if (G.view) {
        t = -128;
        b = 128;
    }
    return FN(0x06046094)(l, t, r, b);
}

/* HUD_1's "1/8" ends in a picture of its own, at column 6, rows 5 and 6 of the text plane: a 2 in its place, two bits a dot,
   lines 42 to 54 of the screen. */
T2 static void of_two(void)
{
    static const unsigned short two[14] = {0x1554, 0x6AA9, 0x6969, 0x6969, 0x5569, 0x01A9, 0x06A4, 0x1A90, 0x6A40, 0x6955,
                                              0x6AA9, 0x6AA9, 0x5555, 0};
    static const unsigned char ink[4] = {0, 0x2B, 0x28, 0x28};
    unsigned long at;
    unsigned short row, pair;
    int y, x;

    for (y = 0; y < 14; y++) {
        at = 0x25E00000 + (0x1000 | (W(0x25E30000 + 128 * ((y + 42) >> 3) + 12) & 0x0FFF)) * 32 + ((y + 42) & 7) * 8;
        for (row = two[y], x = 0; x < 8; x += 2, row <<= 4) {
            pair = ink[row >> 14] << 8 | ink[row >> 12 & 3];
            W(at + x) = pair;
        }
    }
}

/* The set-up goes on for both kinds: no window over the ground's two halves. */
T2 long hook_open(long a)
{
    if (G.view) {
        of_two();
        L(0x06057DB4) = 1;
        W(0x06071244 + 0xD6) = 0;
    }
    return FN(0x06043EFC)(a);
}

T2 static int shown(long i)
{
    return G.view ? G.seat : i;
}

T2 long hook_look(long i)       /* a player's camera record */
{
    return FN(0x0602D218)(shown(i));
}

T2 long hook_speed(long i)
{
    return FN(0x06033030)(shown(i));
}

T2 long hook_gear(long i)
{
    return FN(0x06033000)(shown(i));
}

/* A model for the screen (0x06045E58): none while the other player's pass runs, which only the first processor does. */
volatile unsigned long hook_quiet;
__asm__(".text\n.global _hook_model\n_hook_model:\n  mov.l 1f,r0\n  mov.l @r0,r0\n  tst r0,r0\n  bf 9f\n  mov.l r8,@-r15\n"
        "  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n  sts.l pr,@-r15\n  mov.l 2f,r0\n  jmp @r0\n  mov r4,r10\n"
        "9: rts\n  nop\n  .align 2\n1: .long _hook_quiet\n2: .long 0x06045E64\n");

/* A player's pass over the race's things (0x06037D08) also moves them: what he rides into flies off, by random numbers. So every
   console runs both players' passes, in their order, and draws its own player's. The road, the game's second processor draws
   for view 1 of its two alone (tst r11,r11 at ROAD_BY): for ours, whichever it is. */
#define ROAD_BY 0x06038FA2
T2 static long pass(long vp, long node, int who)
{
    long task = L(node + 20);
    unsigned short was = G.view ? 0x0018 : 0x2BB8;      /* sett */

    if (W(ROAD_BY) != was) {
        W(ROAD_BY) = was;
        L((ROAD_BY - 2) | 0x40000000) = 0;              /* out of the cache */
    }
    if (!G.view)
        return FN(who ? 0x06023F08 : 0x06023E84)(vp, node);
    if (who != G.seat) {
        FN(0x0602EC74)(RIDERS + 76 * who, 0x0607CA60 + 0x178 * who);    /* where on the course: the road's first step */
        hook_quiet = 1;
        FN(0x06037D08)(vp, who);
        hook_quiet = 0;
        return 0;
    }
    FN(0x06038D84)(vp, L(task + 0xEC), who);
    FN(0x0602A6CC)(vp, task, who);
    FN(0x06037D08)(vp, who);
    return FN(0x06023BC0)(vp, task);
}

T2 long hook_first(long vp, long node)
{
    return pass(vp, node, 0);
}

T2 long hook_second(long vp, long node)
{
    return pass(vp, node, 1);
}

T2 static void sprite(long vp, long which, long x, long y, long flip)
{
    FN(0x06043620)(vp, L(L(RACE + 0x134) + 4 * which), x, y, 0, flip);
}

/* The needle, the map and who won, for one screen (in place of 0x06023FC0). */
T2 long hook_dials(long vp, long node)
{
    const long *r = (const long *)RIDERS;
    int i, c = B(COURSE);

    if (!G.view)
        return FN(0x06023FC0)(vp, node);
    FN(0x06028608)(vp, 287, 205, 27, FN(0x06033018)(G.seat));
    if (L(STATE) == 6 || L(STATE) == 7)
        sprite(vp, (B(RIDERS + 0x3E) < B(RIDERS + 76 + 0x3E)) == !G.seat ? 23 : 24, 176, 120, 0);
    if (B(0x0606EDF0)) {
        for (i = 0; i < PLAYERS; i++, r += 19)
            sprite(vp, 6 + i, 285 + FN(0x06059700)(r[0], 0xF7), 84 - FN(0x06059700)(r[2], 0xF7), 0);
        sprite(vp, c & 1, 285, 84, c & 2 ? 16 : 0);
    }
    return 0;
}

/* A text for the screen (0x06014C30): ours alone, and none that a race for two has not. */
T2 long hook_text(long queue, long what, long value, long who, long how, long whose)
{
    if (G.view) {
        if (what == 0x06028834)
            who = whose == G.seat ? who : -1;
        else if (what == 0x060289A0 || what == 0x06028F18 || what == 0x06028BB8)
            who = who == G.seat ? 0 : -1;
        else if (what == 0x06028FDC && !value && !L(0x0607C50C + 4 * G.seat))
            who = -1;
        else if (what == 0x0602876C || what == 0x06028A20 || what == 0x06028B08)
            who = -1;
        if (who < 0)
            return 0;
    }
    return FN(0x06014C30)(queue, what, value, who, how, whose);
}

/* A movie plays at its own drive's speed. It ends 20 pictures before its last (0x0603DFD6), or by a message to its task that no
   more come (0x0603EBA8, sent at every step from then on): both wait until all players' movies are that far. */
T2 static int over(void)
{
    if (!S.seats)
        return 1;
    G.over = 2;
    if (!G.all)
        return 0;
    G.over = G.all = 0;
    G.still = S.run + 120;
    return 1;
}

T2 long hook_over(long task, long what, long a, long b)
{
    return what != 9 || over() ? FN(0x0603FA90)(task, what, a, b) : 0;
}

T2 long hook_shown(long task, long what, long a, long b)
{
    long r = FN(0x0603FA90)(task, what, a, b), last;

    if (!S.seats || what != 0x40A)
        return r;
    last = FN(0x0603FA90)(task, 0x40B, 0, 0);
    if (r <= last - 20 && !G.all)
        return 0;
    return over() ? last : 0;
}

/* New options and records (0x060153F8): the Super Bikes are open. */
T2 void hook_fresh(void)
{
    FN(0x060153F8)();
    B(0x06089D98) = 1;
}

/* In place of VBLANK_OUT, in an interrupt: our own pad for the next step. */
void hook_vblank(void)
{
    const unsigned char *p;
    unsigned long own = 0;
    int i, n;

    FN(VBLANK_OUT)();
    if (!S.seats) {
        hook_fields = L(FIELDS);
        return;
    }
    for (i = 0; i < 2 && !own; i++) {
        p = (const unsigned char *)L(L(PORTS) + 8 * i + 4);
        for (n = B(L(PORTS) + 8 * i + 1); n-- && !own; p += 8)
            own = pack(p);
    }
    G.own = own;
    ls_leave_watch((own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
}

/* In place of READ_PADS, once in every pass of the game's one loop: a session's step. */
void hook_step(void)
{
    unsigned long v;
    int i, all = 1;

    follow();
    if (!S.seats) {
        FN(READ_PADS)();
        return;
    }
    if (!S.armed)
        ls_arm();
    *(volatile unsigned char *)&G.rx = 1;
    S.local = G.over ? LS_PAD_SYNC : G.own;
    if (G.over)
        G.over--;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if ((S.place == 1 || S.place == 2) && G.seat != S.place - 1) {
        G.seat = S.place - 1;
        if (G.view)
            L(PLACE_SHOWN + 4 * G.seat) = 30;
    }
    for (i = 0; i < 12; i++)
        L(PAD_KIND + 4 * i) = 0x8FFF;
    for (i = 0; i < PLAYERS; i++) {
        v = ls_pad_of(i);
        if (v >= LS_PAD_ABSENT)
            v = 0;
        else
            all = 0;
        if ((v & LS_ABCS) == LS_ABCS)   /* the leaving player's A+B+C+Start would reset every console's game */
            v &= ~LS_START;
        G.pad[i] = v;
        L(PAD_KIND + 4 * i) = unpack((volatile unsigned long *)(PADS + 24 * i), v);
    }
    L(PAD_COUNT) = L(PAD_THERE) = PLAYERS;
    G.all = all && S.run >= G.still;
    hook_fields += W(PACE);
    LS_SNAP();
    S.run++;
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06007000
#define LS_SAVE_MAX  0x1414
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#define LS_SAVE_ATTR T2
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

/* The four ghost riders' files (MANXTT_OG01 to 04) stay out of a session: never there, and written nowhere. */
T2 long hook_bup(long a, long b, long c, long d, long op)
{
    if (!LS_SAVE_ON() || op < LS_B_WRITE || op > LS_B_DIR || B(b + 8) != 'G')
        return ls_bup(a, b, c, d, op);
    return op == LS_B_DIR || op == LS_B_WRITE ? 0 : LS_BUP_NOT_FOUND;
}

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to hook_bup as a fifth argument. */
__asm__(".text\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _hook_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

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

extern unsigned long bss_start[], bss_end[], more[], more_end[];
#define MORE_AT ((const unsigned long *)0x06079190)     /* .more as loaded, in the program's debug texts (mkmanx.py) */

/* In place of the IP's end. */
void hook_boot(void)
{
    const unsigned long *from = MORE_AT;
    unsigned long *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    for (p = more; p < more_end; )
        *p++ = *from++;
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        LS_SAVE->len = LS_SAVE->own = 0;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        LS_SAVE->magic = LS_SAVE_MAGIC;
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
