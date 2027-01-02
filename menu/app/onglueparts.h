/* menu/app/onglueparts.h -- what the parts of the link's glue (onglue.h) share. BSD-3-Clause. */
#ifndef OM_ONGLUEPARTS_H
#define OM_ONGLUEPARTS_H
#include "nlc.h"                                        /* g_frames, g_fps */
#include "onglue.h"

/* onglue.c */
void ui_event(om_onui *ui, uint8_t kind, uint8_t step, const char *who);   /* OM_LE_*; who may be NULL */
void hang_up(om_glue *g);

/* ongluerooms.c */
enum { ROOM_UNREAD, ROOM_READ, ROOM_STARTING };         /* STARTING: the host's Start counts, or the load has begun */
int room_read(om_glue *g, om_onui *ui, uint32_t frame);
void first_read(om_glue *g, om_onui *ui, int starting); /* the call's first ROOM is in */
void invites_announce(om_glue *g, om_onui *ui);
/* a start's countdown: with an older helper it begins here, a newer one's ROOM carries it (ms_known) */
void count_begin(om_glue *g, om_onui *ui, uint32_t frame);
void count_over(om_glue *g, om_onui *ui);               /* the load began */
void count_stop(om_glue *g, om_onui *ui);               /* cancelled: its LOAD is not launched */
void count_show(om_glue *g, om_onui *ui, uint32_t frame);

/* ongluedisc.c */
/* ROOM_DO op for a press that joins room handle or picks its game, our disc for that game told with it */
int room_do_game(om_glue *g, uint8_t op, uint8_t a, uint32_t b, uint8_t handle, uint32_t game);
uint32_t listed_room_game(const om_glue *g, uint8_t handle);       /* 0: not listed, or none yet */
void disc_tell(om_glue *g);                             /* our room's game changed: told once, no reply being due */
int disc_wait(const om_glue *g, const om_lact *act);    /* 1: act asks the card, and a reply is due: later */

/* onplayergames.c */
#define OM_CARD_GAMES_MAX 250u                          /* with the card's other rows a cursor is a byte */
int player_games_step(om_glue *g, const om_onui *ui);   /* 1: its request is out (g->due), no other may follow it */

/* onglueact.c */
void act_send(om_glue *g, om_onui *ui, uint32_t frame); /* ui->act */
void leave_again(om_glue *g, uint32_t frame);           /* our LEAVE that went unanswered (OM_GLUE_LEFT_DUE) */
#endif
