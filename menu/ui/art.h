/* menu/ui/art.h -- VDP1 art panel: hero cover / folder art / placeholder and the JP-title bitmap. BSD-3-Clause. */
#ifndef OM_ART_H
#define OM_ART_H
#include <stdint.h>
#include "browse.h"
#include "card.h"
#include "tree.h"
int om_art_init(void);
void om_art_tick(const om_card *c, const om_tree *t, const om_item *sel);
/* the view draws the art (menu/views/folders.c). The shown hero's VRAM address and texture size; tall = a
 * 128x200 cover (shown 100x156), otherwise 160x160 (shown 100x100: square art, folder art). Returns 0 when there is no
 * art (the view draws its NO ART card). */
int om_art_hero(uint32_t *tex, int *w, int *h, int *tall);
/* 1 when the hero shown is library entry idx's own art (a launch's loading screen: never another game's cover) */
int om_art_shows(uint16_t idx);
/* A launch's cover, for both loading screens (folders.c): 1 and the hero when it is the launched LIBRARY.IDX entry's own
 * cover; 0 otherwise, never another game's (2026-12-10: a room's game handed the launcher the library cursor's art) */
int om_art_launch_cover(uint16_t idx, uint32_t *tex, int *w, int *h, int *tall);
/* A room game's cover at its launch (the user's option C, 2026-12-10): when it is not shown already, it is loaded now,
 * a frame at a time (frame() between ticks, NULL: none), at most frames ticks; 1 = it shows. Shown or in the cache: no
 * read. It wants the entry through om_art_want_lib, which it leaves set. Under om_art_hold (a helper reply
 * due) it reads nothing: NO ART. */
int om_art_fetch(const om_card *c, const om_tree *t, uint16_t idx, uint16_t frames, void (*frame)(void));
int om_art_jp(uint32_t *tex, int *w, int *h);           /* the JP-title bitmap (4 bpp LUT at OM_VRAM_LUT), 0 if none */
void om_art_jp_lut(uint16_t fg, uint16_t bg);           /* RGB555 text colour and the backdrop under it */
int om_art_loading(void);                               /* a selection's art is not on screen yet (shimmer) */
uint32_t om_art_serial(void);                           /* changes whenever the shown image changes (fade-in) */
const char *om_art_message(void);
/* coordinator fix round 1, Task 15, point 2: cancel any in-flight art job and force a fresh
 * re-request of the current selection. Call this when something else may have overwritten
 * OM_LW_STAGE underneath the job (e.g. a failed LAUNCHER.BIN prepare). */
void om_art_invalidate(void);
/* a launch: the job and an unfinished upload are dropped, and the decode canvas (53,760 B, 4-aligned) is the caller's
 * scratch until the next om_art_tick; the cache's finished slots stay */
uint8_t *om_art_lend(void);
#define OM_ART_LEND_BYTES 53760u
/* Ruling M3-R52, the cover cache (art.c's header): */
int om_art_cache_claim(void);          /* after the UI pool is laid out: C2 joins if the pool's top is free (1) */
int om_art_cache_slots(void);          /* VRAM cover slots in use by the cache (4 or 5) */
uint32_t om_art_cache_hits(void);      /* selections shown straight from the cache */
void om_art_theme_changed(void);       /* the tiles follow the theme: re-drawn */
/* Aether Online (ONLINE.BIN writes these, the menu's own art job does the work):
 * om_art_want_lib: LIBRARY.IDX entry + 1 whose cover om_art_tick loads and om_art_hero shows in place of the library's
 *   selection (same cache, rest and upload as a library cover); 0 = the library's selection again. An entry past the
 *   library shows no art. No prefetch while set.
 * om_art_hold: 1 = no SD command from art this frame (no job start, read step, cancel or prefetch: the link is waiting
 *   for a reply on its polled UART); a started VRAM upload still steps. Set it every frame (0 when quiet). */
extern uint16_t om_art_want_lib;
extern uint8_t om_art_hold;
/* om_art_want_near: while om_art_want_lib is set, the two covers next to it (LIBRARY.IDX entry + 1, 0 none) that the
 *   idle frames prefetch in place of the library's items (the Lobby's and Rooms' rows above and below the selection). */
extern uint16_t om_art_want_near[2];
/* a game's cover if the cache holds it (no load from here: the room lists' thumbnails, ondraw.c): its VRAM address,
 * tall = 128x200 (else 160x160); 0 when not cached */
int om_art_thumb(uint16_t idx, uint32_t *tex, int *tall);
/* Idle frames (the cursor at rest, nothing loading): prefetch cur, +1, -1, +2, -2 of the view's items. */
void om_art_prefetch(const om_card *c, const om_tree *t, const om_item *items, uint16_t n, uint16_t cur);
#endif
