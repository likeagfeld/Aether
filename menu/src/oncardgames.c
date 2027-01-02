/* menu/src/oncardgames.c -- see oncardgames.h. BSD-3-Clause. */
#include "oncardgames.h"
#include <string.h>

int om_cardgames_cursor(const om_cardgames *games, const om_onui *ui)
{
    uint8_t actions[3];
    int i = ui->sel - om_onui_card_rows(ui, actions);
    if (i >= games->total) i = games->total - 1;
    return i < 0 ? 0 : i;
}

int om_cardgames_slot(const om_cardgames *games, int i)
{
    return games->row[i % OM_CG_KEPT].at == i + 1 ? i % OM_CG_KEPT : -1;
}

static int missing(const om_cardgames *games, int i)
{
    return i >= 0 && (games->state != OM_CG_READ || i < games->total) && om_cardgames_slot(games, i) < 0;
}

int om_cardgames_wanted(const om_cardgames *games, int cursor)
{   /* the rows showing first, then those below and above them, once a whole page of them fits in what is kept */
    int i, first = cursor >= OM_CG_SHOWN ? cursor - OM_CG_SHOWN + 1 : 0, from = cursor - OM_CG_BEHIND;
    for (i = first; i <= from + OM_CG_KEPT - OM_CG_PAGE; i++)
        if (missing(games, i)) return i;
    for (i = first - 1; i >= from + OM_CG_PAGE - 1; i--)
        if (missing(games, i)) return i >= OM_CG_PAGE ? i - OM_CG_PAGE + 1 : 0;
    return -1;
}

void om_cardgames_keep(om_cardgames *games, int cursor, int i, const char *title, int shared)
{
    int slot = i % OM_CG_KEPT;
    if (i < cursor - OM_CG_BEHIND || i >= cursor - OM_CG_BEHIND + OM_CG_KEPT) return;
    games->row[slot].at = (uint8_t)(i + 1);
    games->row[slot].shared = (uint8_t)shared;
    strcpy(games->row[slot].title, title);
}
