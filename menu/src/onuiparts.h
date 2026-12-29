/* menu/src/onuiparts.h -- what the parts of Aether Online's screens (onui.h) share. BSD-3-Clause. */
#ifndef OM_ONUIPARTS_H
#define OM_ONUIPARTS_H
#include "onui.h"

/* onui.c */
extern const om_ongame *g_onui_card;                /* om_onui_set_card's */
extern uint8_t g_onui_n_card;
extern const om_game_rules k_onui_two_seats;        /* a room's until the helper tells its own (OM_LE_ROOM) */
void onui_copy_name(char *out, const char *s);
void onui_ask_link(om_onui *ui, uint8_t kind, uint8_t a, uint32_t b);   /* OM_LA_* */
void onui_go_to(om_onui *ui, uint8_t screen, uint8_t row);              /* OM_SC_* */
void onui_to_library(om_onui *ui);
void onui_start_call(om_onui *ui);
void onui_go_offline(om_onui *ui);
void onui_enter_room(om_onui *ui, int host);
void onui_leave_room(om_onui *ui, int send);
void onui_make_held_room(om_onui *ui);              /* the room om_onui_host or New room asked for */
void onui_hold_new_room(om_onui *ui);               /* made at once, or when the call's first room read is in */

/* onuidialog.c */
void onui_open_dialog(om_onui *ui, uint8_t kind, const char *title, const char *line);   /* OM_DL_* */
void onui_press_dialog(om_onui *ui, uint16_t keys);

/* onuiname.c */
void onui_name_open(om_onui *ui, const char *name);
void onui_press_name(om_onui *ui, uint16_t keys);

/* onuiroom.c */
void onui_do_action(om_onui *ui, uint8_t action);   /* OM_RA_*, for the place acts[] was made for */
void onui_press_room(om_onui *ui, uint16_t keys);

/* onuipress.c */
void onui_join_room(om_onui *ui, int watch);
void onui_open_card(om_onui *ui, uint8_t back);     /* the highlighted player's */
#endif
