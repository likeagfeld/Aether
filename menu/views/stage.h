/* menu/views/stage.h -- where PERGAME.INI and SETTINGS.INI are read and written in OM_LW_STAGE. BSD-3-Clause. */
#ifndef OM_STAGE_H
#define OM_STAGE_H
#include <stdint.h>
#include "cheatpak.h"
#include "omlayout.h"
#include "pergame.h"
#include "settings.h"

/* The art job, the stage's everyday tenant, rests while the Launch Options panel is open (stage_busy). The screensaver's
 * logo may still borrow the stage and hands it back zeroed, so the panel reads PERGAME.INI again before it saves. */
#define PERGAME_CAP      (OM_PERGAME_MAX_BYTES + 4u)       /* om_sd_read_all wants size + 4 */
#define PERGAME_IN_OFF   0x0000u
#define PERGAME_OUT_OFF  0x4400u
#define SETTINGS_IN_OFF  0x19000u                          /* the file as it is on the card, read before each save */
#define SETTINGS_OUT_OFF 0x1C000u
#define PERGAME_IN       ((char *)OM_CT(OM_LW_STAGE + PERGAME_IN_OFF))
#define PERGAME_OUT      ((char *)OM_CT(OM_LW_STAGE + PERGAME_OUT_OFF))
#define SETTINGS_IN      ((uint8_t *)OM_CT(OM_LW_STAGE + SETTINGS_IN_OFF))
#define SETTINGS_OUT     ((char *)OM_CT(OM_LW_STAGE + SETTINGS_OUT_OFF))
_Static_assert(PERGAME_CAP >= OM_CP_STAGE, "the panel counts cheats in one CHEATS.PAK record at PERGAME_OUT");
_Static_assert(PERGAME_IN_OFF + PERGAME_CAP <= PERGAME_OUT_OFF, "PERGAME_IN runs into PERGAME_OUT");
_Static_assert(PERGAME_OUT_OFF + PERGAME_CAP <= SETTINGS_IN_OFF, "PERGAME_OUT runs into SETTINGS_IN");
_Static_assert(SETTINGS_IN_OFF + OM_SETTINGS_IN <= SETTINGS_OUT_OFF, "SETTINGS_IN runs into SETTINGS_OUT");
_Static_assert(SETTINGS_OUT_OFF + OM_SETTINGS_MAX <= OM_LW_STAGE_MAX, "SETTINGS_OUT runs past the stage");
_Static_assert(PERGAME_OUT_OFF + PERGAME_CAP <= OM_LW_LBG - OM_LW_STAGE,
               "a launch reads PERGAME.INI while LOADBG.BIN's read-ahead still holds OM_LW_LBG");
#endif
