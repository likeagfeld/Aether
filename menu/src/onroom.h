/* menu/src/onroom.h -- Aether Online. BSD-3-Clause. */
#ifndef OM_ONROOM_H
#define OM_ONROOM_H
#include <stdint.h>

#define OM_ROOM_MAX       12   /* people in a room: players + watchers */
#define OM_ROOM_SLOTS     16   /* + invited */
#define OM_NAME_MAX       12
#define OM_SEATS_MAX      12
#define OM_PER_SATURN_MAX 4

enum { OM_RM_PLAYER, OM_RM_WATCHER, OM_RM_INVITED };
enum { OM_ST_NOT_READY, OM_ST_READY, OM_ST_PLAYING, OM_ST_LEFT, OM_ST_IDLE, OM_ST_LOADING, OM_ST_RETURNING,
       OM_ST_RECONNECTING, OM_ST_OFFLINE };
enum { OM_PH_ROOM, OM_PH_PLAYING };
enum { OM_RR_OK, OM_RR_FULL, OM_RR_TAKEN, OM_RR_BAD, OM_RR_NOT_HOST, OM_RR_BUSY, OM_RR_PRIVATE, OM_RR_NO_GAME,
       OM_RR_OTHER_VERSION, OM_RR_NO_LINK, OM_RR_WAIT, OM_RR_CLOSED };

typedef struct { uint8_t seats, min_players, per_saturn; } om_game_rules;
/* cant: it cannot start in this room as it is, and the room's news says why. conn: how its Saturn is connected (sbc.h SB_CONN_*); 0 unknown. ping: the link's round trip to its Saturn's helper,
 * ms (0 or 0xFFFF: unknown; ours is never known). peer: the link's number of it (0: us, or not told yet) */
typedef struct { char name[OM_NAME_MAX + 1]; uint8_t role, st; uint16_t seats, queue, ping; uint8_t conn, peer, cant; } om_member;
/* dmode: the input delay mode (OM_DM_*, the helper's DM_ADAPTIVE / DM_FIXED / DM_BREAKS / DM_EDGE) */
enum { OM_DM_ADAPTIVE, OM_DM_FIXED, OM_DM_BREAKS, OM_DM_EDGE, OM_DM_COUNT };
typedef struct {
    om_member m[OM_ROOM_SLOTS]; om_game_rules g; uint8_t n, host, priv, phase, dmode, dmode_def, dmode_fix; uint16_t qseq, ping_max;   /* ping_max: the host's limit in ms, 0: none;
                        * dmode_def: the game's default delay mode, 0xFF: none or not told. dmode_fix: Fixed's frames, 0: measured,
                        * OM_FIX_NONE: the helper takes no number */
} om_room;
#define OM_FIX_NONE 0xFFu

void om_room_init(om_room *r, const char *host, const om_game_rules *g, uint8_t priv);
int om_room_find(const om_room *r, const char *name);
/* the members on their way back from a game or to a new call: how many, *first the first of them (-1: none) */
int om_room_coming(const om_room *r, int *first);
uint8_t om_member_seat(const om_member *m);
uint8_t om_member_seat_count(const om_member *m);
uint8_t om_room_in_room(const om_room *r);
uint8_t om_room_players(const om_room *r);
uint8_t om_room_free_seat(const om_room *r);
int om_room_join(om_room *r, const char *name, int watch);
int om_room_take_seat(om_room *r, const char *name, uint8_t seat);
int om_room_give_up_seat(om_room *r, const char *name, uint8_t seat);
int om_room_watch(om_room *r, const char *name);
int om_room_set_ready(om_room *r, const char *name, int ready);
typedef struct { uint8_t has_game, same_version, reaches_all; } om_joiner;
int om_room_check(const om_room *r, const char *name, const om_joiner *j);
int om_room_invite(om_room *r, const char *actor, const char *name);
int om_room_decline(om_room *r, const char *name);
int om_room_to_watching(om_room *r, const char *actor, const char *name);
int om_room_move_seat(om_room *r, const char *actor, const char *name, uint8_t seat);
int om_room_remove(om_room *r, const char *actor, const char *name);
int om_room_make_host(om_room *r, const char *actor, const char *name);
int om_room_leave(om_room *r, const char *name);
const char *om_room_host(const om_room *r);
int om_room_can_start(const om_room *r, const char *actor);
int om_room_start(om_room *r, const char *actor);
int om_room_left_game(om_room *r, const char *name);
int om_room_dropped(om_room *r, const char *name);
int om_room_end(om_room *r, const char *actor);
void om_room_game_over(om_room *r);
int om_room_wait(om_room *r, const char *name);
int om_room_unwait(om_room *r, const char *name);
#endif
