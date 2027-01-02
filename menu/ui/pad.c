/* menu/ui/pad.c -- SGL pad data is active-low (SGL302 SAMPLE/S_9_1/MAIN.C:54-62); PER_DGT_* per
 * SL_DEF.H:1250-1262. Returned masks use pressed = 1. BSD-3-Clause. */
#include "pad.h"
#include "hang.h"
#include "vdp2theme.h"
#ifdef OMSAT_FAKECARD
#include "fakepad.h"
#endif

static Uint16 s_prev;
static Uint16 s_pk, s_latch;   /* the keys at the last peek; presses seen there, for the poll */
static Uint16 s_rep, s_repd;   /* s_repd: the keys the last poll reported only because they auto-repeated */
static Uint8 s_start;   /* polls since a Start that waits went down, from 1; 0: none waits */
static Uint16 s_repm = PER_DGT_KU | PER_DGT_KD | PER_DGT_TL | PER_DGT_TR;

Uint16 om_pad_remote;
Uint32 om_pad_remote_end;

void om_pad_set_repeat(Uint16 mask) { s_repm = mask; s_rep = 0; }

static Uint16 remote(void)
{
    if (om_pad_remote && (Sint32)(om_v2_vblanks() - om_pad_remote_end) >= 0) om_pad_remote = 0;
    return om_pad_remote;
}

Uint16 om_pad_held(void)
{
#ifdef OMSAT_FAKECARD
    return om_fakepad_held();       /* scripted pad in the fake-card build only */
#endif
    return (Uint16)((Per_Connect1 ? ~Smpc_Peripheral[0].data : 0) | remote());
}

void om_pad_prime(void) { s_prev = s_pk = om_pad_held(); s_rep = 0; s_latch = 0; s_repd = 0; s_start = 0; }

Uint16 om_pad_repeated(void) { return s_repd; }

Uint16 om_pad_peek(void)
{   /* a long frame looks between its steps: a press is latched for the next om_pad_poll, so a short tap is not lost.
     * SGL refreshes Smpc_Peripheral outside slSynch, within 1 V-blank (measured on Mednafen) */
#ifdef OMSAT_FAKECARD
    Uint16 cur = om_fakepad_peek();
#else
    Uint16 cur = (Uint16)((Per_Connect1 ? ~Smpc_Peripheral[0].data : 0) | remote());
#endif
    Uint16 n = (Uint16)(cur & ~s_pk);
    s_pk = cur;
    s_latch |= n;
    return n;
}

Uint16 om_pad_poll(void)
{
#ifdef OMSAT_FAKECARD
    om_fakepad_tick();
#endif
    const Uint16 rep = s_repm;
    if (s_start) s_start++;
    OM_HANG_BEAT();                 /* every interactive loop polls once a frame: the hang watchdog's beat */
    Uint16 cur = om_pad_held(), newly = (Uint16)((cur & ~s_prev) | s_latch);   /* + the peeks' presses */
    s_repd = 0;
    if (cur & s_prev & rep) {
        if (++s_rep >= OM_PAD_REPEAT_DELAY && (s_rep - OM_PAD_REPEAT_DELAY) % OM_PAD_REPEAT_RATE == 0) {
            s_repd = (Uint16)(cur & rep & ~newly);
            newly |= (Uint16)(cur & rep);
        }
    } else
        s_rep = 0;
    s_prev = s_pk = cur;
    s_latch = 0;
    return newly;
}

#define ABC (PER_DGT_TA | PER_DGT_TB | PER_DGT_TC)
Uint16 om_pad_start_alone(Uint16 fresh)
{
    if (fresh & PER_DGT_ST) s_start = 1;
    fresh &= (Uint16)~PER_DGT_ST;
    if (((s_prev | fresh) & ABC) || s_start > OM_PAD_START_WAIT + 1)   /* past it: another screen polled meanwhile */
        s_start = 0;
    else if (s_start && (s_start > OM_PAD_START_WAIT || !(s_prev & PER_DGT_ST))) {
        s_start = 0;
        fresh |= PER_DGT_ST;
    }
    return fresh;
}

int om_pad_soft_reset(Uint16 held)
{
    const Uint16 m = ABC | PER_DGT_ST;
    return (held & m) == m;
}

Uint8 om_pad_port1_id(void)
{
#ifdef OMSAT_FAKECARD
    return om_fakepad_port1_id();       /* a scripted 3D-pad id in the fake-card build only */
#endif
    return Per_Connect1 ? Smpc_Peripheral[0].id : (Uint8)0xFF;   /* SGL's PER_ID_NotConnect */
}
