/* p2hook.h - a game's call on the WiFi adapter on controller port 2: when its visits run, how they begin and end.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * It includes p2link.h (GPL-3.0-only): a program built with it is a combined work under GPL-3.0-only.
 *
 * Only in the module the room program loads when its own call is the adapter's (p2mod/). The visits run once a field, from
 * V-BLANK-IN, so that none falls into the SMPC's pad read:
 *  - ls_p2_isr stands in front of the vector and calls the game's own routine first (a return frame of our own under
 *    it), then visits. Every status read puts it back if the game has set the vector again. V-BLANK-OUT's has one too, that only says
 *    when the game's routine runs.
 *  - a wait with interrupts masked never gets there: its status reads see V-blank begin and visit at that moment. The
 *    interrupt due since then finds its visit made (P2H.owed).
 * LS_P2_LATE (0 or 1, per game): the game's pad request is time-optimised (IREG1 bit 1 clear), so a visit may run on into the
 * picture. The game's V-BLANK-OUT comes in during it: the adapter waits for every bit. A wait in there that sees the next
 * V-blank begin makes its own visit, and the one it cut off returns without a word.
 * Between two V-BLANK-INs, only with LS_P2_LATE and not in the picture's last part, where the SMPC reads the pads:
 *  - LS_P2_PADW: a visit as soon as a whole packet of the hook's (lsnet.h ls_send) is written, two for more than 16 bytes; V-BLANK-IN then
 *    makes none, so that a game that steps every field pays for one. In the middle of another visit it is left to that one's end.
 *  - LS_P2_POLL: a wait's visits, each after so many status reads that found nothing.
 *  - LS_P2_SPAN: V-BLANK-IN visits when it interrupts the game's own idle code (LS_P2_IDLE, SPAN bytes): the step is done and
 *    nobody misses the time. Else only in a wait of the hook's, and after LS_P2_NONE fields without one: a load pays for few.
 *    Of the packets only the one that ends a wait has a visit of its own: the helper times the wait by it.
 *  - LS_P2_WAITS: a packet waits for the next V-BLANK-IN, and every one visits, whatever it interrupts: a visit right after the packet comes out
 *    of the step's own time, and a game that steps every field misses the picture for it. One that ends a wait goes at once here too.
 *  - LS_P2_FREE: a game that looks for V-blank itself would never see one that every visit outlasts. While it sends nothing, one field in 4 to
 *    13 has no visit.
 *  - LS_P2_INSIDE: the hook sends in V-BLANK-OUT, which comes in the middle of a visit: that packet starts LS_P2_FREE's count anew too.
 *  - LS_P2_BRIEF: a status read masks V-BLANK-IN for a moment. If it comes just then it is not taken for one that a wait keeps out: it comes in
 *    right after the read, and the scroll that the game writes there is not held up by a visit.
 * They run with the caller's interrupts as they are: V-BLANK-IN may cut one off and makes its own.
 * No visit holds up what the game does in its own V-BLANK handlers: a packet written in V-BLANK-OUT's goes with the next V-BLANK-IN, one
 * written in V-BLANK-IN's when that is done. Only a wait in there, for which the game stands still anyway, visits.
 * The lost call and the leave go through ls_p2_end. */
#ifndef P2HOOK_H
#define P2HOOK_H

#define P2_FIELD
#ifndef LS_P2_TVSTAT
#define LS_P2_TVSTAT (*(volatile unsigned short *)0x25F80004)
#endif
#ifndef LS_P2_DENSE
#define LS_P2_DENSE 0                       /* 1: the game uses double density, where the line counter runs twice as high, or 240 lines */
#endif
#ifndef LS_P2_TVMD
#define LS_P2_TVMD (*(volatile unsigned short *)0x25F80000)
#endif
#ifndef LS_P2_RAW                           /* the line counter: a read of EXTEN latches it */
static int __attribute__((noinline)) ls_p2_line(void)
{
    volatile short *vdp2 = (volatile short *)0x25F80000;

    (void)vdp2[1];
    return vdp2[5] & 0x3FF;
}
#define LS_P2_RAW() ls_p2_line()
#endif
#if LS_P2_DENSE
static int __attribute__((noinline)) ls_p2_at(void)
{
    int at = LS_P2_RAW();

    return (LS_P2_TVMD & 0xC0) == 0xC0 ? at >> 1 : at;
}
#define LS_P2_LINE() ls_p2_at()
#define LS_P2_TOP (224 + (LS_P2_TVMD & 0x30))       /* the first line of V-blank: 224, 240, 256 */
#else
#define LS_P2_TOP 224
#define LS_P2_LINE() LS_P2_RAW()
#endif
#ifndef LS_P2_LAST
#define LS_P2_LAST 110                      /* no visit begins below this line: 9.4 ms after V-BLANK-IN, 3 to 4 ms before the pads */
#endif
#ifndef LS_P2_PADW
#define LS_P2_PADW 0                        /* bytes of a pad in the hook's packets; 0: no visit after one */
#define LS_P2_POLL 0                        /* 0: none */
#endif
#ifndef LS_P2_SPAN
#define LS_P2_IDLE 0
#define LS_P2_SPAN 0                        /* 0: a visit at every V-BLANK-IN */
#endif
#ifndef LS_P2_WAITS
#define LS_P2_WAITS 0
#endif
#ifndef LS_P2_FREE
#define LS_P2_FREE LS_P2_WAITS
#endif
#ifndef LS_P2_UNTIL
#define LS_P2_UNTIL 100                     /* V-BLANK-IN's visit is over at this line, 8.8 ms after it. 24, 3.9 ms, with P2_CHUNK 8: a game
                                             * that has its own draw end routine and is not shown to do without its time */
#endif
#ifndef LS_P2_FILM
#define LS_P2_FILM 0                        /* a movie plays: 1; 2: and it waits for its frame change, after which it clears a flag that the draw end
                                             * sets. A visit now could hold the clear up past the draw end, and it would wait for ever */
#endif
#ifndef LS_P2_SEEN_BITS
#define LS_P2_SEEN_BITS 0xFFFF              /* of LS_P2_SEEN's word */
#endif
#ifndef LS_P2_TURNS
#define LS_P2_TURNS 0                       /* n: for n fields after one that found the game at work, no two visits in a row */
#endif
#ifndef LS_P2_PADS
#define LS_P2_PADS 160                      /* one in the picture at this line, before the pads are read */
#endif
#ifndef LS_P2_NONE
#define LS_P2_NONE 3                        /* fields in a row without a visit, at most */
#endif
/* With the display off TVSTAT's bit is set at every line. */
static int __attribute__((noinline, unused)) ls_p2_vblank(void)
{
    return (LS_P2_TVSTAT & 8) && LS_P2_LINE() >= LS_P2_TOP;
}
#define LS_P2_VBLANK() ls_p2_vblank()
#ifndef LS_P2_LATE
#define LS_P2_LATE 0
#endif
#ifndef LS_P2_LETS
#define LS_P2_LETS 0                        /* 1: a visit lets in what the interrupted program let in. The SCU offers the CPU one interrupt at a time,
                                             * and one below level 14 that has to wait (Winter Heat: the SMPC's answer) keeps V-BLANK-OUT out. So it
                                             * is in the emulator; the SCU manual does not say what a refused one does to a higher one. The System
                                             * Library User's Guide (ST-162-R1, SCU Interrupt Routine Priority Change) forbids the case: SR alone,
                                             * without the SCU's mask, may be 0 or 15 only, the SH-2 must never refuse what the SCU lets through */
#endif
#ifndef LS_P2_FULL
#define LS_P2_FULL 1                        /* 0: a full frame of the adapter's asks for no second one at once. For a game whose bundle is just that long
                                             * (WarCraft II, 16 bytes a step): the adapter, without its receipt yet, sends the same bytes again, 3.4 ms */
#endif
#ifndef LS_P2_CLEAR
#define LS_P2_CLEAR 0                       /* N: in V-blank a packet adds an exchange only before line N. A later one keeps out V-BLANK-OUT, where the
                                             * game asks for its frame change; its bytes go with the next field's visit */
#endif
#ifndef LS_P2_BRIEF
#define LS_P2_BRIEF 0                       /* 1: a status read visits in V-blank only for a caller that is masked itself */
#endif
#ifndef LS_P2_PAST
#define LS_P2_PAST 0                        /* 1: a hook that chains itself into V-BLANK-IN (ls_vbl.h) only reads the modem there. Here the bytes come in the visit, behind
                                             * the game's routine: past the hook, straight to that one. For a game that asks for the VDP1's erase in V-blank:
                                             * TVMR's VBE has to be set before the first H-BLANK-IN after V-BLANK-IN (VDP1 User's Manual, ST-013-R3, TVMR) */
#endif
#ifndef P2_SHUT
#define P2_SHUT(sr) (((sr) & 0xF0) == 0xF0) /* V-BLANK-IN is level 15 */
#endif
#ifndef LS_P2_AFTER
#define LS_P2_AFTER 0                       /* 1: V-BLANK-IN's visit begins behind the game's V-BLANK-OUT routine. For a game whose main program writes the
                                             * scroll in V-blank, after its wait for it: a visit first makes that write come into the picture, and NBG2
                                             * and NBG3 begin anew from their top at that line. Not for one that clears a flag of the draw end's then */
#endif
#ifndef LS_P2_ENDS
#define LS_P2_ENDS 0                        /* 1, LS_P2_AFTER: V-BLANK-OUT is shut and the hook looks at the status once, at the end of the main program's
                                             * pass. What is left to send goes then, up to three frames; a pass that ends in the last lines before the
                                             * picture waits for it. With one frame a pass and none for one in V-blank the ring fills */
#endif
#ifndef LS_P2_TICK
#define LS_P2_TICK() ((void)0)
#endif
#define LS_P2_MASK(sr, was) (((sr) & ~0xF0UL) | (LS_P2_LETS ? (was) & 0xF0 : 0xD0))     /* SR during a visit */
#define P2_MORE() (LS_P2_ENDS ? ls_p2_room() : LS_P2_LATE ? ls_p2_on == LS_P2_UP : LS_P2_VBLANK() != 0)
enum { LS_P2_NEW, LS_P2_UP, LS_P2_OVER };   /* over: nothing begins it again before the next launch */
typedef void (*ls_p2_fn)(void);
struct ls_p2_v {
    ls_p2_fn game;                  /* what the vector held */
    signed char low;                /* V-BLANK-IN's: a status read has seen the picture since it last came, or since the last visit */
    signed char came;               /* the game's routine runs: TVSTAT as it began | 80; bit 3 clear, it was held up into the picture */
    signed char on;                 /* the first one's: LS_P2_NEW, UP, OVER; the module is loaded anew at every launch: NEW */
    unsigned char sr;               /* LS_P2_LETS: SR's low byte of what it interrupted */
    unsigned long pc;               /* what it interrupted */
    volatile ls_p2_fn *chain;       /* a hook that chains itself into this vector (ls_vbl.h): its ls_vbl_orig. game is its ls_vbl_isr */
};
volatile struct ls_p2_v ls_p2_v[2] __attribute__((section(".data"))) = { { 0, 0, 0, 0, 0, 0, 0 }, { 0, 0, 0, 0, 0, 0, 0 } };   /* V-BLANK-IN, V-BLANK-OUT */
#define ls_p2_on ls_p2_v[0].on
#ifdef LS_P2_HANG
static signed char p2_hung;
#endif
LS_FN int ls_p2_room(void);
#include "p2link.h"

static struct {
    p2_byte owed;             /* 1: a masked wait made the visit of an interrupt still due; 2, LS_P2_AFTER: V-BLANK-OUT's is due */
    p2_byte left;             /* bytes to come of the packet the hook is writing */
    p2_byte went;             /* a packet has had its visit since V-BLANK-IN */
    p2_byte idle;             /* status reads in the picture that found nothing, since the last visit */
    p2_byte wait;             /* bit 7, LS_STALL of the last whole packet: the hook waits */
    p2_byte info, at;         /* the packet's info byte; how many come after it (0: none is looked for) */
#ifdef LS_P2_STEP
    p2_byte due;              /* the step's packet waits for the frame wait */
#endif
    p2_byte none;             /* fields without a visit; LS_P2_FREE: since the last packet, 4 for a visit that lasted past V-blank, 1 for another */
#if defined P2_HOST || LS_P2_TURNS
    p2_byte turns;            /* fields left in which visits take turns with none */
    p2_byte last;             /* the field before had one */
#endif
} P2H P2_STATE;                     /* ls_p2_begin clears it */

/* May a visit of our own begin here? */
LS_FN int ls_p2_room(void)
{
    if (!LS_P2_LATE || ls_p2_on != LS_P2_UP)
        return 0;
    if (LS_P2_VBLANK())
        return !ls_p2_v[0].low && !LS_P2_AFTER;     /* this V-blank's visit has been made */
    return LS_P2_LINE() < LS_P2_LAST;
}

/* What has been written leaves now: as many visits as the bytes need that no frame has carried yet, and no more than n. */
LS_FN void ls_p2_flush(int n)
{
    if (ls_p2_v[0].came | ls_p2_v[1].came)      /* not in the game's own routines (SR does not tell: some hooks send with all masked) */
        return;
    while (n-- && p2_left() && ls_p2_room())
        P2H.went = (p2_byte)p2_visit(LS_P2_PADS);
}

/* The hook has written v. How many visits has a packet that ends with it? */
LS_FN int ls_p2_whole(unsigned char v)
{
    if (!LS_P2_PADW) {
        if (LS_P2_FREE)
            P2H.none = 0;
        return 0;
    }
    if (!P2H.left) {
        if (v < 0xA3 || v > 0xA6)           /* LS_UPLOCAL, LS_UPSYNC3, LS_SYNC, LS_UPSYNC: other bytes go with the field's visit */
            return 0;
        P2H.at = v == 0xA3 ? 0 : v == 0xA4 ? 2 : 1;
        P2H.left = v == 0xA3 ? 11 : LS_P2_PADW + 3 + P2H.at;
    }
    if (--P2H.left) {
        if (P2H.left == P2H.at)
            P2H.info = v;
        return 0;
    }
    if (LS_P2_FREE)
        P2H.none = 0;
    if (P2H.at) {
        v = P2H.wait & ~P2H.info;
        P2H.wait = P2H.info & 0x80;
    } else
        v = 0;
#ifdef LS_P2_STEP
    /* In play (the game's scene LS_P2_STEP) a step has one exchange, in its frame wait (p2m_wait): put off by one step at most. */
    v |= P2H.due;
    P2H.due = *(volatile signed char *)0x060FFC00 == LS_P2_STEP;
    if (v)
        return 3;                           /* and the wait has its own all the same: V-BLANK-IN has none in the step's work */
    if (P2H.due)
        return 0;
#else
    if (LS_P2_CLEAR && !v && LS_P2_LINE() >= LS_P2_CLEAR)
        return 0;
    if ((!LS_P2_SPAN && !LS_P2_WAITS) || v)
        return 3;
#endif
    return p2_left() > P2_CHUNK;    /* one: the next V-BLANK-IN's first frame cannot carry it all */
}

/* After the game's V-BLANK-IN work; interrupts masked. */
LS_FN void ls_p2_field(void)
{
    unsigned char came = ls_p2_v[0].came;
    int film = LS_P2_FILM;

    ls_p2_v[0].came = 0;
    P2H.idle = 0;
    if (ls_p2_on != LS_P2_UP)
        return;
    if (LS_P2_AFTER && P2H.owed == 2)
        P2H.owed = 0;                       /* V-BLANK-OUT did not come */
    if (P2H.owed) {
        P2H.owed = 0;
        return;
    }
    if (!(came & 8))                        /* held up into the picture: the pad read the game just asked for may run at once */
        return;
    if (!LS_P2_LATE && !LS_P2_VBLANK())     /* the game's own routine lasted into the picture */
        return;
    ls_p2_v[0].low = 0;
    if (LS_P2_DENSE && LS_P2_LATE && !LS_P2_AFTER && !ls_p2_room())     /* so did NiGHTS's, over the pads. The four games without LS_P2_DENSE play as they were tried */
        return;
    if (film > 1)
        return;
#ifdef LS_P2_SEEN
    if (*(volatile unsigned short *)LS_P2_SEEN & LS_P2_SEEN_BITS) {   /* a word the game's own routine set for this V-blank only: the main program has to see it */
        P2H.went = 0;
        return;
    }
#endif
#ifdef LS_P2_STEP
    if (P2H.due && !P2H.wait) {
        if (++P2H.none < 8)
            return;
        P2H.due = 0;                        /* no frame wait for so long: the game loads */
    }
#endif
    if (P2H.went && !p2_left()) {           /* the game steps: the visit after its packet is this field's too */
        P2H.went = 0;
        return;
    }
    P2H.went = 0;
#if defined P2_HOST || LS_P2_SPAN    /* a host test's LS_P2_SPAN is a variable */
    if (LS_P2_SPAN && !film && ls_p2_v[0].pc - LS_P2_IDLE >= LS_P2_SPAN && !P2H.wait && ++P2H.none <= LS_P2_NONE) {     /* the game is at work */
#if defined P2_HOST || LS_P2_TURNS
        P2H.turns = LS_P2_TURNS;
        P2H.last = 0;
#endif
        return;
    }
#endif
#if defined P2_HOST || LS_P2_TURNS    /* a step with a visit in it was too long: the next visit comes in the next step, and then in every other one */
    if (P2H.turns) {
        P2H.turns--;
        P2H.last ^= 1;
        if (!P2H.last && !P2H.wait)
            return;
    }
#endif
    if (LS_P2_FREE && P2H.none >= 4 * LS_P2_NONE) {    /* a game that looks for V-blank itself has not seen one: this one is its own */
        P2H.none = 0;
        return;
    }
    if (LS_P2_AFTER) {
        P2H.owed = 2;
        return;
    }
    p2_pump(LS_P2_UNTIL);           /* and no more: what V-BLANK-OUT writes during it would hold the picture's start up */
    if (LS_P2_FREE)
#ifdef LS_P2_INSIDE     /* a packet sent in V-BLANK-OUT, in the middle of this visit, has set it to 0: the compiler wrote the old count back */
        P2H.none = *(volatile p2_byte *)&P2H.none + (LS_P2_VBLANK() ? 1 : 4);
#else
        P2H.none += LS_P2_VBLANK() ? 1 : 4;
#endif
    else
        P2H.none = p2_left() ? LS_P2_NONE : 0;     /* the rest goes in the next field */
    if (ls_p2_on != LS_P2_UP)       /* ls_p2_end came in during it */
        p2_give();
}

/* LS_P2_AFTER: after the game's V-BLANK-OUT work. */
LS_FN void ls_p2_after(void)
{
    int at;

    if (P2H.owed != 2)
        return;
    P2H.owed = 0;
    at = LS_P2_LINE();      /* V-BLANK-OUT comes in the last line before the picture: the counter may be at V-blank's still */
    if (ls_p2_on != LS_P2_UP || (at >= LS_P2_LAST && at < LS_P2_TOP))
        return;
#if defined P2_HOST || LS_P2_TURNS
    if (P2H.turns)
        (void)p2_visit(LS_P2_UNTIL);           /* one exchange: a second would make the short step too long */
    else
#endif
    p2_pump(LS_P2_UNTIL);
    P2H.none = p2_left() ? LS_P2_NONE : 0;     /* as V-BLANK-IN's */
    if (ls_p2_on != LS_P2_UP)       /* as V-BLANK-IN's */
        p2_give();
}

void ls_p2_isr(void);
void ls_p2_out(void);
#ifndef P2_HOST
void __attribute__((used)) ls_p2_isr_c(volatile struct ls_p2_v *v)
{
    unsigned long sr;

    if (v != ls_p2_v) {
        v->came = 0;
        if (!LS_P2_AFTER || LS_P2_ENDS)     /* LS_P2_ENDS: it is shut; if it came, the next status read in the picture visits */
            return;
    }
    sr = p2_mask();
    if (LS_P2_LATE)                 /* the visit is longer than V-blank: V-BLANK-OUT (level 14) comes in between */
        P2_UNMASK(LS_P2_MASK(sr, v->sr));
    if (LS_P2_AFTER && !LS_P2_ENDS && v != ls_p2_v)
        ls_p2_after();
    else
        ls_p2_field();
    P2_UNMASK(sr);
}

/* The game's routine ends with its own rte, into the frame made here: SR as it is on entry (level 15 or 14). */
__asm__(".text\n"
        "  .align 2\n"
        ".global _ls_p2_out\n"
        "_ls_p2_out:\n"
        "  mov.l r1,@-r15\n"
        "  mov.l 6f,r1\n"
        "  bra 7f\n"
        "  mov.l r0,@-r15\n"
        ".global _ls_p2_isr\n"
        "_ls_p2_isr:\n"
        "  mov.l r1,@-r15\n"
        "  mov.l 5f,r1\n"
        "  mov.l r0,@-r15\n"
        "7:\n"
        "  mov.l r1,@-r15\n"
        "  stc.l sr,@-r15\n"
        "  mov.l 4f,r0\n"
        "  mov.w @r0,r0\n"
        "  extu.b r0,r0\n"
        "  or #0x80,r0\n"
        "  mov.w r0,@(4,r1)\n"         /* low 0, came */
        "  mov.l @(16,r15),r0\n"      /* under SR, v, r0 and r1 */
        "  mov.l r0,@(8,r1)\n"
#if LS_P2_LETS
        "  mov.l @(20,r15),r0\n"
        "  mov.b r0,@(7,r1)\n"
#endif
        "  mova 1f,r0\n"
        "  mov.l r0,@-r15\n"
#if LS_P2_PAST
        "  mov.l @(12,r1),r0\n"        /* v->chain: the word with the game's own routine */
        "  tst r0,r0\n"
        "  bf 8f\n"
        "  mov r1,r0\n"               /* v->game */
        "8:\n"
        "  mov.l @r0,r0\n"
#else
        "  mov.l @r1,r0\n"
#endif
        "  jmp @r0\n"
        "  nop\n"
        "  .align 2\n"
        "1:\n"
        "  mov.l @r15+,r0\n"
        "  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n"
        "  mov.l r5,@-r15\n  mov.l r6,@-r15\n  mov.l r7,@-r15\n"
        "  sts.l pr,@-r15\n"
        "  mov.l 3f,r1\n"
        "  jsr @r1\n"
        "  mov r0,r4\n"
        "  lds.l @r15+,pr\n"
        "  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n"
        "  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r0\n  mov.l @r15+,r1\n"
        "  rte\n"
        "  nop\n"
        "  .align 2\n"
        "3: .long _ls_p2_isr_c\n"
        "4: .long 0x25F80004\n"
        "5: .long _ls_p2_v\n"
        "6: .long _ls_p2_v+16\n");

/* The vectors' words, cached and not. */
LS_FN volatile ls_p2_fn *ls_p2_slot(int k)
{
    unsigned long at;

    __asm__ volatile("stc vbr,%0" : "=r"(at));
    return (volatile ls_p2_fn *)(at + ((0x40 + k) << 2));
}
#define LS_P2_SLOT(k) (*(volatile ls_p2_fn *)((unsigned long)ls_p2_slot(k) | 0x20000000UL))
#define LS_P2_SLOT_W(k, f) (*ls_p2_slot(k) = (f), LS_P2_SLOT(k) = (f))
#endif

/* PUT 1: our stubs stand in both vectors; 0: what the game had there again.
 * A hook with a chain of its own puts ours there too (tools/adapterfile.py): two that each took the front again would call one another
 * for ever. What stood there goes where the hook keeps it, and ours stays after the end. */
LS_FN void __attribute__((noinline)) ls_p2_vec1(int k, int put)      /* the compiler would write it out for each */
{
    volatile struct ls_p2_v *v = &ls_p2_v[k];
    ls_p2_fn ours = k ? ls_p2_out : ls_p2_isr, cur = LS_P2_SLOT(k);

    if ((cur == ours) == put)
        return;
    if (!put) {
        if (!v->chain)
            LS_P2_SLOT_W(k, v->game);
        return;
    }
    if (v->chain)
        *v->chain = cur;
    else
        v->game = cur;
    LS_P2_SLOT_W(k, ours);
}

LS_FN void ls_p2_vec(int put)
{
    ls_p2_vec1(0, put);
    ls_p2_vec1(1, put);
}

/* At every status read. */
LS_FN void ls_p2_look(void)
{
    unsigned long sr;

    if (LS_P2_ENDS && P2H.owed == 2 && LS_P2_LINE() >= 254)      /* behind the scroll's place: the main program only waits for V-blank now */
        while (LS_P2_VBLANK())
            LS_P2_TICK();
    sr = p2_mask();
    if (!LS_P2_VBLANK()) {
        ls_p2_v[0].low = 1;
        ls_p2_vec(1);
        if (LS_P2_AFTER && P2H.owed == 2 && !(ls_p2_v[0].came | ls_p2_v[1].came)) {    /* the game keeps V-BLANK-OUT shut: its visit comes here,
                                         * or the ring fills and every packet waits for room with the scroll behind it */
            P2H.owed = 0;
            goto visit;
        }
        if (P2.rh != P2.rt || !LS_P2_POLL)
            P2H.idle = 0;
        else if (++P2H.idle >= LS_P2_POLL) {
visit:
            P2H.idle = 0;
            if (ls_p2_room()) {
                P2_UNMASK(sr);              /* a visit this wait came in on is void now: it could not go on before the wait ends */
                if (LS_P2_ENDS)
                    p2_pump(LS_P2_UNTIL);
                else
                    (void)p2_visit(LS_P2_PADS);
                return;
            }
        }
    } else if (!LS_P2_AFTER && ls_p2_v[0].low && (!LS_P2_BRIEF || P2_SHUT(sr))) {    /* V-BLANK-IN has not come yet: it is masked. When it has, the visit follows the game's work.
                                         * LS_P2_AFTER: only this read masks it, or the wait's reads in the picture visit; none in V-blank */
        ls_p2_v[0].low = 0;
        P2H.owed = 1;
        p2_pump(LS_P2_UNTIL);
    }
    P2_UNMASK(sr);
}

#ifdef LS_P2_ASK
#ifndef LS_P2_SF
#define LS_P2_SF() (*(volatile unsigned char *)0x20100063 & 1)
#endif
/* The game asks for the pads with IREG1 bit 1 set: the SMPC reads port 2 0.35 ms after V-BLANK-OUT, and a visit may still be on. LS_P2_ASK, the
 * long with that number, gets another, and a read that is under way ends first. */
LS_FN void ls_p2_ask(void)
{
    int n = 0x4000;

    if (*(volatile unsigned long *)LS_P2_ASK != LS_P2_ASK_WAS)
        return;
    *(volatile unsigned long *)LS_P2_ASK = LS_P2_ASK_NEW;
    while (LS_P2_SF() && --n)
        ;
}
#endif

/* The hook's first look at its UART. */
LS_FN void ls_p2_begin(void)
{
#ifdef LS_P2_ASK
    ls_p2_ask();
#endif
    p2_begin();
    ls_p2_v[0].low = P2H.owed = P2H.left = P2H.idle = P2H.went = P2H.wait = P2H.none = 0;
#ifdef LS_P2_STEP
    P2H.due = 0;
#endif
#if defined P2_HOST || LS_P2_TURNS
    P2H.turns = P2H.last = 0;
#endif
    ls_p2_on = LS_P2_UP;
}

/* The session is over on this console: the game's routine and the port are given back, what was sent has left. */
LS_FN void __attribute__((noinline)) ls_p2_end(void)
{
    unsigned long sr;

    if (ls_p2_on != LS_P2_UP) {
        ls_p2_on = LS_P2_OVER;
        return;
    }
    sr = p2_mask();
    ls_p2_vec(0);
    p2_off();
    ls_p2_on = LS_P2_OVER;
    P2_UNMASK(sr);
}

#ifdef LS_P2_HANG
/* The game hangs up where the NetLink's DTR goes off, and may mask everything after it: the adapter hears it now, in a whole frame. */
LS_FN void ls_p2_hang(void)
{
    unsigned long sr = p2_mask();
    int n = 20;

    if (ls_p2_on == LS_P2_UP) {
        p2_hung = 1;
        while (!p2_visit(P2_EVER) && --n)
            ;
        ls_p2_end();
    }
    P2_UNMASK(sr);
}
#endif
#endif
