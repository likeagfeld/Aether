/* menu/app/onupdate.c -- between the modem and the call: is there an update for what we are connected with (online/sb/p2upd.h: only the
 * adapter on controller port 2 has one). The questions are its lines; the player's answer comes back in ui->upd_key. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include <saturn_io/net.h>
#include "../../online/sb/p2bus.h"

static void link_close(void) { modem_let_go(); }
static int upd_open(void) { return modem_adapter_open(); }
#include "../../online/sb/p2upd.h"

static char s_words[64];

int update_begin(void)
{
    upd_begin();
    return g_upd.at != UPD_CALL;
}

static void box(om_onui *ui, int look)
{
    int asks = look == UPD_OFFER;
    const char *t;
    char *cut;
    ui->dl = asks ? OM_DL_UPDATE : OM_DL_UPDATING;
    ui->dl_sel = 0;
    if ((t = upd_text(s_words)) != s_words) strcpy(s_words, t);
    ui->dl_title = s_words;
    ui->dl_line = !asks ? "" : g_upd.restart ? "Restart now" : "Update now";
    if (!asks && (cut = strstr(s_words, ". ")) != 0) {      /* a second sentence: the line under the title */
        cut[1] = 0;
        ui->dl_line = cut + 2;
    }
}

int update_step(om_onui *ui)
{
    int was = upd_look(), at = upd_step(ui->upd_key), look = upd_look();
    ui->upd_key = 0;
    ui->upd_bar = look == UPD_GOES ? (uint8_t)(upd_percent() + 1) : 0;
    if (at == UPD_CALL) {
        if (ui->dl == OM_DL_UPDATE || ui->dl == OM_DL_UPDATING) ui->dl = OM_DL_NONE;
        return modem_is_open() ? UPDATE_CALL : UPDATE_LOOK;
    }
    if (look != was && look != UPD_NOTHING) box(ui, look);
    return UPDATE_WAIT;
}
