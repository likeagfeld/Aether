/* menu/host-tests/test_ondisc.c -- Aether Online's link: a disc's own ids: its stamp goes with a join, an accepted
 * invite and a game picked. BSD-3-Clause. */
#include "fake_onnet.h"

/* --- a disc's own ids: its stamp goes with JOIN, ANSWER (yes) and GAME, and by itself (op 22) when the room's game
 * changes, only to a helper with SB_CAP_DISC_REPORT. Each ROOM_DO is checked as the helper gets it: 6 bytes or 75 */
static const uint8_t k_stamp[64] = {
    0x41, 0x4F, 0x49, 0x44, 0x00, 0x01, 0x00, 0x3C, 0xA0, 0x07, 0x00, 0x02, 0x1A, 0x2B, 0x3C, 0x4D,
    0x5E, 0x6F, 0x70, 0x81, 0x0B, 0xAD, 0xF0, 0x0D, 0x84, 0x1A, 0x2D, 0x68, 0x9A, 0xD8, 0x6B, 0xD1,
    0x61, 0x14, 0x47, 0x45, 0x3C, 0x22, 0xC6, 0xFC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x71, 0x49, 0x0C, 0x2C };
static int s_dk_calls, s_dk_asked;
static uint32_t s_dk_id;
static uint8_t s_dk_st;
static uint8_t t_disc(uint32_t id, int asked, uint8_t *stamp)
{
    s_dk_calls++; s_dk_id = id; s_dk_asked = asked;
    if (s_dk_st == OM_DS_READ) memcpy(stamp, k_stamp, 64);
    else memset(stamp, 0xEE, 64);                                  /* what a read that failed left: never sent */
    return s_dk_st;
}
static int ops(uint8_t op)
{
    int i, n = 0;
    for (i = 0; i < s_dos; i++) n += s_do[i][0] == op;
    return n;
}
/* ROOM_DO number i as the helper got it: op, a, b alone (st < 0: 6 bytes), or with the 69 bytes after them (75) --
 * status st, the game asked about, the stamp (zeros unless st is 0) */
#define do_is(i, op, a, b, st, game) do_is_(__LINE__, i, op, a, b, st, game)
static void do_is_(int line, int i, uint8_t op, uint8_t a, uint32_t b, int st, uint32_t game)
{
    uint8_t w[75];
    memset(w, 0, sizeof w);
    w[0] = op; w[1] = a; w[2] = (uint8_t)(b >> 24); w[3] = (uint8_t)(b >> 16); w[4] = (uint8_t)(b >> 8); w[5] = (uint8_t)b;
    w[6] = (uint8_t)st; w[7] = (uint8_t)(game >> 24); w[8] = (uint8_t)(game >> 16); w[9] = (uint8_t)(game >> 8);
    w[10] = (uint8_t)game;
    if (st == 0) memcpy(w + 11, k_stamp, 64);
    CHECK(i >= 0 && i < s_dos);
    if (i < 0 || i >= s_dos) return;
    CHECK_INT(s_do_n[i], st >= 0 ? 75 : 6);
    if (s_do_n[i] != (st >= 0 ? 75 : 6) || memcmp(s_do_b[i], w, (size_t)s_do_n[i])) { CHECK_INT(line, 0); }
    else CHECK(1);
}
static void disc_setup(int cap)
{
    reset("WARY");
    if (cap) s_caps |= SB_CAP_DISC_REPORT;
    om_glue_set_disc(&g, t_disc, cap == 2 ? 0 : sbc_room_do_disc);
    s_dk_calls = 0; s_dk_st = OM_DS_READ; s_dk_id = 0; s_dk_asked = -1;
    s_game_real = 1;
    go_online();
}

/* the same presses to a helper without the capability (cap 0), with it (1), and with it but no call to send a trailer
 * with (2): without, every ROOM_DO is 6 bytes and the card is never asked */
static void disc_presses(int cap)
{
    static const uint32_t ids[] = { 0x12345678u };
    int on = cap == 1, st = on ? OM_DS_READ : -1, i;
    disc_setup(cap);
    om_glue_set_games(&g, ids, 1);
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS);   /* our HELLO: as it was */
    s_invited = 1; s_rooms_gen++;                                  /* RUDGER's room 5 (Sega Rally) invites */
    frames(120);
    om_onui_press(&u, OM_PK_B);                                    /* Decline: no room joined, nothing to report */
    frames(1);
    do_is(s_dos - 1, SB_RO_ANSWER, 5, 0, -1, 0);
    CHECK_INT(s_dk_calls, 0);
    u.act.kind = OM_LA_ANSWER; u.act.a = 5; u.act.b = 1;           /* Accept: the inviting room's game */
    frames(1);
    do_is(s_dos - 1, SB_RO_ANSWER, 5, 1, st, 0x12345678u);
    CHECK_INT(s_dk_calls, on ? 1 : 0);
    if (on) { CHECK_INT(s_dk_id, 0x12345678u); CHECK_INT(s_dk_asked, 1); }
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;             /* the listed room, to play */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, st, 0x12345678u);
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 1;             /* ... and to watch */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 1, st, 0x12345678u);
    u.act.kind = OM_LA_ASKJOIN; u.act.b = 3;                       /* by its host (the players list) */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, st, 0x12345678u);
    CHECK_INT(s_dk_calls, on ? 1 : 0);                            /* read once: the same game's stamp is kept */
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 0;             /* a room not in the list: its game is unknown;
                                                                    * status 3 says this menu can report */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 3, 0, on ? OM_DS_ABSENT : -1, 0);
    CHECK_INT(s_dk_calls, on ? 1 : 0);
    s_ok_arg = 5;                                                  /* CREATE's OK: the new room's handle (sbhelper.py) */
    s_in_room = 1;                                                 /* ... and we are in it from then on */
    u.act.kind = OM_LA_CREATE; u.act.b = 0;                        /* Host online: CREATE as ever, then its GAME */
    frames(1);
    do_is(s_dos - 2, SB_RO_CREATE, 0, 0, -1, 0);
    do_is(s_dos - 1, SB_RO_GAME, 0, 0x12345678u, st, 0x12345678u);
    s_ok_arg = 0;
    frames(120);
    CHECK_INT(g.room_handle, 5); CHECK_INT(g.room_game, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 0);                                 /* the room's game is the one just told */
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 1; u.act.kind = OM_LA_GAMES;
    frames(1);
    u.act.kind = OM_LA_SETGAME; u.act.b = 0xAAAA0001u;                       /* Change game: Die Hard Arcade */
    frames(1);
    do_is(s_dos - 1, SB_RO_GAME, 0, 0xAAAA0001u, st, 0xAAAA0001u);
    CHECK_INT(s_dk_calls, on ? 2 : 0);
    frames(240);                                                   /* the ROOM shows what we just told: no op 22 */
    CHECK_INT(g.room_game, 0xAAAA0001u);
    CHECK_INT(ops(SB_RO_DISC), 0);
    CHECK_INT(s_dk_calls, on ? 2 : 0);
    if (!on) {
        s_room_game = 0xAAAA0003u; s_room_gen++;                   /* the host changes the game: nothing new is sent */
        frames(240);
        CHECK_INT(ops(SB_RO_DISC), 0);
        for (i = 0; i < s_dos; i++) CHECK_INT(s_do_n[i], 6);
        CHECK_INT(s_dk_calls, 0);
    }
    CHECK(s_dos < 32);
}

/* the host changes the game under us: one read of the new disc, one op 22, by itself -- not again on a later frame,
 * a redraw or another read of the same ROOM */
static void disc_game_changes(void)
{
    int k, n;
    disc_setup(1);
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 0;             /* a room not listed: joined with no stamp read, */
    frames(1);                                                     /* told as "not known yet" (status 3, id 0) */
    do_is(s_dos - 1, SB_RO_JOIN, 3, 0, OM_DS_ABSENT, 0);
    CHECK_INT(s_dk_calls, 0);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.room_game, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1); CHECK_INT(s_dk_asked, 0);   /* the room's game, told once */
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }         /* the ROOM read again and again: the same game */
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1);
    s_room_game = 0xAAAA0003u; s_room_gen++;                       /* the host picks Bomberman */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, 2); CHECK_INT(s_dk_id, 0xAAAA0003u); CHECK_INT(s_dk_asked, 0);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0003u, OM_DS_READ, 0xAAAA0003u);
    frames(1200);
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, 2);
    s_dk_st = OM_DS_SILENT; s_room_game = 0x12345678u; s_room_gen++;   /* back to the first: read anew (one is kept); */
    frames(120);                                                   /* the card silent: said once */
    CHECK_INT(ops(SB_RO_DISC), 3);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_SILENT, 0x12345678u);
    n = s_dk_calls;
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }         /* still silent: not said again. The reader is */
    CHECK_INT(ops(SB_RO_DISC), 3);                                 /* asked at the quiet POLLs, never as a press (the */
    CHECK(s_dk_calls > n); CHECK_INT(s_dk_asked, 0);               /* card's own commands are its to hold: idx_hold) */
    s_dk_st = OM_DS_LATER;                                         /* the reader cannot ask yet: nothing said */
    frames(400);
    CHECK_INT(ops(SB_RO_DISC), 3);
    s_dk_st = OM_DS_NOSTAMP;                                       /* the card answers (a disc made before the stamp): */
    frames(200);                                                   /* told by a second op 22, once */
    CHECK_INT(ops(SB_RO_DISC), 4);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_NOSTAMP, 0x12345678u);
    n = s_dk_calls;
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }         /* an answer is kept: nothing asked or said again */
    CHECK_INT(ops(SB_RO_DISC), 4); CHECK_INT(s_dk_calls, n);
    s_room_game = 0xAAAA0001u; s_room_gen++;
    frames(120);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0001u, OM_DS_NOSTAMP, 0xAAAA0001u);
    s_dk_st = OM_DS_ABSENT; s_room_game = 0xAAAA0005u; s_room_gen++;   /* a game this card does not have */
    frames(120);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0005u, OM_DS_ABSENT, 0xAAAA0005u);
    CHECK_INT(ops(SB_RO_DISC), 6); CHECK_INT(s_dk_calls, n + 2);
    frames(600);                                                   /* "not on this card" is an answer: not asked again */
    CHECK_INT(ops(SB_RO_DISC), 6); CHECK_INT(s_dk_calls, n + 2);
    s_room_game = 0; s_room_gen++;                                 /* no game: nothing to say */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 6); CHECK_INT(s_dk_calls, n + 2);
    s_dk_st = OM_DS_READ; s_room_game = 0xAAAA0005u; s_room_gen++; /* and that game again: asked again */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 7); CHECK_INT(s_dk_calls, n + 3);
    s_refuse = SB_E_BAD_BODY; s_refuse_op = SB_RO_DISC;            /* op 22 refused or unanswered: not sent again, */
    s_room_game = 0xAAAA0003u; s_room_gen++;                       /* nothing said on screen, the room stays */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 8);
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 8); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.dl, OM_DL_NONE);
    s_refuse = 0; s_refuse_op = 0;
    CHECK(s_dos < 32);
}

/* what the card said last is asked again at the next press unless it was read (a stamp, or none): a silent card gets
 * one fresh try a press */
static void disc_asked_again(void)
{
    disc_setup(1);
    s_invited = 1; s_rooms_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    s_dk_st = OM_DS_SILENT;
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_SILENT, 0x12345678u);
    CHECK_INT(s_dk_calls, 1);
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;             /* pressed again: asked again */
    frames(1);
    CHECK_INT(s_dk_calls, 2);
    s_dk_st = OM_DS_NOSTAMP;                                       /* the card answers: no stamp there */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_NOSTAMP, 0x12345678u);
    CHECK_INT(s_dk_calls, 3);
    s_in_room = 1; s_room_gen++;                                   /* (the helper seats us at this JOIN) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;             /* that is an answer: kept */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_NOSTAMP, 0x12345678u);
    CHECK_INT(s_dk_calls, 3);
    frames(240);                                                   /* joined with the stamp: the ROOM brings no op 22 */
    CHECK_INT(g.room_handle, 5);
    CHECK_INT(ops(SB_RO_DISC), 0); CHECK_INT(s_dk_calls, 3);
}

/* a card that was silent at the join is asked again by itself at the quiet POLLs, once a POLL at most, and its answer
 * told by one op 22. The helper does not ask again: without this the player has no seat */
static void disc_silent_then_answers(void)
{
    int k, n, p;
    disc_setup(1);
    s_invited = 1; s_rooms_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    s_dk_st = OM_DS_SILENT;
    s_in_room = 1; s_room_gen++;                                   /* (the helper lets us in at this JOIN, no seat) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    p = s_polls;
    frames(1);                                                     /* (the press's POLL comes in the same frame: its */
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_SILENT, 0x12345678u); /* ROOM is ours, and the reader's first turn) */
    CHECK(s_dk_calls >= 1 && s_dk_calls <= 2);
    frames(600);
    CHECK_INT(g.room_handle, 5); CHECK_INT(g.room_game, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 0);                                 /* still silent: nothing more said */
    CHECK(s_dk_calls > 1); CHECK_INT(s_dk_asked, 0);               /* asked by itself, */
    CHECK(s_dk_calls - 1 <= s_polls - p);                          /* a POLL's turn each, not a frame's */
    s_dk_st = OM_DS_LATER;                                         /* the reader cannot ask yet: nothing said */
    frames(400);
    CHECK_INT(ops(SB_RO_DISC), 0);
    s_dk_st = OM_DS_READ;                                          /* the card answers: its stamp, by op 22, once */
    frames(200);
    CHECK_INT(ops(SB_RO_DISC), 1);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    n = s_dk_calls;
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, n);
    s_dk_st = OM_DS_SILENT; s_room_game = 0xAAAA0003u; s_room_gen++;   /* silent for the next game, told so; then out of */
    frames(200);                                                   /* the room: the card is asked for no room's game */
    CHECK_INT(ops(SB_RO_DISC), 2);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0003u, OM_DS_SILENT, 0xAAAA0003u);
    s_in_room = 0; s_room_gen++;
    frames(200);
    CHECK_INT(g.room_handle, 0);
    n = s_dk_calls;
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, n);
}

/* the card is read only when no reply is due (the UART is polled): a press that needs the read waits for the POLL's
 * answer; a helper without the capability gets the press at once, as before */
static void disc_waits_for_quiet(void)
{
    int cap, k;
    for (cap = 0; cap < 2; cap++) {
        disc_setup(cap);
        s_invited = 1; s_rooms_gen++;
        frames(120);
        om_onui_press(&u, OM_PK_B);
        frames(1);
        k = s_dos;
        s_silent = 1;
        while (!g.due && g_frames < 100000u) frames(1);            /* a POLL's try unanswered */
        CHECK_INT(g.due, 1);
        u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
        s_silent = 0;
        if (cap) {
            om_glue_step(&g, &u, g_frames);                        /* the press's own tick (onnet.c link_pressed) */
            CHECK_INT(s_dk_calls, 0); CHECK_INT(s_dos, k); CHECK_INT(u.act.kind, OM_LA_JOIN);
            frames((int)g_fps + 3);                                /* the POLL's next try answered: the read, then the JOIN */
            CHECK_INT(s_dk_calls, 1); CHECK_INT(s_dos, k + 1);
            do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_READ, 0x12345678u);
        } else {
            frames(1);
            CHECK_INT(s_dos, k + 1);
            do_is(s_dos - 1, SB_RO_JOIN, 5, 0, -1, 0);
        }
        CHECK_INT(u.act.kind, OM_LA_NONE);
    }
}

/* our own pick is taken and the ROOM that shows it is lost on the line: the room's game as last read is the old
 * one -- nothing is read or told for it; the ROOM read again shows the game already told */
static void disc_room_answer_lost(void)
{
    int k;
    for (k = 1; k <= 3; k++) {
        disc_setup(1);
        s_in_room = 1; s_room_gen++;
        frames(120);
        CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1);
        u.sc = OM_SC_CHANGE_GAME; u.is_host = 1; u.act.kind = OM_LA_GAMES;
        frames(1);
        s_drop_room = k;
        u.act.kind = OM_LA_SETGAME; u.act.b = 0xAAAA0001u;
        frames(1);
        do_is(s_dos - 1, SB_RO_GAME, 0, 0xAAAA0001u, OM_DS_READ, 0xAAAA0001u);
        frames(600);
        CHECK_INT(s_drop_room, 0); CHECK_INT(g.room_game, 0xAAAA0001u);
        CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 2);
    }
}

/* back in the room after a game the card's games are read on the first quiet frame, after the first ROOM: the
 * reader says "not yet" and nothing is told or settled until it can ask -- then once */
static void disc_not_yet(void)
{
    int k;
    disc_setup(1);
    s_dk_st = OM_DS_LATER;
    s_in_room = 1; s_room_gen++;
    frames(400);
    CHECK_INT(ops(SB_RO_DISC), 0); CHECK_INT(g.room_handle, 5);
    CHECK(s_dk_calls >= 2);                                        /* asked again at each POLL: no card command in it */
    s_dk_st = OM_DS_READ;
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 1);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    k = s_dk_calls;
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, k);
    s_dk_st = OM_DS_LATER;                                         /* a press never waits on it: the join goes with */
    s_invited = 1; s_rooms_gen++;                                  /* "not known yet" (status 3, id 0), and op 22 */
                                                                   /* follows the ROOM */
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    g.disc_game = 0;                                                   /* (nothing kept of the game) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_ABSENT, 0);
}

/* a join told as "not known yet" is not the game told: once the ROOM shows the game, and the reader can ask, the disc
 * goes out by op 22 -- for the same room and game too */
static void disc_join_not_yet(void)
{
    disc_setup(1);
    s_invited = 1; s_rooms_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    s_dk_st = OM_DS_LATER;
    s_in_room = 1; s_room_gen++;                                   /* (the helper lets us in at this JOIN) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_ABSENT, 0);
    frames(200);
    CHECK_INT(ops(SB_RO_DISC), 0);                                 /* the reader still cannot ask */
    s_dk_st = OM_DS_READ;
    frames(200);
    CHECK_INT(g.room_handle, 5); CHECK_INT(g.room_game, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_asked, 0);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 1);
}

/* the names of online/sbc.h only: the glue keeps none of its own beside them, and the trailer onstamp.h builds is as
 * long as that call's */
static void disc_names(void)
{
#if defined(OM_GLUE_CAP_DISC) || defined(OM_GLUE_RO_DISC)
    CHECK(0);
#else
    CHECK(1);
#endif
    CHECK_INT(SB_CAP_DISC_REPORT, 0x00400000); CHECK_INT(SB_RO_DISC, 22); CHECK_INT(SB_E_DISC, 28);
    CHECK_INT(SB_DISC_REPORT, OM_STAMP_TRAILER);
}

/* refusal 28 (SB_E_DISC: the helper gives no seat, or no join, over a disc; its reason is the room's news line) has
 * its own words, by each way a refusal reaches the screen */
#define K28 "This room needs matching discs"
static void refused_disc(void)
{
    reset("WARY");
    go_online();
    frames(120);
    s_refuse = SB_E_DISC;                                          /* a JOIN, refused at once */
    press_join(5, "RUDGER");
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, K28); CHECK_STR(u.dl_line, "");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0;
    s_note = SB_E_DISC;                                            /* a JOIN, refused by the host (ROOM's note) */
    u.sel = 1; u.hl.kind = OM_HL_ROOM; u.hl.id = 5; strcpy(u.hl.name, "RUDGER"); u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);        /* Play */
    CHECK_INT(u.sess.in_room, 1);
    s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, K28);
    om_onui_press(&u, OM_PK_A);
    s_note = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM;
    s_refuse = SB_E_DISC;                                          /* a seat, refused: the room stays */
    u.act.kind = OM_LA_SEAT; u.act.a = 0; u.act.b = 0;
    frames(1);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, K28);
    om_onui_press(&u, OM_PK_A);
    s_refuse = 27;                                                 /* a number with no words of its own: as before */
    u.act.kind = OM_LA_SEAT; u.act.a = 0; u.act.b = 0;
    frames(1);
    CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0;
}

/* a new call (the line lost, redialled): the room it still holds for us is told our disc again, from what was read */
static void disc_new_call(void)
{
    int k;
    disc_setup(1);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1);
    s_silent = 1;
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    s_silent = 0;
    frames(200);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(g.room_handle, 5);
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, 1);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
}

int main(void)
{
    disc_presses(0);
    disc_presses(1);
    disc_presses(2);
    disc_game_changes();
    disc_asked_again();
    disc_silent_then_answers();
    disc_waits_for_quiet();
    disc_room_answer_lost();
    disc_not_yet();
    disc_new_call();
    disc_join_not_yet();
    disc_names();
    refused_disc();
    return th_done("test_ondisc");
}
