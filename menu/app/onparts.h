/* menu/app/onparts.h -- what the files of ONLINE.BIN's entry and link share; onnet.c is the entry. BSD-3-Clause. */
#ifndef OM_ONPARTS_H
#define OM_ONPARTS_H
#include <stdint.h>
#include "card.h"
#include "libidx.h"
#include "nlc.h"                                        /* g_frames, g_fps */
#include "onart.h"
#include "ondraw.h"
#include "onglue.h"
#include "onini.h"
#include "onui.h"
#include "sbc.h"

extern om_card g_card;                                  /* the menu's */

/* onnet.c */
extern om_onui g_on_ui;                                 /* the screens' state */
extern om_odlobby g_on_lobby;                           /* the lobby as the link knows it: the screens' lists */
extern uint8_t g_n_online;                              /* players online */
extern uint8_t g_launch_due;                            /* 1: a room's game is to start, 2: its launch began */

/* the link, called by onnet.c: onlink.c, or onfakelink.c in the fake card build */
extern om_glue g_on_link;
extern uint32_t g_host_id;
void link_init(void);
void link_touched(void);                                /* a person pressed something: not idle (POLL) */
void link_tick(void);
void link_pressed(void);                                /* what the press asked for (g_on_ui.act) */
uint32_t host(uint16_t at);                             /* Host online with library entry at */
uint32_t picked(void);                                  /* A in Change game's list */
void game_list(void);                                   /* after a press: Change game's list, when it opened */
void link_pad(void);                                    /* DEBUG.INI's remote pad */
void link_back(void);                                   /* back from a room's game */
uint8_t link_kind(uint8_t kind, uint16_t at);
uint8_t link_prelaunch(uint32_t *game);
void link_exit(void);
void link_shutdown(void);
int sd_free(void);                                      /* no helper reply due: the card may be used */
void terms_tick(void);

/* onidx.c. One command the card does not answer stops the menu for some 28 s: after one none is asked until the card
 * has answered another command (s_diag.ok moved); a read nobody asked for OM_IDX_TRIES times a session at most */
#define OM_IDX_TRIES  3u
#define OM_IDX_GAP_S  120u                              /* and this far apart, then twice that */
#define OM_IDX_ONCE_S 60u                               /* idx_scan_once: the helper's START_LOAD_S */
extern uint32_t g_silent_since;                         /* the card's answered commands by then, + 1; 0: it answers */
extern uint32_t g_next_unasked;                         /* the frame from which a read nobody asked for may come */
extern uint8_t g_unanswered;                            /* such reads the card did not answer */
extern uint8_t g_players_ask;                           /* a read the player asked for is under way */
int card_silent(void);
int card_gap(void);                                     /* 1: too soon after an unanswered one */
int card_hold(void);                                    /* 1: no read that nobody asked for */
void card_asked(uint32_t t);                            /* after a command; t: s_diag.tmo before it */
void card_ask_begin(void);                              /* a player's ask: one try, whatever the card did before */
int card_ask_end(void);                                 /* 1: the card answered all of it */
extern uint32_t g_idx_size;                             /* 0: no ONLINE.IDX */
extern const char *g_idx_text;                          /* no card: the same lines in memory (ongames.h) */
extern uint32_t g_idx_text_len;
extern uint32_t g_once_key;
int idx_read(uint32_t off, void *dst, uint32_t len);
void idx_close(void);
void idx_size_read(void);
typedef int (*idx_each_fn)(const om_idx_line *l, void *ctx);
int idx_scan(idx_each_fn each, void *ctx);              /* 0, < 0 a read failed */
int idx_scan_asked(idx_each_fn each, void *ctx);        /* the player's: one try */
int idx_scan_once(uint32_t key, idx_each_fn each, void *ctx);      /* asked again and again: one such try a minute */
void terms_load(uint8_t which);                         /* TERMS.TXT's lines the draw asked for */

/* onlib.c */
#define NO_ENTRY 0xFFFFu                                /* of a library entry */
extern uint16_t g_cover_lib;                            /* our room's game's entry, */
extern uint32_t g_cover_id;                             /* resolved for this game */
extern om_onart g_covers;                               /* the listed rooms' games */
uint16_t lib_dir(const char *dir);                      /* a disc's entry, by its folder */
const char *lib_path(uint16_t e);                       /* its image, as satfs.c takes it */
void cover_set(uint8_t hold);
void rows_covers(void);                                 /* onto g_on_lobby's rows */

/* oncache.c: the card's online games by id */
extern uint32_t g_cache_id[OM_GLUE_PICK];
extern uint16_t g_cache_lib[OM_GLUE_PICK];
extern uint8_t g_cache_n, g_cache_ok;                   /* g_cache_ok: the card answered all of the read */
extern uint8_t g_games_read;                            /* the discs that read counted */
extern uint8_t g_n_my_games;                            /* the card's discs (MY_GAMES' count is a byte) */
extern om_idx_cur g_my_games;                           /* MY_GAMES' discs by number */
extern uint8_t g_my_games_asked;                        /* MY_GAMES' next read is the player's */
void cache_read(void);
void cache_tick(void);                                  /* a quiet frame online */
uint16_t lib_cached(uint32_t id);
uint16_t lib_of(uint32_t id, void *ctx);
const char *my_game_at(int i, uint32_t *id);
void games_load(void);
void helper_games(void);                                /* no drive of our own: what the helper can load here */
uint8_t disc_stamp(uint32_t id, int asked, uint8_t *stamp);        /* onglue.h om_glue_disc_fn */

/* ontitles.c */
extern uint8_t g_n_titles, g_title_used, g_title_missing;     /* g_title_missing: a title is to be read */
extern uint32_t g_title_asked;                          /* the game of the host's question */
void titles_read(void);
const char *title_of(uint32_t id, int ask);             /* "": not known; ask: then it is read */

/* onpicker.c: Change game's list */
extern uint8_t g_pick_ready;                            /* it is made (OM_ON_F_ROOM) */
extern uint8_t g_pick_changed;                          /* its rows changed under the menu (OM_ON_F_RESORT, once) */
extern uint8_t g_pick_checking;                         /* the helper's answer (who has what) is awaited */
extern uint8_t g_pick_gen;                              /* the GAMES read it was made from */
extern uint8_t g_games_due;                             /* frames until the helper is asked: the list drawn first */
extern uint16_t g_not_all_lib[OM_GLUE_GAMES];           /* the games not everyone has (g_on_link.not_all_id) */
int pick_cache_read(void);
void pick_map(void);
void pick_list_card(void);
void pick_list(void);                                   /* made once Change game opens */
void pick_answer(void);                                 /* the helper's GAMES came */
int pick_refused(uint16_t at);
uint32_t pick_take(uint16_t at);                        /* the list's A; OM_ON_F_* */

/* onlobbyfill.c */
void lobby_fill(void);

/* onmodem.c, beside onglue.h's om_nh_* */
extern uint8_t g_slowed;                                /* a call at 28800 answered nothing: the next are at 14400 */
uint16_t modem_bps(void);                               /* 0: no call */
void modem_forget(void);                                /* the modem is the game's now */

/* onport2.c: the WiFi adapter on controller port 2, looked for before the NetLink */
int om_p2_step(int late);                                /* 0: again next frame; 1: the modem is chosen. late: asked for 3 s */
void om_p2_give(void);                                  /* port 2 is SGL's again; the adapter keeps its call */

/* onprefs.c: ONLINE.INI */
extern om_onini g_on_ini;                               /* as last read or written */
extern uint8_t g_on_ini_ok;                             /* the card answered for it */
extern uint8_t g_on_ini_tries;                          /* tries left to write a change */
void prefs_load(void);
void prefs_due(void);                                   /* written on the first frame no helper reply is due */
void online_ret_mark(void);
#endif
