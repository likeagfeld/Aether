/* menu/host-tests/test_onhint.c -- Aether Online: button bars match the canvas. BSD-3-Clause. */
#include "th.h"
#include "onui.h"
#include "onhint.h"

static void bar(om_onui *u, const char *want)   /* want = "A Go online|B Back|ST Settings" (red/green/dim marked !/+/-) */
{
    om_hint h[7];
    char got[160] = "", one[40];
    uint8_t i, n = om_hints(u, h);
    static const char *const k[] = { "A", "B", "C", "X", "Y", "Z", "R", "ST" };
    for (i = 0; i < n; i++) {
        snprintf(one, sizeof one, "%s%s%s %s", i ? "|" : "", h[i].tone == OM_HT_RED ? "!" : h[i].tone == OM_HT_GREEN ? "+" :
                 h[i].tone == OM_HT_DIM ? "-" : "",
                 k[h[i].key], h[i].label);
        strcat(got, one);
    }
    CHECK_STR(got, want);
}

int main(void)
{
    om_onui u;
    om_onui_init(&u, "WARY");
    u.sc = OM_SC_LIBRARY; u.sel = 0;                          /* the Online row, offline */
    bar(&u, "A Go online|B Back|ST Settings");
    u.sel = 1;                                                /* a game row: the library's own bar */
    bar(&u, "A Play|B Back");
    u.sess.st = OM_SS_ONLINE; u.sc = OM_SC_LOBBY;
    bar(&u, "A Open|X Players|!C Disconnect|B Library");
    u.hl.kind = OM_HL_PEER; strcpy(u.hl.name, "ORIN");         /* F2.1: on a player */
    bar(&u, "A Player card|X Players|!C Disconnect|B Library");   /* A opens the card */
    strcpy(u.me, "WARY"); strcpy(u.hl.name, "WARY");          /* our own row: nothing for A */
    bar(&u, "X Players|!C Disconnect|B Library");
    u.sess.in_room = 1;                                       /* the room list from inside our room: B goes back */
    bar(&u, "X Players|!C Disconnect|B My room");
    u.sess.in_room = 0;
    strcpy(u.hl.name, "ORIN");
    u.hl.kind = OM_HL_NONE;
    u.sc = OM_SC_ROOM; u.is_host = 1;
    bar(&u, "+ST Start|Z Rooms|Y Change game|X Invite|B Leave");   /* no place under the cursor: no A */
    u.is_host = 0;
    bar(&u, "R Help|Z Rooms|B Leave");                        /* F5.3, F6.3 */
    {   /* in a seat: A says what it does on the place under the cursor; no Ready */
        static const om_game_rules g4 = { 4, 2, 1 };
        strcpy(u.me, "WARY");
        om_room_init(&u.room, "RUDGER", &g4, 0);
        om_room_join(&u.room, "WARY", 0);
        u.sel = 0;
        bar(&u, "A Player card|R Help|Z Rooms|B Leave");        /* RUDGER's seat */
        u.sel = 1;
        bar(&u, "A Watch|R Help|Z Rooms|B Leave");               /* ours: Watch, its one action */
        u.sel = 2;
        bar(&u, "A Take seat P3|R Help|Z Rooms|B Leave");
        om_room_watch(&u.room, "WARY");
        om_room_join(&u.room, "MAYU", 1);
        u.sel = 4;
        bar(&u, "A Join the line|R Help|Z Rooms|B Leave");      /* watching (the places: 4 seats, then us) */
        om_room_wait(&u.room, "WARY");
        bar(&u, "A Watch instead|R Help|Z Rooms|B Leave");      /* in the line */
        u.is_host = 1; strcpy(u.me, "RUDGER"); u.sel = 0;
        om_room_join(&u.room, "ORIN", 0);
        u.sel = 1;
        bar(&u, "+ST Start|A Move\xE2\x80\xA6|Y Change game|X Invite|B Leave");   /* the host on another player */
        u.sel = 3;
        bar(&u, "+ST Start|A Take seat P4|Y Change game|X Invite|B Leave");   /* an open seat */
        u.nogame = 1;                                        /* a new room: Start waits, Y picks the game */
        bar(&u, "-ST Start|A Take seat P4|Y Pick game|X Invite|B Leave");
        u.nogame = 0;
        u.is_host = 0;
        memset(&u.room, 0, sizeof u.room);
        u.sel = 0;
    }
    u.sc = OM_SC_PLAYERS;
    bar(&u, "A Open|B Back");                                /* no Y Free only: nothing handles it */
    u.sess.in_room = 1;
    bar(&u, "A Open|B Back");                                /* a guest in a room opens the card */
    u.is_host = 1;
    bar(&u, "A Invite|B Done");                              /* F3.5: the host invites */
    u.is_host = 0;
    u.sess.in_room = 0;
    u.sc = OM_SC_PLAYER;
    u.sel = 0;
    bar(&u, "A OK|B Back");                                  /* F2.3 */
    u.card.no_shared = 1; bar(&u, "-A OK|B Back"); u.card.no_shared = 0;
    u.sel = 1; bar(&u, "B Back"); u.sel = 0;                 /* on one of the player's games */
    u.sc = OM_SC_SETTINGS; u.sel = 1;
    bar(&u, "A Change|B Back");                              /* F1.b6 */
    u.sel = 3;
    bar(&u, "A Change|B Back");                              /* Modem speed */
    u.sel = 5;
    bar(&u, "A Open|B Back");
    u.sel = 4;
    bar(&u, "A Open|B Back");                                /* G.3 */
    u.sc = OM_SC_TERMS;
    bar(&u, "B Back");                                       /* G.4 */
    u.sc = OM_SC_NAME;
    bar(&u, "A Type|B Delete|X Cancel|ST Done");             /* the name keyboard, renaming */
    u.sc = OM_SC_CONNECT;                                     /* connecting, then a failed step */
    bar(&u, "B Cancel");
    u.ret = 1;                                                /* back from a room's game, before the modem */
    bar(&u, "B Stay offline");
    u.ret = 0;
    u.sess.st = OM_SS_OFF;
    bar(&u, "A Try again|B Back");
    om_call_goes_over(OM_VIA_BOTH);                                  /* the WiFi adapter failed, a NetLink is there */
    bar(&u, "A Try again|X Use the modem|B Back");
    om_call_goes_over(OM_VIA_NETLINK);
    u.sc = OM_SC_NAME;
    bar(&u, "A Type|B Delete|X Cancel|ST Done");             /* the first time too */
    u.sc = OM_SC_ROOM; u.dl = OM_DL_HELP;
    bar(&u, "R Close|B Close");
    u.dl = OM_DL_DISCONNECT;                                  /* any other dialog: A OK */
    bar(&u, "A OK");
    u.dl = OM_DL_GO_ONLINE;                                   /* F1.2 */
    bar(&u, "A OK|B Cancel");
    return th_done("test_onhint");
}
