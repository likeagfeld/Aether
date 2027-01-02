/* menu/launcher/relaunch.c -- see relaunch.h. BSD-3-Clause. */
#include <string.h>
#include "cdblk.h"
#include "relaunch.h"
#include "igr.h"
#include "menuimg.h"
#include "smpcpad.h"

#define SAT_ETIMEDOUT_RC (-20)                /* satiator.h SAT_ETIMEDOUT */
#define EMU_OFF_OK_RC (-6)

/* Aether's own image (menuimg.h's order), relative to "/"; neither image: the .cue */
static const char *menu_disc(int (*exists)(const char *path))
{
    return exists(OM_IMG_ALT) ? OM_IMG_ALT + 1 : exists(OM_IMG_MAIN) ? OM_IMG_MAIN + 1 : "autoboot.cue";
}

const char *om_rl_split(const char *path, char *dir, uint32_t cap)
{
    const char *sl = strrchr(path, '/');
    uint32_t n = sl ? (uint32_t)(sl - path) : 0;
    dir[0] = '/'; dir[1] = 0;
    if (!sl || n + 2u > cap)
        return path;
    memcpy(dir + 1, path, n);
    dir[1 + n] = 0;
    return sl + 1;
}

int om_relaunch(const om_relaunch_ops *o)
{
    int rc = 0, i;
    o->say("re-launching Aether: stopping the CD...", 0);
    o->cd_stop();
    o->say("re-launching Aether: Satiator API mode...", 0);
    for (i = 0; i < OM_RELAUNCH_TRIES; i++) {
        if ((rc = o->mode_api()) == 0 || rc == SAT_ETIMEDOUT_RC)
            break;
    }
    if (rc) {
        o->say("SATIATOR API MODE FAILED", rc);
        goto reset;
    }
    o->say("re-launching Aether: ending the emulation...", 0);
    if ((rc = o->emulate_off()) < 0 && rc != EMU_OFF_OK_RC) {
        o->say("SATIATOR: EMULATION STOP FAILED", rc);
        goto reset;
    }
    if ((rc = o->chdir_root()) < 0) {
        o->say("SATIATOR: CARD ROOT NOT REACHED", rc);
        goto reset;
    }
    rc = o->run(menu_disc(o->exists));
    o->say("AETHER DID NOT START", rc);
reset:
    o->say("resetting the console...", rc);
    return o->sysres();
}

int om_ret_take(volatile uint32_t *mark, uint8_t *area)
{   /* the menu's hand-off block starts "OMSA": left alone */
    if (mark[0] != OM_IGR_RET_MAGIC)
        return 0;
    mark[0] = 0;
    *area = (uint8_t)mark[1];
    return mark[1] < 0x100u;
}

int om_ret_trip(uint32_t guard0, uint32_t saved, uint16_t master_now)
{
    return guard0 == OM_RET_GUARD0 && master_now == (uint16_t)(saved >> 16);
}

static int s_ret_resd = -1;                   /* Reset's mode as the return found it: 0 on, 1 off, < 0 unread */
int om_ret_resd(void) { return s_ret_resd; }

int om_return(const om_return_ops *o)
{
    int rc, clk;
    s_ret_resd = o->resd();                   /* first: the clock change (BIOS 0x060006B0) and C's RESENAB set it */
    clk = o->clock320();                      /* before any VDP write: it resets VDP1/VDP2/SCU/SCSP (ST-169-R1) */
    o->screen();
    if (clk)
        o->say("SYSTEM CLOCK NOT CHANGED", clk);
    if ((rc = o->resenab()) != 0)             /* Reset during a hang: an NMI, the error screen and its boot trace */
        o->say("RESET BUTTON NOT ENABLED", rc);
    o->say("returning to Aether...", 0);
    if ((rc = o->sndoff()) != 0)
        o->say("SOUND CPU NOT STOPPED", rc);
    o->say("returning to Aether: stopping the CD...", 0);
    o->cd_stop();                             /* play stopped before the API switch */
    if ((rc = o->resenab()) != 0)             /* again, just before the launch that ends in the BIOS boot */
        o->say("RESET BUTTON NOT ENABLED", rc);
    rc = o->run(menu_disc(o->exists));
    o->say("AETHER DID NOT START", rc);
    o->say("resetting the console...", rc);
    return o->sysres();
}

int om_ret_boot(const om_ret_boot_ops *o)
{
    int t, rc;
    for (t = 0; t < OM_RET_WARM_TRIES; t++) {
        (void)o->warm();                      /* any failure: the BIOS boot shows its own */
        o->cd_stop();
        if (!o->disc_back())
            break;
    }
    rc = o->bios();
    if (rc == OM_CD_E_BOOTWAIT) {
        o->cd_stop();
        (void)o->warm();
    }
    return rc;
}

int om_ret_clk_ok(uint32_t entry, uint32_t clock, uint32_t after)
{   /* the entry in the BIOS's Work RAM area (US ROM: 0x060006B0), the routines in the 512 KB boot ROM; all even */
    if ((entry | clock | after) & 1u)
        return 0;
    return entry >= 0x06000000u && entry < 0x06001000u && clock && clock < 0x80000u && after && after < 0x80000u;
}

int om_ret_boot_resdisa(int ret, int resd, int (*cmd_b)(uint8_t cmd), void (*say)(const char *what, int rc))
{
    int rc;
    if (!ret || resd != 1)
        return 0;                             /* a normal launch, or Reset was on (or unread): left on */
    if ((rc = cmd_b(OM_SMPC_RESDISA)) != 0)
        say("RESET BUTTON STILL ON", rc);
    return rc;
}
