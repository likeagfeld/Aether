/* menu/src/onsess.h -- Aether Online. BSD-3-Clause. */
#ifndef OM_ONSESS_H
#define OM_ONSESS_H
#include <stdint.h>

#define OM_RECONNECT_TRIES 5
enum { OM_SS_OFF, OM_SS_CONNECTING, OM_SS_ONLINE, OM_SS_RECONNECTING };
enum { OM_LK_NORMAL, OM_LK_CLASSIC, OM_LK_ROOM };
typedef struct { uint8_t st, tries, in_room; } om_sess;

void om_sess_init(om_sess *s);
void om_sess_connect(om_sess *s);
void om_sess_connected(om_sess *s);
void om_sess_failed(om_sess *s);
void om_sess_link_lost(om_sess *s);
void om_sess_disconnect(om_sess *s);
int om_sess_needs_disconnect(const om_sess *s, uint8_t kind);
int om_name_valid(const char *name);
int om_sess_can_rename(const om_sess *s);
#endif
