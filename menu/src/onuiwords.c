/* menu/src/onuiwords.c -- names and terms Aether Online's screens show. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

static const char *const k_delay_modes[OM_DM_COUNT][2] = {   /* the name, the term R explains */
    { "Adaptive", "Adaptive delay" }, { "Fixed", "Fixed delay" }, { "At breaks", "Delay at breaks" },
    { "Per player", "Per player delay" } };

const char *om_onui_dmode_name(uint8_t dmode) { return k_delay_modes[dmode < OM_DM_COUNT ? dmode : 0][0]; }

void om_onui_delay_value(char out[16], uint8_t dmode, uint8_t fix)
{
    strcpy(out, om_onui_dmode_name(dmode));
    if (dmode != OM_DM_FIXED || !fix || fix > 99u) return;
    out += strlen(out);
    *out++ = ' ';
    if (fix >= 10u) *out++ = (char)('0' + fix / 10u);
    *out++ = (char)('0' + fix % 10u);
    *out = 0;
}

const char *om_onui_dmode_term(uint8_t dmode) { return k_delay_modes[dmode < OM_DM_COUNT ? dmode : 0][1]; }

void om_onui_invite_toast(const om_onui *ui, char *out, unsigned cap)
{
    static const char tail[] = " invites you \xC2\xB7 Aether Online";
    unsigned n = 0, i;
    if (!cap) return;
    for (i = 0; ui->inv[i] && i < OM_NAME_MAX && n + 1 < cap; i++) out[n++] = ui->inv[i];
    for (i = 0; tail[i] && n + 1 < cap; i++) out[n++] = tail[i];
    out[n] = 0;
}

static const char *room_term(const om_onui *ui)
{
    int i = om_room_find(&ui->room, ui->me);
    if (ui->sel == OM_RROW_WAIT) return "Watching";
    if (ui->is_host && ui->sel == OM_RROW_PRIV) return "Private";
    if (ui->is_host && ui->sel == OM_RROW_DELAY) return om_onui_dmode_term(ui->room.dmode);
    if (ui->is_host) return "Host";
    if (i < 0) return "Seat";
    return ui->room.m[i].role == OM_RM_WATCHER ? "Watching" : ui->room.m[i].st == OM_ST_READY ? "Ready" : "Seat";
}

const char *om_onui_term(const om_onui *ui)
{
    switch (ui->sc) {
    case OM_SC_ROOM: return room_term(ui);
    case OM_SC_LOBBY:
        return ui->hl.kind == OM_HL_PEER ? "Lobby" : ui->hl.kind == OM_HL_CLASSIC ? "Classic games" :
               ui->hl.kind == OM_HL_ROOM && (ui->hl.flags & OM_HLF_PRIVATE) ? "Private" : "Room";
    case OM_SC_PLAYERS: return "Lobby";
    case OM_SC_PLAYER: return "Ping";
    default: return 0;
    }
}

const char *om_onui_ra_name(uint8_t action)
{
    static const char *const names[] = { "Take this seat", "Watch", "Join the wait line", "Watch instead",
                                         "Move to a seat", "Move to watching", "Remove from room", "Player card" };
    return action < sizeof names / sizeof names[0] ? names[action] : "";
}

const char *om_onui_wait_label(const om_onui *ui)
{
    int i = om_room_find(&ui->room, ui->me);
    if (i < 0 || ui->room.m[i].role == OM_RM_INVITED) return 0;
    if (ui->room.m[i].role == OM_RM_PLAYER) return "Watch";
    return ui->room.m[i].queue ? "Leave the wait line" : "Join the wait line";
}
