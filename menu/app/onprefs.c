/* menu/app/onprefs.c -- ONLINE.INI: Online settings' choices and the last call's speed (onini.h),
    on the card or in the save
 * memory. BSD-3-Clause. */
#include "onparts.h"
#include "art.h"
#include "drive.h"
#include "keep.h"
#include "onglue.h"
#include "popup.h"
#include "satiator.h"
#include "sd.h"
#include "status.h"

om_onini g_on_ini;
uint8_t g_on_ini_ok, g_on_ini_tries;


/* Online settings' choices and the last call's speed (onini.h); a change is written on the first frame no helper reply
 * is due (prefs_due), as the card's other uses */
static void ini_save(uint8_t ret)
{
    char t[OM_INI_MAX] __attribute__((aligned(4)));        /* (om_keep_put) */
    uint32_t n;
    if (g_on_ui.at_start != OM_AT_ALWAYS) g_on_ini.at_start = g_on_ui.at_start;
    g_on_ini.pop_all = g_on_ui.pop_all;
    g_on_ini.modem = g_on_ui.modem;
    g_on_ini.ret = ret;
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    n = om_onini_compose(&g_on_ini, t);
    if (om_drive_now->can & OM_DRV_KEEPS) {
        int rc = om_keep_put(OM_KEEP_ONLINE, t, n);
        const char *m = rc && g_on_ini_tries > 1 ? om_keep_error(rc) : 0;
        if (m) om_status_soft(m);   /* the player's change, not a call's dte */
        return;
    }
    om_sd_replace(OM_INI_PATH, t, n);
}

static void prefs_save(void) { ini_save(0); }
#ifndef OMSAT_FAKECARD
void online_ret_mark(void)
{ /* no card: its boot goes online without ret=1 (onlinerow.c boot_online_read): only a change still
     * waiting is written */
    if (!(om_drive_now->can & OM_DRV_KEEPS)) ini_save(1);
    else if (g_on_ini_tries && !om_pop_active()) ini_save(0);
}
#endif

void prefs_due(void)
{
    uint32_t t = s_diag.tmo;
    if (om_pop_active()) return;                           /* its arena is keep.h's work area */
    if (!g_on_ini_tries || !sd_free() || card_silent() || (g_silent_since && (int32_t)(g_frames - g_next_unasked) < 0))
        return; /* (idx_read's
                                                            * rule, and the gap: a change not taken is tried again) */
    g_players_ask = 1;                                         /* the player's change: not one of the OM_IDX_TRIES */
    prefs_save();
    if (s_diag.tmo == t) g_on_ini_tries = 0;
    else g_on_ini_tries--; /* not answered: due once more (it was dropped), no more:
                                                            * each try on a card that stalls stops the menu */
    card_asked(t);
    g_players_ask = 0;
}

void prefs_load(void)
{
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    char t[OM_INI_MAX] __attribute__((aligned(4)));
    uint32_t n, t0 = s_diag.tmo;
    int r;
    om_onini_defaults(&g_on_ini);
    g_on_ini_ok = 0;
    if (!(om_drive_now->can & OM_DRV_READS)) g_on_ui.at_start = OM_AT_ALWAYS;
    if (card_silent()) return;                              /* (idx_read's rule) */
    r = om_drive_now->can & OM_DRV_KEEPS ? om_keep_get(OM_KEEP_ONLINE, t, sizeof t, &n)
                                         : om_sd_read_all(OM_INI_PATH, t, sizeof t, &n);
    card_asked(t0);
    g_on_ini_ok = s_diag.tmo == t0;                           /* no file yet is an answer too */
    if (r) return;
    om_onini_parse(&g_on_ini, t, n);
    if (g_on_ui.at_start != OM_AT_ALWAYS) g_on_ui.at_start = g_on_ini.at_start;
    g_on_ui.pop_all = g_on_ini.pop_all;
    g_on_ui.modem = g_on_ini.modem;
}
