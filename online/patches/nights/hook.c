/* NiGHTS into Dreams (USA): 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06004000)
#define BIOS_MASK  (*(void (**)(long, long))0x06000344)
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FN(a) ((void (*)())(a))

#define GBR        0x060FFC00           /* the game's variables */
#define VERSUS     (GBR + 60)           /* .b: NiGHTS against Reala, two views */
#define RANDOM     (GBR + 752)
#define PLAYER     0x060F3064           /* .l: player 1's record; player 2's 4 bytes on */
#define LOADING    0x06064FA4           /* .l: files still to come */
#define LOAD       0x06006EA0           /* one bit of that */
#define READ_PADS  0x06006304           /* both ports' SMPC data into the arrays below: 6 entries a port */
#define TAKE_PADS  0x060049B0           /* calls it, then the first two pads found become players 1 and 2 */
#define P_TYPE     0x060FF05C           /* .b: 3 a digital pad, 7 a 3D pad with triggers */
#define P_HELD     0x060FEF5E           /* .w: St A C B R L D U, above them L, R X Y Z */
#define P_PRESSED  0x060FEF76
#define P_X        0x060FF01E           /* .b */
#define P_Y        0x060FF02A
#define P_R        0x060FF042
#define P_L        0x060FF04E
#define LOAD_PICTURE (GBR + 34)         /* .b: a course loads */
#define RUN_LIST   0x0600D1F8           /* the objects of the list r2 names */
#define MOVIE      0x060B9800           /* PRGMOVIE: a pass of a movie's loop */
#define DIARIES    0x002FF628           /* 5 of 80 bytes; +64: 16 courses' grades, -1 before the first */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS    2
#define LS_SEATS   PLAYERS
#define LS_PADW    4
#define LS_READ2                        /* says LS_CAP_READ2: hook_pads reads the FIFO at every vblank (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26002800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06002800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#define LS_PLACE
#define LS_MOVIE
#define LS_SENDS_SYNC                   /* a console whose movie is over waits for the others' with LS_PAD_SYNC */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned long own, pad[PLAYERS];
    unsigned short bupcfg[6], pressed[PLAYERS];
    unsigned char rx, seat, step, alife;            /* rx: the step reads the FIFO itself */
    unsigned char movie, skip, half;                /* one plays; somebody pressed START in it */
    unsigned long fields, stepped, offered;         /* vblanks; the count at the movie's last run; the run whose pad went up, +1 */
} G;

static unsigned long ls_hash(void)
{
    unsigned long v = L(RANDOM), p;
    int i, j;

    for (i = 0; i < PLAYERS; i++) {
        p = L(PLAYER + 4 * i);
        if (p >> 16 == 0x060F && !(p & 3))
            for (j = 48; j < 60; j += 4)
                v = (v << 1 | v >> 31) ^ L(p + j);
    }
    return ls_fold(v);
}

/* The pad on the line (lsnet.h's LS_PADW 4) from the game's arrays, and back. */
static unsigned long pack(int i)
{
    unsigned long h = W(P_HELD + 2 * i), v;

    v = ((h & 0x0F) << 4 | (h >> 4 & 0x0F)) << 24 | (h >> 4 & 0xF0) << 16 | (h & 0x1000) << 7;
    if (B(P_TYPE + i) == 7)
        v |= (B(P_X + i) & 0xFC) << 8 | (B(P_Y + i) & 0xFC) | 1;
    return v;
}

static unsigned short held(unsigned long v)
{
    return (v >> 28 & 0x0F) | (v >> 20 & 0xF0) | (v >> 12 & 0x0F00) | (v >> 7 & 0x1000);
}

static void give_pads(void)
{
    unsigned long v;
    int i;

    for (i = 0; i < 12; i++)
        B(P_TYPE + i) = 0;
    for (i = 0; i < PLAYERS; i++) {
        v = G.pad[i];
        B(P_TYPE + i) = v & 1 ? 7 : 3;
        W(P_HELD + 2 * i) = held(v);
        W(P_PRESSED + 2 * i) = G.pressed[i] | (i ? 0 : G.skip);
        B(P_X + i) = v & 1 ? (v >> 8 & 0xFC) : 0x80;
        B(P_Y + i) = v & 1 ? (v & 0xFC) : 0x80;
        B(P_R + i) = v & 0x00800000 ? 0xFF : 0;
        B(P_L + i) = v & 0x00080000 ? 0xFF : 0;
    }
}

/* In place of READ_PADS, at every vblank and in the step: a session's game sees the step's pads. */
void hook_pads(void)
{
    int i;

    if (!*(volatile unsigned char *)&G.step) {
        G.fields++;
        FN(READ_PADS)();
        if (!S.seats)
            return;
        for (i = 0; i < 12 && !B(P_TYPE + i); i++)
            ;
        G.own = i < 12 ? pack(i) : 0;
        ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
        if (S.armed && !*(volatile unsigned char *)&G.rx)
            ls_rx();
    }
    give_pads();
}

/* Versus in a session: each console shows one player's view, full screen (NOTES.md, The view). The code's own values, then
   those for player 1's view and player 2's. */
struct site { unsigned long at; unsigned short was, view[2]; };
static const struct site sites[] = {
    {0x0601F0B2, 0xC43C, {0xE000, 0xE000}},     /* the clip area and the centre of one player's screen */
    {0x0601F206, 0xC43C, {0xE000, 0xE000}}, {0x0601F2C0, 0xC43C, {0xE000, 0xE000}},
    {0x06004776, 0xC43C, {0xE000, 0xE000}},     /* no second list */
    {0x0602F464, 0x8B03, {0x8903, 0x8B03}}, {0x0602F466, 0xC43C, {0xE000, 0xE000}},     /* the other view's pass draws nothing */
    {0x0602F1E4, 0x060D, {0x060D, 0x060B}}, {0x0602F1E6, 0xC000, {0xC000, 0x0000}},     /* ours goes into the first list */
    {0x0602F1EC, 0x060B, {0x060B, 0x060D}}, {0x0602F1EE, 0x0000, {0x0000, 0xC000}},
    {0x0602F5AE, 0xC43C, {0xE000, 0xE000}}, {0x0602F5B8, 0x890A, {0x8B0A, 0x890A}},     /* that pass hands no list over */
    {0x0601B3B8, 0x0018, {0x0200, 0x0200}}, {0x060426EC, 0x00CC, {0x0200, 0x0200}},     /* the one-player clock and dash bar: below the screen */
    {0x0601B6A0, 0xC46E, {0xE000, 0xE000}},     /* ... and its links are not drawn */
    {0x060C382C, 0xC43C, {0xE000, 0xE000}}, {0x060C39B8, 0xC43C, {0xE000, 0xE000}},     /* PRG4M: the floor and the sky */
    {0x060C3A10, 0xC43C, {0xE000, 0xE000}}, {0x060C3B66, 0xC43C, {0xE000, 0xE000}},
    {0x060C37E6, 0x8911, {0x8911, 0x8B11}},
};
volatile unsigned long hook_purge;

static void show_view(void)
{
    const struct site *s;
    int v = B(VERSUS) ? G.seat + 1 : 0, changed = 0;
    unsigned short x;

    for (s = sites; s < sites + sizeof(sites) / sizeof(*s); s++) {
        x = W(s->at);
        if (x != s->was && x != s->view[0] && x != s->view[1])
            continue;                   /* PRG4M is not there */
        if (x != (v ? s->view[v - 1] : s->was)) {
            W(s->at) = v ? s->view[v - 1] : s->was;
            changed = 1;
        }
    }
    if (changed) {
        *(volatile unsigned long *)((unsigned long)&hook_purge | 0x20000000) = 1;
        B(0xFFFFFE92) |= 0x10;
    }
}
/* The second processor's first job of every frame (0x0601F124): its cache is purged first when the code has changed. */
__asm__(".text\n.global _hook_second\n_hook_second:\n  mov.l 1f,r0\n  mov.l @r0,r2\n  tst r2,r2\n  bt 2f\n  mov #0,r2\n"
        "  mov.l r2,@r0\n  mov.l 3f,r2\n  mov.b @r2,r0\n  or #16,r0\n  mov.b r0,@r2\n  nop\n  nop\n  nop\n  nop\n"
        "2: mov.l 4f,r0\n  jmp @r0\n  nop\n  .align 2\n1: .long _hook_purge+0x20000000\n3: .long 0xFFFFFE92\n4: .long 0x0601F124\n");

/* Two courses unpack moving pictures into 6 KB at 0x06002000, and their files name the address: they are unpacked into the
   backup library's work memory instead (mknights.py), and what is sent on from there (0x060045BC, r4 the source) is found there. */
__asm__(".text\n.global _hook_dma\n_hook_dma:\n  mov.l 1f,r0\n  add r4,r0\n  shlr8 r0\n  shlr2 r0\n  shlr2 r0\n  shlr r0\n"
        "  tst r0,r0\n  bf 9f\n  mov.l 2f,r0\n  add r0,r4\n9: mov.l 3f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n1: .long -0x06002000\n2: .long 0x06063500-0x06002000\n3: .long 0x060045BC\n");

/* A run's pads for the game; whether every console says its movie is over. */
static int take(void)
{
    unsigned long v;
    int i, over = 1;

    if (S.place == 1 || S.place == 2)
        G.seat = S.place - 1;
    for (i = 0; i < PLAYERS; i++) {
        v = ls_pad_of(i);
        if (v < LS_PAD_ABSENT)
            over = 0;
        else
            v = 0;
        if ((v & LS_ABCS) == LS_ABCS)   /* the leaving player's A+B+C+Start would reset every console's game */
            v &= ~LS_START;
        G.pressed[i] = held(v) & ~held(G.pad[i]);
        G.pad[i] = v;
        if (G.movie)
            G.skip |= G.pressed[i] & 0x80;
    }
    *(volatile unsigned char *)&G.step = 1;
    FN(TAKE_PADS)();
    *(volatile unsigned char *)&G.step = 0;
    LS_SNAP();
    S.run++;
    return over;
}

/* An assembler routine that keeps no register; r2 is LIST. */
void call(long at, long list);
__asm__(".text\n.global _call\n_call:\n  mov.l r8,@-r15\n  mov.l r9,@-r15\n  mov.l r10,@-r15\n  mov.l r11,@-r15\n"
        "  mov.l r12,@-r15\n  mov.l r13,@-r15\n  mov.l r14,@-r15\n  sts.l pr,@-r15\n  jsr @r4\n  mov r5,r2\n  lds.l @r15+,pr\n"
        "  mov.l @r15+,r14\n  mov.l @r15+,r13\n  mov.l @r15+,r12\n  mov.l @r15+,r11\n  mov.l @r15+,r10\n  mov.l @r15+,r9\n"
        "  rts\n  mov.l @r15+,r8\n");

/* While a course loads, the game moves its objects and its clock in the vblank, for as long as this console's drive takes. A
   session does it here, half of it a step; the vblank only while the main program waits, without a step, for that picture's
   end (0x0602E516 is 0). hook_still: a session. */
volatile unsigned long hook_still;
extern const char picture[];

static void load_picture(void)
{
    unsigned long sr;

    if (!B(LOAD_PICTURE))
        return;
    __asm__ volatile("stc sr,%0" : "=r"(sr));       /* as in the vblank: its handler sets +110 too */
    __asm__ volatile("ldc %0,sr" : : "r"(sr | 0xF0));
    call(RUN_LIST, 0x060FFFD0);
    B(GBR + 110) = G.half;
    call((long)picture, 0);
    B(GBR + 110) = 1;
    G.half ^= 1;
    __asm__ volatile("ldc %0,sr" : : "r"(sr));
}
__asm__(".text\n.global _hook_list\n_hook_list:\n  mov.l 1f,r0\n  mov.l @r0,r0\n  tst r0,r0\n  bt 3f\n  mov.l 2f,r0\n"
        "  mov.w @r0,r0\n  tst r0,r0\n  bt 3f\n  rts\n  nop\n3: mov.l 4f,r0\n  jmp @r0\n  nop\n"
        ".global _hook_picture\n_hook_picture:\n  mov.l 1f,r0\n  mov.l @r0,r0\n  tst r0,r0\n  bt _picture\n  mov.l 2f,r0\n"
        "  mov.w @r0,r0\n  tst r0,r0\n  bt _picture\n  rts\n  nop\n_picture: sts.l pr,@-r15\n  mov.l 5f,r4\n  mov.b @(110,gbr),r0\n"
        "  tst r0,r0\n  bf 7f\n  add #-2,r4\n7: mov.l 6f,r0\n  jmp @r0\n  nop\n"
        "  .align 2\n1: .long _hook_still\n2: .long 0x0602E516\n4: .long 0x0600D1F8\n5: .long 0x06004CE6\n6: .long 0x06004F30\n");

/* The end of every frame wait (0x06004BAE): a session's step. */
static void step(void)
{
    if (!S.seats)
        return;
    if (!S.armed)
        ls_arm();
    *(volatile unsigned char *)&G.rx = 1;
    while (L(LOADING)) {                /* a file is waited for inside the step: no console's drive counts */
        FN(LOAD)();
        ls_rx();
    }
    S.local = G.own;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (S.seats) {
        take();
        show_view();
        load_picture();
    } else
        hook_still = 0;
}

/* One pass of a movie's loop (state 17): at most one run a field, and only when its bundle is in, so the movie plays on at its
   own speed. START of anyone skips it for all; when it is over here, the others' ends are waited for. */
void hook_movie(void)
{
    unsigned long now = *(volatile unsigned long *)&G.fields;
    int over;

    if (!S.seats) {
        call(MOVIE, 0);
        return;
    }
    if (!S.armed)
        ls_arm();
    if (!G.movie) {
        G.movie = 1;
        G.offered = 0;
    }
    *(volatile unsigned char *)&G.rx = 1;
    ls_poll();
    if (G.offered != S.run + 1) {
        S.local = G.own;
        ls_offer();
        G.offered = S.run + 1;
    }
    if (now != G.stepped && ls_ask(now)) {
        G.stepped = now;
        take();
    }
    *(volatile unsigned char *)&G.rx = 0;
    call(MOVIE, 0);
    if (B(GBR) == 17)
        return;
    *(volatile unsigned char *)&G.rx = 1;
    do {
        S.local = LS_PAD_SYNC;
        ls_next();
        over = !S.seats || take();
    } while (!over);
    *(volatile unsigned char *)&G.rx = 0;
    G.movie = G.skip = 0;
}

/* In place of the BIOS's interrupt mask call in the frame wait: its second one comes when the frame is over. FROM is where the
   wait was called: four loops wait for this console's own picture or clock (0x0602F116, 0x0604511C, 0x0604C89C, 0x0600563C),
   and those waits are no steps. */
void mask(long keep, long set, long from)
{
    BIOS_MASK(keep, set);
    if (keep == -9 && from != 0x0602F122 && from != 0x06045128 && from != 0x0604C8AA && from != 0x0600563C)
        step();
}
__asm__(".text\n.global _hook_mask\n_hook_mask:\n  mov.l 1f,r0\n  jmp @r0\n  mov.l @(56,r15),r6\n  .align 2\n1: .long _mask\n");
void hook_mask(void);
const unsigned long hook_mask_ptr = (unsigned long)hook_mask;

/* New diaries (0x0604A8EC): grade C everywhere opens all dreams and the match for two. */
void hook_fresh(void)
{
    int i, j, at;

    FN(0x0604A8EC)();
    for (at = 0; at < 0x780 * 2; at += 0x780)
        for (i = 0; i < 5; i++)
            for (j = 0; j < 16; j += 4)
                L(DIARIES + at + 80 * i + 64 + j) = 0x02020202;
}

/* The save: a session's consoles see the host's diaries alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06002000
#define LS_SAVE_MAX  0x0740
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

/* The A-life file (its name ends in 2) stays out of a session: not there at first, then as the game wrote it, in its memory. */
long hook_bup(long a, long b, long c, long d, long op)
{
    if (!LS_SAVE_ON() || op < LS_B_WRITE || op > LS_B_DIR || B(b + 9) != '2')
        return ls_bup(a, b, c, d, op);
    if (op == LS_B_WRITE)
        G.alife = 1;
    if (op == LS_B_DIR)
        return G.alife;
    return G.alife ? 0 : LS_BUP_NOT_FOUND;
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
static void hook_bup_init(long lib, long work, long cfg)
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

/* In place of the IP's end. */
void hook_boot(void)
{
    unsigned long *p;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        hook_still = 1;
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
