/* menu/src/stall.h -- the hang watchdog's rule. BSD-3-Clause. */
#ifndef OM_STALL_H
#define OM_STALL_H
#include <stdint.h>

#define OM_STALL_VB 240u            /* ~4 s at 60 Hz of the menu's own time with no frame */
#define OM_STALL_HINT_VB 45u        /* 0.75 s in one Satiator command: the hint */
#define OM_STALL_BUSY_VB 1200u      /* 20 s in one command: the HANG (a timeout is ~28 s) */

typedef struct { uint32_t beat, n, b; uint8_t shown; } om_stall;   /* n: own V-blanks, b: this command's; shown 1 hint, 2 HANG */
enum { OM_STALL_NONE, OM_STALL_SHOW, OM_STALL_CLEAR, OM_STALL_HINT, OM_STALL_UNHINT };

/* OM_STALL_SHOW once (OM_STALL_VB own V-blanks, or OM_STALL_BUSY_VB in one command), OM_STALL_CLEAR when
 * the beat moves after it */
int om_stall_step(om_stall *s, uint32_t beat, int busy);
/* One V-blank: 1 when on changed (v->on the new state) */
#define OM_STALL_COMBO_VB 60u
typedef struct { uint8_t held, trip, on; } om_stall_view;
int om_stall_view_step(om_stall_view *v, int ev, uint16_t pad, uint16_t mask);
/* out = label, then each of v[0..n) as " xxxxxxxx" (n <= 4 with a label of up to 4 characters: <= 40 columns) */
void om_stall_hex(char *out, const char *label, const uint32_t *v, int n);
#endif
