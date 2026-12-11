/* menu/launcher/smpcpad.h -- standard pad on port 1 via SMPC INTBACK, bare metal (no SGL in the launcher). */
#ifndef OM_SMPCPAD_H
#define OM_SMPCPAD_H
#include <stdint.h>
#define OM_PAD_B (1u << 8)    /* SGL PER_DGT_TB (SL_DEF.H:1257) */
#define OM_PAD_A (1u << 10)   /* SGL PER_DGT_TA (SL_DEF.H:1255) */
#define OM_PAD_C (1u << 9)    /* SGL PER_DGT_TC (SL_DEF.H:1256) */
#define OM_PAD_Z (1u << 4)    /* SGL PER_DGT_TZ (SL_DEF.H:1261); held at step 1 = the BRAM listing */
void om_smpc_pad_init(void);                  /* once, display on: calibrates polls per line (smpcwait.h) */
uint16_t om_smpc_pad(void);                   /* one field; pressed = 1 */
int om_smpc_pad_ok(void);                     /* 1 when that field's read got pad data (0 = no window, no pad) */
int om_smpc_pad_fallback(int *last_rc);       /* 1 while the fallback timing is engaged; *last_rc = why */
uint32_t om_smpc_pad_ppl(void);               /* calibrated polls per line, 0 = calibration failed */
/* Returns only on failure. */
#define OM_SMPC_E_BUSY    -63         /* SF stayed set: the SMPC never took the command */
#define OM_SMPC_E_NORESET -64         /* SYSRES issued, the console did not reset within the wait */
int om_smpc_sysres(void);
/* A Type B command (SMPC_Manual.txt:798, Figure 2.2: wait for SF clear, set SF, write COMREG), then a wait
 * for SF clear so the next command is never issued over it (the sequential-issue rule, :1004-1007). */
#define OM_SMPC_RESENAB 0x19u         /* reset button -> NMI enabled (SMPC_Manual.txt:1331-1352) */
#define OM_SMPC_RESDISA 0x1Au         /* disabled; the power-on default (:1354-1375) */
int om_smpc_cmd_b(uint8_t cmd);
int om_smpc_resd(void);
/* OM_SMPC_RTC_UNSET when STE = 0 (never set since a cold reset) or a field is not valid BCD; or
 * OM_SMPC_E_BUSY. out is "" on any failure. */
#define OM_SMPC_RTC_UNSET -65
int om_smpc_rtc(char out[16]);
/* the pure part (host-tested, smpcwait.c): OREG0..OREG7 as read -> out, 0 or OM_SMPC_RTC_UNSET */
int om_rtc_fmt(const uint8_t oreg[8], char out[16]);

#endif
