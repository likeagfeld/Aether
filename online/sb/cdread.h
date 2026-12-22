/* cdread.h - CD block sector reads and ISO 9660 lookups, polled, no library: the loader, the launcher and launch.c. */
#ifndef CDREAD_H
#define CDREAD_H
#include <stdint.h>

/* What the last cd_start or cd_read met, for the launch's report (patches/common/cdfail.h): the failed step, its command
 * code, sectors still to come, tries, HIRQ and the command's raw answer (a good read: the last command's); that
 * answer's CR1 and CR2 as they read at CMOK; the last play's; since the start, commands whose answer was zeros at CMOK
 * and not after the settle, and WAIT answers. */
enum { CD_STEP_RESET = 1, CD_STEP_LENGTH, CD_STEP_DEVICE, CD_STEP_FILTER, CD_STEP_EMPTY, CD_STEP_PLAY, CD_STEP_SECTOR,
       CD_STEP_GET, CD_STEP_END };
typedef struct { uint32_t step, op, left, tries, early_n, busy_n; uint16_t hirq, cr[4], early[2], play[2]; } cd_report_t;
extern cd_report_t cd_report;

/* Every call returns 0 on success. */
int cd_start(void);                                               /* drive -> filter 0 -> partition 0, 2048 B sectors */
int cd_read(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes);   /* the last sector's tail past bytes dropped */
int cd_root(uint32_t *lba, uint32_t *size);
/* In the directory at (*lba, *size): the record `name` (no version), or with name 0 the record number `index` (0 is
 * "."); its extent replaces *lba and *size. */
int cd_record(uint32_t *lba, uint32_t *size, const char *name, uint32_t index);

#endif
