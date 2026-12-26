/* menu/src/onatsync.h -- Aether Online: the modem answers before the dial. AT until OK, then ATZ until OK, each resent
 * on its interval, then ATI0 once; past OM_ATS_TOTAL_MS the dial goes on as it did before. BSD-3-Clause. */
#ifndef OM_ONATSYNC_H
#define OM_ONATSYNC_H
#include <stdint.h>

#define OM_ATS_AT_MS    1000u
#define OM_ATS_ATZ_MS   2000u
#define OM_ATS_ATI_MS   1500u               /* ATI0 unanswered: ready anyway, the modem unidentified */
#define OM_ATS_TOTAL_MS 12000u
#define OM_ATS_RATE_MS  3000u               /* om_atsync_begin_at: AT at a new rate, late after this */
enum { OM_ATS_WAIT, OM_ATS_READY, OM_ATS_LATE };
enum { OM_ATS_NONE, OM_ATS_OK, OM_ATS_ERROR };
typedef struct { uint8_t ph, at_only; uint32_t start, sent; } om_atsync;

void om_atsync_begin(om_atsync *s, uint32_t now_ms);
void om_atsync_begin_at(om_atsync *s, uint32_t now_ms);   /* AT until OK only */
int om_atsync_ati(const om_atsync *s);      /* ATI0 sent and not answered yet: its text is the next line */
/* once a frame: res = the result line since the last call (OM_ATS_*; ERROR ends ATI0 only); *send = the command to
 * send now (no CR), else 0 */
int om_atsync_step(om_atsync *s, uint32_t now_ms, int res, const char **send);
#endif
