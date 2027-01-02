/* menu/launcher/relaunch.h -- the error screen's exit A: back to Aether (menuimg.h) after a failed launch.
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
    int (*run)(const char *image);            /* om_run_launch of the menu disc, its path relative to "/" */
    int (*sysres)(void);                      /* SMPC SYSRES: the Satiator's own menu then autoboots autoboot.iso */
    void (*say)(const char *what, int rc);    /* one progress or error line */
} om_relaunch_ops;
#define OM_RELAUNCH_TRIES 3                   /* s_mode(s_api) attempts, unless one times out */
int om_relaunch(const om_relaunch_ops *o);    /* returns only if SYSRES failed too: its rc */
/* run's path as the launch's folder and file: "aether/Aether.iso" -> "/aether" + "Aether.iso" (it runs in its folder, as
 * games do); "autoboot.iso" -> "/" + itself; a folder longer than cap - 2 stays whole in "/" */
const char *om_rl_split(const char *path, char *dir, uint32_t cap);

/* The in-game reset's return. */
int om_ret_take(volatile uint32_t *mark, uint8_t *area);
/* a cheat trip (chkai.c om_chk_guard): the guard's first long, the saved word's long (+0x3C) and the master's word now */
int om_ret_trip(uint32_t guard0, uint32_t saved, uint16_t master_now);
#define OM_RET_GUARD0 0x2F062F16u             /* the cheat guard's first two instructions */
typedef struct {
    int (*clock320)(void);                    /* SYS_CHGSYSCK(0) first: 0, or OM_RET_CLK_E_VEC when the BIOS slots refused */
    void (*screen)(void);                     /* the launcher's text screen, after the clock change */
    int (*sndoff)(void);                      /* SMPC SNDOFF: the game's 68000 stopped */
    void (*cd_stop)(void);                    /* the CD play stopped before the launch's s_mode(s_api) */
    int (*exists)(const char *path);
    int (*run)(const char *image);            /* om_run_launch of the menu disc, its path relative to "/" */
    int (*sysres)(void);
    void (*say)(const char *what, int rc);
    int (*resenab)(void);                     /* SMPC RESENAB: Reset -> NMI -> the launcher's error screen */
    int (*resd)(void);                        /* om_smpc_resd, first of all: 0 Reset on, 1 off, < 0 not read */
} om_return_ops;
int om_return(const om_return_ops *o);        /* returns only if SYSRES failed too: its rc */
#define OM_RET_CLK_E_VEC (-70)                /* the BIOS's clock-change slots do not look like its own: not called */
/* The mode of the Reset button that om_return read before anything changed it: 0 on, 1 off, < 0 not read. */
int om_ret_resd(void);
/* The return's boot of the menu disc: the warm entry, which comes back only on failure (its rc), then the CD play it may
 * have left running stopped. Once more when the drive had been opened under it, as the game's disc may leave only after
 * the menu's was asked for; then the BIOS boot, and if that stays busy to its limit the warm entry one last time. */
#define OM_RET_WARM_TRIES 3
typedef struct {
    int (*warm)(void);
    void (*cd_stop)(void);
    int (*disc_back)(void);                   /* 1: the disc was changed during warm, and one is in again */
    int (*bios)(void);                        /* comes back only on failure: the launcher's own state again */
} om_ret_boot_ops;
int om_ret_boot(const om_ret_boot_ops *o);    /* the BIOS boot's rc */
/* Just before the return's BIOS hand-off: RESDISA only if resd says Reset was off (1); on or unread: left on. 0, or
 * cmd_b's rc, said once; the boot goes on either way. ret: h->flags & OM_LSEQ_RETURN */
int om_ret_boot_resdisa(int ret, int resd, int (*cmd_b)(uint8_t cmd), void (*say)(const char *what, int rc));
/* SYS_CHGSYSCK's slots: *0x06000320 (the entry), *0x06000328 (the clock routine), *0x0600032C (the SCU set-up after it) */
int om_ret_clk_ok(uint32_t entry, uint32_t clock, uint32_t after);
#endif
