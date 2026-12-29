/* menu/src/onlink.h -- Aether Online. BSD-3-Clause. */
#ifndef OM_ONLINK_H
#define OM_ONLINK_H
#include <stdint.h>
enum { OM_LE_NONE, OM_LE_STEP_OK, OM_LE_STEP_FAIL, OM_LE_NAME_TAKEN, OM_LE_INVITE, OM_LE_ROOM, OM_LE_START,
       OM_LE_BACK, OM_LE_LINK_LOST, OM_LE_RECONNECTED, OM_LE_LEFT, OM_LE_REFUSED, OM_LE_GAMES, OM_LE_INVITED };
/* GAMES: Change game's list read (step: its rows, row 0 the room's own; 0: not read) */
enum { OM_STEP_MODEM, OM_STEP_PC, OM_STEP_LOBBY, OM_STEP_NAME };
/* what the call goes through (app/onport2.c). VIA_BOTH: the adapter, a NetLink is there too; VIA_HELD: the NetLink, it had the
 * call; VIA_PICKED: the NetLink, the player's choice; VIA_OLD: the adapter's firmware is too old, the NetLink */
enum { OM_VIA_NETLINK, OM_VIA_ADAPTER, OM_VIA_BOTH, OM_VIA_HELD, OM_VIA_PICKED, OM_VIA_OLD };
extern uint8_t om_on_via;                               /* onuipress.c */
typedef struct { uint8_t kind, step; char who[13]; char room[13]; } om_lev;   /* who = inviter, room = its host */

/* INVITE's b is the link's own id of the player (sbc's peer idx), never a screen row; ANSWER's a the inviting room's,
 * which the INVITE event gave as its step */
enum { OM_LA_NONE, OM_LA_CONNECT, OM_LA_DISCONNECT, OM_LA_NAME, OM_LA_CREATE, OM_LA_ANSWER, OM_LA_LEAVE,
       OM_LA_INVITE, OM_LA_SEAT, OM_LA_START, OM_LA_WAIT, OM_LA_UNWAIT, OM_LA_JOIN, OM_LA_MOVE, OM_LA_KICK,
       OM_LA_CANCEL, OM_LA_PRIVATE, OM_LA_GAMES, OM_LA_SETGAME, OM_LA_ASKJOIN, OM_LA_DELAY, OM_LA_PINGS };
/* PRIVATE: a 1 by invite only, 0 open (ROOM_DO 7) */
/* MOVE: the host seats member b (the room's m[] index) at seat a (OM_LA_SEAT_NONE: watching); KICK: removes member b */
/* SETGAME: a 0, b Change game's row (0: the room's own); a 1 (the host's yes to "Remove NAME and play it?"), b the
 * game's id: onui's rm is taken out of the room first */
#define OM_LA_SEAT_NONE 0xFFu
typedef struct { uint8_t kind, a; uint32_t b; } om_lact;
#endif
