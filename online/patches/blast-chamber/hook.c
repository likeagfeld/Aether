/* Blast Chamber (USA) T-13003H V1.000: 2-4 players online through SGL's pad table (NOTES.md). The lockstep transport
 * is patches/common/lsnet.h. */

#define SYNCH      ((void (*)(void))0x0600D88A)     /* slSynch */
#define GAME_ENTRY ((void (*)(void))0x060101D8)     /* the IP's last jsr: stack, SR, GBR, then main */
#define GAME_VBL   ((void (*)(void))0x06012258)     /* the game's slIntFunction callback */
#define SYS_EXECDMP (*(void (**)(void))0x0600026C)
#define SGL_PER    0x0600C5A0                       /* _Smpc_Peripheral: SGL's table pointer */
#define RAND_REENT (*(volatile unsigned long *)0x0605725C)  /* _impure_ptr: rand()'s state is the word at +48 */
#define MENU_FRAMES (*(volatile unsigned long *)0x0021ADDC) /* the menu frame wrapper's count (2NDPROG) */
#define PLAY_FRAMES (*(volatile unsigned long *)0x060580B8) /* the match frame step's count */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)   /* [0] session seed, [1] START seed 4C53 <seats> 02 */
#define VBLANKS    (*(volatile long *)0x0605A818)   /* the game's vblank count (its slIntFunction callback) */
#define NOW        (*(volatile long *)0x0606A074)   /* the game's clock: what its timers and the match clock read */
#define PREV       (*(volatile long *)0x0605B88C)   /* the clock at the last frame */
#define PLAY_ADJ   (*(volatile short *)0x06054384)  /* fields a match frame takes past 3 */
#define MENU_ADJ   (*(volatile short *)0x0021A98E)  /* the menus' frame wait: 0 waits one field */
#define LIMIT_PLAY ((void (*)(void))0x060122AC)     /* the match frame wait: NOW = the vblank count after it */
#define LIMIT_MENU ((void (*)(void))0x0020AC2C)     /* the menus' frame wait, likewise */
#define IDLE_STAMP (*(volatile long *)0x0021983C)   /* the menus' last input: NOW past it by 0x708 starts the attract */
#define IDLE_MAX   0x0700

#define POLL_A     ((long (*)(void))0x0020A87C)    /* movies 0-2's pad poll (2NDPROG): any seat's Start */
#define POLL_B     ((long (*)(void))0x0020A7E0)    /* movies 3-9's: the same, and the 12 pads to 0x0021E4CC */
#define MOVIE_PLAY ((long (*)(long, long, long, long, long, long, long))0x06035814)  /* the movie program */
#define MOVIE_PADS ((volatile unsigned short *)0x0021E4CC)
#define VWAIT      ((void (*)(void))0x06040D0A)     /* waits for the vblank count to change */
#define PAUSE_PAD  ((void (*)(void))0x06025856)     /* the pause menu's pad read for every player */
#define RELEASE    ((long (*)(long))0x0020B0A4)     /* spins until no button is held (or A+B+C+Start): no frame */
#define RELEASE_TICK ((void (*)(long))0x0603F2BC)   /* its per-pass call */
#define MENU_PAD   ((long (*)(long, long, long))0x00206732)  /* the menus' pad read, from the table */
#define MENU_HELD  (*(volatile long *)0x002197D4)
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)
#define SAVE_FROM  0x060FE000                       /* where the switchboard leaves the host's save (mkdisc --save) */

#define PLAYERS 4
#define LS_SENDS_SYNC               /* a console whose movie ended waits for the others' with LS_PAD_SYNC */

#define LS_MOVIE
#define LS_LSR_GONE 120             /* a UART that reads 0xFF this often in a row: the call is lost */
#define LS_SEATS PLAYERS
#define LS_PADW  2
#ifdef HARNESS
#define LS_MB     0x26001400        /* rig/lsharness.py's mailbox: the BIOS work's unused 0x06001000-0x06001BFF */
#define LS_PADLOG
#define LS_NO_GUARD                 /* no Aether in the rig either: its room goes to the pad log */
#endif
#define LS_NO_STUCK                 /* the freeze report: no vblank call yet (common/lsnet.h) */
__attribute__((section(".text2"), noinline)) static void ls_offer(void);    /* limit() is in the tail for it */
#include "lsnet.h"
#include "bc_logic.h"

/* .text2: game-time code, copied into the IP's dead code by hook_boot (hook.ld). */
#define T2 __attribute__((section(".text2"), noinline))
#ifdef HARNESS
#define T2_RELEASE __attribute__((noinline))        /* the pad log's bytes are in .text2: this one goes to the tail */
#else
#define T2_RELEASE T2
#endif
#define GAME_SIZE  340704                           /* 1STPROG.BIN as retail: .text2 follows it in the file */

/* The game's literals for SGL's table pointer (1STPROG 0x06041054's data read and the id checks; 2NDPROG's
   connection scans): in a session they point at G.per, the session's table. */
#define NPER 7
static const unsigned long per_lit[NPER] = {
    0x060237C0, 0x060328D0, 0x06041114, 0x0020B0A0, 0x002107C4, 0x00210828, 0x00210868,
};

/* The menus' clock start (0x0020AB6E sets NOW from the vblank count): in a session it reads G.clock. */
#define CLOCK_LIT 0x0020AB98

/* bss lies in the IP's dead code (hook.ld), zeroed by hook_boot. */
static struct {
    unsigned long seed;
    long clock;                                         /* the session's NOW, by frames: the same on every console */
    long real;                                          /* the vblank count at the last frame wait (pacing only) */
    volatile unsigned char *per;                        /* what the game reads as SGL's table pointer */
    unsigned long offered;                              /* the run whose pad went up from a movie, plus 1 */
    long field;                                         /* the vblank count at the movie's last run */
    unsigned short stopped;                             /* the Start that stopped this movie, on every console; or 0 */
    unsigned char fake[BC_RECS * BC_REC] __attribute__((aligned(4)));  /* the game reads its words: never odd */
} G;

static unsigned long ls_hash(void)
{
    unsigned long v = *(volatile unsigned long *)(RAND_REENT + 48) ^ MENU_FRAMES ^ (PLAY_FRAMES << 8);

    v ^= v >> 16;
    v ^= v >> 8;
    return v ^ v >> 6;
}

static void __attribute__((noinline)) per_point(unsigned long to)
{
    int i;

    for (i = 0; i < NPER; i++)
        *(volatile unsigned long *)per_lit[i] = to;
}

static void disarm(void)
{
    S.armed = 0;
    S.seats = 0;
    per_point(SGL_PER);
    *(volatile unsigned long *)CLOCK_LIT = (unsigned long)&VBLANKS;
}

/* The session's table in place of SGL's: every seat a digital pad with nothing held. hook_vbl calls it as soon as
   2NDPROG.BIN is loaded, long before arm(): the game's first screens wait for a pad it knows in port 1 (0x0020B078,
   "CONNECT CONTROL PAD TO PORT 1") and refuse one it does not (0x002107D4, "UNSUPPORTED PERIPHERAL"), in loops with no
   frame step, before the first movie. On the console's real table a 3D pad in analog mode (id 0x16) held a session
   there for ever. */
static void __attribute__((noinline)) table(void)
{
    int k;

    for (k = 0; k < BC_RECS; k++)
        bc_record(G.fake + BC_REC * k, k, S.seats, 0);
    G.per = G.fake;
    per_point((unsigned long)&G.per);
}

static void __attribute__((noinline)) arm(void)
{
    *(volatile unsigned long *)CLOCK_LIT = (unsigned long)&G.clock;
    G.clock = NOW = PREV = IDLE_STAMP = 0;          /* each console booted in its own time */
    G.real = VBLANKS;
    *(volatile unsigned long *)(RAND_REENT + 48) = G.seed;
    /* again: a literal loaded late, or once more, is right from here */
    table();
    ls_arm();
}

/* This console's pad: port 1's first connector (the tap's first, or the pad itself). */
static unsigned short local_pad(void)
{
    return bc_local(*(volatile unsigned char *volatile *)SGL_PER);
}

/* The run's bundle becomes the table every pad read takes until the next run. */
static void take(void)
{
    int k;

    for (k = 0; k < BC_TAP; k++)
        bc_record(G.fake + BC_REC * k, k, S.seats, k < S.seats ? ls_pad_of(k) : 0);
    LS_SNAP();
    S.run++;
}

/* A run: PAD goes up, then the run's bundle is taken. */
static void __attribute__((noinline)) step_with(ls_pad pad)
{
    S.local = pad;
    ls_next();
    if (S.seats)
        take();
    else
        disarm();
}

T2 static void step(void)
{
    step_with(local_pad());
}

/* A movie's pad poll: at most one run a field, and only once its bundle is in (never a wait), so the movie plays at
   its own speed; the stock poll then reads every seat's pad from the table, so either player's Start skips on every
   console at the same run. The vblank count is ls_ask's clock: it goes on while the movie holds its run. */
T2 static long movie_pad(long (*stock)(void))
{
    long now;

    if (!S.armed)
        return stock();
    ls_poll();
    if (G.offered != S.run + 1) {
        S.local = local_pad();
        ls_offer();
        G.offered = S.run + 1;
    }
    now = VBLANKS;
    if (G.stopped || now == G.field || !ls_ask(now))
        return 0;
    G.field = now;
    take();
    return G.stopped = stock();
}

long hook_poll_a(void)
{
    return movie_pad(POLL_A);
}

long hook_poll_b(void)
{
    return movie_pad(POLL_B);
}

/* In place of the movie dispatcher's call of the movie program (literal 0x0020AB34): then every console steps on with
   LS_PAD_SYNC up until the run whose bundle says every seat's movie is over, so all leave it at one run. A session arms
   here, before the first boot movie. After one of those the game asks whether Start was down (then the title, no more
   movies): the same answer on every console, whichever run its own movie ended at. */
T2 long hook_movie(long a, long b, long c, long d, long e, long f, long g)
{
    long r;
    int k, more;

    if (S.seats && !S.armed)
        arm();
    G.offered = 0;
    G.stopped = 0;
    G.field = VBLANKS;
    r = MOVIE_PLAY(a, b, c, d, e, f, g);
    if (!S.armed)
        return r;
    do {
        step_with(LS_PAD_SYNC);
        for (more = k = 0; k < S.seats; k++)
            more |= S.q[(S.run - 1) % LS_QN][k] < LS_PAD_ABSENT;    /* the run just taken */
        G.stopped |= POLL_A();
    } while (more);
    MOVIE_PADS[0] = G.stopped;
    return r;
}

/* In place of slSynch at the frame's end in the menus (2NDPROG 0x0020EF78) and in a match (0x06014BFC): one run per
   frame the game reads pads in. The loads' own slSynch calls stay stock: their count is each console's CD time. */
void hook_synch(void)
{
    SYNCH();
    if (S.armed)
        step();
}

/* In place of 0x0020B0A4 (literals 0x002105B0, 0x002113F4, 0x0021362C, 0x00218708), which spins on the pad with no
   frame until every button is up: in a session each pass that still sees a button takes the next run, so the wait
   ends on every console at the run whose bundle has nothing held. */
long hook_release(long a)
{
    long in;

    if (!S.armed)
        return RELEASE(a);
    for (;;) {
        RELEASE_TICK(0);
        MENU_HELD = in = MENU_PAD(0, 0, 0);
        if (!in)
            return 0;
        if (in == 0x08D0)
            return 1;
        step();
        if (!S.armed)
            return 0;
    }
}

/* In place of the vblank wait in the score screens' frame loops (2NDPROG literals 0x00217AD0, 0x00217C40): those
   frames read pads too, so each is a run. */
void hook_vwait(void)
{
    VWAIT();
    if (S.armed)
        step();
}

/* In place of the pause menu's pad read (literal 0x060231E0): its loop passes with no frame while nothing changes on
   screen, so in a session every pass is a run (the next bundle), the same count on every console. */
void hook_pause_pad(void)
{
    if (S.armed)
        step();
    PAUSE_PAD();
}

/* A session's frame wait: the stock pacing on the real vblank count, but the game's clock moves by the frame's
   nominal fields, never by how long this console took (its timers and the match clock read NOW). */
__attribute__((noinline)) static void limit(long fields)
{
    long d;

    if (fields < 1)
        fields = 1;
    for (;;) {
        d = VBLANKS - G.real;
        if (d < 0)                          /* the game zeroed its count (a match's start) */
            G.real = VBLANKS;
        else if (d >= fields)
            break;
    }
    G.real = VBLANKS;
    PREV = NOW;
    NOW = PREV + fields;
    G.clock = NOW;
}

/* In place of the match frame wait 0x060122AC (its caller's literal 0x06014C80). */
void hook_limit_play(void)
{
    if (!S.armed) {
        LIMIT_PLAY();
        return;
    }
    limit(3 + PLAY_ADJ);
}

/* In place of the menus' frame wait 0x0020AC2C (literal 0x0020AE18): a field, or as many as MENU_ADJ below 0 asks. */
T2_RELEASE void hook_limit_menu(void)
{
    if (!S.armed) {
        LIMIT_MENU();
        return;
    }
    limit(1 - MENU_ADJ);
    if (NOW - IDLE_STAMP > IDLE_MAX)        /* no attract demo or score table online: the menus never go idle */
        IDLE_STAMP = NOW - IDLE_MAX;
}

/* In place of the game's vblank callback: A+B+C+Start on this console's pad leaves in any scene, a load included. In a
   session the table is the session's from the field 2NDPROG.BIN's last literal of SGL's is in memory (the file loads
   upwards, so the others are too); with no session nothing is written. */
void hook_vbl(void)
{
    GAME_VBL();
    if (S.seats && *(volatile unsigned long *)per_lit[NPER - 1] == SGL_PER)
        table();
    ls_leave_watch((local_pad() & LS_LEAVE) == LS_LEAVE);
}

/* Every exit the game takes through SYS_EXECDMP (all players' A+B+C+Start, the quit entries, file and load errors, an
   open lid; mkbc.py LITS): in a session, back to Aether (or the Lite room) as a leave; otherwise the stock call. */
static void hook_reset(void)
{
    if (S.seats)
        ls_sysres();
    SYS_EXECDMP();
}

const unsigned long hook_reset_ptr = (unsigned long)hook_reset;

extern unsigned long bss_start[], bss_end[], text2[], text2_end[];

static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* The session's save (patches/common/lssave.h): the switchboard leaves the host's BLASTCH_ON at SAVE_FROM and
   hook_boot moves it into the IP's dead code; the game's BUP calls reach ls_bup through bup_fake. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06002000
#define LS_SAVE_MAX  0x390
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#define LS_SAVE_ATTR T2
#include "lssave.h"

extern const unsigned long bup_fake[11];

/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".section .text2,\"ax\"\n"
        "_bup_e0: rts\n mov #0,r0\n"
        "_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n_bup_e5: bra 1f\n mov #5,r0\n"
        "_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n"
        ".text\n");

unsigned long hook_bup_tbl;                 /* the game's literals for 0x06000354 point here: set by every init */

/* In place of BUP_Init (the game's literal for 0x06000358 points at hook_bup_init_ptr). The BIOS's own runs in a
   session too: its table serves the host's write-back. */
T2 static void hook_bup_init(long lib, long work, long cfg)
{
    BIOS_BUP_INIT(lib, work, cfg);
    hook_bup_tbl = LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;
}

const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

/* In place of the IP's jsr to the game: zero the RAM the switchboard and the online-disc boot left, as a cold boot does,
   and take START's seed from the mailbox. */
void hook_boot(void)
{
    unsigned long sp;

    unsigned long *from = (unsigned long *)(0x06004000 + GAME_SIZE), *to, *f2;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    for (to = (unsigned long *)LS_SAVE_AT, f2 = (unsigned long *)SAVE_FROM; to < (unsigned long *)(LS_SAVE + 1); )
        *to++ = *f2++;
    for (to = text2; to < text2_end; )
        *to++ = *from++;
    zero(bss_start, bss_end, sp);
    if (ls_take_seed(MAILBOX[1]))
        G.seed = MAILBOX[0];
    MAILBOX[0] = MAILBOX[1] = 0;            /* a warm reset must not find it again */
    if (!S.seats || LS_SAVE->len > LS_SAVE_MAX)
        LS_SAVE->magic = 0;
    hook_bup_tbl = BIOS_BUP_TBL;
    zero((unsigned long *)0x060572E0, (unsigned long *)0x060FFC00, sp);
    zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    GAME_ENTRY();
}
