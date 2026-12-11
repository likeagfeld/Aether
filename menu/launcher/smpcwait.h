/* menu/launcher/smpcwait.h -- INTBACK issue window. BSD-3-Clause. */
#ifndef OM_SMPCWAIT_H
#define OM_SMPCWAIT_H
#include <stdint.h>
#define OM_INTBACK_HBLANKS 7          /* HBLANK-IN edges counted after V-BLANK-IN */
#define OM_LINE_NS_MIN     63000u     /* shortest line period assumed, ns (derivation above) */
#define OM_SMPCWAIT_POLLS  2000000u   /* poll cap for each phase */
#define OM_SMPC_E_VBLANK   -60        /* no V-BLANK-IN edge within the cap */
#define OM_SMPC_E_DELAY    -61        /* HBLANK edges did not arrive within the cap */
#define OM_SMPC_E_WINDOW   -62        /* V-BLANK-OUT came before the delay ended: skip this field */
#define OM_TV_VBLANK       0x0008u    /* TVSTAT bit3 (HWF-10) */
#define OM_TV_HBLANK       0x0004u    /* TVSTAT bit2 (ST-058-R2 VDP2_Manual.txt:1505-1510) */

/* Returns 0 when INTBACK may be issued now, else one of the codes above. tvstat() returns the TVSTAT word. */
int om_intback_wait(uint16_t (*tvstat)(void *), void *ctx);

#define OM_VIA_PRIMARY  1
#define OM_VIA_FALLBACK 2
int om_intback_wait2(uint16_t (*tvstat)(void *), void *ctx, uint32_t fb_polls, int *via);

#define OM_CAL_LINES 16
uint32_t om_poll_calibrate(uint16_t (*tvstat)(void *), void *ctx);

#define OM_PAD_FALLBACK_AFTER 8       /* consecutive failing fields before the fallback engages */
#define OM_FALLBACK_LINES     8
/* Used only when the calibration failed. */
#define OM_POLL_MIN_INSNS        8u
#define OM_FALLBACK_POLLS_FIXED  1500u

typedef struct { uint32_t ppl; int fails, fallback, last_rc; } om_padtime;
typedef struct { uint16_t (*tvstat)(void *); int (*intback)(void *, uint16_t *pressed); void *ctx; } om_padio;
void om_padtime_init(om_padtime *pt, uint32_t ppl);
uint32_t om_pad_fallback_polls(const om_padtime *pt);
/* Returns the pressed-button mask, 0 if no window or no pad. pt->fallback / pt->last_rc drive the "PAD: NO
 * DATA" line. */
uint16_t om_pad_read(om_padtime *pt, const om_padio *io);
#endif
