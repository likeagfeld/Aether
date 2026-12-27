/* Sexy Parodius (Japan) V1.040: 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06004000)
#define PADS       ((long (*)(unsigned long *, unsigned long *))0x0606E328)     /* SBL: the pads' data and the ports, 0 done */

#define VBLANK_OUT ((void (*)(void))0x06021800)
#define DRAWN      ((void (*)(void))0x06021850)     /* waits until the sprites are drawn */
#define REQUEST    ((long (*)(long))0x0601EA9C)     /* a file, read in the background; -1: one is on its way */
#define BANK       ((void (*)(long))0x06025F88)     /* a bank of sounds, read by the vblank */
#define SOUND      ((void (*)(long))0x06024810)

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FIELDS     0x0607F888           /* .l: vblanks since the loop's last pass */
#define READING    0x060B6460           /* .w: the background read's state, 0 none */
#define GATE       0x060B6462           /* .w: nobody's; the game asks here instead */
#define BANKING    0x06082DE8           /* .l: a bank is being read */
#define MUSIC      0x060B12C8           /* .w: music to begin when the background read is done */
#define JOBS       0x260B6360           /* 32 x 8 bytes, .w: the second processor's unpacking, 0 done; past the cache */
#define JOB_BUSY   0x260B11EE           /* .w: it is at one */
#define PASSES     0x060B11B8           /* .w */
#define SCENE      0x060B11B0
#define RANDOM     0x060B149C
#define PLAYER     0x060B1354           /* two, 0x80 bytes each */
#define TVMD       0x25F80000           /* bit 15: the display is on; off, TVSTAT always says vblank */
#define TVSTAT     0x25F80004           /* bit 3: in the vblank */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PLAYERS 2
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: hook_vblank reads the FIFO at every vblank (no ls_read2 call) */
#define LS_EARLY_WAIT                   /* hook_drawn waits before the step */
#ifdef HARNESS
#define LS_MB      0x260CD800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x060CD800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

#define NOT_YET 7                       /* a pad's low bits while a read is out: the read that is done here (1-6), or this */
#define GONE    120                     /* steps without either: that player has left */

static struct {
    unsigned char ports[4], pads[PLAYERS][4];   /* what the game's own pad code reads: two plain pads, one a port */
    unsigned short bupcfg[6];
    unsigned short own;                 /* this console's pad */
    unsigned char rx;                   /* the step reads the FIFO itself */
    unsigned char seq, busy, quiet[PLAYERS];
    unsigned char was;                  /* a session began: the program is changed (hook_boot) */
    unsigned long banking, fields;      /* the game asks these instead of BANKING and FIELDS (hook_boot) */
    unsigned long system[4];            /* the console's own settings: stereo */
} G;

static unsigned long ls_hash(void)
{
    unsigned long v = L(SCENE) ^ (unsigned long)W(PASSES) << 16;
    int i;

    for (i = 0; i < 16; i += 4)
        v = (v << 1 | v >> 31) + L(RANDOM + i);
    for (i = 0; i < 0x100; i += 4)
        v = (v << 1 | v >> 31) + L(PLAYER + i);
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

/* In place of the vblank-out handler. While the step waits for the others, nobody else asks for the pads: we do. */
void hook_vblank(void)
{
    unsigned long data, ports;

    VBLANK_OUT();
    if (!S.seats)
        return;
    if (*(volatile unsigned char *)&G.rx && !PADS(&data, &ports))
        G.own = own((const unsigned char *)data, (const unsigned char *)ports);
    ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
    if (S.armed && !*(volatile unsigned char *)&G.rx)
        ls_rx();
}

/* A read has begun, at the same step everywhere: the game hears that it is done at the step whose pads all say so. */
static void begun(void)
{
    G.seq = G.seq >= 6 ? 1 : G.seq + 1;
    G.busy = 1;
    G.quiet[0] = G.quiet[1] = 0;
}

long hook_request(long file)
{
    long r;

    if (S.seats && W(GATE))
        return -1;
    r = REQUEST(file);
    if (S.seats) {
        W(GATE) = 1;
        begun();
    }
    return r;
}

void hook_bank(long bank)
{
    if (S.seats && G.banking)           /* the game drops it, too */
        return;
    BANK(bank);
    if (S.seats && L(BANKING)) {
        G.banking = 1;
        begun();
    }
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
    if (!all)
        return;
    G.busy = 0;
    G.banking = 0;
    W(GATE) = 0;
    if (W(MUSIC)) {                     /* asked for after this console's own read was done */
        SOUND((short)W(MUSIC));
        W(MUSIC) = 0;
    }
}

/* What the second processor unpacks is there at a step or it is not: here it always is. A few fields at a scene's start. */
static void unpacked(void)
{
    unsigned long from = L(FIELDS);
    int i;

    for (i = 0; i < 32 && L(FIELDS) - from < 120; )
        i = W(JOB_BUSY) || W(JOBS + 8 * i) ? 0 : i + 1;
}

/* This console's pad for the step to come, and its answer while a read is out. */
static void sample(void)
{
    S.local = G.own;
    if (G.busy)
        S.local |= W(READING) || L(BANKING) ? NOT_YET : G.seq;
}

/* In place of the wait for the sprites at the end of a pass. The next picture is shown at the first vblank after it, its scroll
   and colours at the step: a late step is waited for here, so both stay together. */
void hook_drawn(void)
{
    unsigned long now;

    DRAWN();
    if (!S.seats || !S.armed)
        return;
    unpacked();
    *(volatile unsigned char *)&G.rx = 1;
    for (now = L(FIELDS); !ls_have() && L(FIELDS) == now; )
        ls_rx();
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
    long r = PADS(data, ports);
    int i;

    if (!S.seats) {
        if (G.was) {                    /* a lost call: the game goes on with its own */
            W(GATE) = W(READING);
            G.banking = L(BANKING);
            G.fields = L(FIELDS);
        }
        return r;
    }
    if (!S.armed)
        ls_arm();
    if (!r)
        G.own = own((const unsigned char *)*data, (const unsigned char *)*ports);
    sample();
    now = L(FIELDS);
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    gate();
    for (i = 0; i < PLAYERS; i++) {
        b = ls_pad_of(i);
        if (b == LS_PAD_ABSENT || b == LS_PAD_SYNC || (b & LS_LEAVE) == LS_LEAVE)      /* the game's own reset */
            b = 0;
        G.pads[i][0] = 0;
        G.pads[i][1] = 2;
        G.pads[i][2] = (unsigned char)(~b >> 8);
        G.pads[i][3] = (unsigned char)(~b | 7);
    }
    G.ports[1] = G.ports[3] = 1;
    *data = (unsigned long)G.pads;
    *ports = (unsigned long)G.ports;
    LS_SNAP();
    S.run++;
    G.fields = 1 + (S.run & 1);
    if (L(FIELDS) != now)               /* the first step: the scroll registers and the colours are written in a vblank */
        for (now = L(FIELDS); L(FIELDS) == now; )
            ;
    return 0;
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x060CFC00
#define LS_SAVE_MAX  0x00A0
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

extern unsigned long bss_start[], bss_end[];

/* In place of the IP's jump to the program. */
void hook_boot(void)
{
    static const unsigned long banking[] = { 0x0600942C, 0x0600947C, 0x06009600, 0x0600ACCC, 0x060281E8, 0x06028F84 };
    static const unsigned long reading[] = { 0x0600C480, 0x06028F6C, 0x0605FF94, 0x06062392 };
    unsigned long *p;
    int i;

    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    LS_SAVE->magic = 0;
    if (ls_take_seed(MAILBOX[1])) {
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        else
            LS_SAVE->magic = LS_SAVE_MAGIC;
        for (p = (unsigned long *)0x060A8480; p < (unsigned long *)0x060CD800; p++)
            *p = 0;
        for (p = (unsigned long *)0x060D0000; p < (unsigned long *)0x060FF000; p++)
            *p = 0;
        for (p = (unsigned long *)0x00200000; p < (unsigned long *)0x00300000; p++)
            *p = 0;
        G.was = 1;
        for (i = 0; i < 6; i++)
            L(banking[i]) = (unsigned long)&G.banking;
        for (i = 0; i < 4; i++)
            W(reading[i]) = GATE - SCENE;
        L(0x060220CC) = (unsigned long)&G.fields;       /* the KONAMI logo goes by them */
        L(0x060214B4) = (unsigned long)G.system;
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    GAME_ENTRY();
}
