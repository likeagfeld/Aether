/* menu/src/onhint.c -- see onhint.h. A bar is written as one string of items, "<tone?><key><label>\0" each ('+'
 * green, '!' red; keys A B C X Y Z R S(tart)), an empty item ending it: the labels point into it. BSD-3-Clause. */
#include "onhint.h"
#include <string.h>

static uint8_t bar(om_hint *o, uint8_t n, const char *s)
{
    static const char k[] = "ABCXYZRS";
    while (*s && n < 7) {
        uint8_t t = *s == '+' ? OM_HT_GREEN : *s == '!' ? OM_HT_RED : OM_HT_PLAIN;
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
    if (OM_ON_COUNTDOWN && u->dl == OM_DL_COUNT) return bar(out, 0, u->is_host ? "BCancel start\0" : "");   /* a guest waits */
    if (u->dl != OM_DL_NONE)
        return bar(out, 0, u->dl == OM_DL_NAME_OK ? "AOK\0BEdit\0" :   /* "Use GARY?" */
                           u->dl == OM_DL_GO_ONLINE || u->dl == OM_DL_ROOM_ACT || u->dl == OM_DL_JOINQ ||
                           u->dl == OM_DL_REJOIN ? "AOK\0BCancel\0" : "AOK\0");
    switch (u->sc) {
    case OM_SC_LIBRARY:
        if (u->sel == 0 && u->sess.st == OM_SS_OFF) return bar(out, 0, "AGo online\0BBack\0SSettings\0");
        return bar(out, 0, u->sel == 0 ? "AOpen\0BBack\0" : "APlay\0BBack\0");
    case OM_SC_LOBBY:
        if (u->hl.kind == OM_HL_PEER && !strcmp(u->hl.name, u->me))
            ;                                              /* our own row (om_glue_peer's first): nothing for A */
        else if (u->hl.kind == OM_HL_PEER)                 /* A opens the player's card (audit B7) */
            n = bar(out, n, "APlayer card\0");
        else
            n = bar(out, n, "AOpen\0");
        /* "All players" cut the Lobby bar's B Library off (hardware 2026-12-02) */
        return bar(out, n, "XPlayers\0!CDisconnect\0BLibrary\0");
    case OM_SC_ROOM: {                                     /* A on a place: what it does there (2026-12-03) */
        static char t[16];
        uint8_t seat;
        int m = om_onui_room_at(u, u->sel, &seat), me = m >= 0 && !strcmp(u->room.m[m].name, u->me);
        const om_member *x = m >= 0 ? &u->room.m[m] : 0;
        int i = om_room_find(&u->room, u->me);
        if (u->mv) return bar(out, 0, "AMove here\0BCancel\0");
        if (u->is_host) n = bar(out, 0, "+SStart\0");
        else if (i >= 0 && u->room.m[i].role == OM_RM_PLAYER)   /* in a seat: Y Ready / Not ready (onui.c press_room) */
            n = bar(out, n, u->room.m[i].st == OM_ST_READY ? "YNot ready\0" : "YReady\0");
        if (!x && seat != 0xFFu) {                         /* "A Take seat P3" */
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
        else if (x)
            n = bar(out, n, !me && x->role == OM_RM_PLAYER ? "AMove\xE2\x80\xA6\0" : "AChoose\0");
        return bar(out, n, u->is_host ? "XInvite\0RHelp\0BLeave\0" : "RHelp\0BLeave\0");
    }
    case OM_SC_ROOMS:
        return bar(out, 0, u->sel == 0 ? "ACreate\0BBack\0" : "AJoin\0XWatch\0BBack\0");   /* F3.1 */
    case OM_SC_PLAYERS:
        return bar(out, 0, u->sess.in_room && u->is_host ? "AInvite\0BDone\0" : "AOpen\0BBack\0");   /* F3.5 */
    case OM_SC_SETTINGS:                                   /* F1.b6; G.3 on a row that opens */
        return bar(out, 0, u->sel == 3 || u->sel == 4 ? "AOpen\0BBack\0" : "AChange\0BBack\0");
    case OM_SC_PLAYER: return bar(out, 0, "AOK\0BBack\0");   /* F2.3 */
    case OM_SC_TERMS: return bar(out, 0, "BBack\0");          /* G.4 */
    case OM_SC_CONNECT:
        if (u->ret) return bar(out, 0, "BStay offline\0");   /* back from a room's game */
        return bar(out, 0, u->sess.st != OM_SS_OFF ? "BCancel\0" : "ATry again\0BBack\0");   /* a step failed */
    case OM_SC_ROOM_SETTINGS: return bar(out, 0, "AChange\0BBack\0");
    case OM_SC_NAME:                                       /* then "Use GARY?" (Yes / Edit); F1.b7 */
        return bar(out, 0, u->sess.st == OM_SS_ONLINE ? "ADone\0BCancel\0" : "ADone\0BBack\0");
    default:
        return bar(out, 0, "APick\0BBack\0");
    }
}
