/* DecAthlete (USA) V1.000: 2 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define GAME_ENTRY ((void (*)(void))0x06004000)
#define VBL_CB     ((void (*)(void))0x0603B25C)     /* the game's SGL vblank callback: map, palettes, sound queue */
#define SYNCH      ((void (*)(void))0x060104BE)     /* slSynch */
#define BG_READS   ((long (*)(void))0x06022EE2)     /* how many of the background reads are not in yet */
#define BG_PUMP    ((void (*)(void))0x06022D66)     /* the file library's work, as the main loop calls it */
#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define SGL_PER    0x0600FEF0                       /* SGL: the address of its pad table, 30 records of 0x18 bytes */
#define SGL_STAT   0x0600FEE8                       /* SGL: the address of its SMPC status (the RTC at +4) */
#define FPF        0x060FFC12                       /* SGL: fields per frame (gbr+18) */
#define SGL_IDLE   0x060FFFB0                       /* SGL: slSynch's idle callback (gbr+944) */
#define SGL_RAND   0x060FFF3C                       /* SGL: slRandom's state (gbr+0x33C) */
#define FIELDS     0x0605024C                       /* +1 a field (the callback): the events' clock */
#define FIELDS109  0x06050258                       /* +109 a field */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */
#define CD_HIRQ    0x25890008
#define CD_CR1     0x25890018

#define PLAYERS 2
#define PER_N   30
#define PORT2   15                  /* SGL's record of the second port's first pad */

#define T2 __attribute__((section(".text2")))

#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_RX_ATTR __attribute__((noinline))
#define LS_RUN_ATTR T2
#define LS_PARTS
#define LS_READ2                    /* says LS_CAP_READ2: hook_idle reads the FIFO through each field (no ls_read2 call) */
/* The Lite path's reboot: the game runs at the 352 clock (NOTES.md), so the 320 clock first, as Aether's launcher
   does on its return (menu/launcher/lmain.c: SYS_CHGSYSCK(0); its entry is *0x06000320). */
#define LS_LITE_PREP() ((void (*)(long))(*(volatile unsigned long *)0x06000320))(0)
#ifndef HARNESS
#define LS_IGR_DIAG                 /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#define LS_ACTIVE                   /* the one player competing plays its own pad at once (lsnet.h) */
#define LS_TURN    turn()

#include "turn.h"
#ifdef HARNESS
#define LS_MB      0x26003E00       /* rig/lsharness.py's mailbox, past the hook in the IP tail */
#define LS_PADLOG
#endif
#define LS_NO_STUCK                 /* the freeze report: no vblank call yet (common/lsnet.h) */
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#include "lsnet.h"

struct per {                        /* SGL PerDigital */
    unsigned char id, ext;
    unsigned short data, push, pull;
    unsigned long pad[4];
};

/* bss in the IP's security code below Aether's stub (hook.ld), zeroed by hook_boot. */
static struct {
    unsigned char ready;
    unsigned short f_any;                              /* this console's port 1 at every field since the last step */
    unsigned long seed, fc, f109;
    unsigned short held[PLAYERS];
    struct per tab[PER_N];
    unsigned short status[8], dated;
    unsigned long idle;                                 /* SGL's idle callback before the session's */
    unsigned short bupcfg[6];                           /* this console's devices from BUP_Init, in a session */
} G;

#ifdef HARNESS
const unsigned long MB_HARNESS = 0x06003E00;         /* hook.ld: the hook must end below it */
#endif

static unsigned long ls_hash(void)
{
    return ls_fold(L(SGL_RAND) ^ L(0x06050250));     /* slRandom's state and the main loop's own clock */
}

/* The drive's status code, and HIRQ's PEND (a CD-DA play ended): read in main-loop context, as the game's CDC calls. */
static unsigned long ls_part(int p)
{
    return p == 1 ? B(FPF) : p == 2 ? L(FIELDS) : (W(CD_CR1) >> 8 & 0x0F) | (W(CD_HIRQ) & 0x10);
}

/* SGL's idle callback (gbr+972, called in slSynch's wait for the vblank): the 16-byte FIFO is read through the frame,
   not only at the step (an event's frame is two fields). Main-loop context only: an interrupt touching the cart's UART
   could land inside the game's own A-bus (CD block) accesses. */
void hook_idle(void)
{
    ((void (*)(void))G.idle)();
    ls_rx();
}

/* A pad record SGL keeps (active low) -> R L D U St A C B | R X Y Z L 0 0 0, active high; 0 if none. */
static unsigned short digital(const volatile struct per *p)
{
    unsigned short v;

    if (p->id == 0xFF || (p->id & 0xF0) == 0xE0)
        return 0;
    v = (unsigned short)~p->data & 0xFFF8;
    if ((v & 0x3000) == 0x3000)             /* U and D together: never a pad the helper reserves */
        v &= ~0x2000;
    return v;
}

/* Player 1 on the first port, player 2 on the second; the rest of SGL's records empty. */
T2 static void fill(void)
{
    unsigned short b, o;
    int i;

    for (i = 0; i < S.seats; i++) {
        volatile struct per *p = &G.tab[i ? PORT2 : 0];

        b = ls_pad_of(i);
        if (b == LS_PAD_SYNC || b == LS_PAD_ABSENT)
            b = 0;
        b &= 0xFFF8;
        o = G.held[i];
        p->data = (unsigned short)~b;
        p->push = (unsigned short)~(b & ~o);
        p->pull = (unsigned short)~(o & ~b);
        G.held[i] = b;
    }
}

/* The game's reads of SGL's two addresses go through these (mkda.py): SGL's own outside a session. */
unsigned long hook_per, hook_stat;

/* The callback's two counters: its own ones in a session, the step counts the game's. */
T2 static void patch(int on)
{
    L(0x0603B3CC) = on ? (unsigned long)&G.fc : FIELDS;
    L(0x0603B3D0) = on ? (unsigned long)&G.f109 : FIELDS109;
}

static void disarm(void)
{
    L(SGL_IDLE) = G.idle;
    patch(0);
    S.armed = 0;
    S.seats = 0;
}

static void arm(void);
void hook_idle(void);

/* A session's input step, at every slSynch: the run's bundle becomes SGL's records, and the field counts advance by the
   frame's fields. */
T2 void synch_step(void)
{
    int n;

    if (S.seats && !S.armed && G.ready)
        arm();
    if (!S.armed) {
        hook_per = L(SGL_PER);
        if (!G.dated)
            hook_stat = L(SGL_STAT);
        return;
    }
    /* A C B seen only at a vblank-in since the last step go up too. */
    n = digital((const volatile struct per *)L(SGL_PER));
    S.local = (unsigned short)n | ((G.f_any & ~n & ~S.up_pad) & 0x0700);
    G.f_any = (unsigned short)n;
    ls_next();
    if (!S.seats) {
        disarm();
        hook_per = L(SGL_PER);
        return;
    }
    fill();
    n = B(FPF);
    L(FIELDS) += n;
    L(FIELDS109) += 109 * n;
    LS_SNAP();
    S.run++;
}

T2 static void arm(void)
{
    int i;

    for (i = 0; i < PER_N; i++) {
        G.tab[i].id = i == 0 || (i == PORT2 && S.seats > 1) ? 0x02 : 0xFF;
        G.tab[i].data = G.tab[i].push = G.tab[i].pull = 0xFFFF;
    }
    hook_per = (unsigned long)G.tab;
    L(SGL_RAND) = G.seed;
    L(FIELDS) = L(FIELDS109) = 0;
    G.idle = L(SGL_IDLE);
    L(SGL_IDLE) = (unsigned long)hook_idle;
    patch(1);
    ls_arm();
    S.r2 = 1;
}

/* In place of the main loop's own slSynch: lockstep starts at its first. */
void hook_main(void)
{
    G.ready = 1;
    SYNCH();
}

/* In place of the count a loading screen polls each frame: each console's drive ends at its own frame, so a session
   takes no step until they are in. */
T2 long hook_reads(void)
{
    long n = BG_READS();

    while (n && S.armed) {
        BG_PUMP();
        n = BG_READS();
    }
    return n;
}

/* In place of the game's vblank callback (SGL, every vblank-in): this console's port 1 is sampled each field. */
void hook_vbl(void)
{
    unsigned short n;

    if (S.armed) {
        n = digital((const volatile struct per *)L(SGL_PER));
        G.f_any |= n;
        ls_leave_watch((n & LS_LEAVE) == LS_LEAVE);
    }
    VBL_CB();
}

/* The session's save (patches/common/lssave.h): the switchboard stages the host's at SAVE_STAGE, hook_boot moves it
   past Aether's stub (mkda.py SAVE_ADDR), and the game's BUP calls reach ls_bup through bup_fake. */
typedef long (*bup4)(long, long, long, long);
#define LS_SAVE_AT   0x06002D48
#define LS_SAVE_MAX  0x4B8
#define LS_SAVE_ATTR
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

extern const unsigned long bup_fake[11];

/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".section .text2,\"ax\"\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n"
        ".text\n");

unsigned long hook_bup_tbl;

/* The BIOS's own BUP_Init runs in a session too (its table serves the host's write-back), reporting this console's
   devices to G.bupcfg only: the game's wrappers then reach bup_fake. */
static void hook_bup_init(long lib, long work, long cfg)
{
    BIOS_BUP_INIT(lib, work, LS_SAVE_ON() ? (long)G.bupcfg : cfg);
    hook_bup_tbl = LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;
}

const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

/* The end of the game's allocator (mkda.py ALLOC): r6 is the block it gives. A session clears each one: the host's own
   backup RAM work leaves bytes in the heap that no other console has. */
T2 __attribute__((used)) unsigned long *alloc_end(unsigned long *b)
{
    long n = S.seats ? ((long *)b[0])[2] >> 2 : 0;

    b += 4;
    while (--n >= 0)
        b[n] = 0;
    return b;
}

__asm__(".section .text2,\"ax\"\n"
        ".global _hook_alloc\n"
        "_hook_alloc: lds.l @r15+,pr\n  bra _alloc_end\n  mov r6,r4\n"
        ".text\n");

extern unsigned long bss_start[], bss_end[];

T2 static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* In place of the AIP's jump to 00EXEC.EXE: take START's seed, move the shared save out of low RAM, zero the RAM the
   switchboard and the online-disc boot left (the game clears none of it), enter the game. */
T2 void hook_boot(void)
{
    unsigned long sp;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    if (ls_take_seed(MAILBOX[1]))
        G.seed = MAILBOX[0];
    MAILBOX[0] = MAILBOX[1] = 0;
    if (S.seats) {                          /* records' dates: SGL's RTC fixed at 1996-06-11 12:00 */
        G.dated = 1;
        G.status[2] = 0x1996;
        G.status[3] = 0x2611;
        G.status[4] = 0x1200;
        hook_stat = (unsigned long)G.status;
    }
    LS_SAVE->magic = 0;
    if (S.seats && SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
        ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                     8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
    zero((unsigned long *)0x06056000, (unsigned long *)0x06100000, sp);
    zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    W(CD_HIRQ) = (unsigned short)~0x0020;  /* DCHG, still up from the power on: the vblank callback takes it for an open lid */
    GAME_ENTRY();
}

const unsigned long hook_boot_ptr = (unsigned long)hook_boot;

/* In place of slSynch's first 10 bytes (mkda.py): a session's step, then slSynch's own first instructions. The step
   keeps MACH/MACL: slMulFX clobbers them and the game keeps MACL across calls. 0x060104C8: slSynch past the 10 bytes. */
__asm__(
    ".section .text.hook_synch,\"ax\"\n"
    ".global _hook_synch\n"
    "_hook_synch:\n"
    "    sts.l   pr,@-r15\n"
    "    sts.l   mach,@-r15\n"
    "    sts.l   macl,@-r15\n"
    "    mov.l   2f,r1\n"
    "    jsr     @r1\n"
    "    nop\n"
    "    lds.l   @r15+,macl\n"
    "    lds.l   @r15+,mach\n"
    "    mov     #0,r0\n"
    "    mov.b   r0,@(168,gbr)\n"
    "    mov.b   r0,@(166,gbr)\n"
    "    mov.l   3f,r1\n"
    "    jmp     @r1\n"
    "    mov.l   @(72,gbr),r0\n"
    "    .align 2\n"
    "2:  .long   _synch_step\n"
    "3:  .long   0x060104C8\n"
    ".text\n"
);
