/* menu/src/msgfmt.h -- build a bounded-width "prefix + reason + rc" status/error line. BSD-3-Clause. */
#ifndef OM_MSGFMT_H
#define OM_MSGFMT_H
#include <stdint.h>
/* Writes into out[0..cap-1], always NUL-terminated within cap bytes. */
void om_msg_rc(char *out, uint32_t cap, const char *prefix, const char *reason, int rc);
#endif
