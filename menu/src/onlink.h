/* menu/src/onlink.h -- Aether Online: the events a link delivers to the screens (onui), and the requests the screens
 * leave for it (om_onui.act). The real link (menu/app/onglue.c: sbhelper over the modem call) and the scripted fake
 * (onlink_fake) both produce the events. BSD-3-Clause. */
#ifndef OM_ONLINK_H
#define OM_ONLINK_H
#include <stdint.h>
enum { OM_LE_NONE, OM_LE_STEP_OK, OM_LE_STEP_FAIL, OM_LE_NAME_TAKEN, OM_LE_INVITE, OM_LE_ROOM, OM_LE_START,
       OM_LE_BACK, OM_LE_LINK_LOST, OM_LE_RECONNECTED, OM_LE_LEFT, OM_LE_REFUSED, OM_LE_GAMES, OM_LE_INVITED };
/* LEFT: the helper has us in no room (step: its note, a refusal code or 0); REFUSED: a request was refused (step: the
 * helper's code, sbc.h SB_E_*) -- audit B1, B3; GAMES: Change game's list read (step: its rows, row 0 the room's own;
 * 0: not read) */
enum { OM_STEP_MODEM, OM_STEP_PC, OM_STEP_LOBBY, OM_STEP_NAME };
typedef struct { uint8_t kind, step; char who[13]; char room[13]; } om_lev;   /* who = inviter, room = its host */

/* a request (one a press): CONNECT / DISCONNECT the call; NAME (me); CREATE a room (a 1 = by invite, b = the card's
 * game row); ANSWER the invite waiting (b 1 = accept); LEAVE; INVITE (b = a player row); SEAT (a = 0-based seat,
 * OM_LA_SEAT_NONE = watch); START; WAIT / UNWAIT the room's wait line (ROOM_DO 17 / 18); JOIN a room (a = its
 * handle, b 1 = to watch). INVITE's b is the link's own id of the player (sbc's peer idx), never a screen row. */
enum { OM_LA_NONE, OM_LA_CONNECT, OM_LA_DISCONNECT, OM_LA_NAME, OM_LA_CREATE, OM_LA_ANSWER, OM_LA_LEAVE,
       OM_LA_INVITE, OM_LA_SEAT, OM_LA_START, OM_LA_WAIT, OM_LA_UNWAIT, OM_LA_JOIN, OM_LA_MOVE, OM_LA_KICK,
       OM_LA_READY, OM_LA_CANCEL, OM_LA_PRIVATE, OM_LA_GAMES, OM_LA_SETGAME, OM_LA_ASKJOIN };
/* READY: a 1 Ready, 0 Not ready (ROOM_DO 19 / 20); CANCEL the start; PRIVATE: a 1 by invite only, 0 open (ROOM_DO 7);
 * GAMES: the room's games everyone has, read (OM_LE_GAMES); SETGAME: row b of them, the room's game (row 0, the room's
 * own: nothing); ASKJOIN: b the player's peer idx, their room */
/* MOVE: the host seats member b (the room's m[] index) at seat a (OM_LA_SEAT_NONE: watching); KICK: removes member b */
#define OM_LA_SEAT_NONE 0xFFu
typedef struct { uint8_t kind, a; uint32_t b; } om_lact;
#endif
