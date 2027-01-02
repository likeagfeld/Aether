/* menu/views/ondraw.h -- Aether Online's screens drawn. BSD-3-Clause. */
#ifndef OM_ONDRAW_H
#define OM_ONDRAW_H
#include <stdint.h>
#include "oncardgames.h"
#include "onui.h"
#include "uiview.h"

/* what the link knows about the lobby (onlobbyfill.c fills it, or onfakelink.c: a script, or the helper's STATE / ROOMS) */
enum { OM_ODR_PLAYING = 1, OM_ODR_PRIVATE = 2, OM_ODR_MINE = 4 };
typedef struct { const char *host, *game; uint8_t n, flags, handle; uint16_t ping, lib; uint8_t seats, taken, conn; } om_odroom;
/* host: the link's; seats, taken: its game's seats and those in use (A on it: what Play does); seats 0: not known */
enum { OM_ODP_LOBBY, OM_ODP_ROOM, OM_ODP_PLAYING, OM_ODP_LOADING, OM_ODP_RETURNING, OM_ODP_RECONNECTING, OM_ODP_OFFLINE };
/* where: in the lobby, in a room ("In <host>'s room", else "In <what>"), loading or playing <what>, returning,
 * reconnecting, offline */
typedef struct { const char *name; uint8_t where, idx; const char *what; uint16_t ping; const char *host; uint8_t conn, no_shared; } om_odpeer;
/* idx: sbc's; name: the link's; no_shared: no game both of you have */
#define OM_OD_ROOMS 8
#define OM_OD_PEERS 12                      /* the helper may know more: the first 12 */
typedef struct {
    om_odroom r[OM_OD_ROOMS];
    om_odpeer p[OM_OD_PEERS];
    uint8_t nr, np;
    uint16_t online;                        /* players online (the chip's n) */
    const char *game;                       /* the game of the room we are in (NULL: unknown) */
    uint16_t bps, rtt;                      /* Connection test: the modem's link (bps), the helper's answer (frames) */
    uint8_t waits;                          /* ... its polls are read waiting (sbc_waits) */
    uint8_t room_ok;                        /* Change game's list is in the library (OM_ON_F_ROOM): no room under it */
    uint8_t checking;                       /* and the helper's answer on who has what is still to come */
    const om_cardgames *card_games;         /* of the player whose card shows (NULL: none told) */
    const char *pick;                       /* OM_DL_REMOVE: the title of the game asked about (NULL, "": not read) */
} om_odlobby;

/* the rows Up / Down move over on the screen showing (0: none) */
uint8_t om_ondraw_rows(const om_onui *u, const om_odlobby *l);
/* the Lobby's first player row (Right jumps to it, Left back to the rooms) */
uint8_t om_ondraw_lobby_players(const om_odlobby *l);
/* what the highlighted row is (u->hl), from the screen showing and its lists: before each press and draw. Under a box it
 * stays, and the cursor follows the room a join box asks about */
void om_ondraw_hl(om_onui *u, const om_odlobby *l);
/* once a frame while an Online screen or dialog shows; frame: the menu's frame counter (a gap: the textures, which a
 * popup, the saver or the loading screen may have overwritten, are made again) */
void om_ondraw(const om_onui *u, const om_odlobby *l, const om_style *s, uint16_t vis, uint32_t frame);
void om_ondraw_fps(uint32_t fps);                      /* the marquees' rate x100 (6000 until set); 0: they never scroll */
char *om_od_num(char *o, uint32_t v);                 /* v in decimal at o, terminated; returns the end */
#endif
