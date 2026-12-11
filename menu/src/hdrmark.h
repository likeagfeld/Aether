/* menu/src/hdrmark.h -- which wordmark the menu's header shows. BSD-3-Clause. */
#ifndef OM_HDRMARK_H
#define OM_HDRMARK_H
#include <stdint.h>
#include "onabi.h"

static inline int om_hdr_online_mark(uint32_t flags) { return (flags & (OM_ON_F_SCREEN | OM_ON_F_BODY)) != 0; }
#endif
