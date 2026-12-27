/* Salamander Deluxe Pack Plus (Japan) V1.010: Salamander, Life Force and Salamander 2, 2 players online (NOTES.md). The lockstep
 * transport is patches/common/lsnet.h. */

#define MENU_BASE  0x00200000           /* A.BIN, the disc's menu */
#define MENU_SIZE  0xC8220
#define MENU_FIRST 0x06010000           /* where the boot reads it: Aether's launcher is still at 0x00200000 then */
#define TOP        0x002FDC00           /* the hook's home to 0x00300000 */

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

/* The menu */
#define SCENE      0x002C87D2           /* .w */
#define LOGO       0                    /* the vblank reads the pads in this scene, not the loop */
#define FILM       12                   /* the same; OPDEMO.BIN runs inside it */
#define MENU_PADS  ((void (*)(void))0x00200404)
#define LOGO_SKIP  ((void (*)(void))0x00202960)     /* remembers a START */
#define LOAD       ((void (*)(long))0x002006C4)     /* a game, read while the menu fades */
#define LOADED     ((long (*)(void))0x002007B4)     /* asked once a pass: 1 once it is there */
#define FILM_PADS  0x002CB974           /* .w: both players' buttons, held; the film looks at them */
#define FILM_SKIPS 0x0F70
#define FILM_MAIN  ((void (*)(void))0x06002050)     /* OPDEMO.BIN's; its start, before it, calls hook_film and is returned to */

/* Salamander 2 */
#define REQUEST    ((long (*)(long))0x060087E8)     /* a file, read in the background; -1: one is on its way */
#define ABORT      ((void (*)(void))0x0600884C)
#define READING    0x060BAA4C           /* .w: the background read's state, 0 none */
#define JOBS       0x260AC5A0           /* 32 x 8 bytes, .w: the second processor's unpacking, 0 done; past the cache */
#define JOB_BUSY   0x260BAA46           /* .w: it is at one */

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: hook_vblank reads the FIFO at every vblank (no ls_read2 call) */
#define LS_EARLY_WAIT                   /* hook_drawn waits before the step */
#define LS_MOVIE
#define LS_SENDS_SYNC                   /* a console whose film is over waits for the others' with LS_PAD_SYNC */
#ifdef HARNESS
#define LS_MB      0x202FFD00
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x002FFD00;
#endif
#define LS_DROP_RESETS                  /* a lost call: back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
static void igr_put(void);
#define LS_GUARD_PREP() igr_put()       /* the games lie over Aether's return code */
#include "lsnet.h"

#define IGR_HOME  0x06002800UL
#define IGR_LONGS 0x152
static unsigned long igr_copy[IGR_LONGS];

static void igr_put(void)
{
    int i;

    for (i = 0; i < IGR_LONGS; i++)
        L(IGR_HOME + 4 * i) = igr_copy[i];
}

#define NOT_YET 7                       /* a pad's low bits while a read is out: the read that is done here (1-6), or this */
#define GONE    120                     /* steps without either: that player has left */

/* A program: what the hook calls and reads in it. */
struct prog {
    void (*entry)(void);
    long (*pads)(unsigned long *, unsigned long *);     /* SBL PER_GetPer: the pads' data and the ports, 0 done */
    void (*vblank)(void), (*drawn)(void);   /* the vblank-out handler; the pass's last call before it waits for a vblank */
    unsigned long fields;               /* .l: vblanks since the loop's last pass */
    unsigned long timer;                /* .l: one more at every vblank while not 0: a step's here */
    unsigned long state, end;           /* what the check word covers; the program's end */
};
enum { MENU, SALA, LIFE, SALA2 };
static const struct prog PROG[] = {
    { (void (*)(void))0x00203B9C, (void *)0x0020D7D4, (void (*)(void))0x0020028C, (void (*)(void))0x00202A74,
      0x002195D0, 0, 0x002C87D0, MENU_BASE + MENU_SIZE },
    { (void (*)(void))0x0601DCA8, (void *)0x06032134, (void (*)(void))0x06017174, (void (*)(void))0x060171C4,
      0x060823B8, 0x060B14B4, 0x060B5D70, 0x060AC5E4 },
    { (void (*)(void))0x0601CF68, (void *)0x06031360, (void (*)(void))0x06016710, (void (*)(void))0x06016760,
      0x06081258, 0x060AF364, 0x060B3C20, 0x060AA4A0 },
    { (void (*)(void))0x0600236C, (void *)0x0607364C, (void (*)(void))0x06003CFC, (void (*)(void))0x06003D4C,
      0x0607BA80, 0x060D0660, 0x060B4518, 0x060AA2C8 },
};

static struct {
    const struct prog *p;
    unsigned char ports[4], pads[PLAYERS][4];   /* what the game's own pad code reads: two plain pads, one a port */
    unsigned short bupcfg[6];
    unsigned short own;                 /* this console's pad */
    unsigned char prog, rx;             /* rx: the step reads the FIFO itself */
    unsigned char given;                /* the pads are this pass's already */
    unsigned char seq, busy, quiet[PLAYERS];
    unsigned char loaded;               /* the menu's own LOADED */
    unsigned char back[PLAYERS];        /* X+Y+Z+Start: 1 the game sees A+B+C, 2 START as well */
    unsigned char film, asked;          /* film: OPDEMO.BIN plays; asked: fields, ls_ask's clock */
    unsigned short skip;
    unsigned long offered, still;       /* still: the step at the last vblank, quietly: fields since */
    unsigned char quietly, low;         /* low: the film's looks at a line that is gone */
    /* the programs ask these in a session (hook_start) */
    unsigned long logo, timer, date, system[4];
    unsigned char clock[8];
} G;

static unsigned long ls_hash(void)
{
    unsigned long v = G.prog, a = G.p->state;
    int i;

    for (i = 0; i < 0x40; i += 4)
        v = (v << 1 | v >> 31) + L(a + i);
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

static void look(void)
{
    unsigned long data, ports;

    if (!G.p->pads(&data, &ports))
        G.own = own((const unsigned char *)data, (const unsigned char *)ports);
}

/* In place of the vblank-out handler. While the step waits for the others, and in a load, nobody else asks for the pads: we do. */
void hook_vblank(void)
{
    unsigned int *v;

    G.p->vblank();
    if (!S.seats)
        return;
    if (*(volatile unsigned char *)&G.rx || G.quietly > 4)
        look();
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
    if (G.still != S.run) {
        G.still = S.run;
        G.quietly = 0;
    } else if (++G.quietly > 60) {
        G.quietly = 61;
        v = S.armed ? ls_stuck() : 0;
        if (v) {                        /* no pc, sr and pr here: the program, its last read and its scene */
            v[0] = G.prog;
            v[1] = G.busy << 8 | G.loaded;
            v[2] = 0;
            v[3] = (unsigned int)L(G.p->state);
        }
    }
}

/* A read has begun, at the same step everywhere: the game hears that it is done at the step whose pads all say so. */
static void begun(void)
{
    G.seq = G.seq >= 6 ? 1 : G.seq + 1;
    G.busy = S.seats != 0;
    G.quiet[0] = G.quiet[1] = 0;
}

void hook_load(long game)
{
    LOAD(game);
    G.loaded = 0;
    begun();
}

long hook_loaded(void)
{
    if (!G.loaded)
        G.loaded = LOADED() != 0;
    return G.loaded && !(S.seats && G.busy);
}

/* Salamander 2's */
long hook_request(long file)
{
    long r;

    if (S.seats && G.busy)
        return -1;
    r = REQUEST(file);
    if (W(READING))
        begun();
    return r;
}

long hook_reading(void)
{
    return S.seats ? G.busy : W(READING);
}

void hook_abort(void)
{
    ABORT();
    G.busy = 0;
}

static void gate(void)
{
    int i, all = 1;
    unsigned v;

    if (!G.busy)
        return;
    for (i = 0; i < S.seats; i++) {
        v = ls_pad_of(i) >= LS_PAD_ABSENT ? 0 : ls_pad_of(i) & 7;
        if (v == G.seq || G.quiet[i] >= GONE)
            continue;
        G.quiet[i] = v ? 0 : G.quiet[i] + 1;
        all = 0;
    }
    if (all)
        G.busy = 0;
}

/* What the second processor unpacks is there at a step or it is not: here it always is. */
static void unpacked(void)
{
    unsigned long from = L(G.p->fields);
    int i;

    if (G.prog != SALA2)
        return;
    for (i = 0; i < 32 && L(G.p->fields) - from < 120; )
        i = W(JOB_BUSY) || W(JOBS + 8 * i) ? 0 : i + 1;
}

/* This console's pad for the step to come, and its answer while a read is out. */
static void sample(void)
{
    S.local = G.own;
    if (G.busy)
        S.local |= (G.prog == MENU ? !G.loaded : W(READING)) ? NOT_YET : G.seq;
}

/* A player's pad as the game sees it. A+B+C+Start is ours; X+Y+Z+Start is the game's own way back to its title and to the
   disc's menu: it wants A, B and C held first. The disc's menu itself would leave the disc: nothing there. */
static unsigned short seen(int i)
{
    unsigned short b = ls_pad_of(i);

    if (b >= LS_PAD_ABSENT || (b & LS_LEAVE) == LS_LEAVE)
        b = 0;
    if ((b & LS_XYZS) != LS_XYZS)
        G.back[i] = 0;
    else if (G.prog == MENU)
        b = 0;
    else if (!G.back[i]++)
        b = 0x0700;
    else {
        G.back[i] = 2;
        b = 0x0F00;
    }
    return b;
}

static void step(void)
{
    unsigned short b;
    int i;

    if (!S.armed)
        ls_arm();
    sample();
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
#ifdef HARNESS
    LS_MBP[0x158] = G.busy;             /* rig/lsharness.py: a file is on its way */
#endif
    LS_SNAP();
    S.run++;
    G.logo += 1 + (S.run & 1);          /* the KONAMI logo goes by fields */
    if (G.p->timer && L(G.p->timer) && ++L(G.p->timer) > 0x57E3F)
        L(G.p->timer) = 1;
}

/* In place of the last call of a pass. The next picture is shown at the first vblank after it, its scroll and colours at the
   step: a late step is waited for here, so both stay together. */
void hook_drawn(void)
{
    unsigned long now, f = G.p->fields;

    G.p->drawn();
    if (!S.seats)
        return;
    if (S.armed) {
        unpacked();
        *(volatile unsigned char *)&G.rx = 1;
        for (now = L(f); !ls_have() && L(f) == now; )
            ls_rx();
        if (!ls_have()) {
            sample();
            ls_wait();
        }
        *(volatile unsigned char *)&G.rx = 0;
    }
    if (G.prog == MENU && (W(SCENE) == LOGO || W(SCENE) == FILM)) {
        step();
        G.given = 1;
        MENU_PADS();
        G.given = 0;
        LOGO_SKIP();
    }
}

/* In place of the pad code's PER_GetPer, once a pass: a session's step. */
long hook_pads(unsigned long *data, unsigned long *ports)
{
    unsigned long now, f = G.p->fields;

    if (!S.seats)
        return G.p->pads(data, ports);
    look();
    *data = (unsigned long)G.pads;
    *ports = (unsigned long)G.ports;
    if (G.given)
        return 0;
    now = L(f);
    step();
    if (L(f) != now)                    /* the first step: the scroll registers and the colours are written in a vblank */
        for (now = L(f); L(f) == now; )
            ;
    return 0;
}

/* The menu's vblank reads the pads itself while the logo is shown: not in a session. */
void hook_logo_pads(void)
{
    if (!S.seats)
        MENU_PADS();
}

void hook_logo_skip(void)
{
    if (!S.seats)
        LOGO_SKIP();
}

/* The film's pad poll, from its vblank: at most one step a field, and only once its bundle is in, never a wait. A button that
   skips it stays down until every console has seen it. */
void hook_film_pads(void)
{
    unsigned short v;

    if (!S.seats) {
        MENU_PADS();
        return;
    }
    look();
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (!*(volatile unsigned char *)&G.film)
        return;
    ls_poll();
    if (G.offered != S.run + 1) {
        S.local = G.own;
        ls_offer();
        G.offered = S.run + 1;
    }
    if (!ls_ask(++G.asked)) {
        G.low = ls_rd(LS_MSR) & 0x80 ? 0 : G.low + 1;
        if (G.low == 2)
            ls_sysres();
        return;
    }
    v = seen(0) | seen(1);
    S.run++;
    G.skip |= v & FILM_SKIPS;
    W(FILM_PADS) = v | G.skip;
}

static void clear(unsigned long a, unsigned long end)
{
    for (; a < end; a += 4)
        L(a) = 0;
}

/* In place of the film's program: then every console steps on, LS_PAD_SYNC up, until the step whose bundle says every seat's
   film is over. */
void hook_film(void)
{
    int i, more;

    G.skip = 0;
    G.offered = 0;
    W(FILM_PADS) = 0;
    *(volatile unsigned char *)&G.film = S.seats != 0;
    FILM_MAIN();
    *(volatile unsigned char *)&G.film = 0;
    if (!S.seats)
        return;
    clear((unsigned long)FILM_MAIN, 0x060FF000);        /* each console skipped its film at a point of its own */
    do {
        S.local = LS_PAD_SYNC;
        ls_next();
        for (more = i = 0; i < S.seats; i++)
            more |= ls_pad_of(i) < LS_PAD_ABSENT;
        S.run++;
    } while (more && S.seats);
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
static unsigned long save_at[(44 + 0x1F4) / 4];
#define LS_SAVE_AT   save_at
#define LS_SAVE_MAX  0x01F4
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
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

/* What a session changes in a program once it is loaded: a place and the word of ours it asks. */
static const struct { unsigned long prog, at, ours; } SESSION[] = {
    { MENU, 0x00202938, (unsigned long)&G.logo }, { MENU, 0x002009F8, (unsigned long)G.system },
    { SALA, 0x0601716C, (unsigned long)&G.timer }, { SALA, 0x06015AD8, (unsigned long)G.system },
    { LIFE, 0x06016708, (unsigned long)&G.timer }, { LIFE, 0x06015078, (unsigned long)G.system },
    { SALA2, 0x06003CF4, (unsigned long)&G.timer }, { SALA2, 0x06006A08, (unsigned long)G.system },
    { SALA2, 0x060024A4, (unsigned long)&G.date },
};

/* In place of a program's own start. */
static void __attribute__((noreturn)) begin(int n)
{
    unsigned i;

    G.prog = (unsigned char)n;
    G.p = &PROG[n];
    G.busy = 0;
    if (LS_SAVE_ON()) {                 /* memory as another program left it differs from console to console */
        if (n == MENU) {
            clear(PROG[n].end, TOP);
            clear(0x06002000, 0x060FF000);
        } else {
            clear(MENU_BASE, TOP);
            clear(PROG[n].end, 0x060FF000);
        }
        for (i = 0; i < sizeof SESSION / sizeof *SESSION; i++)
            if (SESSION[i].prog == (unsigned long)n)
                L(SESSION[i].at) = SESSION[i].ours;
    }
    G.p->entry();
    for (;;)
        ;
}

void hook_start_menu(void) { begin(MENU); }
void hook_start_sala(void) { begin(SALA); }
void hook_start_life(void) { begin(LIFE); }
void hook_start_sala2(void) { begin(SALA2); }

extern unsigned long bss_start[], bss_end[];

/* From hook_entry, once the body is in its home and A.BIN in its own. */
void hook_boot(void)
{
    unsigned long seed = MAILBOX[0];
    int i;

    clear((unsigned long)bss_start, (unsigned long)bss_end);
    for (i = 0; i < IGR_LONGS; i++)
        igr_copy[i] = L(IGR_HOME + 4 * i);
    if (ls_take_seed(MAILBOX[1])) {
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        else
            LS_SAVE->magic = LS_SAVE_MAGIC;
        G.date = (unsigned long)G.clock;
        G.clock[3] = 1 + (seed & 1);    /* the minute: which of two pictures and tunes Salamander 2 begins with */
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    ((void (*)(void))MENU_BASE)();
}

/* In place of the IP's jump to the program: the body goes home from the IP's tail, A.BIN from where the boot read it. */
extern unsigned long body_lma[], body_start[], body_end[];
void __attribute__((section(".boot"))) hook_entry(void)
{
    unsigned long *s = body_lma, *d = body_start;

    while (d < body_end)
        *d++ = *s++;
    for (s = (unsigned long *)MENU_FIRST, d = (unsigned long *)MENU_BASE; d < (unsigned long *)(MENU_BASE + MENU_SIZE); )
        *d++ = *s++;
    hook_boot();
}
