/* menu/views/diag.h -- the hidden diagnostics screen. BSD-3-Clause. */
#ifndef OM_DIAG_H
#define OM_DIAG_H
#include <stdint.h>
#include "loading.h"   /* om_load_out: the only exported path to loading.c's (file-static) background counters */

void om_diag_record_load(const om_load_out *out);
typedef struct { int have; uint32_t bg_late, bg_wraps, bg_frames; int bg_rc; } om_diag_load;
extern om_diag_load g_om_diag_load;     /* the copy (menu/views/diag.c), read by the screen (DIAG.BIN, pdiag.c) */

/* Returns once a button other than L/R (reserved for paging) is freshly pressed; never hangs or returns
 * early on a failure -- every failure is shown with its own rc instead. */
#endif
