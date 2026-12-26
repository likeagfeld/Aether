/* menu/app/drive.h -- what lists and starts the games: the Satiator, or nothing. BSD-3-Clause. */
#ifndef OM_DRIVE_H
#define OM_DRIVE_H
#include <stdint.h>
#include "card.h"

#define OM_DRV_READS  1u        /* it has files (sd.h) */
#define OM_DRV_WRITES 2u
#define OM_DRV_STARTS 4u        /* it starts a game itself: start is set */
#define OM_DRV_KEEPS  8u        /* no files, but the settings are kept in the save memory (keep.h) */

typedef struct {
    const char *name;
    uint8_t can;                                            /* OM_DRV_* */
    int (*find)(void);                                      /* 0: here; else its error */
    int (*version)(char *buf, int cap);                     /* as s_get_fw_version; NULL: it has none */
    int (*games)(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx);   /* as om_card_load */
    void (*start)(void);                                    /* the hand-off is written: does not return */
} om_drive;

#define OM_DRV_NONE (-1)        /* s_mode's "not detected" */
extern const om_drive om_drive_sat, om_drive_none;
extern const om_drive *om_drive_now;                        /* the Satiator until om_drive_find says otherwise */
/* Once, at boot; "not detected" is asked twice. Not 0: the Satiator's rc, and om_drive_now is om_drive_none if an ordinary CD drive answered. */
int om_drive_find(void);
extern uint8_t s_absent;                                    /* satiator.c: set, every call answers -FR_NO_FILE and no
                                                             * command is issued */
const char *om_drive_error(int rc);                         /* the fatal screen's line for it */
#endif
