/* menu/launcher/lseq.h -- the launch sequence. BSD-3-Clause. */
#ifndef OM_LSEQ_H
#define OM_LSEQ_H
#include <stdint.h>
#include "handoff.h"
#include "jhboot.h"
/* trace: step 9's boot trace for the error screen (om_boot_last for JHL, om_cwx_last for CWX); NULL before step 9 */
typedef struct { int step, rc; const char *what, *detail; const om_boot_trace *trace; const char *hint[2]; } om_lerr;
void om_restore_vdp1(void);
void om_reset_interrupts(void);
#define OM_LSEQ_RETURN   0x40000000u
#define OM_LSEQ_TRIP     0x20000000u
#define OM_LSEQ_TRIP_DIR "/aether/trip"   /* menu/app/sd.h OM_TRIP_DIR */
/* the hand-off block (v2) drives the launch: dir, image, area, flags, the loader (step 9: om_boot_disc
 * for JHL, om_cwx_boot for CWX) and igr (arm the in-game reset). */
int om_run_launch(const om_handoff *h, om_lerr *err);
extern int om_warm_rc;                                        /* why a return's first quick entry failed, 0: none did */
int om_lseq_step(void);                                       /* the last step announced (for the EXC screen) */
void om_fail_screen(const om_lerr *e) __attribute__((noreturn));   /* lmain.c: error screen + exits */
#endif
