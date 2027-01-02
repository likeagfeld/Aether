/* menu/launcher/lseqparts.h -- what the files of a launch share: lseq.c is the launch, step by step; lswap.c runs the
 * save swap in it, lstep.c says what it does, lpace.c keeps the eye moving meanwhile, l1launch.c is the L1 harness's
 * part (not in a release). BSD-3-Clause. */
#ifndef OM_LSEQPARTS_H
#define OM_LSEQPARTS_H
#include <stdint.h>
#include <string.h>
#include "handoff.h"
#include "lgfx.h"
#include "lreturn.h"
#include "lscreen.h"
#include "lseq.h"
#include "pgsbak.h"
#include "vdp2txt.h"

/* lstep.c: on the loading screen's look or the return's (lreturn.h) while it is up, else on the text screen */
extern uint8_t g_quiet;                                 /* the return to Aether: only failures are said */
void say_step(int n, const char *what);                 /* what: the text screen's words */
void say_notice(const char *line, const char *more, int row);   /* for 3 s; row, row + 1: the text screen's */
void om_text_screen(void);                              /* the text screen, set up again after any other */
int launch_fail(om_lerr *e, int step, int rc, const char *what, const char *detail);   /* rc, never 0 */
const char *aligned_path(const char *path);             /* libsatiator reads a name in whole words */
void put_blank_row(int row);

/* lpace.c. In LWRAM, so a stale hook never calls into .lui: each function checks that the screens are up and .lui still
 * is in High Work RAM */
void pace(void);
void pace_hooks(int on);                                /* the eye moves through every card command */
void gap_beat(void);                                    /* between two chunks of a file written: until the V-blank */

/* lswap.c */
int swap_saves(const om_handoff *h, const char *game_dir, om_lerr *e);
void show_swap(const om_pgs_prog *p);

#ifdef OM_L1_HARNESS
#include "chkai.h"
/* l1launch.c */
void om_l1g_pre(void);                                  /* l1gate.h: the slave SH-2 gate's two halts */
void om_l1g_halt(void);
void l1_slave_result(int rc);
int l1_film_in_memory(void);
void l1_show_swap(void);                                /* the swap's page, as a swap would drive it */
void l1_plan_cheats(int cwx, om_chk_plan *plan);
int l1_fail_step9(const om_boot_trace **trace);         /* a CWX launch that fails after wiping High Work RAM */
#endif
#endif
