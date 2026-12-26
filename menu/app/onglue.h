/* menu/app/onglue.h -- Aether Online's link. BSD-3-Clause. */
#ifndef OM_ONGLUE_H
#define OM_ONGLUE_H
#include <stdint.h>
#include "sbc.h"
#include "linkrtt.h"
#include "onui.h"
#include "onstamp.h"

#define OM_GLUE_CODE   "7926"               /* the helper's number: room -1, one helper shared with switchboard */
#define OM_GLUE_CAPS   (SB_CAPS | SB_CAP_LOADS_DISCS | SB_CAP_ROOMS | SB_CAP_PINGS | SB_CAP_LINKS)   /* 0x208435F: a menu client that
                                             * shows rooms, ROOM with pings, Ready and the start's ms, and is sent
                                             * the lobby's rows only when they change */
#define OM_GLUE_TITLE  "AETHER"
#define OM_GLUE_DIAL_S 30u                  /* the call's time limit, s */
#define OM_GLUE_POLL   90u                  /* frames between POLLs: under 2 s at 50 and 60 Hz */
#define OM_GLUE_LIST_TRIES 3u               /* MY_GAMES unanswered: sent this often in all, after a POLL's answer */
#define OM_GLUE_MISSES 3u                   /* unanswered POLLs in a row: the link is lost */
#define OM_GLUE_COUNT_S 5u
#define OM_GLUE_NEWS_S 5u                   /* the room's news on its head (om_onui_news), s */
#define OM_GLUE_BACK_HOLD_S 0u              /* back from a room's game: no hold before the modem (was 3 s of "B Stay
                                             * offline"; the user, 2026-12-10: the return is too slow), s */
#define OM_GLUE_REATTACH_QUIET_MS 1200u     /* a kept call's re-attach: silence before the marker and HELLO, at least the
                                             * helper's REATTACH_QUIET_S 1.0 (a relay call forwards a HELLO after less to
                                             * the peer as game data; R11 #20 2026-12-11), as before 4b4b2e65 */
#define OM_GLUE_LOAD_OWN 1u                 /* LOAD's why: our own pick (a room's start is 2, the partner's) */
#define OM_GLUE_LOAD_ROOM 2u
#define OM_GLUE_LEFT_S 10u                  /* after we leave a room, no LOAD outside one is taken for this long, s */
#define OM_GLUE_LEFT_DUE 2u                 /* om_glue.left: our own LEAVE has had no answer yet -- the helper may still
                                             * have us in the room. Until it answers (OK, or its "no room") or a ROOM
                                             * comes without a room, that room is not shown and never loaded, and the
                                             * LEAVE is sent again, one try before each POLL */

int om_nh_modem(void);                      /* 1: a call is up, the UART at its speed */
int om_nh_dial_begin(void);
int om_nh_dial_step(void);
void om_nh_hangup(void);
int om_nh_redivide(uint8_t div);            /* the open UART at another speed, the call left up: 0 done */
uint8_t om_nh_div(void);
void om_nh_drop(void);                      /* a call nobody answered on: hung up at its speed, then at the other */
void om_nh_silent(void);                    /* a call we dialled answered nothing: at 28800, the next are at 14400 */
void om_nh_report(uint8_t tries);           /* after HELLO, for the helper's log; tries 0: dialled here */
int om_nh_handover(void);                   /* the UART quiet and let go, the call left up for the game: 1 = up */

/* A line is a disc when its id and seats are not 0 and it has the tab */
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
/* The discs by number, as sbc_my_games asks for them (in order, the same one again after a full body):
 * from where the last one ended, so once through the file; an earlier number reads from the start. */
typedef struct {
    om_idx_read_fn rd;
    uint32_t size, next, id;
    uint16_t k;                             /* the number at next */
    int16_t at;                             /* the number kept (-1: none) */
    char title[OM_IDX_TITLE];
} om_idx_cur;
void om_idx_cur_init(om_idx_cur *c, om_idx_read_fn rd, uint32_t size);
const char *om_idx_at(om_idx_cur *c, int i, uint32_t *id);   /* "" and id 0 past the last, or on a read error */

/* A game's disc on the card, for the helper (onstamp.h): its status (OM_DS_*) and, read, its stamp's 64 bytes.
 * asked: a press of the player's (else the room's game changed under us). onnet.c's, over the card. */
typedef uint8_t (*om_glue_disc_fn)(uint32_t game, int asked, uint8_t *stamp);
/* The helper's side of it is Rudger's, in sbc.h: the capability in its WELCOME (SB_CAP_DISC_REPORT), ROOM_DO's op
 * "the host changed the game" (SB_RO_DISC; b: the game, then our disc for it), and the call below.
 * sbc_room_do with disc's SB_DISC_REPORT bytes (OM_STAMP_TRAILER) after ROOM_DO's six (-1: refused, sbc_error; else
 * OK's arg): sbc_room_do_disc, which onnet.c gives */
typedef int (*om_glue_do_disc_fn)(uint8_t op, uint8_t a, uint32_t b, const uint8_t *disc);
enum { OM_GS_OFF, OM_GS_MODEM, OM_GS_DIAL, OM_GS_CALLING, OM_GS_HELLO, OM_GS_NAME, OM_GS_ONLINE };
typedef struct {
    uint8_t st, again, tries, misses;       /* again: reconnecting (RECONNECTED, not the checklist) */
    uint8_t due;                            /* a HELLO or POLL try went unanswered: its reply may still come */
    uint8_t dte_try;                        /* the re-attach is on its second try, at 14400 */
    uint8_t reattach, no_reattach;          /* the HELLO is a re-attach's; one failed (dial this connect) */
    uint8_t back;                           /* back from a room's game (onnet.c): Online opens on our room, once */
    uint8_t first;                          /* a call's first room read is still to come (om_onui_returned) */
    char news[SB_NEWS_MAX + 1];             /* our room's last news line, */
    uint8_t nseq;                           /* and its number (sb_room_t news_seq: a new one is shown) */
    uint32_t hold;
    uint32_t cd_end;                        /* the start's countdown ends then (frames; 0: not counting) */
    uint8_t cd;                             /* a start counted (until the room's start is over) */
    uint8_t ms_known;                       /* the last ROOM carried the start's ms (a 75830ff helper) */                          /* until then (frames) the connect waits: B Stay offline (u->ret) */
    link_rtt_t line;                        /* what our helper was told of our line (linkrtt.h) */
    uint8_t rtt;                            /* the last POLL's round trip in frames (Connection test) */
    uint8_t note;                           /* the last ROOM's refusal note (a new one ends a refused JOIN) */
    uint8_t ngames;
    uint8_t games_gen;
    uint32_t gid[OM_GLUE_PICK];
    uint8_t nnot;                           /* and the room's games we have but not everyone does: their ids, and in */
    uint32_t nid[OM_GLUE_GAMES], nthr;      /* nthr bit k the helper's THEIRS (another member has nid[k]) */
    char lwho[OM_NAME_MAX + 1];             /* the one other member those flags were read with ("": none, or several) */
    uint8_t touched;
    uint8_t page, have, rooms_gen, room_gen, inv_handle, n_inv;
    uint8_t inv[SB_MAX_ROOMS];              /* the rooms whose invite was announced */
    uint32_t next_poll;
    const uint32_t *ids;                    /* New room's game rows' ids (om_glue_set_games); NULL: the row */
    uint8_t n_ids;
    uint8_t my_n;                           /* MY_GAMES after HELLO: the card's online games, by number */
    uint8_t my_unread;                      /* the card did not answer for them: MY_GAMES says that instead */
    uint8_t my_due;                         /* times MY_GAMES may still be sent on this call (0: the helper has it) */
    const char *(*my_at)(int i, uint32_t *id);
    sb_state_t state;
    sb_rooms_t rooms;
    uint8_t rhandle;                        /* our room as the last ROOM had it: its handle (0: none), its game, */
    uint32_t rgame;                         /* and each om_room member's peer idx (0 us, FF unknown) */
    uint8_t ridx[OM_ROOM_SLOTS];
    sb_load_t load;                         /* the last LOAD (the game to mount) */
    uint8_t load_out;                       /* it came outside a room (why 1): launched with no room */
    uint8_t left;                           /* a room was left (LEAVE sent, or the ROOM lost its handle) at left_at;
                                             * OM_GLUE_LEFT_DUE: the LEAVE unanswered */
    uint32_t left_at;
    uint8_t nodrive;                        /* this menu loads no discs itself: the helper does, from its own folder; set
                                             * after om_glue_init */
    om_glue_disc_fn disc;                   /* the card's stamps, and the call that sends one (om_glue_set_disc): a */
    om_glue_do_disc_fn disc_do;             /* helper with SB_CAP_DISC_REPORT is told our discs */
    uint32_t dk_id;                         /* the game last asked of it, its status and stamp: a stamp read (or none */
    uint8_t dk_st, dk[OM_STAMP_SIZE];       /* there) is kept, the card is not asked again for that game */
    uint8_t dk_h, dk_ts;                    /* the room and its game the helper has our disc for on this call (0: */
    uint32_t dk_told;                       /* none): another game there is told by itself, once (SB_RO_DISC);
                                             * dk_ts: the status it was told -- a silent card's answer is told too */
    uint8_t debug;                          /* /aether/DEBUG.INI: HELLO with SB_CAP_DEBUG and SB_CAP_UNATTENDED, every failed step dialled
                                             * again; set after om_glue_init */
} om_glue;

void om_glue_init(om_glue *g);
void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n);
void om_glue_set_my_games(om_glue *g, uint8_t n, const char *(*at)(int i, uint32_t *id));
/* the card's reader for a disc's stamp and the client's call that sends one: with both, to a helper whose WELCOME
 * has SB_CAP_DISC_REPORT, a join, an accepted invite and a game pick carry the disc's status and stamp after ROOM_DO's
 * six bytes, and a game the room changes to is told by itself (SB_RO_DISC), one read a change, on a frame with
 * no reply due. Without either, or to any other helper: every message as it was, and the card never asked */
void om_glue_set_disc(om_glue *g, om_glue_disc_fn rd, om_glue_do_disc_fn send);
/* the games are read now (n of them), after my_unread: MY_GAMES goes out on the next quiet frame */
void om_glue_my_games_read(om_glue *g, uint8_t n);
/* 1: no reply is due -- offline, or online between POLLs: the overlay may read the card. Never with a reply due: only
 * a modem that holds its bytes while the UART's 16-byte FIFO is full would keep it whole */
int om_glue_quiet(const om_glue *g);
/* no SD command now (the music's refill included): a helper reply is due (a request went unanswered and stands) */
int om_glue_sd_hold(const om_glue *g);
/* the boot after a room's game (OM_ON_KEY_BACK): Online opens on our room, the modem at once (OM_GLUE_BACK_HOLD_S 0;
 * u->ret, "B Stay offline", lasts until the modem step) */
void om_glue_back(om_glue *g, om_onui *u, uint32_t frame);
/* once a frame: the press's request (u->act, then cleared), then the link's next step */
void om_glue_step(om_glue *g, om_onui *u, uint32_t frame);
uint8_t om_glue_players(const om_glue *g);  /* online, as the helper counts them */
typedef struct { const char *name, *host; uint8_t where, idx, conn; uint16_t ping; uint32_t game; } om_glue_row;   /* name: me, or the STATE's; host: the room's (OM_HLP_ROOM) */
int om_glue_peer(const om_glue *g, const char *me, int in_room, int i, om_glue_row *r);
int om_glue_prelaunch(om_glue *g, uint32_t *game);
uint8_t om_glue_launch_kind(om_glue *g, uint8_t kind, uint32_t id);
/* the menu's way out while online: a helper with SB_CAP_KEEP_LINE gets BYE 2 and the call is left up (no ATH0) for the
 * next boot's re-attach; 1 = left up. 0: nothing done */
int om_glue_exit(om_glue *g);
/* the helper's remote pad (PAD, debug) at frame in SGL's PER_DGT_* bits, 0: none */
uint16_t om_glue_pad(uint32_t frame);
/* Change game's A on a game not everyone has. */
const char *om_glue_missing(const om_glue *g, const om_onui *u, int k, char *out, uint32_t cap);
/* ... and the one player who lacks it, when the helper's flags leave no doubt: we host, nobody else has it (no
 * THEIRS), and the room has one other member (the invited not counted), the same one those flags were read with
 * (the list is read once, the room moves on under it). NULL: none, or not known who -- the helper names them only
 * in its news line, so in a room of three or more the menu cannot ask (FOR_RUDGER) */
const char *om_glue_lacker(const om_glue *g, const om_onui *u, int k);
/* The helper's WELCOME bit for "ROOMS carries each room's game's seats and how many are taken" -- Rudger's to
 * name (none in sbc.h yet: 0, so no helper has it). Without it a room's seats byte is the helper's 12 places, not
 * the game's, and the join question shows no count (ondraw.h om_odroom seats 0) */
#ifndef OM_GLUE_CAP_SEATS
#define OM_GLUE_CAP_SEATS 0u
#endif
/* sbc's ROOM as onui's room: names, seats (0-based there, 1-based here), watchers and their place in the wait line,
 * the invited, the host; the game's min players / per-Saturn kept from r */
void om_glue_room_of(const sb_room_t *s, om_room *r);
#endif
