/*
 * vblank.c -- H6 hook body and the stall watchdog (see vblank.h).
 *
 * Watchdog (model: DH H7 VBL wrapper 0x060033AC, findings-03 App. C):
 * counts VBLs during which the lockstep step did not advance. Gameplay limit
 * = XB_PORT.stall_vbls (DH ships > 0x383 = 899). While loading or inside a
 * barrier the limit is the barrier timeout (7200). Counting is SUSPENDED
 * (not reset) while the library reports error recovery through the error
 * callback, because the library manual allows XBConnectionLost recovery to take "up
 * to two minutes" inside XBExchangeGameData; raising the threshold instead
 * would violate R27; the suspension itself is capped at
 * XB_RECOVERY_LIMIT_VBLS (the library manual's two-minute reconnect bound), after
 * which the halter shows 0xD6000003. On expiry the watchdog only records; the halter runs
 * after the interrupt returns (VECTOR mode) or from the hook (SLOT mode).
 */
#include "vblank.h"
#include "lockstep.h"
#include "barrier.h"
#include "halter.h"
#include "session_logic.h"

#define P (&XB_PORT)

void (*volatile xb_vbl_orig)(void);

static u32 vbl_core_body(u32 int_pc);

/* Re-entry guard (T10.2c fix): a VBL that arrives while the glue is already
 * inside its hook or the game's chain it calls (possible only if someone
 * lowered SR inside the handler) is counted, never serviced: XBVBLTask is
 * not re-entered. */
u32 xb_vbl_core(u32 int_pc)
{
    u32 r;
    if (xb_g.in_vbl_core) {
        xb_g.vbl_nested++;
        return 0;
    }
    xb_g.in_vbl_core = 1;
    r = vbl_core_body(int_pc);
    xb_g.in_vbl_core = 0;
    return r;
}

u32 xb_in_interrupt(void)
{
    return xb_g.in_vbl_core || xb_g.in_vbl_chain;
}

static u32 vbl_core_body(u32 int_pc)
{
    u32 limit;

    xb_g.vbl++;
    if (!xb_g.recovering)
        xb_g.live_vbl++;
    if (xb_g.service && !xb_g.halted) {
        xb_vbl_task();
        xb_g.service_count++;
    }
    if (xb_g.halted || !xb_g.active)
        return 0;
    if (xb_g.step != xb_g.wd_last_step) {
        xb_g.wd_last_step = xb_g.step;
        xb_g.stall = 0;
        xb_g.recover_vbls = 0;
        return 0;
    }
    if (xb_recovery_suspends(xb_g.recovering, xb_g.phase == XB_PH_LONG_OP, xb_g.ka_seen)) {
        /* suspended, but bounded: the library manual (XBConnectionLost) "may take up
         * to two minutes" -> XB_RECOVERY_LIMIT_VBLS */
        if (++xb_g.recover_vbls <= XB_RECOVERY_LIMIT_VBLS)
            return 0;
        xb_g.pending_code = XB_E_RECOVERY;
        xb_g.pending_pc = int_pc;
        return 1;
    }
    if (xb_g.phase == XB_PH_LONG_OP)          /* port's bound, or the keepalive
                                                 liveness bound once armed */
        limit = xb_longop_limit(xb_g.ka_seen, xb_g.ka_limit, xb_g.long_limit);
    else if (xb_g.phase == XB_PH_FRAME)
        limit = P->stall_vbls;
    else
        limit = XB_BARRIER_TIMEOUT_VBLS;
    if (limit == 0)
        return 0;
    if (++xb_g.stall <= limit)
        return 0;
    if (xb_g.phase == XB_PH_LONG_OP)
        xb_g.pending_code = (limit < xb_g.long_limit) ? XB_E_KEEPALIVE : XB_E_LONG_OP;
    else
        xb_g.pending_code = (xb_g.phase == XB_PH_FRAME) ? XB_E_STALL : XB_E_STALL_LOAD;
    xb_g.pending_pc = int_pc;
    return 1;
}

void xb_vbl_hook(void)
{
    if (xb_g.in_vbl_chain) {             /* nested VBL inside the game chain */
        xb_g.vbl_nested++;
        return;
    }
    if (xb_vbl_core(XB_PC_UNKNOWN))
        xb_halt_stall();                 /* SLOT mode: no frame to redirect */
    if (xb_vbl_orig) {
        xb_g.in_vbl_chain = 1;           /* game VBL work runs in interrupt
                                            context: barriers refuse here */
        xb_vbl_orig();
        xb_g.in_vbl_chain = 0;
    }
}

void xb_vbl_install(void)
{
    u32 sr = xb_get_sr();
    xb_sr_mask();
    if (P->vbl_mode == XB_VBL_VECTOR) {
        u32 slot = xb_get_vbr() + (XB_VEC_VBLANK_IN << 2);
        /* Read through the cache-through alias: the BIOS or game may have
         * written the vector via 0x26xxxxxx, which does not update a cached
         * copy of the line; a cache-through read "is to the actual access
         * address" (per SH7604_Hardware.txt l.9445, sec. 8.4.3). */
        u32 cur = XB_REG32(XB_CT(slot));
        if (cur != (u32)xb_vbl_isr) {
            xb_vbl_orig = (void (*)(void))cur;
            XB_REG32(slot) = (u32)xb_vbl_isr;
            XB_REG32(XB_CT(slot)) = (u32)xb_vbl_isr;  /* both aliases, as DH */
        }
    } else if (P->vbl_slot) {
        xb_vbl_orig = P->orig_vbl;
        *P->vbl_slot = xb_vbl_hook;
    }
    xb_set_sr(sr);
}

void xb_vbl_reinstall(void)
{
    xb_vbl_install();
}
