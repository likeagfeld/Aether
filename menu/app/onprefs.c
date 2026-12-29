/* menu/app/onprefs.c -- ONLINE.INI: Online settings' choices and the last call's speed (onini.h), on the card or in the
 * save memory. BSD-3-Clause. */
#include "onparts.h"
#include "art.h"
#include "drive.h"
#include "keep.h"
#include "popup.h"
#include "satiator.h"
#include "sd.h"
#include "status.h"

om_onini g_on_ini;
uint8_t g_on_ini_ok, g_on_ini_tries;

static int in_save_memory(void) { return (om_drive_now->can & OM_DRV_KEEPS) != 0; }

static void ini_save(uint8_t ret)
{
    char t[OM_INI_MAX] __attribute__((aligned(4)));     /* (om_keep_put) */
    const char *error;
    uint32_t n;
    int rc;
    if (g_on_ui.at_start != OM_AT_ALWAYS) g_on_ini.at_start = g_on_ui.at_start;
    g_on_ini.pop_all = g_on_ui.pop_all;
    g_on_ini.modem = g_on_ui.modem;
    g_on_ini.ret = ret;
    om_art_invalidate();
    n = om_onini_compose(&g_on_ini, t);
    if (!in_save_memory()) {
        om_sd_replace(OM_INI_PATH, t, n);
        return;
    }
    rc = om_keep_put(OM_KEEP_ONLINE, t, n);
    error = rc && g_on_ini_tries > 1 ? om_keep_error(rc) : 0;      /* the player's change, not a call's own */
    if (error) om_status_soft(error);
}

void online_ret_mark(void)
{   /* without a card the boot goes online by itself (onlinerow.c): only a change still waiting is written */
    if (!in_save_memory()) ini_save(1);
    else if (g_on_ini_tries && !om_pop_active()) ini_save(0);
}

void prefs_due(void)
{   /* a change the card did not take is tried once more, no more: each try on a card that stalls stops the menu */
    uint32_t t = s_diag.tmo;
    if (om_pop_active()) return;                        /* its arena is keep.h's work area */
    if (!g_on_ini_tries || !sd_free() || card_silent() || card_gap()) return;
    g_players_ask = 1;
    ini_save(0);
    if (s_diag.tmo == t) g_on_ini_tries = 0;
    else g_on_ini_tries--;
    card_asked(t);
    g_players_ask = 0;
}

void prefs_load(void)
{
    char t[OM_INI_MAX] __attribute__((aligned(4)));
    uint32_t n, before = s_diag.tmo;
    int r;
    om_art_invalidate();
    om_onini_defaults(&g_on_ini);
    g_on_ini_ok = 0;
    if (!(om_drive_now->can & OM_DRV_READS)) g_on_ui.at_start = OM_AT_ALWAYS;
    if (card_silent()) return;
    r = in_save_memory() ? om_keep_get(OM_KEEP_ONLINE, t, sizeof t, &n) : om_sd_read_all(OM_INI_PATH, t, sizeof t, &n);
    card_asked(before);
    g_on_ini_ok = s_diag.tmo == before;                 /* no file yet is an answer too */
    if (r) return;
    om_onini_parse(&g_on_ini, t, n);
    if (g_on_ui.at_start != OM_AT_ALWAYS) g_on_ui.at_start = g_on_ini.at_start;
    g_on_ui.pop_all = g_on_ini.pop_all;
    g_on_ui.modem = g_on_ini.modem;
}
