/* cdread.h - CD block sector reads and ISO 9660 lookups, polled, no library: the loader, the launcher and launch.c. */
#ifndef CDREAD_H
#define CDREAD_H
#include <stdint.h>

/* What a stage's reads met since its cd_start, for the launch's lines to the helper (patches/common/cdfail.h). A stage:
 * the loader, launch.c, the launcher, the Satiator's boot. No access of its own but the look before the first command. */
enum { CD_STEP_RESET = 1, CD_STEP_LENGTH, CD_STEP_DEVICE, CD_STEP_FILTER, CD_STEP_EMPTY, CD_STEP_PLAY, CD_STEP_SECTOR,
       CD_STEP_GET, CD_STEP_END };
typedef struct {
    uint32_t step, op, left, tries;                 /* the failed step (0: none), its command, sectors to come, the try */
    uint16_t hirq, cr[4];                           /* HIRQ then, and the command's raw answer */
} cd_fail_t;
#define CD_SAID 0xCD5A1D01u
typedef struct {
    uint32_t magic;                                 /* CD_SAID once a stage began */
    uint32_t op, tries;                             /* the last command's code; the last read's tries */
    uint32_t early_n, busy_n;                       /* commands that answered zeros at CMOK only; WAIT answers */
    uint32_t slow;                                  /* the longest wait for sectors, in display fields */
    uint16_t ans[4], early[2];                      /* the last command's answer; its CR1 and CR2 as they read at CMOK */
    uint16_t pre[5];                                /* HIRQ and CR1-CR4 before the stage's first command */
    uint16_t abort[4], reset[4], play[4];           /* the answers to 0x7500, 0x48FC and the last play */
    uint16_t ready;                                 /* HIRQ once cd_start's commands are done (EFLS: the abort's end) */
    cd_fail_t first, last;                          /* the stage's first failed try, after which abort, reset, play and
                                                     * ready stay as they were; the last one */
} cd_said_t;
#define SAT_SAID ((volatile cd_said_t *)0x002EFF00u)   /* satboot.c's, for the next disc's switchboard */

const cd_said_t* cd_said(void);
void cd_unlatch(void);          /* reads CR4: the CD block's periodic report may replace an answer nobody read */
/* Every call returns 0 on success. */
int cd_start(void);                                               /* drive -> filter 0 -> partition 0, 2048 B sectors */
int cd_read(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes);   /* the last sector's tail past bytes dropped */
int cd_root(uint32_t *lba, uint32_t *size);
/* In the directory at (*lba, *size): the record `name` (no version), or with name 0 the record number `index` (0 is
 * "."); its extent replaces *lba and *size. */
int cd_record(uint32_t *lba, uint32_t *size, const char *name, uint32_t index);

#endif
