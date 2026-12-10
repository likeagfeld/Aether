/* menu/app/onglue.h -- Aether Online's link (in ONLINE.BIN): R11's switchboard client (online/sbc.c) driven for the
 * screens (menu/src/onui.c). Connecting: the modem, the call to the helper's code, HELLO (caps 0x435F, title
 * "AETHER"), SET_NAME; then a POLL at least every 2 s. STATE / ROOMS / ROOM / LOAD become onui events, onui's requests
 * (om_onui.act) become ROOM_DO calls. Portable: the modem side is the om_nh_* calls (onnet.c on the Saturn, fakes
 * in menu/host-tests/test_onnet.c). HELLO, POLL, ROOMS and ROOM wait one try (1 s) at most a call
 * (sbc_step: an unanswered HELLO or POLL is resent next frame with its seq); a press's request (SET_NAME, ROOM_DO,
 * BYE) and the launch's LOADING keep R11's tries in one call. A reply is read as it streams in, so a request holds
 * the frame for its round trip: the UART is polled (16-byte FIFO, ~11 ms at 14,400 bps), the menu's frame would
 * overrun it.
 * BSD-3-Clause. */
#ifndef OM_ONGLUE_H
#define OM_ONGLUE_H
#include <stdint.h>
#include "sbc.h"
#include "onui.h"

#define OM_GLUE_CODE   "7926"               /* the helper's number: room -1, one helper shared with switchboard */
#define OM_GLUE_CAPS   (SB_CAPS | SB_CAP_LOADS_DISCS | SB_CAP_ROOMS | SB_CAP_PINGS)   /* 0x435F: a menu client that
                                             * shows rooms, ROOM with pings, Ready and the start's ms */
#define OM_GLUE_TITLE  "AETHER"
#define OM_GLUE_DIAL_S 30u                  /* the call's time limit, s */
#define OM_GLUE_POLL   90u                  /* frames between POLLs: under 2 s at 50 and 60 Hz */
#define OM_GLUE_MISSES 3u                   /* unanswered POLLs in a row: the link is lost */
#define OM_GLUE_COUNT_S 5u                  /* the room's start counts down this long before its game launches (a
                                             * local count: the helper sends no start deadline yet) */
#define OM_GLUE_NEWS_S 5u                   /* the room's news on its head (om_onui_news), s */
#define OM_GLUE_BACK_HOLD_S 0u              /* back from a room's game: no hold before the modem (was 3 s of "B Stay
                                             * offline"; the user, 2026-12-10: the return is too slow), s */

/* the modem (onnet.c): 0 found and its UART set up, 1 found with a call up (DCD: a disc left it, R11's integrating-a-
 * menu.md step 3), < 0 none; the call: AT, ATZ, then the XBAND profile's init and dial (OM_GLUE_DIAL_S), stepped once
 * a frame: 0 calling, 1 up (data mode), < 0 failed; hang up and let the UART go */
int om_nh_modem(void);
int om_nh_dial_begin(void);
int om_nh_dial_step(void);
void om_nh_hangup(void);
int om_nh_handover(void);                   /* the UART quiet and let go, the call left up for the game: 1 = up */

/* the card's online games: /aether/ONLINE.IDX (tools/omsat/online_idx.py, Card Manager's OnlineIndex), a line a disc,
 * "<match id, 8 hex> <seats> <min players> <per Saturn> <folder>\t<title>[\t<display name>[\t<loader>]]\n" (the title is what
 * the helper matches and MY_GAMES sends; the display name, 2026-12-03, what players see -- the title when absent), streamed (no cap on its lines: the
 * overlay keeps only what each use needs). rd(off, dst, len): len bytes at off into a 4-aligned dst (om_sd_read_seq),
 * 0 or < 0. A line is a disc when its id and seats are not 0 and it has the tab; OM_IDX_LINE bytes at most (a card
 * path's 255 for the folder (sd.c, spec section 2), the payload's 32 for the title), a longer one is skipped whole */
#define OM_IDX_LINE  384u
#define OM_IDX_TITLE 33u                    /* a title kept (the payload's 32 and its end) */
#define OM_GLUE_GAMES SB_MAX_GAMES          /* Change game's list: the most one GAMES read gives */
#define OM_GLUE_PICK  48u                   /* its rows when made from the card alone (onnet.c) */
typedef int (*om_idx_read_fn)(uint32_t off, void *dst, uint32_t len);
typedef struct {
    uint32_t id;
    om_game_rules g;
    const char *dir, *title, *display;      /* in the scan's buffer: until each() returns */
    uint32_t next;                          /* the next line's offset (a scan from there goes on) */
    uint16_t k;                             /* the disc's number (0 first, the lines that are no disc not counted) */
    uint8_t cwx;                            /* a fourth column "CWX": a room launch boots it with CWX, else JHL */
} om_idx_line;
/* each disc from offset off (number k there) to the end, or until each() returns non-zero: 0, < 0 a read failed */
int om_idx_scan(om_idx_read_fn rd, uint32_t size, uint32_t off, uint16_t k,
                int (*each)(const om_idx_line *l, void *ctx), void *ctx);
/* the discs by number, as sbc_my_games asks for them (in order, the same one again after a full body): from where the
 * last one ended, so once through the file; an earlier number reads from the start. The title is kept (OM_IDX_TITLE) */
typedef struct {
    om_idx_read_fn rd;
    uint32_t size, next, id;
    uint16_t k;                             /* the number at next */
    int16_t at;                             /* the number kept (-1: none) */
    char title[OM_IDX_TITLE];
} om_idx_cur;
void om_idx_cur_init(om_idx_cur *c, om_idx_read_fn rd, uint32_t size);
const char *om_idx_at(om_idx_cur *c, int i, uint32_t *id);   /* "" and id 0 past the last, or on a read error */

enum { OM_GS_OFF, OM_GS_MODEM, OM_GS_DIAL, OM_GS_CALLING, OM_GS_HELLO, OM_GS_NAME, OM_GS_ONLINE };
typedef struct {
    uint8_t st, again, tries, misses;       /* again: reconnecting (RECONNECTED, not the checklist) */
    uint8_t due;                            /* a HELLO or POLL try went unanswered: its reply may still come */
    uint8_t reattach, no_reattach;          /* the HELLO is a re-attach's; one failed (dial this connect) */
    uint8_t back;                           /* back from a room's game (onnet.c): Online opens on our room, once */
    uint8_t first;                          /* a call's first room read is still to come (om_onui_returned) */
    char news[SB_NEWS_MAX + 1];             /* our room's last news line, */
    uint8_t nseq;                           /* and its number (sb_room_t news_seq: a new one is shown) */
    uint32_t hold;
    uint32_t cd_end;                        /* the start's countdown ends then (frames; 0: not counting) */
    uint8_t cd;                             /* a start counted (until the room's start is over) */
    uint8_t ms_known;                       /* the last ROOM carried the start's ms (a 75830ff helper) */                          /* until then (frames) the connect waits: B Stay offline (u->ret) */
    uint8_t rtt;                            /* the last POLL's round trip in frames (Connection test) */
    uint8_t note;                           /* the last ROOM's refusal note (a new one ends a refused JOIN) */
    uint8_t ngames;                         /* Change game (OM_LA_GAMES): the room's games everyone has, gid[0] the
                                             * room's own (0: not among them); games_gen counts the GAMES reads */
    uint8_t games_gen;
    uint32_t gid[OM_GLUE_PICK];
    uint8_t nnot;                           /* and the room's games we have but not everyone does: their ids, and in */
    uint32_t nid[OM_GLUE_GAMES], nthr;      /* nthr bit k the helper's THEIRS (another member has nid[k]) */
    uint8_t touched;                        /* a button since the last POLL went (onnet.c n_press): POLL's touched, the
                                             * helper's idle timer (live test 2026-12-03: always 0, "Idle" in the lobby) */
    uint8_t page, have, rooms_gen, room_gen, inv_handle, n_inv;
    uint8_t inv[SB_MAX_ROOMS];              /* the rooms whose invite was announced */
    uint32_t next_poll;
    const uint32_t *ids;                    /* New room's game rows' ids (om_glue_set_games); NULL: the row */
    uint8_t n_ids;
    uint8_t my_n;                           /* MY_GAMES after HELLO: the card's online games, by number */
    const char *(*my_at)(int i, uint32_t *id);
    sb_state_t state;
    sb_rooms_t rooms;
    uint8_t rhandle;                        /* our room as the last ROOM had it: its handle (0: none), its game, */
    uint32_t rgame;                         /* and each om_room member's peer idx (0 us, FF unknown) */
    uint8_t ridx[OM_ROOM_SLOTS];
    sb_load_t load;                         /* the last LOAD (the game to mount) */
} om_glue;

void om_glue_init(om_glue *g);
void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n);
/* MY_GAMES' games (R11's integrating-a-menu step 4): n of them (the protocol's count is a byte), at(i) the i-th's
 * title and id; called only inside HELLO's step, between its requests */
void om_glue_set_my_games(om_glue *g, uint8_t n, const char *(*at)(int i, uint32_t *id));
/* 1: no reply is due -- offline, or online between POLLs: the overlay may read the card (a byte arriving while it
 * does would be lost: the UART is polled, its FIFO 16 bytes) */
int om_glue_quiet(const om_glue *g);
/* no SD command now (the music's refill included): a helper reply is due (a request went unanswered and stands) */
int om_glue_sd_hold(const om_glue *g);
/* the boot after a room's game (OM_ON_KEY_BACK): Online opens on our room, the modem at once (OM_GLUE_BACK_HOLD_S 0;
 * u->ret, "B Stay offline", lasts until the modem step) */
void om_glue_back(om_glue *g, om_onui *u, uint32_t frame);
/* once a frame: the press's request (u->act, then cleared), then the link's next step */
void om_glue_step(om_glue *g, om_onui *u, uint32_t frame);
uint8_t om_glue_players(const om_glue *g);  /* online, as the helper counts them */
/* the Lobby's player rows: row 0 us (me; in a room or the lobby, idx 0), then the helper's STATE rows (its peer idx,
 * where they are as onui's OM_HLP_*, ping); 0 past the last (hardware 2026-12-02: we were missing, the count had us) */
typedef struct { const char *name; uint8_t where, idx; uint16_t ping; uint32_t game; } om_glue_row;   /* name: me, or the STATE's */
int om_glue_peer(const om_glue *g, const char *me, int in_room, int i, om_glue_row *r);
/* before LAUNCHER.BIN's body is read (plan Task 7): LOADING for the game starting (the helper's LOAD, else our
 * room's; none: no LOADING), then the UART let go with the call up (om_nh_handover); the link is off after it.
 * *game: the LOADING game (0: none). 1: a call was left up */
int om_glue_prelaunch(om_glue *g, uint32_t *game);
/* Change game's A on a game not everyone has (nid[k]): who lacks it into out (cap >= 32) -- the others by name when
 * the helper's flags say none of them has it, else "Not everyone here has this game" (GAMES says only whether someone
 * else has it, never who); k not among them (the helper never listed it): "Not available online" */
const char *om_glue_missing(const om_glue *g, const om_onui *u, int k, char *out, uint32_t cap);
/* sbc's ROOM as onui's room: names, seats (0-based there, 1-based here), watchers and their place in the wait line,
 * the invited, the host; the game's min players / per-Saturn kept from r */
void om_glue_room_of(const sb_room_t *s, om_room *r);
#endif
