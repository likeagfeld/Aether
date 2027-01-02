/* menu/views/onviews.h -- Aether Online's screens, each drawn by the file named here; ondraw.c picks. BSD-3-Clause. */
#ifndef OM_ONVIEWS_H
#define OM_ONVIEWS_H
#include <stdint.h>
#include "onpaint.h"
#include "ondraw.h"
#include "onui.h"

/* onconnect.c: going online, and the player's name */
void on_connect_view(const om_onui *ui);
void on_name_view(const om_onui *ui);
void on_name_letters_lost(void);                        /* VRAM was another owner's: the letters are made again */

/* onlobby.c */
void on_lobby_view(const om_onui *ui, const om_odlobby *lobby);
uint8_t on_free_players(const om_odlobby *lobby);
const om_odpeer *on_free_player(const om_odlobby *lobby, int j);

/* onlists.c: the players, one player's card, the settings, the terms */
typedef struct { const char *name, *detail, *tag, *value; uint16_t tag_colour; uint8_t kind; } on_row;
int on_list_row(const om_onui *ui, const om_odlobby *lobby, int i, on_row *row, char text[LINE_CAP]);   /* 0: none */
void on_players_view(const om_onui *ui, const om_odlobby *lobby);
void on_player_view(const om_onui *ui, const om_odlobby *lobby);
void on_settings_view(const om_onui *ui, const om_odlobby *lobby);
void on_terms_view(const om_onui *ui);

/* onroomview.c */
void on_default_mark(int x, int y, uint16_t ink);      /* onroomview.c: a 5 x 5 diamond, the game's default */
void on_room_view(const om_onui *ui, const om_odlobby *lobby);
const char *on_room_game(const om_onui *ui, const om_odlobby *lobby);

/* ondialog.c: the boxes over a screen */
void on_term_bubble(const om_onui *ui);
void on_dialog(const om_onui *ui, const om_odlobby *lobby);
#endif
