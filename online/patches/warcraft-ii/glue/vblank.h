/*
 * vblank.h -- H6 VBlank hook: XBVBLTask first, then the original handler.
 *
 * the library manual "XBVBLTask": "must be called every vertical blanking period as a
 * steady heartbeat ... in your vblank-in or vblank-out function, but not
 * both". W16 and DH both service it from their V-Blank-IN hook (findings-03
 * sec. 2 H6, App. C DH H7). R29: nothing in the hook waits for a tick, exchanges
 * game data or touches VRAM; the hook only counts, services and watches.
 *
 * Two install modes (port.h vbl_mode):
 *  SLOT   -- the game calls a C function pointer each VBL; the patcher points
 *            that slot at xb_vbl_hook (W16: *0x060FFC14).
 *  VECTOR -- xb_vbl_install() writes xb_vbl_isr into SCU V-Blank-IN vector
 *            0x40 at VBR + 0x40*4 (vector table address = VBR + vector*4 per
 *            SH7604_Hardware.txt Table 4.3; V-Blank-IN = vector 0x40 per
 *            SEGA_INT.H INT_SCU_VBLK_IN l.153) and chains to the handler that
 *            was there (DH H7 does the same, findings-03 App. C).
 */
#ifndef XB_VBLANK_H
#define XB_VBLANK_H

#include "xb_types.h"

#define XB_VEC_VBLANK_IN 0x40

void xb_vbl_hook(void);          /* SLOT mode entry (C ABI) */
void xb_vbl_isr(void);           /* VECTOR mode entry (glue_asm.S) */
u32  xb_vbl_core(u32 int_pc);    /* 1 = watchdog fired: redirect to halter */
void xb_vbl_install(void);       /* install per vbl_mode (masked inside) */
void xb_vbl_reinstall(void);     /* after each load (H9) */

extern void (*volatile xb_vbl_orig)(void);  /* chained handler */

/* glue_asm.S */
u32  xb_get_vbr(void);
u32  xb_get_sr(void);
void xb_set_sr(u32 sr);
void xb_sr_mask(void);           /* SR.I = 15 */

#endif
