/*
 * barrier.h -- load barrier (H9) and generic exchange barrier.
 *
 * Model: W16 0x002030B8 (findings-03 sec. 2 H9, App. F Minor 8): hash the file
 * name, barrier(hash), original load, re-install the glue VBL hook (the
 * game's load path re-registers its own VBL callback -- inference, W16
 * re-hooks after every load), barrier(hash + post marker).
 * Re-implemented against the documented exchange API; plan-impacts #11 adds
 * the operation ordinal to the barrier packet.
 */
#ifndef XB_BARRIER_H
#define XB_BARRIER_H

#include "xb_types.h"

/* VBLs a barrier may take before 0xFD1B. W16's barrier timeout is 0x1C20 =
 * 7200 lib ticks (findings-03 App. C); R27 forbids raising it. One lib tick
 * per VBL is unverified, so the glue counts its own VBLs. */
#define XB_BARRIER_TIMEOUT_VBLS 7200u

/* Barrier flags */
#define XB_BF_CMP_HASH  1u   /* both consoles' pad_a/pad_b must match */
#define XB_BF_CMP_CHECK 2u   /* both consoles' check words must match */

struct xb_pkt;
/* Foreground bound on barrier iterations WITHOUT a tick (BUG-E fix 3,
 * review item 7): the counter resets on every XBVBLTask call, so it only
 * fires when ticks stop. can_block already allows 64 exchanges per tick
 * (XB_SERVICE_STUCK_CALLS); this bound is set above that so the more
 * specific D6000005 fires first. */
#define XB_BARRIER_NOTICK_POLLS 128u

u32  xb_name_hash(const char *name);          /* h = h*33 + c, <= 32 chars */
/* Generic barrier. data32 travels in pad_a/pad_b, check32 in check (the port
 * check_word() if check32 is NULL). On exit *adopt (if non-NULL) receives the
 * DIAL console's packet, identical on both consoles. The timeout counts only
 * VBLs outside library recovery (recovery itself is bounded in vblank.c). */
void xb_barrier_ex(u32 kind, u32 data32, const u32 *check32, u32 flags,
                   struct xb_pkt *adopt);
#ifndef XB_NO_DEAD_API   /* 3DD: no caller */
void xb_barrier(u32 hash, u32 kind);          /* CMP_HASH | CMP_CHECK */
#endif

#endif
