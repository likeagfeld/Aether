/* The lockstep transport every game hook includes; the wire is helper/sbhelper.py's (ls_up, ls_down, LsDownParser).
 * The hook defines LS_SEATS (1-10), LS_PADW (bytes per pad) and as needed LS_QN, LS_TX_MASKED (its UART work also runs
 * in an interrupt), LS_KEEPALIVE (LS_KEEPALIVE_INFO LS_STALL: the helper then allows a load's masked VBL a while),
 * LS_EARLY_WAIT (it may wait in its pad read, before the step), LS_RX_ATTR,
 * LS_IO_INLINE, LS_SENDS_SYNC (S.local may be LS_PAD_SYNC), LS_DROP_RESETS (a call lost in a wait resets the console),
 * LS_WAIT_LEAVE (a section attribute: ls_wait runs with interrupts masked, so it reads A+B+C+Start itself),
 * LS_NO_GUARD (no return to Aether and no Lite reboot: ls_sysres stops the console),
 * LS_ABCS_PLAY (A+B+C+Start is play in this game: where X+Y+Z+Start leaves, the game gets all four), LS_XYZ_CALLS (how
 * many calls of ls_leave_watch in a row X+Y+Z+Start is held for, 30), LS_NO_WATCH (it counts them in ls_lv itself; the helper's RESET does the leave),
 * LS_LEAVE_QUIET (fields with no step before its vblank's ls_leave_field() watches A+B+C+Start: a leave during a load
 * or a wait),
 * LS_PARTS (it defines ls_part(p) too: the check word's parts 1-3, helper LS_PARTS) or LS_PARTS_AT (instead of the
 * function a table, ls_part_at[3]: the aligned long each part samples, 0 for none), LS_FREEZE (its interrupt work
 * asks ls_waiting(); ls_hold() holds a step unmasked), LS_MOVIE (ls_ask(), a movie's pad poll: its bundle asked for,
 * never waited for), LS_READ2 (its mid-field interrupt calls ls_read2(): the FIFO is
 * read twice a field, and the helper's window shortens), and under HARNESS LS_MB (LS_PADLOG); then ls_hash(), whose low
 * 6 bits go up every 4th run. S.local is active high, Start A C B in bits 3-0 of its first byte. LS_PADW 4: a 3D pad,
 * high byte first: R L D U St A C B | R X Y Z L + 3 spare | X | Y, the stick quantized by the sending hook (low 2 bits
 * dropped), Y bit 0 set when there is a stick (X Y 00 00: a digital pad, the helper's idle pad). LS_PADW LS_TRANSPORT:
 * a slot of the game's own bytes, not a pad; the hook defines LS_LEAVE_OF(pad) and sends no hash, and up packets queue
 * for the FIFO (ls_tx). LS_LAG_PROBE (PROBE=1 builds only) with the hook's LS_PROBE, a watched game value: the
 * runs since it last changed (63: 63 or more) go up in the drops slot every other rotation (helper LS_CAP_PROBE).
 * LS_PLACE: the helper says which seat this console plays, at the start and after a live swap (S.place).
 * LS_VIEW, with LS_PLACE: ls_view() once a step, a watcher's own L and R go through the players' views.
 * LS_ACTIVE with the hook's LS_TURN (a mask of the players competing now, at run & 3 == 2): while the helper's
 * LS_LOCAL covers a run and LS_TURN still names its seat, this console plays its own pad at once and idle pads for
 * the rest (helper LsRelay.loc).
 * The freeze report is on: a vblank calls ls_stuck() each field once no step has run for about 1 s, so that play pays
 * nothing for it. LS_NO_STUCK turns it off, for a hook with no such call or no room. */

#ifndef LS_NO_STUCK
#define LS_STUCK
#endif
#ifndef LS_QN
#define LS_QN 32
#endif
#ifndef LS_RX_ATTR
#define LS_RX_ATTR
#endif
#define LS_FN static __attribute__((unused))
#if defined(LS_ACTIVE) || defined(LS_PLACE)
#define LS_LOC                      /* the helper's LOCAL is read */
#endif
#ifndef LS_S_ATTR
#define LS_S_ATTR                   /* a hook may place S (e.g. a section of its own, which it zeroes itself) */
#endif
#ifdef LS_IO_INLINE
#define LS_IO
#else
#define LS_IO __attribute__((noinline))
#endif

#define LS_MAGIC    0x4C53          /* START's seed: LS_MAGIC << 16 | seats << 8 | LS_PADW */
#define LS_SYNC     0xA5            /* a bundle (down); our packets before a span of 0 (v1) */
#define LS_UPSYNC   0xA6            /* our packets once a span of 0 came (v2) */
#define LS_SPAN     0xA7            /* bundles equal to the last one (down) */
#define LS_RATE     0xA8            /* how often we send (down): A8 | frame | runs (1 or LS_UPK) | chk */
#define LS_RESET    0xA9            /* the helper: reset the console (A9 52 53 9E) */
#define LS_UPSYNC3  0xA4            /* our packets once a RATE came (v3): LEAD before the check */
#define LS_LOCAL    0xAA            /* down: AA | to & FF | n | seat | chk: runs [to - n, to) play that seat's own pad */
#define LS_UPLOCAL  0xA3            /* up, a run played alone: A3 | run | its pad, the two before | info | LEAD | chk */
#define LS_NO_PLACE 0xFF            /* LS_PLACE: a LOCAL of no runs names our seat, this for a watcher (S.place) */
#define LS_NONE     31              /* LEAD: fewest bundles held at a step since our last packet (NONE: no step) */
#define LS_EVERY    0x20            /* LEAD: we send every run */
#define LS_RESETS   0x40            /* LEAD: we take RESET */
#define LS_LEAVING  0x80            /* LEAD: our player leaves (ls_leave_watch); the helper idles its pad from here on */
#define LS_STALL    0x80            /* info: we wait for this run's bundle */
#define LS_VALID    0x40            /* info: the low 6 bits are S.aux[run & 3], or the check at run & 3 == 0 */
#define LS_CAP_PARTS 0x01           /* info without LS_VALID (a wait's packets): the check is in parts (helper LS_CAP_PARTS) */
#define LS_CAP_READ2 0x02           /* ... the FIFO is read twice a field (helper LS_CAP_READ2: a shorter window) */
#define LS_CAP_PROBE 0x04           /* ... and run & 7 == 6 carries the probe's age, not drops (helper LS_CAP_PROBE) */
#define LS_CAP_TURN 0x08            /* ... and run & 3 == 2 carries LS_TURN, run & 7 == 7 the drops (helper LS_CAP_TURN) */
#define LS_CAP_PLACE 0x20           /* ... and it takes which seat this console plays (LS_PLACE; helper LS_CAP_PLACE) */
#define LS_CAP_ENDED 0x10           /* ... and at this run our game ended our turn inside a LOCAL: none played alone from it */
#define LS_TURN_MENU 0x10           /* LS_TURN: a menu any pad moves, not a player's turn (helper LS_TURN_MENU) */
#define LS_TURN_HALF 0x20           /* LS_TURN: the game steps every other field now (helper LS_TURN_HALF) */
#define LS_RACE_RUNS 32             /* none plays alone this long after two or more competed: over any delay's frames */
#define LS_UPK      5               /* an unchanged pad goes up every LS_UPK runs (helper LS_UPK) */
#define LS_STALLS   1               /* S.aux indexes, as helper LS_AUX */
#define LS_DROPS    2
#define LS_RX_BAD   3
#define LS_TRANSPORT 12             /* helper LS_TRANSPORT: the slot's bytes; its seat never gets its own slot back */

/* The buttons that leave (make LEAVE=n): 0 A+B+C+Start in every game; 1 X+Y+Z+Start in the LS_ABCS_PLAY games; 2 in every
 * game. */
#ifndef LS_LEAVE_SET
#define LS_LEAVE_SET 0
#endif
#if LS_LEAVE_SET == 2 || (LS_LEAVE_SET == 1 && defined(LS_ABCS_PLAY))
#define LS_LEAVE_XYZ
#ifdef LS_ABCS_PLAY
#define LS_LEAVE_OWN                /* A+B+C+Start goes to the game */
#endif
#ifndef LS_XYZ_CALLS
#define LS_XYZ_CALLS 30
#endif
#define LS_LEAVE_FIELDS LS_XYZ_CALLS
#define LS_LEAVE_RAW(hi, lo) (!(((hi) & 0x08) | ((lo) & 0x70)))     /* a pad's two data bytes, active low: held? */
#else
#define LS_LEAVE_FIELDS 2
#define LS_LEAVE_RAW(hi, lo) (!((hi) & 0x0F))
#endif

#if LS_PADW == 2
typedef unsigned short ls_pad;
#define LS_PAD_SYNC   0xFFFF        /* helper LS_SYNC, LS_ABSENT: pads no player can send */
#define LS_PAD_ABSENT 0xFFFE
#define LS_ABCS       0x0F00        /* Start A C B */
#define LS_START      0x0800
#define LS_XYZS       0x0870
#elif LS_PADW == 4
typedef unsigned int ls_pad;
#define LS_PAD_SYNC   0xFFFFFFFFu
#define LS_PAD_ABSENT 0xFFFFFFFEu
#define LS_ABCS       0x0F000000u
#define LS_START      0x08000000u
#define LS_XYZS       0x08700000u
#elif LS_PADW == LS_TRANSPORT
#define LS_ABCS       0x0F00        /* of the game's own pad word: the hook tests it */
#define LS_XYZS       0x0870
typedef union { unsigned char b[16]; unsigned int w[4]; } ls_pad;      /* 16 bytes: rows index by shifts */
#ifndef LS_LEAVE_OF
#error "a transport hook defines LS_LEAVE_OF(pad): when its player leaves"
#endif
#ifdef LS_KEEPALIVE
#error "no keepalive at the transport width"
#endif
#else
typedef unsigned char ls_pad;
#define LS_PAD_SYNC   0xFF
#define LS_PAD_ABSENT 0xFE
#define LS_ABCS       0x0F
#define LS_START      0x08          /* X, Y, Z are not in it: LS_LEAVE_RAW on the pad's own record */
#endif
#ifdef LS_LEAVE_XYZ
#define LS_LEAVE      LS_XYZS
#else
#define LS_LEAVE      LS_ABCS
#endif
#if LS_SEATS > 8
typedef unsigned short ls_mask;
#else
typedef unsigned char ls_mask;
#endif

enum { LS_IDLE, LS_GOT_SYNC, LS_GOT_SPAN, LS_MASK_LO, LS_MASK_HI, LS_PAD_HI, LS_PAD_LO, LS_BUNDLE_CHK, LS_COUNT,
       LS_SPAN_CHK, LS_RESET1, LS_LOC0 = LS_RESET1 + 4, LS_LOC1, LS_LOC2, LS_LOC3 };

/* run first and armed at +5: rig scripts read them. Byte fields at +4..+15: SH-2 reaches bytes only there. */
static struct {
    unsigned long run;
    unsigned char seats, armed, st, k, c, rate, v2, v3, every, lo, waited, upk;
    ls_mask rem, extra;             /* extra: mask bits past the room's seats */
    unsigned short aux[4];          /* sent in turn after the hash: [0] unused */
    ls_pad local, up_pad;           /* this run's pad; the pad of the last run that went up */
    unsigned long rx_next, up_run;
#ifdef LS_KEEPALIVE
    unsigned char quiet;            /* fields since our last packet */
#endif
#if defined(LS_LAG_PROBE) && defined(LS_PROBE)
    unsigned long probe_v, probe_run;
#endif
#if LS_PADW == 4
    unsigned char pb;               /* the pad byte being read */
#endif
#if LS_PADW == LS_TRANSPORT
    unsigned char pb, txh, txt, txq[32];    /* the slot byte being read; the up queue (an up packet is 17 bytes) */
    unsigned long rxn, txn, ovr;            /* bytes read and written, overruns */
#endif
    ls_pad q[LS_QN][LS_SEATS], last[LS_SEATS], cur[LS_SEATS];
#ifdef LS_READ2
    unsigned char rxing;            /* the main context is in ls_rx: ls_read2() leaves the FIFO to it */
    unsigned char r2;               /* a second read has run (or the hook reads more often): LS_CAP_READ2 */
#endif
#ifdef LS_LOC
    unsigned char lb[3];            /* a LOCAL's bytes */
#endif
#ifdef LS_PLACE
    unsigned char place;            /* our seat now, from 1; 0 not said yet; LS_NO_PLACE a watcher: for drawing only */
#ifdef LS_VIEW
    unsigned char gone, lr;         /* a bit per seat whose player left; our L and R at the last step */
#endif
#endif
#ifdef LS_ACTIVE
    unsigned char lseat, left, tsent;    /* a LOCAL's seat; LEAD said we leave; LS_TURN as last sent */
    unsigned long lfrom, lto;       /* runs [lfrom, lto) are ours to play alone ... */
    unsigned long lcut;             /* ... under this run: where our game ended the turn (~0: it has not) */
    unsigned long lrace;            /* the last run two or more competed at */
#endif
#ifdef LS_STUCK
    unsigned char sending;          /* the main context is in ls_send: ls_stuck() keeps off the UART */
#endif
#ifdef LS_LSR_GONE
    unsigned char gone;             /* LSR reads of 0xFF in a row (stops at LS_LSR_GONE) */
#endif
} S LS_S_ATTR;

#ifdef LS_STUCK
#define LS_SENDING(v) (*(volatile unsigned char *)&S.sending = (v))
#else
#define LS_SENDING(v)
#endif
/* LS_LSR_GONE n: a UART that reads 0xFF (no modem answers) never hangs a read loop, and n such LSR reads in a row are
   a lost call, as the carrier's loss is. */
#ifdef LS_LSR_GONE
#define LS_GONE() (S.gone == LS_LSR_GONE)
#define LS_DRAIN 64                 /* reads per drain: the FIFO holds 16 */
#else
#define LS_GONE() 0
#endif

#if LS_PADW != LS_TRANSPORT
LS_FN unsigned long ls_hash(void);
#endif

/* 32 bits to the 6 a check carries. */
LS_FN unsigned long ls_fold(unsigned long v)
{
    v ^= v >> 16;
    v ^= v >> 8;
    return v ^ v >> 6;
}

#ifdef LS_READ2
#define LS_CAP_R2 (*(volatile unsigned char *)&S.r2 ? LS_CAP_READ2 : 0)
#define LS_RXING (*(volatile unsigned char *)&S.rxing)
#else
#define LS_CAP_R2 0
#endif
#ifdef LS_PLACE
#define LS_PLACE_CAP LS_CAP_PLACE
#else
#define LS_PLACE_CAP 0
#endif
#ifdef LS_ACTIVE
#define LS_TURN_CAP LS_CAP_TURN
#define LS_TURN_SLOT(r) (((r) & 3) == 2)
#define LS_AUX_RAW(r) (LS_TURN_SLOT(r) ? (unsigned long)(S.tsent = (unsigned char)(LS_TURN)) : \
                       S.aux[((r) & 7) == 7 ? LS_DROPS : (r) & 3])
#define LS_LOCAL_NOW() ls_local_now()
#define LS_END_CAP (S.lcut == S.run ? LS_CAP_ENDED : 0)
LS_FN int ls_local_now(void);
#else
#define LS_TURN_CAP 0
#define LS_END_CAP 0
#define LS_AUX_RAW(r) S.aux[(r) & 3]
#endif
#if defined(LS_LAG_PROBE) && defined(LS_PROBE)
#define LS_PROBE_CAP LS_CAP_PROBE
#define LS_PROBE_SLOT(r) (((r) & 7) == 6)
#define LS_AUX_OF(r) (LS_PROBE_SLOT(r) ? ls_probe_age() : LS_AUX_RAW(r))
/* Saturated, not wrapped: a change the helper never saw reads as old, never as a later one. */
LS_FN unsigned long ls_probe_age(void)
{
    unsigned long a = S.run - S.probe_run;

    return a < 63 ? a : 63;
}
#else
#define LS_PROBE_CAP 0
#define LS_PROBE_SLOT(r) 0
#define LS_AUX_OF(r) LS_AUX_RAW(r)
#endif
#ifdef LS_PARTS_AT
#define LS_PARTS
#endif
#ifdef LS_PARTS
#define LS_CAPS (LS_CAP_PARTS | LS_CAP_R2 | LS_PROBE_CAP | LS_TURN_CAP | LS_END_CAP | LS_PLACE_CAP)
#ifdef LS_PARTS_AT
static const unsigned long ls_part_at[3];
LS_FN unsigned long ls_part(int p)
{
    unsigned long at = ls_part_at[p - 1];

    return at ? *(volatile unsigned long *)at : 0;
}
#else
LS_FN unsigned long ls_part(int p);
#endif
/* The check at run & 3 == 0 is part (run >> 2) & 3: 0 ls_hash(), 1 fields per frame, 2 a field count, 3 the CD status. */
LS_FN unsigned long ls_check(void)
{
    int p = (int)(S.run >> 2) & 3;

    return p ? ls_fold(ls_part(p)) : ls_hash();
}
#else
#define LS_CAPS (LS_CAP_R2 | LS_PROBE_CAP | LS_TURN_CAP | LS_END_CAP | LS_PLACE_CAP)
#define ls_check ls_hash
#endif

#define LS_UART  ((volatile unsigned char *)0x25895001)    /* 16550, registers 4 bytes apart */
#define LS_QUIRK (*(volatile unsigned char *)0x2582503D)
#define LS_RBR 0
#define LS_THR 0
#define LS_LSR 20
#define LS_MSR 24

#if defined(HARNESS)
/* Rx head (driver), rx tail, tx head; rx ring +0x10, tx ring +0x90. */
#define LS_MBP ((volatile unsigned char *)(LS_MB))
LS_FN unsigned char ls_rd(int r)
{
    unsigned char v;

    if (r != LS_RBR)
        return r == LS_LSR ? 0x60 | (LS_MBP[0] != LS_MBP[1]) : 0x80;
    v = LS_MBP[0x10 + LS_MBP[1]];
    LS_MBP[1] = (LS_MBP[1] + 1) & 0x7F;
    return v;
}

LS_FN void ls_wr(unsigned char v)
{
    LS_MBP[0x90 + LS_MBP[2]] = v;
    LS_MBP[2] = (LS_MBP[2] + 1) & 0x3F;
}
#define LS_SNAP() do { if (LS_MBP[0x151]) { LS_MBP[0x150] = 1; while (LS_MBP[0x150]) ; } } while (0)
#elif !defined(LS_HOST)
LS_FN unsigned char LS_IO ls_rd(int r)
{
    unsigned char v = LS_UART[r];
    LS_QUIRK = 0;
    return v;
}

LS_FN void LS_IO ls_wr(unsigned char v)
{
    LS_UART[LS_THR] = v;
    LS_QUIRK = 0;
}
#define LS_SNAP()
#endif

#ifndef LS_HOST
LS_FN unsigned long ls_mask_irq(void)
{
    unsigned long sr;
    __asm__ volatile("stc sr,%0" : "=r"(sr));
    __asm__ volatile("ldc %0,sr" : : "r"(sr | 0xF0) : "memory");
    return sr;
}

LS_FN void ls_unmask_irq(unsigned long sr)
{
    __asm__ volatile("ldc %0,sr" : : "r"(sr) : "memory");
}

#define LS_MASK_ALL() __asm__ volatile("stc sr,r0\n\tor #0xF0,r0\n\tldc r0,sr" : : : "r0", "memory")
#define LS_R8(a) (*(volatile unsigned char *)(a))
#define LS_W8(a, v) (*(volatile unsigned char *)(a) = (v))
#define LS_R32(a) (*(volatile unsigned long *)(a))
#define LS_W16(a, v) (*(volatile unsigned short *)(a) = (v))
#define LS_W32(a, v) (*(volatile unsigned long *)(a) = (v))
#define LS_JSR(a) ((void (*)(void))(a))()
#define LS_JMP(a) do { __asm__ volatile("jmp @%0\n\tnop" : : "r"(a)); __builtin_unreachable(); } while (0)
#endif

#if LS_PADW != LS_TRANSPORT
#define LS_LEAVE_SAY 0x3C
#define LS_LEAVE_LAST (LS_LEAVING + LS_LEAVE_SAY + 7)
#define LS_LEAVE_NOT (LS_LEAVING - LS_LEAVE_FIELDS)
static unsigned char ls_lv;         /* LS_LEAVE_NOT + the calls in a row LS_LEAVE is held: LS_LEAVING, it leaves */
#endif
#if !defined(LS_HOST) || defined(LS_HOST_SYSRES)
#define LS_IGR_EXECDMP 0x0600026C   /* Aether's in-game-reset guard is installed when SYS_EXECDMP points at it */
#define LS_IGR_GUARD   0x060003C0
#ifdef LS_IGR_DIAG
#include "igrdiag.h"
/* "IGR3 guard sum first last" (Aether's stub home 0x06002800-0x06002D47) to the helper before the leave; then ~0.2 s
 * more, so the modem has sent it before a SYSRES hangs up. */
LS_FN void __attribute__((noinline)) ls_igr_diag(void)
{
    char o[IGR_DIAG_MAX];
    unsigned int v[4], s = 0, t;
    int i, n;

    for (i = 0; i < 0x152; i++)
        s += (unsigned int)LS_R32(0x06002800 + 4 * i);
    v[0] = (unsigned int)LS_R32(LS_IGR_EXECDMP);
    v[1] = s;
    v[2] = (unsigned int)LS_R32(0x06002800);
    v[3] = (unsigned int)LS_R32(0x06002D44);
    n = igr_diag_fmt(o, '3', v, 4);
    for (i = 0; i < n; i++) {
        for (t = 200000; t && !(ls_rd(LS_LSR) & 0x20); t--)
            ;
        ls_wr((unsigned char)o[i]);
    }
    for (t = 200000; t && !(ls_rd(LS_LSR) & 0x40); t--)
        ;
    for (t = 0x200000; t; t--)
        __asm__ volatile("");
}
#endif
#ifndef LS_HALT
#define LS_HALT() for (;;)
#endif
#define LS_STOP_COLOUR 0x021F       /* orange: no colour Aether's return shows */
#define LS_LITE_MARK 0x4C495445UL   /* "LITE" (then its complement), then the switchboard's SYSRES stub (igrkeep.c, #20) */
/* RESET from the helper, a leave or a lost call: back to Aether through its guard, keeping the call (its stub takes a
 * set HIRQ DCHG for a lid exit, so clear it first); with no guard, the Lite mark's stub reboots the disc; else, or
 * if that did not take, the console stops on a solid colour. Never returns. */
LS_FN void __attribute__((noinline, noreturn)) ls_sysres(void)
{
    unsigned long g = LS_IGR_GUARD;

    LS_MASK_ALL();
#ifdef LS_IGR_DIAG
    ls_igr_diag();
#endif
    __asm__("" : "+r"(g));
#ifndef LS_NO_GUARD
    if (LS_R32(g - (LS_IGR_GUARD - LS_IGR_EXECDMP)) == g) {
#ifdef LS_GUARD_PREP
        LS_GUARD_PREP();                    /* the hook's own before the guard (a game whose loads overwrite the stub) */
#endif
        LS_W16(0x25890008, (unsigned short)~0x0020);
        LS_JMP(g);
    }
    if (LS_R32(g) == LS_LITE_MARK) {       /* the mark's second word is not read: hooks with no room (Oasis) */
#ifdef LS_LITE_PREP
        LS_LITE_PREP();                     /* the hook's own before the disc's reboot (a 352 game: the 320 clock) */
#endif
        LS_JSR(g + 8);
    }
#endif
    LS_W32(0x25F800AC, 0x0003FFFF);         /* back screen: one colour, the last word of VDP2 VRAM */
    LS_W16(0x25E7FFFE, LS_STOP_COLOUR);
    LS_W16(0x25F80020, 0);                  /* BGON: no scroll screen */
    LS_W32(0x25F800F0, 0);                  /* PRISA-PRISD: no sprite */
    LS_W32(0x25F800F4, 0);
    LS_W16(0x25F800EC, 0);                  /* CCCTL */
    LS_HALT();
}
#endif

/* From a vblank, LS_LEAVE held or not: held LS_LEAVE_FIELDS calls in a row in a session leaves, let go or not (no sync).
 * The reset comes 4 to 7 calls after a packet has said so (ls_send), or 67 if none can go up: the helper's leave
 * and the console's are one. */
#ifdef LS_LEAVE_XYZ                         /* for a watch that looks every 4th field: the hold counts as in the others */
#define LS_LEAVE_4(watch, held) do { int k_ = 4; while (k_--) watch(held); } while (0)
#else
#define LS_LEAVE_4(watch, held) watch(held)
#endif
#if LS_PADW != LS_TRANSPORT
#ifdef LS_WAIT_LEAVE
LS_FN void __attribute__((noinline)) ls_leave_watch(int held)
#else
LS_FN void ls_leave_watch(int held)
#endif
{
    if (!S.seats || (!held && !(ls_lv & LS_LEAVING)))
        ls_lv = LS_LEAVE_NOT;
    else if (++ls_lv >= LS_LEAVE_LAST)
        ls_sysres();
}
#endif

#ifdef LS_LEAVE_QUIET
static unsigned char ls_lq, ls_lb;
/* For a hook whose steps stop for a while (a load, a wait for the other console): its step calls ls_leave_step() in
 * ls_leave_watch()'s place and its vblank ls_leave_field(), once a field, each with this console's own A+B+C+Start
 * held or not. While steps run only they count, so a leave in play comes at the run it always did; after
 * LS_LEAVE_QUIET fields with no step the fields count instead, two held in a row. The field's call makes no SMPC or
 * UART access of its own before the leave. A hook may read ls_lq (the quiet fields so far) and zero it where its own
 * loop shows a pass has begun. LS_LEAVE_HOLD(1) to (0), around a call that must not be cut short (lssave.h: the
 * console's own backup RAM): no field leaves between them, and the quiet fields do not count; one held through the
 * call leaves once it is over. */
#define LS_LEAVE_HOLD(v) (*(volatile unsigned char *)&ls_lb = (v))
LS_FN void ls_leave_step(int held)
{
    ls_lq = 0;
    ls_leave_watch(held);
}

LS_FN void ls_leave_field(int held)
{
    if (ls_lb)
        return;
    if (ls_lq < LS_LEAVE_QUIET)
        ls_lq++;
    else
        ls_leave_watch(held);
}
#endif

LS_FN unsigned char __attribute__((noinline)) ls_chk(unsigned char a, unsigned char b)
{
    return (unsigned char)(((a << 1) | (a >> 7)) ^ b);
}

/* START's seed: the room's seats, if it is a session of this game's wire. */
LS_FN int ls_seed_seats(unsigned long d)
{
    int n = (d >> 8) & 0xFF;

    return (d >> 16) == LS_MAGIC && (d & 0xFF) == LS_PADW && n >= 1 && n <= LS_SEATS ? n : 0;
}

LS_FN int ls_take_seed(unsigned long d)
{
    int i, n = ls_seed_seats(d);

    S.seats = (unsigned char)n;
    S.extra = (ls_mask)~0U;
    for (i = 0; i < n; i++)                 /* no shift by a variable: SH-2's is libgcc's */
        S.extra <<= 1;
    return n;
}

/* A bundle: A5 | frame & FF | mask of changed seats (1-8, then 9-10 past 8 seats) | each changed pad, high byte first |
   chk. A span: A7 | frame | n | chk, n bundles equal to the last (n 0: the helper takes A6). A rate: A8 | frame |
   runs | chk. The byte after any A9 is taken as RESET's second, so the helper puts a 00 after a packet ending A9. */
LS_FN void LS_RX_ATTR ls_rx_byte(unsigned char b)
{
    int i, k, st = S.st;
    unsigned long n;
    unsigned char c = S.c;

#ifdef LS_LOC
    S.c = ls_chk(st <= LS_GOT_SPAN || st == LS_LOC0 ? 0x5A : c, b);
#else
    S.c = ls_chk(st <= LS_GOT_SPAN ? 0x5A : c, b);     /* dead in the states that take no check */
#endif
    if (st <= LS_GOT_SPAN) {
        if (st && b == (unsigned char)S.rx_next && S.rx_next - S.run < LS_QN) {
            st = st == LS_GOT_SYNC ? LS_MASK_LO : LS_COUNT;
        } else {
            st = b == LS_SYNC ? LS_GOT_SYNC : b == LS_SPAN || b == LS_RATE ? LS_GOT_SPAN :
#ifdef LS_LOC
                 b == LS_LOCAL ? LS_LOC0 :
#endif
                 b == LS_RESET ? LS_RESET1 : LS_IDLE;
            S.rate = b == LS_RATE;
        }
#ifdef LS_LOC
    } else if (st >= LS_LOC0) {
        if (st < LS_LOC3) {
            S.lb[st++ - LS_LOC0] = b;
        } else {
            st = LS_IDLE;
#ifdef LS_PLACE
            if (b == c && !S.lb[1]) {
                S.place = S.lb[2] < S.seats ? S.lb[2] + 1 : LS_NO_PLACE;
#ifdef LS_VIEW
                S.gone = S.lb[0];
#endif
            } else
#endif
            if (b != c || S.lb[2] >= S.seats) { /* no such seat here: its row would hold nobody's pad */
                S.aux[LS_RX_BAD]++;
            } else {                        /* `to` is within 128 runs of ours */
#ifdef LS_ACTIVE
                n = S.run + (signed char)(S.lb[0] - (unsigned char)S.run);
                if (S.lcut == ~0UL || n - S.lb[1] > S.lcut) {   /* not the stretch our game has ended */
                    S.lto = n;
                    S.lfrom = n - S.lb[1];
                    S.lseat = S.lb[2];
                    S.lcut = ~0UL;
                }
#endif
            }
        }
#endif
    } else if (st >= LS_RESET1) {
        st = b == (st == LS_RESET1 ? 0x52 : st == LS_RESET1 + 1 ? 0x53 : 0x9E) ? st + 1 : LS_IDLE;
        if (st == LS_RESET1 + 3)
            ls_sysres();
    } else if (st <= LS_MASK_HI) {
#if LS_SEATS > 8
        if (b & (ls_mask)(st == LS_MASK_LO ? S.extra : S.extra >> 8)) {
#else
        if (b & S.extra) {
#endif
            st = LS_IDLE;
            S.aux[LS_RX_BAD]++;
            goto out;
        }
#if LS_SEATS > 8
        if (st == LS_MASK_HI) {
            S.rem |= (ls_mask)(b << 8);
        } else {
            S.rem = b;
            if (S.seats > 8) {
                st = LS_MASK_HI;
                goto out;
            }
        }
#else
        S.rem = b;
#endif
        for (i = 0; i < LS_SEATS; i++)
            S.cur[i] = S.last[i];
        S.k = 0;
#if LS_PADW == LS_TRANSPORT || LS_PADW == 4
        S.pb = 0;
#endif
        st = S.rem ? LS_PAD_HI : LS_BUNDLE_CHK;
    } else if (st <= LS_PAD_LO) {
        ls_mask r = S.rem;

        k = S.k;
        while (!(r & 1)) {
            r >>= 1;
            k++;
        }
#if LS_PADW == 2
        if (st == LS_PAD_HI) {
            S.cur[k] = (ls_pad)(b << 8);
            st = LS_PAD_LO;
        } else {
            S.cur[k++] |= b;
            r >>= 1;
            st = r ? LS_PAD_HI : LS_BUNDLE_CHK;
        }
#elif LS_PADW == 4
        S.cur[k] = S.pb ? S.cur[k] << 8 | b : b;
        if (++S.pb == 4) {
            S.pb = 0;
            k++;
            r >>= 1;
            st = r ? LS_PAD_HI : LS_BUNDLE_CHK;
        }
#elif LS_PADW == LS_TRANSPORT
        S.cur[k].b[S.pb] = b;
        if (++S.pb == LS_PADW) {
            S.pb = 0;
            k++;
            r >>= 1;
            st = r ? LS_PAD_HI : LS_BUNDLE_CHK;
        }
#else
        S.cur[k++] = b;
        r >>= 1;
        st = r ? LS_PAD_HI : LS_BUNDLE_CHK;
#endif
        S.rem = r;
        S.k = (unsigned char)k;
    } else if (st == LS_COUNT) {
        S.k = b;
        st = LS_SPAN_CHK;
    } else {
        i = st;
        st = LS_IDLE;
        if (b != c) {
            S.aux[LS_RX_BAD]++;
        } else if (i == LS_BUNDLE_CHK) {    /* stored as a span of 1 */
            for (i = 0; i < LS_SEATS; i++)
                S.last[i] = S.cur[i];
            k = 1;
            goto store;
        } else if (S.rate) {
            S.v2 = S.v3 = 1;
            S.every = S.k == 1;
        } else {
            k = S.k;
            if (!k)
                S.v2 = 1;
store:
            for (n = S.rx_next; k && n - S.run < LS_QN; k--, n++)
                for (i = 0; i < LS_SEATS; i++)
                    S.q[n % LS_QN][i] = S.last[i];
            S.rx_next = n;
        }
    }
out:
    S.st = (unsigned char)st;
}

/* LSR. An overrun lost bytes after those the FIFO holds: they go too, and the parser resyncs after the gap. */
#ifdef LS_LSR_GONE
LS_FN void ls_drain(void)
{
    unsigned char n = LS_DRAIN;

    while ((ls_rd(LS_LSR) & 1) && n--)
        (void)ls_rd(LS_RBR);
}
#else                               /* a macro: the hooks without LS_LSR_GONE keep their bytes */
#define ls_drain() while (ls_rd(LS_LSR) & 1) (void)ls_rd(LS_RBR)
#endif

LS_FN unsigned char __attribute__((noinline)) ls_lsr(void)
{
    unsigned char s = ls_rd(LS_LSR);

#ifdef LS_LSR_GONE
    if (s == 0xFF) {
        if (!LS_GONE())
            S.gone++;
        return 0;
    }
    S.gone = 0;
#endif
    if (s & 2) {
        S.aux[LS_RX_BAD]++;
#if LS_PADW == LS_TRANSPORT
        S.ovr++;
#endif
        S.st = LS_IDLE;
        ls_drain();
        s &= ~1;
    }
    return s;
}

#if LS_PADW == LS_TRANSPORT
/* The FIFO takes up to 16 queued bytes once it says empty. */
LS_FN void ls_tx(void)
{
    int n = 16;

    if (S.txh == S.txt || !(ls_lsr() & 0x20))
        return;
    while (n-- && S.txh != S.txt) {
        ls_wr(S.txq[S.txt++ & 31]);
        S.txn++;
    }
}
#endif

LS_FN void ls_rx(void)
{
    int n = 48;

#ifdef LS_READ2
    LS_RXING = 1;
#endif
    while (n-- && (ls_lsr() & 1)) {
        ls_rx_byte(ls_rd(LS_RBR));
#if LS_PADW == LS_TRANSPORT
        S.rxn++;
#endif
    }
#if LS_PADW == LS_TRANSPORT
    ls_tx();
#endif
#ifdef LS_READ2
    LS_RXING = 0;
#endif
}

#ifdef LS_READ2
/* The second FIFO read of a field (#20, B1 point 5), from the hook's mid-field interrupt: it only fills the queue
   sooner, so a bundle is never played at another run. An interrupt that lands inside the main context's ls_rx() reads
   nothing (the parser is that read's); with no session (no seats), nothing either. The cap goes up only once one has
   run, so a hook whose interrupt never fires keeps the helper's full window. */
LS_FN void ls_read2(void)
{
    if (!S.seats)
        return;
    S.r2 = 1;
    if (!LS_RXING)
        ls_rx();
}
#endif

#if LS_PADW == LS_TRANSPORT
/* A byte for the up queue (full: the FIFO drains and the down bytes are read meanwhile). */
LS_FN unsigned char __attribute__((noinline)) ls_out(unsigned char c, unsigned char b)
{
    long i;

    for (i = 200000; i && (unsigned char)(S.txh - S.txt) >= sizeof S.txq; i--)
        ls_rx();
    S.txq[S.txh++ & 31] = b;
    return ls_chk(c, b);
}

LS_FN int ls_pad_ne(const ls_pad *a, const ls_pad *b)
{
    return a->w[0] != b->w[0] || a->w[1] != b->w[1] || a->w[2] != b->w[2];
}

/* An up packet: sync | run & FF | the slot | info | (v3) LEAD | chk, queued for ls_tx. */
LS_FN void ls_send(ls_pad pad, unsigned char info)
{
    unsigned char c;
    int i;
#ifdef LS_TX_MASKED
    unsigned long sr = ls_mask_irq();
#endif

    (void)ls_out(0, S.v3 ? LS_UPSYNC3 : S.v2 ? LS_UPSYNC : LS_SYNC);
    c = ls_out(0x5A, (unsigned char)S.run);
    for (i = 0; i < LS_PADW; i++)
        c = ls_out(c, pad.b[i]);
    c = ls_out(c, info);
    if (S.v3) {
        i = S.lo | (S.every ? LS_EVERY : 0) | LS_RESETS | (LS_LEAVE_OF(pad) ? LS_LEAVING : 0);
        c = ls_out(c, (unsigned char)i);
        S.lo = LS_NONE;
    }
    (void)ls_out(0, c);
    ls_tx();
#ifdef LS_TX_MASKED
    ls_unmask_irq(sr);
#endif
}
#else
LS_FN unsigned char __attribute__((noinline)) ls_out(unsigned char c, unsigned char b)
{
    ls_wr(b);
    return ls_chk(c, b);
}

/* LEAD's leave, marked as said: the reset counts from here (LS_LEAVE_NOT of a short hold has LS_LEAVE_SAY's bits). */
#ifdef LS_ACTIVE
#define LS_SAY() (S.left ? ls_lv |= LS_LEAVE_SAY : 0)
#elif defined(LS_NO_WATCH)
#define LS_SAY() ls_lv
#elif LS_LEAVE_FIELDS <= 4
#define LS_SAY() (ls_lv |= LS_LEAVE_SAY)
#else
#define LS_SAY() (ls_lv & LS_LEAVING ? ls_lv |= LS_LEAVE_SAY : 0)
#endif

/* An up packet: sync | run & FF | pad, high byte first | info | (v3) LEAD | chk. A pad with A+B+C+Start goes without
   its Start (not LS_LEAVE_OWN): no game sees all four, many reset on them. LEAD says a leave once ls_leave_watch has. */
LS_FN void ls_send(ls_pad pad, unsigned char info)
{
    unsigned char c, b = (unsigned char)(pad >> (8 * LS_PADW - 8));
    int i;
#ifdef LS_TX_MASKED
    unsigned long sr = ls_mask_irq();
#endif

#if !defined(LS_LEAVE_OWN) && !defined(LS_ACTIVE)
    if ((b & 0x0F) == 0x0F
#ifdef LS_SENDS_SYNC
        && b != 0xFF                                /* LS_PAD_SYNC */
#endif
        )
        b -= 0x08;
#endif
    LS_SENDING(1);
    for (i = 20000; i && !(ls_lsr() & 0x20); i--)
        ;
    ls_wr(S.v3 ? LS_UPSYNC3 : S.v2 ? LS_UPSYNC : LS_SYNC);
    c = ls_out(0x5A, (unsigned char)S.run);
#if LS_PADW == 4
    c = ls_out(ls_out(ls_out(ls_out(c, b), (unsigned char)(pad >> 16)), (unsigned char)(pad >> 8)), (unsigned char)pad);
#elif LS_PADW == 2
    c = ls_out(ls_out(c, b), (unsigned char)pad);
#else
    c = ls_out(c, b);
#endif
    c = ls_out(c, info);
    if (S.v3) {
        c = ls_out(c, S.lo | (S.every ? LS_EVERY : 0) | LS_RESETS | (LS_SAY() & LS_LEAVING));
        S.lo = LS_NONE;
    }
    ls_wr(c);
    LS_SENDING(0);
#ifdef LS_TX_MASKED
    ls_unmask_irq(sr);
#endif
#ifdef LS_KEEPALIVE
    S.quiet = 0;
#endif
}
#endif

#ifdef LS_ACTIVE
#if LS_PADW != 2 || defined(LS_SENDS_SYNC) || defined(LS_KEEPALIVE) || defined(LS_EARLY_WAIT) || defined(LS_TX_MASKED)
#error "LS_ACTIVE: two-byte pads, and none of LS_SENDS_SYNC, LS_KEEPALIVE, LS_EARLY_WAIT, LS_TX_MASKED"
#endif
/* This run is ours to play alone: inside the LOCAL, and our game still says the turn is ours alone (or a menu). The
   first run it does not ends the LOCAL for good: the wait there says so (LS_CAP_ENDED), and the host ends the stretch. */
LS_FN int __attribute__((noinline)) ls_local_now(void)
{
    unsigned long t;

    if (S.run - S.lfrom >= S.lto - S.lfrom || S.run >= S.lcut)
        return 0;
    t = (unsigned long)(LS_TURN) & (LS_TURN_HALF - 1);
    if ((t == 1UL << S.lseat || t == LS_TURN_MENU) && S.run - S.lrace >= LS_RACE_RUNS)
        return 1;
    S.lcut = S.run;
    return 0;
}

/* The pads this console played at runs r, r - 1, r - 2: the helper must know each exactly, so each goes three times. */
LS_FN void __attribute__((noinline)) ls_send_local(unsigned long r, unsigned char info)
{
    unsigned char c;
    int i;

    for (i = 20000; i && !(ls_lsr() & 0x20); i--)
        ;
    ls_wr(LS_UPLOCAL);
    c = ls_out(0x5A, (unsigned char)r);
    for (i = 0; i < 3; i++) {
        ls_pad p = S.q[(r - i) % LS_QN][S.lseat];

        c = ls_out(ls_out(c, (unsigned char)(p >> 8)), (unsigned char)p);
    }
    c = ls_out(ls_out(c, info), LS_NONE | LS_EVERY | LS_RESETS | (LS_SAY() & LS_LEAVING));
    ls_wr(c);
}

/* This run's row made here, where a bundle would have put it: our pad as it went up (idle once LEAD said we leave),
   idle pads for the rest. The parser drops any bundle it was in the middle of: that one is this run's. */
LS_FN void __attribute__((noinline)) ls_local_row(void)
{
    ls_pad *q = S.q[S.run % LS_QN];
    int i;

    for (i = 0; i < LS_SEATS; i++)
        S.last[i] = q[i] = i == S.lseat ? (ls_pad)(S.left ? 0 : S.up_pad) :
                           S.last[i] == LS_PAD_ABSENT ? LS_PAD_ABSENT : 0;
    S.rx_next++;
    if (S.st < LS_RESET1)
        S.st = LS_IDLE;
}
#endif

#ifdef LS_ACTIVE
#ifndef LS_RUN_ATTR
#define LS_RUN_ATTR
#endif
/* This run's pad and leave, the same in all its packets and in the row made here: A+B+C+Start goes without its Start. */
LS_FN void LS_RUN_ATTR __attribute__((noinline)) ls_run_pad(void)
{
    if ((S.local & LS_ABCS) == LS_ABCS)
        S.local -= LS_START;
    S.up_pad = S.local;
    S.left |= ls_lv & LS_LEAVING;
}
#endif

#ifdef LS_VIEW
/* The seat this console shows, `seat` before: its own, a watcher's by L and R (lr: our pad's R 0x80, L 0x08), past who
   left. For drawing only. */
LS_FN int ls_view(int seat, int lr)
{
    int i = S.seats, press = lr & ~S.lr & 0x88;

    S.lr = (unsigned char)lr;
    if (S.place && S.place <= S.seats)
        return S.place - 1;
    if (S.place != LS_NO_PLACE || !press || press == 0x88)
        return seat;
    do {
        if (press & 0x80)
            seat = seat + 1 < S.seats ? seat + 1 : 0;
        else
            seat = seat ? seat - 1 : S.seats - 1;
    } while (--i && S.gone >> seat & 1);
    return seat;
}
#endif

/* info 0: a step's packet, with S.aux[run & 3] or the hash; else LS_STALL, with neither (one may go before the run's
   step). The helper takes a run's first packet only: later ones carry the pad that one had. */
LS_FN void ls_send_up(unsigned char info)
{
    unsigned long v;

    if (S.up_run != S.run) {
        S.up_run = S.run;
#ifdef LS_ACTIVE
        ls_run_pad();
#else
        S.up_pad = S.local;
#endif
        S.waited = 0;
    }
    if (!info) {
#if LS_PADW == LS_TRANSPORT
        v = LS_AUX_OF(S.run);               /* no hash: each console runs its own side of a transport game */
        info = S.run & 3 ? LS_VALID | (v & 0x3F) : 0;
#else
        v = S.run & 3 ? LS_AUX_OF(S.run) : ls_check();
        info = LS_VALID | (v & 0x3F);
#endif
    }
    ls_send(S.up_pad, info);
}

#ifdef DIAG
/* Bench only: held about 2 s at one run, send D7 x4, a byte count and work RAM high (rig/sbdiag.py writes it to a
   file). */
LS_FN void ls_dump(void)
{
    static const unsigned char head[8] = { 0xD7, 0xD7, 0xD7, 0xD7, 0, 0x10, 0, 0 };   /* the byte count, 0x100000 */
    unsigned long a;

    for (a = 0x26000000 - 8; a < 0x26100000; a++) {
        while (!(ls_rd(LS_LSR) & 0x20))
            ;
        ls_wr(a < 0x26000000 ? head[a - (0x26000000 - 8)] : *(const volatile unsigned char *)a);
    }
}
#endif

LS_FN int ls_have(void)
{
    return S.rx_next > S.run;
}

LS_FN ls_pad ls_pad_of(int seat)
{
    return S.q[S.run % LS_QN][seat];
}

/* Read what has come, and note the fewest bundles held at a step for LEAD. */
LS_FN void ls_poll(void)
{
    ls_rx();
    if (S.rx_next - S.run < S.lo)
        S.lo = (unsigned char)(S.rx_next - S.run);
}

/* Once per run, S.local set: send it if it must go up (v2: changed, every LS_UPK runs, after a wait, or before
   one; else the helper plays the pad of the run before). */
LS_FN void ls_offer(void)
{
#ifdef LS_ACTIVE
    unsigned long rt = (unsigned long)(LS_TURN) & (LS_TURN_MENU - 1);

    if (rt & (rt - 1))
        S.lrace = S.run;                    /* a pad sampled here is played as ever: its frame is no console's alone */
#endif
#if defined(LS_LAG_PROBE) && defined(LS_PROBE)
    unsigned long pv = (unsigned long)(LS_PROBE);

    if (pv != S.probe_v) {
        S.probe_v = pv;
        S.probe_run = S.run;
    }
#endif
#ifdef LS_PADLOG
#if LS_PADW == 4
    ((volatile unsigned short *)(LS_MBP + 0xD0))[S.run & 63] = (unsigned short)(S.local >> 16);  /* the button word */
#else
    ((volatile unsigned short *)(LS_MBP + 0xD0))[S.run & 63] = S.local;
#endif
#endif
#ifdef LS_EARLY_WAIT
    if (S.v2 && S.up_run == S.run && !LS_PROBE_SLOT(S.run))     /* a wait in the pad read already sent it */
        ;
    else
#endif
#ifdef LS_ACTIVE
    if (LS_LOCAL_NOW() && S.rx_next == S.run) {
        unsigned long v;

        S.up_run = S.run;
        ls_run_pad();
        S.waited = 0;
        S.lo = LS_NONE;
        ls_local_row();
        v = S.run & 3 ? LS_AUX_OF(S.run) : ls_check();
        ls_send_local(S.run, LS_VALID | (v & 0x3F));
    } else if (LS_TURN_SLOT(S.run) && (unsigned char)(LS_TURN) != S.tsent) {
        ls_send_up(0);                      /* a turn change goes up at its next slot, pad changed or not */
    } else
#endif
#if LS_PADW == LS_TRANSPORT
    if (!S.v2 || S.every || !S.upk || ls_pad_ne(&S.local, &S.up_pad) || S.waited || S.rx_next <= S.run)
#else
    if (!S.v2 || S.every || !S.upk || S.local != S.up_pad || S.waited || S.rx_next <= S.run)
#endif
        ls_send_up(0);
    if (++S.upk == LS_UPK)
        S.upk = 0;
}

#if defined(LS_FREEZE) || defined(LS_STUCK)
#define LS_WAITED (*(volatile unsigned char *)&S.waited)     /* an interrupt reads it */
#define LS_WAIT_IN() (LS_WAITED = 2)
#define LS_WAIT_OUT() (LS_WAITED = 1)
/* In ls_wait: an interrupt must not run game work then (the game's state moves only with runs). */
LS_FN int ls_waiting(void)
{
    return LS_WAITED == 2;
}

/* This run's step held, interrupts open, until done(): the hook's interrupt work asks ls_waiting() and moves no game
   state meanwhile. No UART access, so it races no interrupt's ls_rx(). */
LS_FN void ls_hold(int (*done)(void))
{
    LS_WAITED = 2;
    while (!done())
        ;
    LS_WAITED = 1;
}
#else
#define LS_WAIT_IN() (S.waited = 1)
#define LS_WAIT_OUT()
#endif

#ifdef LS_WAIT_LEAVE
#ifndef LS_HOST
#define LS_SMPC ((volatile unsigned char *)0x20100001)
#define LS_VBLANK() (*(volatile unsigned short *)0x25F80004 & 8)
#define LS_IST (*(volatile unsigned long *)0x25FE00A4)
#endif
#define LS_IST_SMPC 0x80UL
#ifndef LS_WAIT_DONE_ATTR
#define LS_WAIT_DONE_ATTR LS_WAIT_LEAVE
#endif
static struct { unsigned long theirs; int n, vb; } ls_wl;       /* n: this wait's vblanks */

/* Each pass of a masked wait: vblanks are polled, and from the 60th every 4th asks for the pads (SMPC User's Manual:
   INTBACK from 300 us after V-BLANK-IN), the next one takes the answer. A running command holds the count. */
LS_WAIT_LEAVE static void __attribute__((noinline)) ls_wait_leave(void)
{
    volatile unsigned char *p = LS_SMPC;                /* every other byte: IREG0 +0, OREG0 +0x20, SR +0x60, SF +0x62 */
    int vb = LS_VBLANK(), i;

    __asm__("" : "+r"(p));                              /* one address, not five */
    if (vb == ls_wl.vb)
        return;
    ls_wl.vb = vb;
    if (!vb || p[0x62] & 1 || ++ls_wl.n < 60)
        return;
    if (ls_wl.n == 60)
        ls_wl.theirs = LS_IST & LS_IST_SMPC;            /* the game's own answer is still to be taken */
    i = ls_wl.n & 3;
    if (i == 1) {
        for (p += 0x20, i = 6; p += 2, --i && *p == 0xFF; )     /* a multitap's empty sockets */
            ;
        i = *p < 0x20 && LS_LEAVE_RAW(p[2], p[4]);      /* a pad; no pad: port 2's status, 0xF0 up, is here */
        LS_LEAVE_4(ls_leave_watch, i);
    } else if (!i) {
        if (p[0x60] & 0x20)
            *p = 0x40;                                  /* more data waits: drop it */
        for (i = 3000; i; i--)
            __asm__ __volatile__("");
        p[0x62] = 1;
        *p = 0;
        p[2] = 0x0A;
        p[4] = 0xF0;
        p[0x1E] = 0x10;
    }
}

/* The wait is over: our last answer is let in and its interrupt taken back, unless the game had one of its own due. */
LS_WAIT_DONE_ATTR static void __attribute__((noinline)) ls_wait_done(void)
{
    if (ls_wl.n >= 60) {
        while (LS_SMPC[0x62] & 1)
            ;
        if (!ls_wl.theirs)
            LS_IST = ~LS_IST_SMPC;
    }
    ls_wl.n = 0;
}
#undef LS_WAIT_OUT
#ifdef LS_STUCK
#define LS_WAIT_OUT() (ls_wait_done(), LS_WAITED = 1)
#else
#define LS_WAIT_OUT() ls_wait_done()
#endif
#endif

/* Until this run's bundle is in, or the call is gone: S.seats 0 (play on as the stock disc), or with LS_DROP_RESETS
 * SMPC SYSRES once the carrier reads low twice in a row. */
LS_FN void ls_wait(void)
{
    unsigned short spins = 0;
    unsigned char reps = 0;
#ifdef LS_ACTIVE
    unsigned char again = 0;
#endif
#ifdef LS_DROP_RESETS
    unsigned char low = 0;
#endif
#ifdef DIAG
    unsigned char held = 0;
#endif

    S.aux[LS_STALLS]++;
#ifdef LS_EARLY_WAIT
    S.lo = 0;
#endif
    ls_send_up(LS_STALL | LS_CAPS);         /* v1: earns the helper's budget for this bundle */
    LS_WAIT_IN();
    for (;;) {
#ifdef LS_WAIT_SPIN
        LS_WAIT_SPIN();
#endif
#ifdef LS_WAIT_LEAVE
        ls_wait_leave();
#endif
        ls_rx();
#ifdef LS_ACTIVE
        if (LS_LOCAL_NOW() && S.rx_next == S.run)
            ls_local_row();                 /* the LOCAL came while we waited for this run's bundle */
#endif
        if (S.rx_next > S.run) {
            LS_WAIT_OUT();
            if (S.v2)
                ls_send(S.up_pad, LS_CAPS);     /* the bundle came: the helper times its round trip */
            return;
        }
#ifdef LS_DROP_RESETS
        if (!LS_GONE() && (ls_rd(LS_MSR) & 0x80)) {
            low = 0;
        } else if (++low == 2) {            /* low on two reads in a row: a one-read glitch is not a lost call */
            ls_sysres();
            S.seats = 0;
            LS_WAIT_OUT();
            return;
        }
#else
        if (LS_GONE() || !(ls_rd(LS_MSR) & 0x80)) {
            S.seats = 0;
            LS_WAIT_OUT();
            return;
        }
#endif
        if (++spins == 0x2000) {            /* about 30 ms of A-bus polls */
            spins = 0;
#ifdef LS_ACTIVE
            /* at or past a local span's end the helper may lack a pad we played: the last 24 runs' again, in turn */
            if (S.lto != S.lfrom && S.run - S.lfrom <= S.lto - S.lfrom && S.run >= 3)
                ls_send_local(S.run - 1 - 3 * (again++ & 7), LS_STALL | LS_CAPS);
#endif
            if (!S.v2 || !(++reps & 15))    /* v2: every ~0.5 s, as every packet queues on a modem line */
                ls_send_up(LS_STALL | LS_CAPS);
#ifdef DIAG
            if (++held == 64)
                ls_dump();
#endif
        }
    }
}

/* A step's whole exchange: S.local goes up if it must, then this run's bundle is waited for. */
LS_FN void ls_next(void)
{
    ls_poll();
    ls_offer();
    if (!ls_have())
        ls_wait();
}

#ifdef LS_MOVIE
static struct {
    unsigned long run, at;          /* the run a STALL last went for, plus 1, and when */
} ls_asked;
/* A movie's pad poll, its run's pad offered: is the bundle in (never a wait)? If not it says so, at once and every half
   second: only a STALL makes the helper send a lost bundle again. After one, the packet ls_wait ends with, once it is
   in. NOW: real video fields, counted while the movie holds its run too. */
LS_FN int ls_ask(unsigned long now)
{
    unsigned long r = S.run + 1;

    if (ls_have()) {
        if (ls_asked.run == r && S.v2)
            ls_send(S.up_pad, LS_CAPS);
        return 1;
    }
    if (ls_asked.run != r || now - ls_asked.at >= 30) {
        ls_asked.run = r;
        ls_asked.at = now;
        ls_send_up(LS_STALL | LS_CAPS);
    }
    return 0;
}
#endif

/* Lockstep starts: bytes from before it are dropped. */
#ifdef LS_STUCK
#ifndef LS_STUCK_ATTR
#define LS_STUCK_ATTR
#endif
#ifndef LS_STUCK_FN
#define LS_STUCK_FN
#endif
#define LS_STUCK_END 54
static struct {                     /* words: SH-2 code for them is the shortest */
    unsigned long run;
    int due, n;                     /* fields to the next report; reports made */
    unsigned int at, w, sum, *next; /* the line's next byte; the value going out, its next digit on top; the check */
    int k;                          /* digits left in w */
    unsigned int v[5];
} ls_sk LS_STUCK_ATTR;

/* From a real vblank, each field after about 1 s without a step: S.run has not moved for 15 s outside a wait, so say
   where the main loop is, six times 10 s apart, then once a minute. Returns the 4 values to fill in when a report starts
   (the pc, sr and pr the vblank interrupted, 0 if the hook cannot tell, and a word of its own), else 0. The line is
   igrdiag.h's, "IGR4 run pc sr pr word", a byte a field; it stops where it is once the main loop runs. */
LS_FN LS_STUCK_FN unsigned int *__attribute__((noinline)) ls_stuck(void)
{
    unsigned int c, i = ls_sk.at, w = ls_sk.w;

    if (ls_sk.run != S.run || !S.seats || LS_WAITED == 2 || *(volatile unsigned char *)&S.sending) {
        ls_sk.run = S.run;
        ls_sk.n = 0;
        ls_sk.due = 900;
        ls_sk.at = LS_STUCK_END;
    } else if (i < LS_STUCK_END) {
        if (!(ls_rd(LS_LSR) & 0x20))
            return 0;
        if (i < 4) {
            c = w >> 24;
            w <<= 8;
        } else if (i >= 52) {
            c = 169 - 3 * i;                /* CR, LF */
        } else if (--ls_sk.k >= 0) {
            c = w >> 28;
            w <<= 4;
            c += c < 10 ? '0' : 'A' - 10;
        } else {
            ls_sk.k = 8;
            c = ' ';
            w = i == 49 ? ls_sk.sum << 24 : *ls_sk.next++;
        }
        ls_sk.w = w;
        ls_sk.sum += c;
        ls_sk.at++;
        ls_wr((unsigned char)c);
    } else if (!--ls_sk.due) {
        ls_sk.due = ++ls_sk.n < 6 ? 600 : 3600;
        ls_sk.at = ls_sk.sum = ls_sk.k = 0;
        ls_sk.w = 0x49475234;               /* "IGR4" */
        ls_sk.next = ls_sk.v;
        ls_sk.v[0] = (unsigned int)S.run;
        return ls_sk.v + 1;
    }
    return 0;
}
#endif

LS_FN void ls_arm(void)
{
    ls_drain();
    S.up_run = ~0UL;
    S.lo = LS_NONE;
    S.armed = 1;
}

#ifdef LS_KEEPALIVE
#ifndef LS_KEEPALIVE_INFO
#define LS_KEEPALIVE_INFO 0
#endif
/* Every field while nothing else went up: an old run the helper ignores, so it can tell a reset console. */
LS_FN void ls_keepalive(void)
{
    if (++S.quiet >= (S.v2 ? 30 : 8) && S.run >= 2) {
        S.run -= 2;                         /* in the vblank interrupt: no step sees it */
        ls_send(0, LS_KEEPALIVE_INFO);
        S.run += 2;
    }
}
#endif
