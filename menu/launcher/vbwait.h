/* menu/launcher/vbwait.h -- a bounded TVSTAT V-blank wait with no SGL and no VDP2 setup. Split out of vdp2txt.c in Task
 * 13b so cdblk.c links into the menu without the launcher's bare-metal text screen. BSD-3-Clause. */
#ifndef OM_VBWAIT_H
#define OM_VBWAIT_H
/* With the display off VBLANK does not toggle (HWF-76 (c)): a wait then ends after one field on the FRC, so a cap counted
 * in these waits is that many fields (R11 #20 2026-12-11: SATTECHS 1293 "When DISP bit is 0, VBLANK bit will always be
 * 1"; the old 40 ms stretched jhboot.c's "30 s" to ~72 s). */
#define OM_VBWAIT_NTSC_US 16683u   /* one NTSC field, 1/59.94 s */
#define OM_VBWAIT_PAL_US  20000u   /* one PAL field (TVSTAT bit 0) */
void om_txt_wait_vblank(void);
#endif
