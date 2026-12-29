/* menu/host-tests/test_oninvite.c -- Aether Online's link: invites, and a new room of ours. BSD-3-Clause. */
#include "fake_onnet.h"

/* invites are confirmed on screen, and the player card's rows do what they say. The helper turns an invite to a
 * player whose menu shows no rooms into a 1:1 ask (arg 1) and lists no invite */
static void invites_said(void)
{
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    u.sc = OM_SC_PLAYERS; u.is_host = 1;
    u.hl.kind = OM_HL_PEER; u.hl.id = 9; strcpy(u.hl.name, "R11-EMU");
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_INVITE); CHECK_INT(s_do[s_dos - 1][1], 9);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Invited R11-EMU");
    om_onui_press(&u, OM_PK_A);
    s_ok_arg = 1; u.sc = OM_SC_PLAYERS;                            /* their menu has no rooms: an ask */
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_STR(u.dl_title, "Asked R11-EMU to play: no rooms on their menu");
    om_onui_press(&u, OM_PK_A);
    s_ok_arg = 0; s_refuse = SB_E_NO_PEER; u.sc = OM_SC_PLAYERS;
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_STR(u.dl_title, "That player isn't linked");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0;
    s_in_room = 0; s_room_gen++;
    frames(60);
    om_onui_press(&u, OM_PK_A);
    /* Ask to join (B6): their room by its host, joined */
    u.dl = OM_DL_NONE;
    u.card.kind = OM_HL_PEER; u.card.id = 3; strcpy(u.card.name, "RUDGER"); u.card.flags = OM_HLP_ROOM;
    u.sc = OM_SC_PLAYER; u.sel = 0; u.back = OM_SC_LOBBY; u.sess.in_room = 0;
    s_rooms_gen++; frames(60);
    s_invited = 1; s_rooms_gen++; frames(60);                      /* the fake's ROOMS: RUDGER's room, handle 5 */
    u.dl = OM_DL_NONE; u.sc = OM_SC_PLAYER; u.sel = 0;            /* (its invite announced: set aside) */
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_JOIN); CHECK_INT(s_do[s_dos - 1][1], 5);
    CHECK_INT(u.sc, OM_SC_ROOM);
    s_invited = 0;
}

/* two invites: the box stays the first one's, A and B answer that one, and the second comes after it */
static void two_invites(void)
{
    int yes, i;
    for (yes = 0; yes < 2; yes++) {
        reset("WARY");
        go_online();
        frames(60);
        s_invited = 1; s_rooms_gen++; frames(120);
        CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "RUDGER");
        s_leo_too = 1; s_rooms_gen++; frames(120);
        CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "RUDGER"); CHECK_INT(u.badge, 1);
        om_onui_press(&u, yes ? OM_PK_A : OM_PK_B);
        frames(1);
        CHECK_INT(s_do[s_dos - 1][0], SB_RO_ANSWER); CHECK_INT(s_do[s_dos - 1][1], 5);
        s_invited = 0;                                             /* answered: no longer one, and nothing else is new */
        s_in_room = yes; if (yes) s_room_gen++;
        frames(120);
        CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "LEO"); CHECK_INT(u.badge, 1);
        CHECK_INT(u.sess.in_room, yes);
        om_onui_press(&u, OM_PK_B);
        frames(1);
        CHECK_INT(s_do[s_dos - 1][1], 6);
        frames(120);
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.badge, 0);        /* told once */
    }
    reset("WARY");                                                 /* waiting in the library when its room goes: the next */
    go_online();
    frames(60);
    u.sc = OM_SC_LIBRARY;
    s_invited = 1; s_rooms_gen++; frames(120);
    CHECK_INT(u.badge, 1); CHECK_INT(u.dl, OM_DL_NONE);
    s_invited = 0; s_leo_too = 1; s_rooms_gen++; frames(120);
    CHECK_INT(u.badge, 1); CHECK_STR(u.inv, "LEO");
    s_leo_too = 0; s_rooms_gen++; frames(120);
    CHECK_INT(u.badge, 0);
    reset("WARY");                                                 /* withdrawn while its box is open: the box stays, */
    go_online();
    frames(60);
    s_invited = 1; s_rooms_gen++; frames(120);
    s_invited = 0; s_leo_too = 1; s_rooms_gen++; frames(120);
    CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "RUDGER"); CHECK_INT(u.badge, 0);
    om_onui_press(&u, OM_PK_B);                                    /* its answer goes to no room, and the next one comes */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_ANSWER); CHECK_INT(s_do[s_dos - 1][1], 0);
    frames(120);
    CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "LEO");
    reset("WARY");                                                 /* a redial with the box open: the same box, once */
    go_online();
    frames(60);
    s_leo_too = s_invited = 1; s_rooms_gen++; frames(120);
    CHECK_STR(u.inv, "LEO");
    s_silent = 1;
    for (i = 0; i < 3600 && u.sess.st == OM_SS_ONLINE; i++) frames(1);
    s_silent = 0;
    frames(20 * 60);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "LEO"); CHECK_INT(u.badge, 1);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][1], 6);
    s_leo_too = s_invited = 0; s_rooms_gen++;
    frames(120);
}

/* a redial that finds our room gone while a box is open: out of its screen, and told so */
static void room_gone_behind_a_box(void)
{
    int i;
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.dl, OM_DL_LEAVE_ROOM);
    s_silent = 1;
    for (i = 0; i < 3600 && u.sess.st == OM_SS_ONLINE; i++) frames(1);
    s_silent = 0; s_in_room = 0; s_room_gen++;
    frames(20 * 60);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "You're no longer in the room");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE);
}

/* Host online (Launch Options' Aether Online): offline it dials with no "Go online?", then CREATE and GAME; the call's
 * first ROOM read is the new room, never a "Rejoin"; in a room, "Leave your room?" then CREATE (the helper leaves) */
static void host_online(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int n0, k;
    reset("WARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    n0 = s_dos;
    om_onui_host(&u, 0);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    for (k = 0; k < 200 && s_dos < n0 + 2; k++) frames(1);         /* after the call's first room read: none held */
    s_in_room = 1; s_room_gen++;                                   /* the helper has us in the room once it exists */
    frames(20);
    CHECK_INT(s_dos, n0 + 2);
    CHECK_INT(s_do[n0][0], SB_RO_CREATE); CHECK_INT(s_do[n0][1], 0);
    CHECK_INT(s_do[n0 + 1][0], SB_RO_GAME); CHECK_INT(s_do[n0 + 1][2], 0x12); CHECK_INT(s_do[n0 + 1][5], 0x78);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.nogame, 0);
    CHECK_INT(u.dl, OM_DL_NONE);
    n0 = s_dos;
    u.sc = OM_SC_LIBRARY;                                          /* back in the library, still in the room */
    om_onui_host(&u, 0);
    CHECK_INT(u.dl, OM_DL_HOST_LEAVE); CHECK_STR(u.dl_title, "Leave your room?");
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Leave */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1);          /* (the fake's next ROOM says RUDGER hosts) */
    frames(1);
    CHECK_INT(s_dos, n0 + 2);                                      /* no LEAVE: CREATE leaves the old room */
    CHECK_INT(s_do[n0][0], SB_RO_CREATE); CHECK_INT(s_do[n0 + 1][0], SB_RO_GAME);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* Host online pressed while reconnecting: the reconnect's first room read decides. Held in a room: "Rejoin?" (Rejoin
 * drops the request); in none: the new room at once. It must never be left for a later "Leave the room?" A */
static void host_reconnect(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int n0, k;
    reset("WARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    go_online();
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room */
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.is_host, 0);
    s_silent = 1;
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    n0 = s_dos;
    u.sc = OM_SC_LIBRARY;
    om_onui_host(&u, 0);                                           /* Launch Options' Aether Online, reconnecting */
    CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.dl, OM_DL_NONE);
    s_silent = 0;
    frames(120);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(s_dos, n0);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin: the press is dropped */
    CHECK_INT(u.host, 0); CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.dl, OM_DL_LEAVE_ROOM);  /* the room's B: Leave */
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_LEAVE);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 0);
    s_in_room = 0; s_room_gen++;
    frames(120);
    s_silent = 1;                                                  /* in no room: carried out once back */
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    n0 = s_dos;
    om_onui_host(&u, 0);
    s_silent = 0;
    frames(120);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(s_dos, n0 + 2); CHECK_INT(s_do[n0][0], SB_RO_CREATE); CHECK_INT(s_do[n0 + 1][0], SB_RO_GAME);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* a New room pressed before the call's first room read waits for that read, and "Rejoin?" comes first: else it would
 * silently leave a room the helper still holds */
static void new_room_rejoin(void)
{
    int n0, k;
    reset("WARY");
    s_in_room = 1; s_room_gen++;                                   /* the helper still holds us in RUDGER's room */
    n0 = s_dos;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 40 && u.sc != OM_SC_LOBBY; k++) frames(1);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sync, 1); CHECK_INT(g.first, 1);   /* the lobby, the read not in yet */
    u.hl.kind = OM_HL_CREATE;
    om_onui_press(&u, OM_PK_A);                                    /* New room at once */
    frames(120);
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(s_dos, n0);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* Leave it: our new room */
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_CREATE);
    CHECK_INT(u.sc, OM_SC_ROOM);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

int main(void)
{
    host_online();
    host_reconnect();
    new_room_rejoin();
    invites_said();
    two_invites();
    room_gone_behind_a_box();
    return th_done("test_oninvite");
}
