/* menu/launcher/cwxboot.h -- the CWX boot. BSD-3-Clause. */
#ifndef OM_CWXBOOT_H
#define OM_CWXBOOT_H
#include <stdint.h>
#include "jhboot.h"
#include "chkai.h"

int om_cwx_boot(om_boot_trace *tr, int igr, om_chk_plan *chk);   /* chk: NULL, or Kai's cheats */
const om_boot_trace *om_cwx_last(void);
const char *om_cwx_boot_strerror(int rc);   /* "CWX: ..." */

typedef struct { uint32_t dst, len, sum, execdmp; } om_cwx_res;
#endif
