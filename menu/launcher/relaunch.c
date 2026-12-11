/* menu/launcher/relaunch.c -- see relaunch.h. BSD-3-Clause. */
#include "relaunch.h"
#include "igr.h"

#define SAT_ETIMEDOUT_RC (-20)                /* satiator.h SAT_ETIMEDOUT */
#define EMU_OFF_OK_RC (-6)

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
    rc = o->run(o->exists("/autoboot.iso") ? "autoboot.iso" : "autoboot.cue");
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

int om_return(const om_return_ops *o)
{
    int rc, clk = o->clock320();              /* before any VDP write: the change resets VDP1/VDP2/SCU/SCSP (ST-169-R1) */
    o->screen();
    if (clk)
        o->say("SYSTEM CLOCK NOT CHANGED", clk);
    o->say("returning to Aether...", 0);
    if ((rc = o->sndoff()) != 0)
        o->say("SOUND CPU NOT STOPPED", rc);
    o->say("returning to Aether: stopping the CD...", 0);
    o->cd_stop();                             /* HWF-56: play stopped before the API switch (R11 #20 2026-12-11) */
    rc = o->run(o->exists("/autoboot.iso") ? "autoboot.iso" : "autoboot.cue");
    o->say("AETHER DID NOT START", rc);
    o->say("resetting the console...", rc);
    return o->sysres();
}

int om_ret_clk_ok(uint32_t entry, uint32_t clock, uint32_t after)
{   /* the entry in the BIOS's Work RAM area (US ROM: 0x060006B0), the routines in the 512 KB boot ROM; all even */
    if ((entry | clock | after) & 1u)
        return 0;
    return entry >= 0x06000000u && entry < 0x06001000u && clock && clock < 0x80000u && after && after < 0x80000u;
}
