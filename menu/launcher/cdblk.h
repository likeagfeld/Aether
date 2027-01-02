/* menu/launcher/cdblk.h -- CD-block operations the region-free boot needs (BSD-3-Clause, new code). */
#ifndef OM_CDBLK_H
#define OM_CDBLK_H
#include <stdint.h>
#define OM_CD_E_CMOK     -40
#define OM_CD_E_WAIT     -41
#define OM_CD_E_AUTH     -42
#define OM_CD_E_SECTORS  -43
#define OM_CD_E_BOOTWAIT -44   /* BIOS loadcd_boot kept answering 1 (busy) past its cap (jhboot.c) */
#define OM_CD_E_EHST     -45
#define OM_CD_E_CDC      -46
#define OM_CD_E_CHANGED  -48   /* the disc was taken out while it was waited for (om_cd_watch) */
#define OM_CD_E_AUTHTYPE -47   /* GET_AUTH ended on a disc type other than 4 (a Saturn disc): a stale sector (cdblk.c) */
int om_cd_reset(int rc_out[4]);         /* AbortFile, DataEnd, ResetSelector, SetSctLen 2048 (rc of each) */
int om_cd_init_for_boot(int rc_out[4]); /* om_cd_reset + the BIOS work words jhboot needs: launcher only */
#define OM_CD_AUTH_TRIES 3      /* AUTH then GET_AUTH, again while it ends on a stale type */
int om_cd_auth(uint16_t *status);
int om_cd_read(uint8_t *dst, int32_t fad, int32_t n);   /* blocking: start, wait for n sectors, take */
int om_cd_ready(void);                  /* HIRQ CMOK = 1 now: ready for a command (one read, no wait) */
uint16_t om_cd_hirq(void);              /* HIRQ as it is now (diagnostics) */
uint16_t om_cd_peri(void);              /* CD status code from the periodic report, 0xFFFF if none (diagnostics) */
/* Cap of the polls this file makes before each LIBCD command (default 20,000,000 spins, the launcher's). */
void om_cd_spin_cap(uint32_t spins);
void om_cd_clear_error(void);int om_cd_stream_start(int32_t fad, int32_t n);
int32_t om_cd_stream_count(void);
int om_cd_take(uint8_t *dst, int32_t n);
int om_cd_stream_stop(void);             /* stop the play + om_cd_reset, the reset even if the stop failed */
int om_cd_pause(void);                   /* pause the play (CdSeek "no change"): it stops feeding the selector */
int32_t om_cd_sector_fad(int32_t spos);  /* FAD of waiting sector spos of partition 0 (CDC_GetSctInfo), or OM_CD_E_CDC */
int om_cd_drop(int32_t n);               /* delete the first n waiting sectors of partition 0 (CDC_DelSctData) */
int32_t om_cd_last_error(void);
typedef struct {
    uint16_t pre[5], post[5]; uint32_t ehst_max;
    int32_t cnt_max, cur_rc, cur_fad; uint8_t cur_status;
} om_cd_diag;
const om_cd_diag *om_cd_last_diag(void);
int om_cd_put(const uint8_t *src, int32_t n);
int om_cd_present(void);
/* on: a wait for the disc ends with OM_CD_E_CHANGED, not after its 10 s, once that disc has been taken out */
void om_cd_watch(int on);
int om_cd_changed(void);                 /* watched, and since the last AUTH the drive was open, or is without a disc */
#endif
