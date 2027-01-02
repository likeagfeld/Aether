#ifndef OM_JHBOOT_H
#define OM_JHBOOT_H
#include <stdint.h>
#include "chkai.h"

// return codes for boot_disc
#define BOOT_BAD_HEADER         -1
#define BOOT_BAD_SECURITY_CODE  -4
#define BOOT_BAD_REGION         -8

#define BOOT_UNRECOGNISED_BIOS  -1024

#define OM_BOOT_FRAMES          1800   /* loadcd_boot "busy" (1) cap: 30 s at 60 Hz */
#define OM_BOOT_FRAMES_RETURN    600   /* a return's: the quick entry is tried once more after it */

typedef struct {
    int init_rc[4]; int auth_rc; uint16_t auth_status; int read_rc; int put_rc; int loops; int boot_rc;
    uint16_t hirq, peri, hirq_in; uint8_t head[32];
    int igr;                                  /* OM_IGR_* (igr.h), OM_IGR_OK = armed */
    int32_t cdc; uint16_t cd_pre[5], cd_post[5]; uint32_t ehst_max;
    /* CWX only: a read that timed out (cdblk.h om_cd_diag): most sectors seen, Get CD Status rc / status / FAD */
    int32_t rd_max, rd_cur_rc, rd_fad; uint8_t rd_status;
} om_boot_trace;
const om_boot_trace *om_boot_last(void);      /* the last om_boot_disc's trace (the launch error screen) */

const char *om_region_string(uint8_t area_code);
/* Its status is updated: OM_CHS_NOHOOK when the hook cannot go in (the IP), OM_CHS_NOTSUP / _ERR from
 * om_chk_arm_jhl. */
/* is_return: the in-game reset's return (OM_LSEQ_RETURN): the Reset button's mode put back just before the BIOS
 * hand-off (RESDISA only if it was off; relaunch.h om_ret_boot_resdisa) */
int om_boot_disc(const char *region_string, om_boot_trace *tr, int igr, om_chk_plan *chk, int is_return);
const char *om_boot_strerror(int rc);
/* Supplied by the caller (lseq.c): called once, just before the first loadcd_boot call, to hand the
 * machine to the BIOS (VBR and SR as the official menu leaves them). */
void om_boot_handover(void);
#endif
