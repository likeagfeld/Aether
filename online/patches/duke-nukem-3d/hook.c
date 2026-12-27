/* Duke Nukem 3D (USA) V1.018: DukeMatch and co-op for 2 players online (NOTES.md). The lockstep transport is
 * patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x0600A300)
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define PAD_NOW    0x0607E856           /* our first pad, active low, read by the game in every vblank */
#define STICK      0x0607E89A           /* 1: it has a stick, x at 0x0607E898, y at 0x0607E884, 0 in the middle */
#define VIEW       0x06070B30           /* .w: whose eyes this console shows, 0 player 1's */
#define PLAYERS_AT 0x0607ECA0           /* 100 bytes a player */
#define OURS       0x10000000           /* the game marks the first long of the player it shows, on some levels */
#define RAND       0x06070AE0
#define QUIT       0x06070AF4           /* why the game leaves its call: bit 0 ours, and at +4 both players' */
#define NETLIB     0x06002F00           /* the network library's calls */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 04 */

#define PLAYERS 2
#define HEAD __attribute__((section(".head")))      /* before the library's table (hook.ld) */
#define LS_SEATS   PLAYERS
#define LS_PADW    4
#define LS_READ2                        /* says LS_CAP_READ2: field reads the FIFO at every vblank (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26005800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06005800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#define LS_PLACE
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

/* What the game sends of itself once a picture, 12 bytes. */
struct packet {
    unsigned short aim;                 /* the object it aims at, from OBJECTS; 0xFFFF none */
    unsigned short pad;                 /* active low; bits 0 and 1 up: no stick */
    unsigned char a, b, c, d;           /* a menu's choices, 0xFF none yet; in play the stick */
    unsigned char fields;               /* how many fields the last picture took; type 3: play again */
    unsigned char check, quit, type;    /* type: 0 play, 1 the menu, 2 the totals, 3 play again? */
};
#define OBJECT     76                   /* bytes an object has */

static struct {
    unsigned long seed, stack;
    unsigned short bupcfg[6];
    unsigned char rx, game, seat;       /* rx: the step reads the FIFO itself; seat: whose eyes, a watcher's the last */
} G;

/* What the menus of a call read in place of the last 16 pads, the stick and whose console it is (mkduke.py). */
unsigned short hook_ring[16];
unsigned char hook_stick;
unsigned short hook_first;

static unsigned long ls_hash(void)
{
    const unsigned long *p = (const unsigned long *)PLAYERS_AT;
    unsigned long v = 0;
    int i;

    for (i = 0; i < 50; i++)
        v = (v << 1 | v >> 31) ^ (i % 25 ? p[i] : p[i] & ~OURS);
    return ls_fold(v);
}

/* This console's first pad -> R L D U St A C B | R X Y Z L 0 0 0, active high; the stick as directions. */
static unsigned short own(void)
{
    unsigned short v = (unsigned short)~W(PAD_NOW);
    short x, y;

    if (!G.game)
        return 0;
    if (B(STICK)) {
        x = (short)W(0x0607E898);
        y = (short)W(0x0607E884);
        v |= (x > 48 ? 0x8000 : x < -48 ? 0x4000 : 0) | (y > 48 ? 0x2000 : y < -48 ? 0x1000 : 0);
    }
    v &= 0xFFF8;
    if ((v & 0x3000) == 0x3000)         /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    return v;
}

/* A packet in 32 bits: the pad, type << 17, quit << 16, then by type. The helper sends 0 for a seat whose player is gone:
   nothing held or chosen, in whatever the game asks. */
static unsigned long pack(const struct packet *p)
{
    unsigned long v = (unsigned long)own() << 16 | (unsigned long)(p->type & 3) << 17 | (unsigned long)(p->quit & 1) << 16;

    if (p->type == 1)
        return v | (unsigned char)(p->a + 1) | (unsigned char)(p->b + 1) << 6 | (unsigned char)(p->c + 1) << 10;
    if (p->type == 2)
        return v | (p->a == 1);
    if (p->type == 3)
        return v | (unsigned char)(p->fields + 1);
    return v | (p->aim == 0xFFFF ? 0 : p->aim / OBJECT + 1) | (p->fields > 15 ? 15 : p->fields) << 9;
}

HEAD static void unpack(struct packet *p, unsigned long v, int type)
{
    if (v == LS_PAD_ABSENT || v == LS_PAD_SYNC || !v)
        v = (unsigned long)type << 17;
    p->pad = (unsigned short)~(v >> 16) | 7;
    p->type = (unsigned char)(v >> 17 & 3);
    p->quit = (unsigned char)(v >> 16 & 1);
    p->check = 0;
    p->a = p->b = p->c = p->d = p->fields = 0;
    p->aim = 0xFFFF;
    if (p->type == 1) {
        p->a = (unsigned char)((v & 0x3F) - 1);
        p->b = (unsigned char)((v >> 6 & 0x0F) - 1);
        p->c = (unsigned char)((v >> 10 & 3) - 1);
    } else if (p->type == 2) {
        p->a = (unsigned char)(v & 1);
    } else if (p->type == 3) {
        p->fields = (unsigned char)((v & 3) - 1);
    } else {
        if (v & 0x1FF)
            p->aim = (unsigned short)(((v & 0x1FF) - 1) * OBJECT);
        p->fields = (unsigned char)(v >> 9 & 15);
    }
}

static void step(unsigned long mine)
{
    if (!S.armed)
        ls_arm();
    S.local = mine;
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    if (S.place == 1 || S.place == 2)
        G.seat = S.place - 1;
}

static void done(void)
{
    LS_SNAP();
    S.run++;
}

/* The library's exchange (0x06002F1C), once a picture: the step. Both players' packets, player 1's first. */
static long exchange(const struct packet *mine, struct packet *p1, struct packet *p2)
{
    int i;

    if (!S.seats)
        return -1;
    G.game = 1;
    step(pack(mine));
    if (!S.seats)
        return -1;
    unpack(p1, ls_pad_of(0), mine->type);
    unpack(p2, ls_pad_of(1), mine->type);
    for (i = 0; i < 16; i++)
        hook_ring[i] = (mine->type != 1 && G.seat ? p2 : p1)->pad;
    if (!mine->type && W(VIEW) != G.seat) {
        W(VIEW) = G.seat;
        L(PLAYERS_AT + 100 * G.seat) |= L(PLAYERS_AT + 100 * !G.seat) & OURS;
    }
    done();
    return 0;
}

/* The library's vblank task (0x06002F5C). */
static long field(void)
{
    ls_leave_watch(((unsigned long)own() << 16 & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
    return 0;
}

static long nothing(void)
{
    return 0;
}

/* Is there a call (0x06002F24)? The game asks once, and for its player right after: steps until the helper has said who
   sits where, as many on every console. */
long linked(unsigned long stack)
{
    int i;

    if (!S.seats)
        return 0;
    G.stack = stack;
    for (i = 0; i < 16; i++) {
        step(0);
        done();
    }
    return 2;
}
__asm__(".text\n_hook_linked: mov.l 1f,r0\n  jmp @r0\n  mov r15,r4\n  .align 2\n1: .long _linked\n");
long hook_linked(void);

static long first(void)                 /* 0x06002F38: is this console player 1? */
{
    return !G.seat;
}

static long seed(void)
{
    return (long)(G.seed & 0x7FFFFFFF);
}

static long name1(void)                 /* what the menu and the score bar call them, 10 letters at most */
{
    return (long)"PLAYER 1";
}

static long name2(void)
{
    return (long)"PLAYER 2";
}

/* The game leaves its call (0x06002F78), from its main routine or a menu's: the session is not over, so back to the place
   where the main routine starts a game (0x060195BC), the call still up. */
static void again(void)
{
    if (!S.seats)
        ((void (*)(void))L(0x0600026C))();
    L(QUIT) = L(QUIT + 4) = 0;
    __asm__ volatile("mov %0,r15\n  mov %1,r14\n  jmp @%2\n  nop" : : "r"(G.stack), "r"(seed()), "r"(0x060195BC));
}

/* The save: a session's consoles see an empty built-in backup RAM, whatever each has (patches/common/lssave.h). */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06004800
#define LS_SAVE_MAX  0x0AC0
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"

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

static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* In place of the IP's end. */
void hook_boot(void)
{
    unsigned long sp;
    int i;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        G.seed = MAILBOX[0];
        LS_SAVE->magic = LS_SAVE_MAGIC;
        LS_SAVE->len = LS_SAVE->own = 0;
        zero((unsigned long *)0x06076B00, (unsigned long *)0x06100000, sp);
        zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    for (i = 0; i < 0x80; i += 4)       /* the disc's network library is not loaded */
        L(NETLIB + i) = (unsigned long)nothing;
    L(NETLIB + 0x1C) = (unsigned long)exchange;
    L(NETLIB + 0x24) = (unsigned long)hook_linked;
    L(NETLIB + 0x28) = (unsigned long)name1;
    L(NETLIB + 0x2C) = (unsigned long)name2;
    L(NETLIB + 0x38) = (unsigned long)first;
    L(NETLIB + 0x40) = (unsigned long)seed;
    L(NETLIB + 0x5C) = (unsigned long)field;
    L(NETLIB + 0x78) = (unsigned long)again;
#ifdef HARNESS
    W(0x06000CCC) = 0x0100;
    W(0x06000CCE) = *(volatile unsigned short *)0x06003FF4;     /* mkduke.py --plain: the folder our launcher names */
#endif
    GAME_ENTRY();
}
