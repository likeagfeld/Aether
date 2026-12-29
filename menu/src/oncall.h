/* menu/src/oncall.h -- Aether Online's call to the DreamPi or PC: how far it has come, over what it goes, and why it failed.
 * The one place for all three: the link tells it here, the screens ask here. BSD-3-Clause. */
#ifndef OM_ONCALL_H
#define OM_ONCALL_H
#include <stdint.h>

enum { OM_STEP_MODEM, OM_STEP_PC, OM_STEP_LOBBY, OM_STEP_NAME };
void om_call_at(uint8_t step);                          /* on this step now, or it failed on it */
uint8_t om_call_step(void);

/* BOTH: the adapter, a NetLink is there too; HELD: the NetLink, it had the call; PICKED: the NetLink, the player's choice;
 * OLD: the adapter's firmware is too old, the NetLink */
enum { OM_VIA_NETLINK, OM_VIA_ADAPTER, OM_VIA_BOTH, OM_VIA_HELD, OM_VIA_PICKED, OM_VIA_OLD };
void om_call_goes_over(uint8_t via);
uint8_t om_call_via(void);

void om_call_modem_sought(void);                        /* again: the last error is not this try's */
/* what: the step that failed, status: saturn-io's; sf, sr: the SMPC's two registers */
void om_call_modem_error(char what, int status, uint8_t sf, uint8_t sr);

const char *om_call_busy_line(void);
const char *om_call_failed_line(void);
#endif
