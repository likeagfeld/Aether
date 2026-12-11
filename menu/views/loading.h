/* menu/views/loading.h -- the loading screen. BSD-3-Clause. */
#ifndef OM_LOADING_H
#define OM_LOADING_H
#include <stdint.h>
#include "launch.h"
#include "uitext.h"
#include "uiview.h"

enum { OM_LOAD_HANDOFF, OM_LOAD_CANCEL, OM_LOAD_FAILED };

typedef struct {
    char title[160], meta1[200], meta2[200];
    int art;                            /* 1: the selected game's cover is the one on screen (not still loading) */
    int square;                         /* the cover's shape (art: from ART.PAK; no art: the region, as the menu) */
    const char *path;                   /* the image, relative to the card root (LIBRARY.IDX) */
    uint8_t area;
    uint32_t flags;                     /* hand-off flags (handoff.h): OM_HO_NO_IGR mirrors opts.igr */
    om_launch_opts opts;                /* the resolved loader and the per-game options (folders.c) */
    const char *label;
} om_load_game;

typedef struct {
    const om_style *sty;                /* the theme colors the menu uses */
    uint8_t anim;                       /* anim= (fades, slides) */
    uint32_t fps;                       /* 5994 or 5000 */
    void (*loaded)(void *ctx, char *msg, uint32_t cap);
    void *ctx;
} om_load_env;

typedef struct {
    int result;                         /* OM_LOAD_* */
    int rc;                             /* the failure's rc */
    char msg[64];                       /* the failure, named, with its rc (om_msg_rc) */
    om_launch_info li;                  /* li.clobbered: GAMES.DB / ART.PAK must be reloaded if the menu comes back */
    uint32_t frames, misses, bg_frames, bg_wraps, bg_held;   /* diagnostics (report, fake build) */
    uint32_t draw_us, frame_us;         /* worst frame: decode + upload + drawing, and with the SD work after it */
    uint32_t crc_misses;                /* fake build: V-blanks lost to its one CRC-32 check of the loop's wrap */
    int bg_rc;                          /* LOADBG.BIN's rc (0 = it played) */
    uint32_t bg_late, pre_vbl;          /* V-blanks the background ran late; V-blanks the preload took (0: not done) */
} om_load_out;

/* The UI slots, from the menu's pool (menu/views/folders.c alloc_slots). */
void om_loading_alloc(void (*alloc)(om_ut *t, int cap, int h));
/* the loading footer's small wordmark (om_icon_wordmark_s, uploaded once): the menu header's top line while online */
om_ut *om_loading_wordmark(void);
void om_loading_preload_begin(uint8_t *arena, uint32_t cap);
void om_loading_preload_tick(uint16_t t0, int32_t until_us);   /* reads until until_us after t0 (om_ut_frc) */
/* the static per-game panel's read-ahead: whole steps until nvbl V-blanks after the iteration began
 * at t0 (om_ut_frc) and V-blank vb0 (om_v2_vblanks) */
void om_loading_preload_tick_vb(uint16_t t0, uint32_t vb0, uint32_t nvbl);
/* Early mode reads only the file's HWRAM part. */
void om_loading_preload_early(uint8_t *arena, uint32_t cap);
void om_loading_preload_pause(void);
void om_loading_preload_drop(void);
uint32_t om_loading_preload_have(void);                        /* bytes read so far (diagnostics) */
int om_loading_preload_lw_held(void);
void om_loading_preload_lw_drop(void);
/* The VDP2 state it changed (NBG1 bitmap, zoom and palette, NBG2 rectangles) is the caller's to restore. */
void om_loading_run(const om_load_game *g, const om_launch_bufs *lb, const om_load_env *env, om_load_out *out);
#endif
