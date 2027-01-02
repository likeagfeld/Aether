/* menu/views/onlinerow.c -- the way into Aether Online, and back into it after a room's game. BSD-3-Clause. */
#include "onlinerow.h"
#include <string.h>
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "card.h"
#include "drive.h"
#include "loading.h"
#include "msgfmt.h"
#include "onabi.h"
#include "onboot.h"
#include "onini.h"
#include "online.h"
#include "popup.h"
#include "sd.h"
#include "status.h"
#include "viewstate.h"

int8_t g_boot_online = -1;              /* the boot's Online start (onboot.h), read once: -1 not yet */
static char s_boot_ini[OM_INI_MAX];                /* ONLINE.INI as om_online_boot_back read it */
static uint32_t s_boot_ini_n;
static uint8_t s_boot_ini_have;

OM_COLD int om_online_boot_back(void)
{
    int clr;
    s_boot_ini_have = !om_sd_read_all("/aether/ONLINE.INI", s_boot_ini, sizeof s_boot_ini, &s_boot_ini_n);
    return om_onboot(s_boot_ini, s_boot_ini_n, s_boot_ini_have, 0, &clr) == OM_OB_BACK;
}

OM_COLD void boot_online_read(void)
{   /* in the loading screen's first idle frame (boot_idle), inside its 4.0 s minimum: it must add no boot time */
    uint32_t n;
    int clear;
    om_online_keep.debug = (uint8_t)(om_sd_size("/aether/DEBUG.INI", &n) == 0);   /* online at once, debug */
    if (!DRIVE_CAN(OM_DRV_READS)) {             /* its games come from the helper, and a room's game ends in a
                                                            * cold boot here: online, and on our room if there is one */
        g_boot_online = OM_OB_BACK;
        return;
    }
    /* the user's choice */
    g_boot_online = (int8_t)om_onboot(s_boot_ini, s_boot_ini_n, s_boot_ini_have, om_online_keep.debug, &clear);
    if (clear) {
        s_boot_ini[25] = '0';
        om_sd_replace("/aether/ONLINE.INI", s_boot_ini, s_boot_ini_n);
    }
}

void online_sfx(uint32_t f)
{
    if (f & OM_ON_F_BACK) om_sfx(OM_SFX_BACK);
    else if (f & OM_ON_F_OK) om_sfx(OM_SFX_SELECT);
    else if (f & OM_ON_F_MOVE) om_sfx(OM_SFX_SCROLL);
}

/* A room's game launches (OM_ON_F_GO): ONLINE.INI's ret=1 (byte 25), its other choices kept, so the boot
 * after the game goes online at once and opens on the room (om_gamelist_run, OM_ON_KEY_BACK). */
OM_COLD void write_online_return(int room)
{
    char t[OM_INI_MAX];
    uint32_t n;
    om_onini i;
    om_onini_defaults(&i);
    if (!om_sd_read_all(OM_INI_PATH, t, sizeof t, &n)) om_onini_parse(&i, t, n);
    i.ret = 1;
    om_sd_replace(OM_INI_PATH, t, om_onini_compose(&i, t));
    strcpy(t, "Back to ");
    strcat(t, !room ? "Aether Online" : om_online_keep.room_of[0] ? om_online_keep.room_of : "your room");
    if (room && om_online_keep.room_of[0]) strcat(t, "'s room");
    om_sd_replace(OM_BACK_PATH, t, (uint32_t)strlen(t));
}

OM_COLD void open_online(const om_card_bufs *bufs, uint16_t key)
{
    int rc;
    om_art_invalidate();                                   /* no art file open while the disc image is read */
    om_loading_preload_drop();                             /* the work area is the directory's */
    if ((rc = om_online_open((uint8_t *)bufs->work)) != 0) {
        char msg[OM_TOAST_MSG];
        om_msg_rc(msg, sizeof msg, "Aether Online: ", rc == OM_POP_E_NONE ? "no ONLINE.BIN" :
                  rc == OM_POP_E_BUILD ? "ONLINE.BIN is another build's" : "could not start", rc);
        om_status_show(msg);
        om_sfx(OM_SFX_ERROR);
        return;
    }
    online_sfx(om_online_press(key, 0));
}
