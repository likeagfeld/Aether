/* menu/src/onatsync.h -- Aether Online: the modem answers before the dial. AT until OK, then ATZ until OK, each resent
 * on its interval; past OM_ATS_TOTAL_MS the dial goes on as it did before. BSD-3-Clause. */
#ifndef OM_ONATSYNC_H
#define OM_ONATSYNC_H
#include <stdint.h>

#define OM_ATS_AT_MS    1000u
#define OM_ATS_ATZ_MS   2000u
#define OM_ATS_TOTAL_MS 12000u
enum { OM_ATS_WAIT, OM_ATS_READY, OM_ATS_LATE };
typedef struct { uint8_t ph; uint32_t start, sent; } om_atsync;

void om_atsync_begin(om_atsync *s, uint32_t now_ms);
/* once a frame: ok = an OK line came since the last call; *send = the command to send now (no CR), else 0 */
int om_atsync_step(om_atsync *s, uint32_t now_ms, int ok, const char **send);
#endif
