/* menu/launcher/relaunch.h -- the error screen's exit A: back to Aether (autoboot.iso) after a failed launch.
 * BSD-3-Clause. */
#ifndef OM_RELAUNCH_H
#define OM_RELAUNCH_H
#include <stdint.h>
/* Each op returns 0 (or >= 0) on success, < 0 on failure. run and sysres return only on failure. */
typedef struct {
    void (*cd_stop)(void);                    /* stop the CD play, reset the selector (cdblk.c), bounded */
    int (*mode_api)(void);                    /* s_mode(s_api) */
    int (*emulate_off)(void);                 /* s_emulate("") */
    int (*chdir_root)(void);                  /* s_chdir("/") */
    int (*exists)(const char *path);          /* 1 if the file is on the card */
    int (*run)(const char *image);            /* om_run_launch of the menu disc in "/" */
    int (*sysres)(void);                      /* SMPC SYSRES: the Satiator's own menu then autoboots autoboot.iso */
    void (*say)(const char *what, int rc);    /* one progress or error line */
} om_relaunch_ops;
#define OM_RELAUNCH_TRIES 3                   /* s_mode(s_api) attempts, unless one times out */
int om_relaunch(const om_relaunch_ops *o);    /* returns only if SYSRES failed too: its rc */

/* The in-game reset's return. */
int om_ret_take(volatile uint32_t *mark, uint8_t *area);
/* a cheat trip (chkai.c om_chk_guard): the guard's first long, the saved word's long (+0x3C) and the master's word now */
int om_ret_trip(uint32_t guard0, uint32_t saved, uint16_t master_now);
#define OM_RET_GUARD0 0x2F062F16u             /* the cheat guard's first two instructions */
typedef struct {
    int (*sndoff)(void);                      /* SMPC SNDOFF: the game's 68000 stopped */
    void (*cd_stop)(void);                    /* the CD play stopped before the launch's s_mode(s_api) (HWF-56) */
    int (*exists)(const char *path);
    int (*run)(const char *image);            /* om_run_launch of the menu disc in "/" */
    int (*sysres)(void);
    void (*say)(const char *what, int rc);
} om_return_ops;
int om_return(const om_return_ops *o);        /* returns only if SYSRES failed too: its rc */
#endif
