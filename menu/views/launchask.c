/* menu/views/launchask.c -- the text pages before a launch: the pad warning, the save slot. BSD-3-Clause. */
#include <string.h>
#include "launchask.h"
#include "audio.h"
#include "fade.h"
#include "fatal.h"
#include "frame.h"
#include "gamedata.h"
#include "menuimg.h"
#include "overlay.h"
#include "pad.h"
#include "pgsplan.h"
#include "safearea.h"
#include "satiator.h"
#include "savegen.h"
#include "sd.h"
#include "sgl.h"
#include "slotpick.h"
#include "text.h"
#include "v1.h"
#include "viewstate.h"

static OM_COLD void page_begin(void)
{
    om_text_set_inset(om_safe_margin(g_om_safe.level) / 8);
    om_text_clear();
    om_fade_black(MENU_FADE_MASK);
    om_v1_begin();
    slSynch();
}

static OM_COLD void page_end(void)
{
    om_text_clear();
    om_text_set_inset(0);
    om_fade_clear(MENU_FADE_MASK);                         /* an open panel's veil comes back with the next frame */
}

/* Unlike fwcheck.c's own continuing A, the loading screen that follows reads only the A+B+C+Start combo
 * and ST_FAILED's "any press". */
OM_COLD int pad_warn(const char *note)
{
    uint32_t n = (uint32_t)strlen(note), cut = 0, j;
    Uint16 p = 0;
    page_begin();
    om_text_put(0, 8, "CONTROLLER WARNING", 34);
    if (n > 34u) {
        for (j = 1; j < n && j < 34u; j++)
            if (note[j] == ' ') cut = j;
        if (!cut) cut = 34;
        om_text_put(0, 10, note, (int)cut);           /* om_text_put itself caps at width: no copy needed */
        om_text_put(0, 11, note + cut + (note[cut] == ' ' ? 1 : 0), 34);
    } else
        om_text_put(0, 10, note, 34);
    om_text_put(0, 13, "A: LAUNCH ANYWAY   B: BACK", 34);
    om_pad_prime();
    for (;;) {
        Uint16 held;
        p = om_pad_poll();
        held = om_pad_held();
        if (om_pad_soft_reset(held)) om_return_official();
        if (p & (PER_DGT_TA | PER_DGT_TB)) break;
        om_audio_tick();                               /* the music's refill: a page is no reason to starve it */
        om_v1_begin();
        slSynch();
    }
    page_end();
    om_pad_prime();
    return (p & PER_DGT_TA) ? 1 : 0;
}

/* Kai's product-only folder is the game's while the region folder is absent (pgsplan.h want_po, the
 * launcher's own rule). */
static OM_COLD int slot_saves(const char *gid, uint8_t slot)
{
    char d[OM_PGS_DIR], p[80], c[80];
    om_gen_scr g;                                          /* savegen.h's listing buffers */
    uint32_t *st = g.st, size, gen;
    int len, n = 0, po = 0;
    if (!om_pgs_product_dir(d, gid)) {
        strcpy(p, "/aether/"); strcat(p, d);
        if (om_sd_size(p, &size) == 0) {
            om_pgs_slot_dir(d, gid, 0);
            strcpy(p, "/aether/"); strcat(p, d);
            po = om_sd_size(p, &size) != 0;
        }
    }
    if (om_pgs_slot_dir_po(d, gid, slot, po)) return -1;
    strcpy(p, "/aether/"); strcat(p, d);
    if (om_gen_cur(p, c, &gen, &g)) return -1;             /* the current set (its newest generation) */
    if ((len = s_opendir(om_sd_path(c))) < 0)
        return len == -FR_NO_PATH || len == -FR_NO_FILE ? 0 : -1;
    while ((len = s_stat(NULL, (s_stat_t *)st, (int)sizeof g.st - 4)) > 0) {
        s_stat_t *e = (s_stat_t *)st;
        const char *nm = e->name;
        if (len > 4 && nm[len - 4] == '.' && (nm[len - 3] | 32) == 'b' && (nm[len - 2] | 32) == 'u' &&
            (nm[len - 1] | 32) == 'p' && !(e->attrib & AM_DIR))
            n++;
    }
    return len == SAT_ETIMEDOUT ? -1 : n;
}

OM_COLD int slot_pick(const char *gid, uint8_t *slot)
{
    char line[40], sel[16];
    int r = 0, shown = -1;
    page_begin();
    om_text_put(0, 8, "PER-GAME SAVES", 34);
    om_text_put(0, 14, "LEFT/RIGHT: SLOT", 34);
    om_text_put(0, 15, "A: LAUNCH   B: BACK", 34);
    om_pad_prime();
    for (;;) {
        Uint16 p, held;
        uint16_t k = 0;
        if (shown != *slot) {
            shown = *slot;
            strcpy(sel, "SAVE SLOT: < 0 >");
            sel[13] = (char)('0' + *slot);
            om_text_put(0, 10, sel, 34);
            om_slot_line(line, sizeof line, *slot, slot_saves(gid, *slot),
                         !strcmp(gid, g_saves_gid) && g_saves_slot == *slot);
            om_text_put(0, 12, "                                  ", 34);
            om_text_put(0, 12, line, 34);
        }
        p = om_pad_poll();
        held = om_pad_held();
        if (om_pad_soft_reset(held)) om_return_official();
        if (p & PER_DGT_KL) k |= OM_K_LEFT;
        if (p & PER_DGT_KR) k |= OM_K_RIGHT;
        if (p & PER_DGT_TA) k |= OM_K_A;
        if (p & PER_DGT_TB) k |= OM_K_B;
        if (p & PER_DGT_ST) k |= OM_K_START;
        if ((r = om_slot_key(slot, k)) != 0) break;
        om_audio_tick();                               /* the music's refill: a page is no reason to starve it */
        om_v1_begin();
        slSynch();
    }
    page_end();
    om_pad_prime();
    return r == OM_SP_LAUNCH;
}
