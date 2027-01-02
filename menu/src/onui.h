/* menu/src/onui.h -- Aether Online. BSD-3-Clause. */
#ifndef OM_ONUI_H
#define OM_ONUI_H
#include <stdint.h>
#include "onroom.h"
#include "onsess.h"
#include "onlink.h"

enum { OM_SC_LIBRARY, OM_SC_CONNECT, OM_SC_NAME, OM_SC_LOBBY, OM_SC_PLAYERS, OM_SC_PLAYER, OM_SC_ROOM,
       OM_SC_SETTINGS, OM_SC_TERMS, OM_SC_CHANGE_GAME };   /* CHANGE_GAME: the host's game list, in the library (onpicker.c) */
enum { OM_DL_NONE, OM_DL_GO_ONLINE, OM_DL_DISCONNECT, OM_DL_DISCONNECT_TO_PLAY, OM_DL_INVITE, OM_DL_JOIN,
       OM_DL_CANT_JOIN, OM_DL_LEAVE_ROOM, OM_DL_HELP, OM_DL_NAME_TAKEN, OM_DL_RECONNECT_FAILED,
       OM_DL_ROOM_ACT, OM_DL_CONNTEST, OM_DL_COUNT, OM_DL_JOINQ, OM_DL_REJOIN, OM_DL_HOST_LEAVE, OM_DL_REMOVE,
       OM_DL_CHOICES,                               /* a room setting's values: the row is sel, the cursor dl_sel */
       OM_DL_NOT_BACK,                              /* the host's Start while someone is on the way back */
       OM_DL_UPDATE, OM_DL_UPDATING };   /* the adapter's own update: offered; under way, restarting or failed (no key) */
enum { OM_JOIN_PLAY, OM_JOIN_WATCH, OM_JOIN_CANCEL };   /* JOINQ, A on a room: its dl_sel */
/* COUNT: the room's start counting down; REJOIN: a redial found us in a room; REMOVE: the host picked a game one
 * player lacks */
#define OM_DL_LAST OM_DL_UPDATING
enum { OM_PK_A = 1, OM_PK_B = 2, OM_PK_C = 4, OM_PK_X = 8, OM_PK_Y = 16, OM_PK_Z = 32, OM_PK_R = 64,
       OM_PK_ST = 128, OM_PK_UP = 256, OM_PK_DOWN = 512, OM_PK_LEFT = 1024, OM_PK_RIGHT = 2048,
       OM_PK_REP = 4096 };   /* REP: the Up / Down is a held auto-repeat, not a fresh press */
/* the name keyboard (OM_SC_NAME): om_onui_keys' rows 1-0, A-J, K-T, U-Z _ (10, 10, 10, 7 keys), then < > Delete Done */
extern const char om_onui_keys[];
enum { OM_KEY_LT = 37, OM_KEY_GT, OM_KEY_DEL, OM_KEY_DONE, OM_KEY_N };
#define OM_AT_ALWAYS 2          /* no card: the games come from the helper */
#define OM_ONUI_SET_ROWS 7                 /* Online settings: at start, name, invites, modem speed, connection test,
                                            * terms, Disconnect */

enum { OM_HL_NONE, OM_HL_CREATE, OM_HL_ROOM, OM_HL_PEER, OM_HL_CLASSIC };
typedef struct { uint8_t kind, id, flags, no_shared; char name[OM_NAME_MAX + 1]; } om_onhl;   /* no_shared: a player you share no game with */
enum { OM_HLF_PLAYING = 1, OM_HLF_PRIVATE = 2, OM_HLF_MINE = 4 };   /* a room's flags (ondraw.h OM_ODR_* agree) */
enum { OM_HLP_LOBBY, OM_HLP_ROOM, OM_HLP_PLAYING, OM_HLP_LOADING, OM_HLP_RETURNING, OM_HLP_RECONNECTING,
       OM_HLP_OFFLINE };                            /* a player's place (ondraw.h OM_ODP_* agree) */
/* a player's card: its rows */
enum { OM_PR_ASK, OM_PR_NEW, OM_PR_MINE };

typedef struct om_onui {
    uint8_t sc, dl, dl_sel, sel, badge;   /* badge: invites waiting (the library's Online row) */
    om_sess sess;
    om_room room;
    char me[OM_NAME_MAX + 1];
    uint8_t is_host;
    const char *dl_title, *dl_line;        /* the open dialog's words (constants) */
    uint8_t game;                          /* the card row of our new room's game (OM_ONUI_NOGAME: none) */
    uint8_t nogame;                        /* our room has no game yet: Start waits for one */
    uint8_t host, host_game;
    uint8_t sync;                          /* the call's first room read is due (ongluerooms.c): New room waits for it */
    char inv[OM_NAME_MAX + 1];             /* the room (its host) of the invite waiting, */
    uint8_t inv_id;                        /* and the link's number of it (0: withdrawn) */
    om_lact act;                           /* the press's request for the link (OM_LA_NONE: none); the glue clears it */
    char edit[OM_NAME_MAX + 1];
    uint8_t cur, key;
    om_onhl hl;                            /* the highlighted row (the view's) */
    om_onhl card;                          /* the player whose card shows (OM_SC_PLAYER) */
    uint8_t back;                          /* the screen B returns to from a player's card */
    uint8_t at_start, pop_all;             /* Online settings: go online at start (OM_AT_ALWAYS: not a choice); invites pop
                                            * up everywhere */
    uint8_t modem;                         /* Modem speed: 0 Auto, else the UART divisor (8 14400, 4 28800) */
    uint8_t inv_after;
    char sent[OM_NAME_MAX + 1];            /* the last player invited (the "Invited <name>" notice) */
    char note[48];                         /* a notice's words, kept for the dialog */
    uint8_t acts[4], n_acts;               /* OM_DL_ROOM_ACT: the selected place's actions (OM_RA_*), dl_sel among them */
    int8_t act_m;                          /* their member (-1: an open seat), */
    char act_name[OM_NAME_MAX + 1];        /* and its name: its place in the list changes when others leave */
    uint8_t act_seat;                      /* their seat (0-based; 0xFF: not a seat) */
    uint8_t mv;                            /* the host's "Move to a seat": member + 1, the next A on an open seat */
    uint8_t count;                         /* OM_DL_COUNT: the start's seconds left (onglue.c from the helper's start) */
    uint8_t fix;                           /* OM_DL_CHOICES: Fixed's frames as chosen there, 0: measured */
    uint8_t lost;                          /* back from a room's game, its call gone: a new one is being made */
    uint8_t ret;                           /* back from a room's game, before the modem: B is "Stay offline" (onglue.c) */
    uint8_t classic;
    const char *news;                      /* the room's news on its head (onroomview.c) while news_n frames are left */
    uint16_t news_n;
    char rm[OM_NAME_MAX + 1];              /* OM_DL_REMOVE: the player who lacks the game picked, */
    uint32_t rm_game;                      /* and that game (the link's id of it); OM_SC_CHANGE_GAME: the one A picks
                                            * (onpicker.c), 0: none, or the room's own */
    uint8_t upd_key;                       /* OM_DL_UPDATE's answer for onupdate.c: 1 yes, 2 later */
    uint8_t upd_bar;                       /* OM_DL_UPDATING: percent + 1 (0: no bar) */
} om_onui;
/* a room's places (OM_SC_ROOM rows): its game's seats, then the members not in a seat: the wait line in its order
 * (NEXT UP), those watching, the invited */
enum { OM_RA_TAKE, OM_RA_WATCH, OM_RA_WAIT, OM_RA_UNWAIT, OM_RA_MOVE, OM_RA_BENCH, OM_RA_KICK, OM_RA_CARD };
#define OM_ONUI_NOGAME 0xFFu
#define OM_RROW_WAIT  0xFCu
#define OM_RROW_PRIV  0xFDu
#define OM_RROW_DELAY 0xFEu
#define OM_RROW_PING  0xFFu
#define OM_PING_STEPS 4u                   /* off, 150, 200, 300 ms (the helper's PING_LIMITS) */
uint16_t om_onui_ping_step(unsigned i);
uint8_t om_onui_choices(const om_onui *u);           /* OM_DL_CHOICES: how many */
#define OM_FIX_MIN 6u                      /* the frames a host may fix, as on the phone's page */
#define OM_FIX_MAX 20u
const char *om_onui_wait_label(const om_onui *u);   /* the waiting area's button, for where we are (NULL: not in the room) */
uint8_t om_onui_room_rows(const om_onui *u);         /* the places: the seats, then the members not in one */
uint8_t om_onui_room_nav(const om_onui *u, uint16_t pk);   /* the cursor after an Up / Down / Left / Right */
int om_onui_room_at(const om_onui *u, uint8_t row, uint8_t *seat);   /* the member at row (-1: none), *seat its seat */
int om_onui_room_nth(const om_room *r, uint8_t k);   /* the k-th member after the seats (-1: none) */
int om_onui_room_place(const om_room *r, int i);
const char *om_onui_ra_name(uint8_t ra);

/* the card's online games; ver: the versions' names (NULL: "Version n") */
typedef struct { const char *title; uint8_t versions; om_game_rules g; const char *ver[3]; } om_ongame;
void om_onui_set_card(const om_ongame *games, uint8_t n);
const om_ongame *om_onui_card(uint8_t *n);   /* what om_onui_set_card gave (NULL, 0: none) */
/* a player's card rows (OM_PR_*): how many */
uint8_t om_onui_card_rows(const om_onui *u, uint8_t out[3]);
int om_onui_card_blocked(const om_onui *u, uint8_t row);      /* not with a player you share no game with */
/* the library's toast for the invite waiting (u->inv), cut to fit out[cap] */
#define OM_INVITE_TOAST 48u
void om_onui_invite_toast(const om_onui *u, char *out, unsigned cap);
/* an input delay mode's name (Adaptive, Fixed, At breaks, Per player) and its term (onterms.c) */
const char *om_onui_dmode_name(uint8_t dmode);
const char *om_onui_dmode_term(uint8_t dmode);
/* the delay's value as the room's row shows it: "Adaptive", "Fixed 10" */
void om_onui_delay_value(char out[16], uint8_t dmode, uint8_t fix);
/* the term R explains on the highlighted item (onterms.c), NULL: none there */
const char *om_onui_term(const om_onui *u);

void om_onui_init(om_onui *u, const char *name);   /* "" = first time online (adds the name step) */
/* Launch Options' Aether Online: a room of ours for card row game -- offline, the call first (no "Go online?"; the name
 * step the first time); in a room, "Leave your room?" first */
void om_onui_host(om_onui *u, uint8_t game);
void om_onui_press(om_onui *u, uint16_t pk);
/* Up / Down in a list of n rows: a fresh press wraps at the ends, a held repeat (OM_PK_REP) stops there */
uint8_t om_onui_step(uint8_t sel, uint8_t n, uint16_t pk);
void om_onui_event(om_onui *u, const om_lev *e);
void om_onui_invite_due(om_onui *u);                    /* once a frame: an invite that waits, when no box is open */
int om_onui_launch(om_onui *u, uint8_t kind);       /* OM_LK_*: 1 = may launch now, 0 = a dialog is shown */
void om_onui_count(om_onui *u, uint8_t n);
/* the call's first room read is in. back 0, a redial into a held room: "Rejoin?"; OM_RET_BACK, the boot after the
 * room's game: the room and its news; OM_RET_STARTING, a redial while the room's game starts: the room */
enum { OM_RET_BACK = 1, OM_RET_STARTING = 2 };
void om_onui_returned(om_onui *u, int back, const char *news);
/* the room's news changed while we are in it (host changed, start cancelled, someone left): on the room's head for
 * frames frames (the glue counts them down), never a dialog */
void om_onui_news(om_onui *u, const char *news, uint16_t frames);
/* Change game open with the card's games not read and the card not answering (onpicker.c): back on the room, told why */
#define OM_ONUI_NO_CARD "The SD card isn't answering"
/* the helper's refusal 29 (E_OLD_HELPER: a member's DreamPi or PC software is too old). The room's news names the
 * player and waits behind the box until OK (onglue.c). Title: one line in the title face; line: 200 px */
#define OM_ONUI_E_OLD_HELPER 29
#define OM_ONUI_OLD_HELPER   "Per player needs an update"
#define OM_ONUI_OLD_HELPER_2 "OK shows who. Or pick another DELAY."
void om_onui_no_card(om_onui *u);
/* the helper's refusal 28 (sbc.h SB_E_DISC): no seat, or no join, over a disc; the room's news line has the reason.
 * One text for all: the menu cannot tell whose disc it is, so "Update your disc" could be false */
#define OM_ONUI_DISC "This room needs matching discs"
/* Change game's A on a game that who lacks: the host is asked, on Cancel. Remove: the link takes who out, then sets
 * the game (OM_LA_SETGAME, a 1, b game). Only for the host, on Change game, no box open. game: the link's id */
#define OM_ONUI_LACKS     " doesn't have "
#define OM_ONUI_LACKS_IT  "this game"     /* in the title's place while it is not read */
#define OM_ONUI_REMOVE_1  "Remove "
#define OM_ONUI_REMOVE_2  " and play it?"
void om_onui_remove_q(om_onui *u, const char *who, uint32_t game);
/* the join question's Play line for a room whose game's seats the helper does not tell (onlobbyfill.c): no count */
#define OM_ONUI_PLAY_ANY  "Takes a seat if one is open"
#endif
