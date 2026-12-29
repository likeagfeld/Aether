/* menu/views/launchpanel.h -- see launchpanel.c. BSD-3-Clause. */
#ifndef OM_LAUNCHPANEL_H
#define OM_LAUNCHPANEL_H
#include <stdint.h>
#include "card.h"
#include "discset.h"
#include "gameid.h"
#include "ovdraw.h"
#include "pergame.h"

extern om_pergame g_game_opts; /* the panel's game, edited in place by om_overlay_key_game */
extern char g_opts_gid[OM_GID_MAX]; /* its id (Reset to defaults clears g_game_opts.id) */
extern char g_opts_db_key[17]; /* the game's GAMES.DB key, its CHEATS.PAK row (the editor's) */
extern uint8_t g_panel_preload; /* opened on the selected game: LOADBG.BIN is read meanwhile (loading.h) */
extern uint8_t g_quiet_frames; /* iterations since the last press while the panel is open */
extern uint16_t g_panel_idx; /* the game the panel was opened on (its LW bytes' owner) */
#define PANEL_READ_VBL 6u          /* V-blanks a frame may take for the read-ahead behind the panel */
#ifdef OMSAT_FAKECARD
extern uint32_t g_panel_presses;
uint32_t panel_read_vbl(void);
#else
#define panel_read_vbl() PANEL_READ_VBL
#endif
extern om_ovgame g_panel;
extern uint16_t g_disc_opt[OM_DS_OPTS];
extern uint8_t g_disc_opts;
extern uint16_t g_picked_disc; /* the panel's Launch: the disc chosen (launch_selected), else the row's */
void panel_disc_text(const om_card *c);
int stage_busy(void);
void panel_loader_text(void);
void panel_reset_notice(uint8_t before);
void panel_cheat_line(void);
int panel_open_selected(const om_card *c, const om_card_bufs *bufs);
void panel_save(void);
int panel_after_key(uint8_t kind, int f);
#endif
