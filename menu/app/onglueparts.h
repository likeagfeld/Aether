/* menu/app/onglueparts.h -- what the parts of the link's glue (onglue.h) share. BSD-3-Clause. */
#ifndef OM_ONGLUEPARTS_H
#define OM_ONGLUEPARTS_H
#include "nlc.h"                                        /* g_frames, g_fps */
#include "onglue.h"

/* onglue.c */
void ui_event(om_onui *ui, uint8_t kind, uint8_t step, const char *who);   /* OM_LE_*; who may be NULL */
void hang_up(om_glue *g);

/* ongluerooms.c */
int room_read(om_glue *g, om_onui *ui, uint32_t frame);
void first_read(om_glue *g, om_onui *ui, int starting);
void invites_announce(om_glue *g, om_onui *ui);
void count_begin(om_glue *g, om_onui *ui, uint32_t frame);
void count_stop(om_glue *g, om_onui *ui);

/* ongluedisc.c */
int room_do_game(om_glue *g, uint8_t op, uint8_t a, uint32_t b, uint8_t handle, uint32_t game);
uint32_t listed_room_game(const om_glue *g, uint8_t handle);
void disc_tell(om_glue *g);
int disc_wait(const om_glue *g, const om_lact *a);

/* onglueact.c */
void act_send(om_glue *g, om_onui *ui, uint32_t frame);
int leave_again(om_glue *g, uint32_t frame);
#endif
