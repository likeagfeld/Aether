/* menu/views/loadsteps.c -- the launch behind the loading screen, one state a frame, and how far the checklist and
 * the bar show it. BSD-3-Clause. */
#include "loadscreen.h"
#include <string.h>
#include "audio.h"
#include "layout.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "preload.h"
#include "text.h"
#include "vdp2theme.h"

#define CARD_STEP_US     3000                           /* a step that cannot be cut up */
#define STEP_WAIT_FRAMES 8u                             /* it waits for time that long, then runs: never a stall */
#define SCREAM_MAX_VBL   120u                           /* whatever the audio side says */
#define NOTICE_VBL       60u                            /* a RECENT.TXT error holds the launch for a second */

enum { STEP_DISC, STEP_LAUNCHER, STEP_START };          /* the checklist's */

/* --- what is shown of it: no faster than the screen's minimum time --- */
static uint32_t shown_for(const load_screen *scr) { return scr->shown_vbl ? om_v2_vblanks() - scr->shown_vbl : 0u; }

static uint32_t scream_from(const load_screen *scr)
{   /* so that it ends with the minimum time, but in its last third */
    uint32_t scream = om_audio_scream_len(), from = scr->min_shown > scream ? scr->min_shown - scream : 0u;
    uint32_t last_third = scr->min_shown * 2u / 3u;
    return from > last_third ? from : last_third;
}

static void bar_move(load_screen *scr, int32_t q12, int ease)
{
    const om_box *b = OM_BX(LD_BAR);
    int32_t width = (int32_t)(((b->x1 - b->x0) * q12) >> 12);
    if (ease) om_tween_to(&scr->bar, width, om_anim_frames(250, scr->env->anim, 0, scr->env->fps));
    else om_tween_jump(&scr->bar, width);
}

static void steps_tick_off(load_screen *scr, uint32_t shown)
{   /* a step is shown as done when it is, the one before it is, and its share of the time is up */
    const uint32_t from[3] = { scr->min_shown / 3u, scream_from(scr), scr->min_shown };
    int i;
    if (!scr->shown_vbl) return;
    for (i = 0; i < 3; i++)
        if (scr->reached[i] && shown >= from[i] && (i == 0 || scr->done[i - 1])) scr->done[i] = 1;
}

void load_pace(load_screen *scr)
{
    uint32_t shown = shown_for(scr);
    int32_t time = shown >= scr->min_shown ? OM_Q : (int32_t)((shown << 12) / scr->min_shown);
    int32_t bar = scr->work_q12 < time ? scr->work_q12 : time;
    steps_tick_off(scr, shown);
    if (bar == scr->bar_q12) return;
    bar_move(scr, bar, bar == scr->work_q12);           /* creeping with the time, or a jump of the work eased */
    scr->bar_q12 = bar;
}

/* --- the launch --- */
static void load_fail(load_screen *scr, int step, const char *prefix, int rc)
{
    om_launch_abort(&scr->launcher);
    scr->failed_step = step;
    scr->state = LOAD_STOPPED;
    scr->out->rc = rc;
    om_msg_rc(scr->out->msg, sizeof scr->out->msg, prefix, om_strerror(rc), rc);
    scr->raster_frame = 1;
}

static void begin_launch(load_screen *scr)
{
    const om_load_game *game = scr->game;
    int rc = om_launch_begin(game->path, game->area, game->flags, &game->opts, scr->bufs, &scr->out->li);
    if (rc < 0) { load_fail(scr, STEP_DISC, "LAUNCH FAILED: DISC IMAGE PATH ", rc); return; }
    scr->reached[STEP_DISC] = 1;
    scr->work_q12 = OM_Q / 3;
    scr->state = LOAD_OPEN;
}

static void read_launcher(load_screen *scr, uint16_t t0)
{
    uint32_t pieces;
    int rc;
    do {
        rc = om_launch_read(&scr->launcher, scr->bufs, &scr->out->li, READ_PIECE);
    } while (rc > 0 && frc_us_since(t0) + 2500 < CARD_END_US);   /* a piece starts only if it ends in time */
    if (rc < 0) { load_fail(scr, STEP_LAUNCHER, "LAUNCH FAILED: LAUNCHER.BIN ", rc); return; }
    pieces = (scr->launcher.inf.body_size >> 8) + 1u;      /* in 256 B: 32 bits hold the product */
    if (scr->launcher.inf.body_size)                    /* the bar follows the bytes: 1/3 .. 72 % */
        scr->work_q12 = OM_Q / 3 + (int32_t)((uint32_t)(OM_Q * 39 / 100) * (scr->launcher.done >> 8) / pieces);
    if (rc == 0) scr->state = LOAD_LOADED;
}

static void begin_scream(load_screen *scr)
{
    if (!scr->done[STEP_LAUNCHER] || shown_for(scr) < scream_from(scr)) return;
    om_audio_event(OM_AEV_SCREAM);
    scr->scream_vbl = om_v2_vblanks();
    scr->work_q12 = OM_Q;
    scr->state = LOAD_SCREAMING;
    if (LOAD_DIAG) {
        char line[41], n[12];
        strcpy(line, "SCREAM HOOK AT V");
        strcat(line, om_itoa(n, (int)scr->scream_vbl));
        om_text_put(0, 2, line, 40);
    }
}

static void commit(load_screen *scr)
{   /* RECENT.TXT; from here there is no cancel */
    scr->notice[0] = 0;
    if (scr->env->loaded) scr->env->loaded(scr->env->ctx, scr->notice, sizeof scr->notice);
    scr->raster_frame = scr->notice[0] != 0;
    scr->state = scr->notice[0] ? LOAD_NOTICE : LOAD_DONE;
    scr->notice_vbl = om_v2_vblanks();
}

static int must_wait(load_screen *scr, uint16_t t0)
{   /* this frame has no time left for a step that cannot be cut up */
    int whole = scr->state == LOAD_OPEN || scr->state == LOAD_COMMIT;
    if (whole && frc_us_since(t0) >= CARD_END_US - CARD_STEP_US && scr->waited < STEP_WAIT_FRAMES) {
        scr->waited++;
        return 1;
    }
    scr->waited = 0;
    return 0;
}

void load_step(load_screen *scr, uint16_t t0)
{
    int rc;
    if (must_wait(scr, t0)) return;
    switch (scr->state) {
    case LOAD_WAIT_FILM:                                /* one file open at a time: the film's first */
        if (g_preload.phase == PRELOAD_READING) return;
        /* fall through */
    case LOAD_BEGIN: begin_launch(scr); return;
    case LOAD_OPEN:
        rc = om_launch_open(&scr->launcher, scr->bufs, &scr->out->li);
        if (rc < 0) { load_fail(scr, STEP_LAUNCHER, "LAUNCH FAILED: LAUNCHER.BIN ", rc); return; }
        scr->state = LOAD_READ;
        /* fall through */
    case LOAD_READ: read_launcher(scr, t0); return;
    case LOAD_LOADED:                                   /* its CRC passed; a tool screams not */
        scr->reached[STEP_LAUNCHER] = 1;
        scr->work_q12 = OM_Q * 72 / 100;
        scr->state = scr->tool ? LOAD_COMMIT : LOAD_SCREAM;
        return;
    case LOAD_SCREAM: begin_scream(scr); return;
    case LOAD_SCREAMING:
        if (om_audio_scream_remaining() && om_v2_vblanks() - scr->scream_vbl < SCREAM_MAX_VBL) return;
        scr->reached[STEP_START] = 1;
        if (scr->done[STEP_START]) scr->state = LOAD_COMMIT;
        return;
    case LOAD_COMMIT: commit(scr); return;
    case LOAD_NOTICE:
        if (om_v2_vblanks() - scr->notice_vbl < NOTICE_VBL) return;
        scr->notice[0] = 0;
        scr->state = LOAD_DONE;
        return;
    default: return;
    }
}
