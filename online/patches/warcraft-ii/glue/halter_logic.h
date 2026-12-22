/*
 * halter_logic.h -- pure decision of the halter's one XBHangupModem call
 * (BUG-G F2a, bugG-review item 1), host-tested in glue/host_test/drain_test.c.
 *
 * The exception guard is based on the ERROR code, not on PC KIND: an
 * exception whose stacked frame could not be read (misaligned / non-RAM SP)
 * is recorded with PC KIND 3 (none) but is still an exception.
 */
#ifndef XB_HALTER_LOGIC_H
#define XB_HALTER_LOGIC_H

#include "xb_types.h"

#define XB_HU_SENT     1   /* call made and returned */
#define XB_HU_NOSESS   2   /* skipped: no network session initialised */
#define XB_HU_INLIB    3   /* skipped: halted inside a library call */
#define XB_HU_EXC      4   /* skipped: CPU exception or a second fault */
#define XB_HU_ATTEMPT  5   /* call in progress (stays if it never returns) */

#define XB_HL_NETWORK_GAME 2u            /* = XB_NETWORK_GAME (static-asserted) */
#define XB_HL_EXCEPTION    0xD6000100UL  /* = XB_E_EXCEPTION, | vector 0..0xFF */

/* Returns XB_HU_SENT ("go ahead") or the skip code. */
static inline u32 xb_hangup_decision(u32 game_type, u32 info_ok, u32 lib_depth,
                                     u32 err, u32 nested)
{
    if (game_type != XB_HL_NETWORK_GAME || !info_ok)
        return XB_HU_NOSESS;
    if (lib_depth != 0)
        return XB_HU_INLIB;
    if ((err & ~0xFFUL) == XB_HL_EXCEPTION || nested != 0)
        return XB_HU_EXC;
    return XB_HU_SENT;
}

#endif
