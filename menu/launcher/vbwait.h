/* menu/launcher/vbwait.h -- a bounded TVSTAT V-blank wait with no SGL and no VDP2 setup, apart from vdp2txt.c so
 * cdblk.c links into the menu without the launcher's text screen. BSD-3-Clause. */
#ifndef OM_VBWAIT_H
#define OM_VBWAIT_H
/* With the display off VBLANK always reads 1 (SATTECHS 1293): a wait then ends after one field on the FRC, so a cap
 * counted in these waits is at most 1.25x that many fields. */
#define OM_VBWAIT_NTSC_US 20853u   /* 1.25 NTSC fields (1/59.94 s each): a margin for entering right at the edge */
#define OM_VBWAIT_PAL_US  25000u   /* 1.25 PAL fields (TVSTAT bit 0) */
void om_txt_wait_vblank(void);
#endif
