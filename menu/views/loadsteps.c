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

#define CARD_STEP_US    3000
#define STEP_WAIT_FRAMES     8u /* ... for at most 8 frames: then it runs anyway (a missed frame, never a stall) */
#define SCREAM_MAX_VBL  120u             /* V-blanks: the scream wait is bounded whatever the audio side reports */
#define NOTICE_VBL  60u              /* a non-fatal notice (RECENT.TXT) holds the launch for one second, as before */

static void bar_move(load_screen *scr, int32_t q12, int ease)
{
    const om_box *b = OM_BX(LD_BAR);
    int32_t width = (int32_t)(((b->x1 - b->x0) * q12) >> 12);
    if (ease) om_tween_to(&scr->bar, width, om_anim_frames(250, scr->env->anim, 0, scr->env->fps));
    else om_tween_jump(&scr->bar, width);
}

static void work_done(load_screen *scr, int32_t q12)
{
    scr->work_q12 = q12;
}

static uint32_t shown_for(const load_screen *scr) { return scr->shown_vbl ? om_v2_vblanks() - scr->shown_vbl : 0u; }

static uint32_t scream_from(const load_screen *scr)
{
    uint32_t scream = om_audio_scream_len(), from = scr->min_shown > scream ? scr->min_shown - scream : 0u;
    return from > scr->min_shown * 2u / 3u ? from : scr->min_shown * 2u / 3u;
}

void load_pace(load_screen *scr)
{
    uint32_t shown = shown_for(scr), gate[3];
    int32_t time_q12 = !scr->shown_vbl ? 0 : shown >= scr->min_shown ? OM_Q : (int32_t)((shown << 12) / scr->min_shown),
        bar_q12;
    int i;
    gate[0] = scr->min_shown / 3u;
    gate[1] = scream_from(scr);
    gate[2] = scr->min_shown;
    for (i = 0; i < 3; i++)
        if (scr->reached[i] && !scr->done[i] && scr->shown_vbl && shown >= gate[i] && (i == 0 || scr->done[i - 1]))
            scr->done[i] = 1;
    bar_q12 = scr->work_q12 < time_q12 ? scr->work_q12 : time_q12;
    if (bar_q12 != scr->bar_q12) {
        bar_move(scr, bar_q12, bar_q12 == scr->work_q12);
        scr->bar_q12 = bar_q12;
    }
}

static void load_fail(load_screen *scr, int step, const char *prefix, int rc)
{
    om_launch_abort(&scr->launcher);
    scr->failed_step = step;
    scr->state = LOAD_STOPPED;
    scr->out->rc = rc;
    om_msg_rc(scr->out->msg, sizeof scr->out->msg, prefix, om_strerror(rc), rc);
    scr->raster_frame = 1; /* the pill's text is rasterized in this frame's drawing */
}

void load_step(load_screen *scr, uint16_t t0)
{   /* the launch, one state per call, SD work within the frame's time budget */
    int rc;
    if ((scr->state == LOAD_OPEN || scr->state == LOAD_COMMIT) && frc_us_since(t0) >= CARD_END_US - CARD_STEP_US &&
        scr->waited < STEP_WAIT_FRAMES) {
        scr->waited++;                                   /* this frame has no time left for an unchunked step */
        return;
    }
    scr->waited = 0;
    switch (scr->state) {
    case LOAD_WAIT_FILM:                                     /* one SD file at a time: the background first */
        if (g_preload.phase == PRELOAD_READING) return;
        scr->state = LOAD_BEGIN;
        /* fall through */
    case LOAD_BEGIN:
        if ((rc = om_launch_begin(scr->game->path, scr->game->area, scr->game->flags, &scr->game->opts, scr->bufs,
                                  &scr->out->li)) < 0) {
            load_fail(scr, 0, "LAUNCH FAILED: DISC IMAGE PATH ", rc);
            return;
        }
        scr->reached[0] = 1;
        work_done(scr, OM_Q / 3);
        scr->state = LOAD_OPEN;
        return;
    case LOAD_OPEN:
        if ((rc = om_launch_open(&scr->launcher, scr->bufs, &scr->out->li)) < 0) {
            load_fail(scr, 1, "LAUNCH FAILED: LAUNCHER.BIN ", rc);
            return;
        }
        scr->state = LOAD_READ;
        /* fall through */
    case LOAD_READ:
        do {
            rc = om_launch_read(&scr->launcher, scr->bufs, &scr->out->li, READ_PIECE);
        } while (rc > 0 && frc_us_since(t0) + 2500 < CARD_END_US);   /* a 2 KB read starts only if it ends in time */
        if (rc < 0) {
            load_fail(scr, 1, "LAUNCH FAILED: LAUNCHER.BIN ", rc);
            return;
        }
        if (scr->launcher.inf.body_size)                         /* the bar follows the bytes read: 1/3 .. 72 % */
            work_done(scr, OM_Q / 3 + (int32_t)((uint32_t)(OM_Q * 39 / 100) * (scr->launcher.done >> 8) /
                                               ((scr->launcher.inf.body_size >> 8) + 1u)));
        if (rc > 0) return;
        scr->state = LOAD_LOADED;
        return;
    case LOAD_LOADED:                                      /* LAUNCHER.BIN in and its CRC passed */
        scr->reached[1] = 1;
        work_done(scr, OM_Q * 72 / 100);
        scr->state = scr->tool ? LOAD_COMMIT : LOAD_SCREAM;      /* a tool: no scream, no minimum time */
        return;
    case LOAD_SCREAM:
        if (!scr->done[1] || shown_for(scr) < scream_from(scr)) return;
        om_audio_event(OM_AEV_SCREAM);
        scr->scream_vbl = om_v2_vblanks();
        work_done(scr, OM_Q);
        scr->state = LOAD_SCREAMING;
        if (LOAD_DIAG) {
            char line[41], n[12];
            strcpy(line, "SCREAM HOOK AT V");
            strcat(line, om_itoa(n, (int)scr->scream_vbl));
            om_text_put(0, 2, line, 40);
        }
        return;
    case LOAD_SCREAMING:
        if (om_audio_scream_remaining() && om_v2_vblanks() - scr->scream_vbl < SCREAM_MAX_VBL) return;
        scr->reached[2] = 1;
        if (!scr->done[2]) return;                         /* pace(): not before the minimum time */
        scr->state = LOAD_COMMIT;
        return;
    case LOAD_COMMIT:
        scr->notice[0] = 0;
        if (scr->env->loaded) scr->env->loaded(scr->env->ctx, scr->notice, sizeof scr->notice);   /* RECENT.TXT */
        scr->state = scr->notice[0] ? LOAD_NOTICE : LOAD_DONE;
        scr->raster_frame = scr->notice[0] != 0;
        scr->notice_vbl = om_v2_vblanks();
        return;
    case LOAD_NOTICE:                                      /* a RECENT.TXT error shows for a second, then the launch */
        if (om_v2_vblanks() - scr->notice_vbl < NOTICE_VBL) return;
        scr->notice[0] = 0;
        scr->state = LOAD_DONE;
        return;
    default:
        return;
    }
}
