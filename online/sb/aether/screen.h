/* screen.h - the panel drawn as VDP1 sprites, as the Satiator menu's own-libs build draws it (Aether's look). */

#ifndef LOBBY_SCREEN_H
#define LOBBY_SCREEN_H

#include "panel.h"

void screen_init(void);          /* resets VDP1 and VDP2 to 320x224, uploads the fonts and art, display on */
extern const panel_draw_t screen_ops;
void screen_off(void);           /* black from the next field: an empty list (both buffers erased), sprites hidden, a
                                  * black back screen, no colour offset: before a game, or VDP2 text */
/* The program calls screen_vblank() once a field (its frame clock) from now on: the status card fades in and out and
 * its dots pulse. game: this disc's title, shown on the card while it joins (NULL: none). Without this call the card
 * is drawn at once at full brightness and stands still. */
void screen_live(const char* game);
void screen_vblank(void);
/* The disc's version line (verline.h), whole forms longest first; the screens with room for one show it. NULL: none. */
void screen_version(const char* full, const char* mid);
#ifdef SB_P2LINK
void screen_bar(int percent);    /* after begin: the message card has a bar under its text (p2upd.h); -1: none */
#endif
void screen_fade_out(void);      /* the card fades to black over the next 12 fields (the game is about to boot) */
/* A Lite disc's cover (cover.h): read once from the drive, timed by the frame clock `now`, when no helper reply is
 * due; drawn in the room and the lobby. fps: the clock's rate. */
void screen_cover(uint32_t (*now)(void), uint32_t fps);
void screen_cover_use(uint32_t vram, uint16_t w, uint16_t h);    /* COVER.BIN as loaded at vram (0: none) */
uint32_t screen_cover_vram(void);
#ifdef SB_LOBBY_DISC
void screen_title(char* title, int size);    /* a disc title as the menu writes it, in place (panel_host_t.nice) */
#endif

#endif
