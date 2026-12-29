/* menu/views/loadscreen.h -- what the parts of the loading screen share; loading.c runs it. BSD-3-Clause. */
#ifndef OM_LOADSCREEN_H
#define OM_LOADSCREEN_H
#include <stdint.h>
#include "anim.h"
#include "boottime.h"
#include "loading.h"

#ifdef OMSAT_FAKECARD
#define LOAD_DIAG om_boot_diag()                        /* `fakecard --diag`: the frame counter and the steps on NBG0 */
#else
#define LOAD_DIAG 0
#endif

/* from LOAD_COMMIT on the launch is committed: no cancel */
enum { LOAD_WAIT_FILM, LOAD_BEGIN, LOAD_OPEN, LOAD_READ, LOAD_LOADED, LOAD_SCREAM, LOAD_SCREAMING, LOAD_COMMIT,
       LOAD_NOTICE, LOAD_DONE, LOAD_STOPPED };
typedef struct {
    const om_load_game *game;
    const om_launch_bufs *bufs;
    const om_load_env *env;
    om_load_out *out;
    om_launch_ld launcher;                              /* LAUNCHER.BIN's read */
    int state;                                          /* LOAD_* */
    int done[3], reached[3];                            /* the checklist: shown as done (load_pace), really done */
    int failed_step, title_lines, leaving, marquee, miss_state, prev_state, crc_frame;
    int raster_frame;                                   /* this frame rasterises a message: the film's work waits */
    int tool;                                           /* a tool's hand-off: no scream, checklist or minimum time */
    uint32_t waited;                                    /* frames an unchunked step has waited for time */
    uint32_t last_vbl, scream_vbl, notice_vbl, film_notice, marquee_frames;
    uint32_t shown_vbl, min_shown;                      /* fully up since (0: not yet), and the minimum time */
    uint32_t fade_vbl;                                  /* the fade-up began: the first visible frame */
    int32_t work_q12, bar_q12;                          /* the bar's target from the work done, and as last set */
    om_tween cover_in, text_in, bar;
    char notice[64];
    uint16_t txt, dim, faint, acc, acc2, err;
} load_screen;

/* loadsteps.c: the launch, and what the checklist and the bar say of it */
#define CARD_END_US 9000                                /* a frame's card work ends by then */
void load_step(load_screen *scr, uint16_t t0);          /* one state of the launch, within the frame's time */
void load_pace(load_screen *scr);

/* loaddraw.c */
void load_papers(void);                                 /* the background's colour under each text, once it is there */
void load_texts_lost(void);                             /* the texts' VRAM was another owner's */
void load_texts(load_screen *scr);                      /* every text rasterised, while black */
void load_shadow(const load_screen *scr);               /* the panels off NBG2, the cover's shadow on it */
void load_reflection(const om_load_game *game);         /* built while black; its colour calculation on */
void load_reflection_off(void);
void load_draw_cover(load_screen *scr);
void load_draw_text(load_screen *scr);
#endif
