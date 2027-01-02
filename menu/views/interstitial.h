/* menu/views/interstitial.h -- the start-up interstitial between the boot animation and the menu.
 * BSD-3-Clause. */
#ifndef OM_INTERSTITIAL_H
#define OM_INTERSTITIAL_H
#include <stdint.h>
#include "sgl.h"

/* before om_istl_begin, the big logo's source: BIGLOGO.BIN (biglogo.h) as read at boot into LWRAM (file, len),
 * or read_rc != 0 when that read failed (file is then ignored). */
void om_istl_set_logo(const uint8_t *file, uint32_t len, int read_rc);
int om_istl_logo(const uint8_t **tbl, uint32_t *tlen);
/* After om_bootplay: decodes the logo (scratch: the zeroed card-scan work area, zeroed again), starts the
 * boot timing (boottime.h) with this module as its hook, and shows the first frame. */
int om_istl_begin(uint8_t *scratch, uint32_t len);
/* before om_istl_begin: the way back from a game. The scene at rest under the launcher's line, at once, as its picture stood;
 * to a room it stays until om_istl_still_over, through the menu's loop (frame.c) */
void om_istl_still(const char *line, int to_room);
int om_istl_stands(void);                    /* it still does, and the loop's frames are om_istl_still_draw's */
void om_istl_still_draw(const char *wait);   /* wait: a word about a wait in the line's place ("": none) */
void om_istl_still_over(void);
void om_istl_counts(uint32_t games, uint32_t folders, uint32_t covers);
void om_istl_status(void);                   /* a chance to draw between blocking work: a frame when due (framepace.h) */
void om_istl_frame(void);                    /* a frame (one slSynch) */
/* After om_istl_begin, before the first SD step: frames until the logo and the background are fully up (FADE_IN,
 * 250 ms; at least two slSynch), so a long blocking step never holds them part-way. */
void om_istl_fade_in(void);                  /* ... and from its end to om_istl_ready, paces the loads (yield.h) */
#ifdef OMSAT_FAKECARD
void om_istl_gt_phase(int ph);               /* fake build: the boot-gap trace's phase (0x30 = after the card load) */
#endif
void om_istl_quick(void);                    /* the return to a room (onboot.h om_boot_quick): no 4 s minimum, this boot */
void om_istl_slow(uint32_t vblanks);         /* fake build (FAKESCRIPT.SLOWBOOT): hold each of steps 1-5 this long */
void om_istl_abort(void);                    /* before a fatal screen: offsets off, nothing more drawn */
/* Before the menu loop, with anim= known: lets the fade-in (and a shown loading UI's minimum time) finish. */
void om_istl_ready(uint8_t anim);
/* run once a frame while om_istl_ready waits (the art cache's prefetch); 0 = none. */
void om_istl_set_idle(void (*fn)(void));
/* The menu loop, once a frame before it draws: advances the glide and the fades, drives NBG2's ratio. */
void om_istl_menu_tick(void);
int om_istl_draw_logo(void);                 /* 1 = it drew the gliding logo (the header must not draw its own) */
enum { OM_ISTL_WORDMARK, OM_ISTL_PANELS, OM_ISTL_CONTENT };
uint16_t om_istl_in(int part);               /* 0..256; 256 once the interstitial is over */
Uint16 om_istl_take_press(Uint16 live);
/* the pad bit that launches (the mapped Play button; default PER_DGT_TA) is the one held back */
void om_istl_set_ok(Uint16 mask);
int om_istl_active(void);                    /* the interstitial still owns part of the screen (stages 0-1) */
int om_istl_menu_visible(void);
/* The V-blank handler the interstitial installs: om_v2_vblank by default, or a chain that calls it (the
 * sound task's om_audio_vblank), so the interstitial never replaces the audio handler. */
void om_istl_set_vblank_chain(void (*fn)(void));
/* Before show_theme in step 3: changes = the theme is not the built-in Saturn gradient already shown. */
void om_istl_bg_dip(int changes);
/* after show_theme, if om_istl_bg_dip dipped: the big logo is decoded again (scratch: 15,352 B, handed back
 * zeroed) and its edges re-blended with the new background. Otherwise nothing. */
void om_istl_rebind(uint8_t *scratch, uint32_t len);
int om_istl_online_begin(uint8_t *scratch, uint32_t len);
void om_istl_online_draw(const char *label, const char *line, uint32_t q12);
#endif
