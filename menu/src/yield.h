/* menu/src/yield.h -- the start-up screen's pacing hook. BSD-3-Clause. */
#ifndef OM_YIELD_H
#define OM_YIELD_H
#include <stdint.h>
extern void (*om_yield_fn)(void);
static inline void om_yield(void) { if (om_yield_fn) om_yield_fn(); }
/* Inside a directory listing (between an s_opendir and its last s_stat(NULL)) no other SD command may run,
 * so a listing's long loop calls om_yield_draw() instead: om_yield_draw_fn draws only. */
extern void (*om_yield_draw_fn)(void);
static inline void om_yield_draw(void) { if (om_yield_draw_fn) om_yield_draw_fn(); }
extern volatile uint8_t om_yield_wr;
#endif
