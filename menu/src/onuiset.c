/* menu/src/onuiset.c -- the host's room settings: A on a row opens its choices, and only A there takes one. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

uint16_t om_onui_ping_step(unsigned i)
{
    static const uint16_t limits[OM_PING_STEPS] = { 0, 150, 200, 300 };
    return limits[i % OM_PING_STEPS];
}

uint8_t om_onui_choices(const om_onui *ui)
{
    return ui->sel == OM_RROW_PRIV ? 2 : ui->sel == OM_RROW_PING ? OM_PING_STEPS : OM_DM_COUNT;
}

static uint8_t choice_now(const om_onui *ui)
{
    const om_room *room = &ui->room;
    uint8_t i = 0;
    if (ui->sel == OM_RROW_PRIV) return room->priv;
    if (ui->sel == OM_RROW_DELAY) return room->dmode < OM_DM_COUNT ? room->dmode : 0;
    while (i + 1u < OM_PING_STEPS && om_onui_ping_step(i) != room->ping_max) i++;
    return i;
}

void onui_open_choices(om_onui *ui)
{
    onui_open_dialog(ui, OM_DL_CHOICES, "", "");
    ui->dl_sel = choice_now(ui);
    ui->fix = ui->room.dmode_fix == OM_FIX_NONE ? 0 : ui->room.dmode_fix;
}

static void take(om_onui *ui)
{   /* shown at once; the helper's ROOM then carries it */
    om_room *room = &ui->room;
    uint8_t at = ui->dl_sel, fix = at == OM_DM_FIXED ? ui->fix : 0;
    if (ui->sel == OM_RROW_DELAY && room->dmode_fix != OM_FIX_NONE && (at != room->dmode || fix != room->dmode_fix)) {
        room->dmode = at;
        room->dmode_fix = fix;
        onui_ask_link(ui, OM_LA_DELAY, at, fix);
        return;
    }
    if (at == choice_now(ui)) return;
    if (ui->sel == OM_RROW_PRIV) {
        room->priv = at;
        onui_ask_link(ui, OM_LA_PRIVATE, at, 0);
    } else if (ui->sel == OM_RROW_PING) {
        room->ping_max = om_onui_ping_step(at);
        onui_ask_link(ui, OM_LA_PINGS, (uint8_t)(room->ping_max / 10u), 0);
    } else {
        room->dmode = at;
        onui_ask_link(ui, OM_LA_DELAY, at, 0);
    }
}

static void step_fix(om_onui *ui, uint16_t keys)
{   /* 0 (measured by the helper), then OM_FIX_MIN to OM_FIX_MAX; it stops at both ends */
    if (keys & OM_PK_RIGHT) ui->fix = !ui->fix ? OM_FIX_MIN : ui->fix < OM_FIX_MAX ? (uint8_t)(ui->fix + 1u) : ui->fix;
    else ui->fix = ui->fix <= OM_FIX_MIN ? 0 : (uint8_t)(ui->fix - 1u);
}

void onui_press_choices(om_onui *ui, uint16_t keys)
{
    if (keys & (OM_PK_LEFT | OM_PK_RIGHT)) {
        if (ui->sel == OM_RROW_DELAY && ui->dl_sel == OM_DM_FIXED && ui->room.dmode_fix != OM_FIX_NONE) step_fix(ui, keys);
    } else if (onui_press_list(ui, om_onui_choices(ui), keys))
        take(ui);
}
