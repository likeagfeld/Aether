/* menu/views/ondraw.h -- Aether Online's screens drawn (in ONLINE.BIN, never in the menu): every om_onui screen and
 * dialog at 320x224 after the canvas boards (gen.py / gen_flows.py / gen_help.py at 3x), in Aether's look: the menu's
 * header (logo, wordmark, clock) stays, the rest below its hairline is this view's -- a body shaded like the theme's
 * background, the crumb, the screen, the dialog or the help bubble, and the button bar from onhint. Text textures live
 * in VDP1 VRAM's saver range (omlayout.h OM_VRAM_SAVER, the popups' too: the menu holds its saver off and opens no
 * popup while an Online screen shows), in front of every band the menu draws (Z 141..128, uiview.h). BSD-3-Clause. */
#ifndef OM_ONDRAW_H
#define OM_ONDRAW_H
#include <stdint.h>
#include "onui.h"
#include "uiview.h"

/* what the link knows about the lobby (onnet.c fills it: the fake script, or the helper's STATE / ROOMS) */
enum { OM_ODR_PLAYING = 1, OM_ODR_PRIVATE = 2 };
/* handle: the link's; ping: its host's, ms (0 or 0xFFFF: unknown); lib: its game's LIBRARY.IDX entry + 1 (0: not on
 * this card, or not known yet), whose cover the row shows when the art cache holds it (ondraw.c thumb) */
typedef struct { const char *host, *game; uint8_t n, flags, handle; uint16_t ping, lib; uint8_t seats, taken; } om_odroom;
/* host: the link's; seats, taken: its game's seats and those in use (A on it: what Play does) */
enum { OM_ODP_LOBBY, OM_ODP_ROOM, OM_ODP_PLAYING };
/* where: in the lobby, in a room ("In <what>", e.g. "RUDGER's room . Bomberman"), playing ("Playing <what>") */
typedef struct { const char *name; uint8_t where, idx; const char *what; uint16_t ping; } om_odpeer;   /* idx: sbc's; name: the link's */
#define OM_OD_ROOMS 8
#define OM_OD_PEERS 12                      /* the helper may know more: the first 12 */
typedef struct {
    om_odroom r[OM_OD_ROOMS];
    om_odpeer p[OM_OD_PEERS];
    uint8_t nr, np;
    uint16_t online;                        /* players online (the chip's n) */
    const char *game;                       /* the game of the room we are in (NULL: unknown) */
    uint16_t bps, rtt;                      /* Connection test: the modem's link (bps), the helper's answer (frames) */
    uint8_t room_ok;                        /* Change game's list is in the library (OM_ON_F_ROOM): no room under it */
} om_odlobby;

/* the rows Up / Down move over on the screen showing (0: none) */
uint8_t om_ondraw_rows(const om_onui *u, const om_odlobby *l);
/* the Lobby's first player row (Right jumps to it, Left back to the rooms) */
uint8_t om_ondraw_lobby_players(const om_odlobby *l);
/* what the highlighted row is (u->hl), from the screen showing and its lists: before each press and draw */
void om_ondraw_hl(om_onui *u, const om_odlobby *l);
/* once a frame while an Online screen or dialog shows; frame: the menu's frame counter (a gap: the textures, which a
 * popup, the saver or the loading screen may have overwritten, are made again) */
void om_ondraw(const om_onui *u, const om_odlobby *l, const om_style *s, uint16_t vis, uint32_t frame);
/* hardware test: the modem step's failure code (onnet.c sets it), shown after "No modem found"; "" none */
extern char om_ondraw_why[40];
#endif
