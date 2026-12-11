/* menu/launcher/sshoff.h -- the SMPC SSHOFF command. BSD-3-Clause. */
#ifndef OM_SSHOFF_H
#define OM_SSHOFF_H
#include <stdint.h>
#define OM_SMPC_SSHOFF      0x03u
#define OM_SSHOFF_WINDOWS   3
#define OM_SSHOFF_SPINS     1000000u  /* SF polls per wait (as smpcpad.c SF_SPINS) */
#define OM_SSHOFF_E_BUSY    -63       /* SF stayed set (= smpcpad.h OM_SMPC_E_BUSY) */
#define OM_SSHOFF_E_OREG    -65       /* SF cleared but OREG31 is not 03H: the SMPC did not run SSHOFF */
int om_smpc_sshoff(void);

#ifdef SSHOFF_HOST_TEST               /* menu/host-tests/test_sshoff.c supplies the registers */
uint8_t om_sshoff_rd(uint32_t off);
void om_sshoff_wr(uint32_t off, uint8_t v);
uint16_t om_sshoff_tvstat(void *ctx);
#endif
#endif
