/* menu/src/onhint.c -- see onhint.h. BSD-3-Clause. */
#include "onhint.h"
#include <string.h>

static uint8_t bar(om_hint *o, uint8_t n, const char *s)
{
    static const char k[] = "ABCXYZRS";
    while (*s && n < 7) {
        uint8_t t = *s == '+' ? OM_HT_GREEN : *s == '!' ? OM_HT_RED : *s == '-' ? OM_HT_DIM : OM_HT_PLAIN;
        if (t) s++;
        o[n].key = (uint8_t)(strchr(k, *s++) - k);
        o[n].tone = t;
        o[n++].label = s;
        s += strlen(s) + 1;
    }
    return n;
}

uint8_t om_hints(const om_onui *u, om_hint out[7])
{
    uint8_t n = 0;
    if (u->dl == OM_DL_HELP) return bar(out, 0, "RClose\0BClose\0");
    if (u->dl == OM_DL_COUNT) return bar(out, 0, u->is_host ? "BCancel start\0" : "BLeave room\0");
    if (u->dl == OM_DL_UPDATING) return 0;
    if (u->dl != OM_DL_NONE)
        return bar(out, 0, u->dl == OM_DL_GO_ONLINE || u->dl == OM_DL_ROOM_ACT || u->dl == OM_DL_CHOICES || u->dl == OM_DL_JOINQ ||
                           u->dl == OM_DL_REJOIN || u->dl == OM_DL_UPDATE ? "AOK\0BCancel\0" : "AOK\0");
    switch (u->sc) {
    case OM_SC_LIBRARY:
        if (u->sel == 0 && u->sess.st == OM_SS_OFF) return bar(out, 0, "AGo online\0BBack\0SSettings\0");
        return bar(out, 0, u->sel == 0 ? "AOpen\0BBack\0" : "APlay\0BBack\0");
    case OM_SC_LOBBY:
        if (u->hl.kind == OM_HL_PEER && !strcmp(u->hl.name, u->me))
            ;                                              /* our own row (om_glue_peer's first): nothing for A */
        else if (u->hl.kind == OM_HL_PEER)                 /* A opens the player's card */
            n = bar(out, n, "APlayer card\0");
        else
            n = bar(out, n, "AOpen\0");
        return bar(out, n, u->sess.in_room ? "XPlayers\0!CDisconnect\0BMy room\0" : "XPlayers\0!CDisconnect\0BLibrary\0");
    case OM_SC_ROOM: {
        static char t[16];
        uint8_t seat;
        int m = om_onui_room_at(u, u->sel, &seat), me = m >= 0 && !strcmp(u->room.m[m].name, u->me);
        const om_member *x = m >= 0 ? &u->room.m[m] : 0;
        if (u->mv) return bar(out, 0, "AMove here\0BCancel\0");
        if (u->is_host) n = bar(out, 0, u->nogame ? "-SStart\0" : "+SStart\0");   /* no game: Start waits */
        if (u->is_host && u->sel >= OM_RROW_PRIV)          /* a room setting: its choices */
            n = bar(out, n, "AChange\0");
        else if (u->sel == OM_RROW_WAIT) {                 /* the waiting area's button: its own words */
            const char *w = om_onui_wait_label(u);
            if (w) n = bar(out, n, *w == 'W' ? "AWatch\0" : *w == 'J' ? "AJoin the line\0" : "ALeave the line\0");
        }
        else if (!x && seat != 0xFFu) {                         /* "A Take seat P3" */
            char *o;
            strcpy(t, "ATake seat P");
            o = t + strlen(t);
            if (seat >= 9) *o++ = (char)('0' + (seat + 1) / 10);
            *o++ = (char)('0' + (seat + 1) % 10);
            *o++ = 0; *o = 0;
            n = bar(out, n, t);
        } else if (me && x->role == OM_RM_WATCHER)
            n = bar(out, n, x->queue ? "AWatch instead\0" : "AJoin the line\0");
        else if (x && !me && !u->is_host)
            n = bar(out, n, "APlayer card\0");
        else if (me)                                       /* our own seat: Watch, its one action */
            n = bar(out, n, "AWatch\0");
        else if (x)
            n = bar(out, n, !me && x->role == OM_RM_PLAYER ? "AMove\xE2\x80\xA6\0" : "AChoose\0");
        /* the host's: no room for R Help with "A Take seat P10" (R still works), nor Z Rooms past an A */
        if (!u->is_host) return bar(out, n, "RHelp\0ZRooms\0BLeave\0");
        if (n <= 1) n = bar(out, n, "ZRooms\0");
        return bar(out, n, u->nogame ? "YPick game\0XInvite\0BLeave\0" : "YChange game\0XInvite\0BLeave\0");
    }
    case OM_SC_PLAYERS:
        if (!u->sess.in_room || !u->is_host) return bar(out, 0, "AOpen\0BBack\0");
        return bar(out, 0, u->hl.no_shared ? "-AInvite\0BDone\0" : "AInvite\0BDone\0");
    case OM_SC_SETTINGS:                                   /* F1.b6; G.3 on a row that opens */
        return bar(out, 0, u->sel == 4 || u->sel == 5 ? "AOpen\0BBack\0" : "AChange\0BBack\0");
    case OM_SC_PLAYER: {
        uint8_t rows[3];
        if (u->sel >= om_onui_card_rows(u, rows)) return bar(out, 0, "BBack\0");      /* on one of their games */
        return bar(out, 0, om_onui_card_blocked(u, rows[u->sel]) ? "-AOK\0BBack\0" : "AOK\0BBack\0");
    }
    case OM_SC_TERMS: return bar(out, 0, "BBack\0");          /* G.4 */
    case OM_SC_CONNECT:
        if (u->ret) return bar(out, 0, "BStay offline\0");   /* back from a room's game */
        if (u->sess.st != OM_SS_OFF) return bar(out, 0, "BCancel\0");
        n = bar(out, 0, "ATry again\0");                   /* a step failed */
        return bar(out, n, om_call_via() == OM_VIA_BOTH ? "XUse the modem\0BBack\0" : "BBack\0");
    case OM_SC_NAME: return bar(out, 0, "AType\0BDelete\0XCancel\0SDone\0");   /* the keyboard */
    default:
        return bar(out, 0, "APick\0BBack\0");
    }
}
