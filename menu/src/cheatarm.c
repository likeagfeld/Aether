/* menu/src/cheatarm.c -- what a launch does with a game's cheats: whether they run, the notice before it and the
 * codes armed. BSD-3-Clause. */
#include <string.h>
#include "cheatpak.h"
#include "om_fmt.h"
#include "pergame.h"

int om_ch_want(int global_on, uint8_t per_game)
{
    if (per_game == OM_PG_ON)
        return 1;
    if (per_game == OM_PG_OFF)
        return 0;
    return global_on != 0;
}

int om_cp_jhl_ok(const uint8_t *rec)
{
    (void)rec;
    return 1;
}

int om_cp_notice(uint8_t flags, int jhl, int cheats_on)
{
    if ((flags & OM_CP_G_JNOIGR) == OM_CP_G_JNOIGR)    /* the pair first: JHL arms its cheats, not its in-game reset */
        return jhl ? OM_CPN_NOIGR : OM_CPN_NONE;
    if ((flags & (OM_CP_G_JNOCH | OM_CP_G_NOCWX)) == (OM_CP_G_JNOCH | OM_CP_G_NOCWX))
        return OM_CPN_NOTSUP;
    if (!jhl)
        return OM_CPN_NONE;
    if (flags & OM_CP_G_JNOCH)
        return OM_CPN_NEEDCWX;
    if (flags & OM_CP_G_JONE)
        return cheats_on ? OM_CPN_IGROFF : OM_CPN_ONE;
    return OM_CPN_NONE;
}

uint32_t om_ch_enabled_codes(const om_ch_file *file, uint8_t out8[][8], uint32_t cap)
{
    uint32_t n = 0, i, j, v;
    for (i = 0; i < file->ncheats; i++) {
        const om_ch_cheat *cheat = &file->cheat[i];
        for (v = 0; v < (cheat->nvar ? cheat->nvar : 1u); v++) {
            if (cheat->nvar ? !om_ch_ticked(file, i, v) : !(cheat->flags & OM_CH_ON))
                continue;
            for (j = 0; j < cheat->count; j++) {
                om_ch_code code = om_ch_code_of(file, i, v, j);
                if (n >= cap)
                    return n;
                om_put32(out8[n], code.addr);
                om_put16(out8[n] + 4, code.value);
                out8[n][6] = code.cmd;
                out8[n][7] = 0;
                n++;
            }
        }
    }
    return n;
}
