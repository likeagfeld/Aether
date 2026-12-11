/* menu/src/frcgap.h -- the time bound of the SD write gap. BSD-3-Clause. */
#ifndef OM_FRCGAP_H
#define OM_FRCGAP_H
#include <stdint.h>
#define OM_FRCGAP_MAX_US  40000u     /* two PAL frames, a little over two NTSC ones */
#define OM_FRCGAP_STEP_US 2000u      /* one poll takes microseconds: a bigger step is the FRC restarting */
#define OM_FRCGAP_POLLS   200000u
typedef struct { uint32_t ticks, us10k, polls, max_us; uint16_t last; } om_frcgap;
/* us10k: microseconds per 10,000 FRC ticks at the current divider (om_ut_frc_us(10000): 2,976 at clock/8, 47,629 at
 * clock/128, so every product below stays inside 32 bits) */
void om_frcgap_start(om_frcgap *g, uint16_t frc, uint32_t us10k);                    /* bound OM_FRCGAP_MAX_US */
void om_frcgap_start_us(om_frcgap *g, uint16_t frc, uint32_t us10k, uint32_t max_us); /* max_us <= OM_FRCGAP_MAX_US */
int om_frcgap_step(om_frcgap *g, uint16_t frc);   /* 1 = the gap ran out (time or poll cap) */
#endif
