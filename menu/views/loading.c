/* menu/views/loading.c -- see loading.h: the loading screen's frame, from its set-up while black to the hand-off.
 * BSD-3-Clause. */
#include "loading.h"
#include <string.h>
#include "sgl.h"
#include "art.h"
#include "fade.h"
#include "loadfilm.h"
#include "loadscreen.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "pad.h"
#include "preload.h"
#include "text.h"
#include "v1.h"
#include "vdp2theme.h"

#define LOAD_FADE_MASK   (NBG1ON | NBG2ON | SPRON | BACKON) /* NBG0 is left alone: the fake build's counters stay up */
#define LOAD_FADE_MS     250u
#define CARD_END_IDLE_US  12500 /* the preload's end while the loop stands still (a step starts only if it fits) */
#define FILM_NOTICE_FRAMES   180u             /* a background notice replaces the cancel hint for three seconds */
#define MIN_SHOWN_NTSC 240u
#define MIN_SHOWN_PAL  200u             /* the final fade; the dots pace to it, the scream ends it */

static uint32_t s_mark_max[4]; /* fake build: the worst time to the end of upload / decode / cover / text, us */

static void frame_mark(const load_screen *scr, int i, uint16_t t0)
{
    uint32_t us;
    if (!LOAD_DIAG || scr->crc_frame) return;
    us = (uint32_t)frc_us_since(t0);
    if (us > s_mark_max[i]) s_mark_max[i] = us;
}

static void diag_lines(const load_screen *scr)
{
    char line[41], n[12];
    if (!LOAD_DIAG) return;
    strcpy(line, "LD F");
    strcat(line, om_itoa(n, (int)g_film.play.frame));
    strcat(line, " V");
    strcat(line, om_itoa(n, (int)om_v2_vblanks()));
    strcat(line, " M");
    strcat(line, om_itoa(n, (int)scr->out->misses));
    if (scr->out->misses) {
        strcat(line, "@S");
        strcat(line, om_itoa(n, scr->miss_state));
    }
    strcat(line, " L");
    strcat(line, om_itoa(n, (int)g_film.loops));
    strcat(line, " C");
    strcat(line, om_itoa(n, (int)(scr->out->draw_us / 100u)));
    strcat(line, "/");
    strcat(line, om_itoa(n, (int)(scr->out->frame_us / 100u)));
    strcat(line, " S");
    strcat(line, om_itoa(n, scr->state));
    if (g_film.loops && !g_film.rc)                          /* frame 0's CRC-32 checked on the first wrap */
        strcat(line, " CRC OK");
    om_text_put(0, 0, line, 40);
    strcpy(line, "LBG ");
    strcat(line, om_itoa(n, (int)g_preload.got));
    strcat(line, " B");
    strcat(line, om_itoa(n, (int)g_preload.took_vbl));
    strcat(line, " RC");
    strcat(line, om_itoa(n, g_film.rc));
    strcat(line, " H");
    strcat(line, om_itoa(n, (int)g_film.frames_held));
    strcat(line, " K"); /* one frame's DMA, timed blocking; worst staging DMA; decode */
    strcat(line, om_itoa(n, (int)(g_film.send_alone_us / 100u)));
    strcat(line, " G");
    strcat(line, om_itoa(n, (int)(g_film.stage_us_max / 100u)));
    strcat(line, " D");
    strcat(line, om_itoa(n, (int)(g_film.decode_us_max / 100u)));
    strcat(line, " S");                                  /* decodes split over V-blanks, V-blanks late */
    strcat(line, om_itoa(n, (int)g_film.decodes_split));
    strcat(line, "/");
    strcat(line, om_itoa(n, (int)g_film.vblanks_late));
    om_text_put(0, 1, line, 40);
    if (scr->state < LOAD_SCREAMING) { /* V-blanks since the launch (A): fade-up, up, first flip */
        strcpy(line, "T VIS");
        strcat(line, om_itoa(n, (int)(scr->fade_vbl - g_preload.began_vbl)));
        strcat(line, " UP");
        strcat(line, om_itoa(n, scr->shown_vbl ? (int)(scr->shown_vbl - g_preload.began_vbl) : -1));
        strcat(line, " ANIM");
        strcat(line, om_itoa(n, g_film.first_flip_vbl ? (int)(g_film.first_flip_vbl - g_preload.began_vbl) : -1));
        strcat(line, " F");
        strcat(line, om_itoa(n, (int)g_film.frames_shown));
        strcat(line, " PRE");                            /* KB the panel's early read brought in */
        strcat(line, om_itoa(n, (int)(g_preload.early_bytes / 1024u)));
        strcat(line, " W");                              /* LW bytes found overwritten (rewinds) */
        strcat(line, om_itoa(n, (int)g_preload.lwram_lost));
        om_text_put(0, 2, line, 40);
    }
}

static void load_frame(void *ctx)
{
    load_screen *scr = (load_screen *)ctx;
    uint16_t t0 = om_ut_frc();
    uint32_t vblank = om_v2_vblanks();
    Uint16 pressed, held;
    if (scr->last_vbl && vblank - scr->last_vbl > 1u) {
        if (scr->crc_frame) /* the fake build's one-off CRC-32 of the wrap: counted apart */
            scr->out->crc_misses += vblank - scr->last_vbl - 1u;
        else {
            if (!scr->out->misses) scr->miss_state = scr->prev_state;      /* the state the slow frame was in */
            scr->out->misses += vblank - scr->last_vbl - 1u;
        }
    }
    scr->crc_frame = 0;
    scr->prev_state = scr->leaving ? 100 + scr->state : scr->state;
    scr->last_vbl = vblank;
    scr->out->frames++;
    if (film_try_start()) load_papers();
    if (LOAD_DIAG && g_film.started && !g_film.loops && g_film.phase == FILM_DECODE && om_lbg_next(&g_film.play,
                                                                      &g_film.file) == 0u)
        scr->crc_frame = 1;                                /* this frame checks the wrap's CRC-32 (~10 ms, fake only) */
    film_flip_step();                                      /* first: a finished frame is flipped to at its V-blank */
    frame_mark(scr, 0, t0);
    pressed = om_pad_poll();
    held = om_pad_held();
    if (!scr->leaving) {
        if (scr->state == LOAD_STOPPED) {
            if (pressed || om_pad_soft_reset(held)) { /* any press, the cancel combination too: the rc stays named */
                scr->out->result = OM_LOAD_FAILED;
                scr->leaving = 1;
            }
        } else if (scr->state < LOAD_COMMIT && om_pad_soft_reset(held)) {   /* A+B+C+Start: cancel, any time before the
                                                                        * fade-out that precedes the hand-off */
            om_launch_abort(&scr->launcher);
            if (g_preload.phase == PRELOAD_READING) preload_fail(OM_E_FIELD);
            scr->out->result = OM_LOAD_CANCEL;
            scr->leaving = 1;
        } else if (scr->state == LOAD_DONE) {
            scr->out->result = OM_LOAD_HANDOFF;
            scr->leaving = 1;
        }
    }
    /* the SD work next, so the launch is never starved by the background: the preload (one file open at a time),
     * then the launch; a step completed now shows from the next frame */
    if (g_preload.phase == PRELOAD_READING) /* the loop waits for its bytes: more of the frame for them */
        preload_step(film_busy() ? CARD_END_US : CARD_END_IDLE_US, t0);
    else if (!scr->leaving && scr->state != LOAD_STOPPED && scr->state != LOAD_DONE)
        load_step(scr, t0);
    /* LW's copy for LAUNCHER.BIN (om_lbp) */
    if (g_preload.phase == PRELOAD_DONE && !scr->leaving) preload_copy_step(CARD_END_US, t0);
    if (scr->state != LOAD_STOPPED) load_pace(scr);
    frame_mark(scr, 1, t0);
    if (!scr->raster_frame)
        film_work(LOAD_DIAG && g_film.loops == 0u, t0);      /* stage, decode, transfer (fake: the wrap's CRC) */
    scr->raster_frame = 0;
    if (g_film.rc && !scr->film_notice) scr->film_notice = FILM_NOTICE_FRAMES;   /* before or after the loop starts */
    om_tween_step(&scr->cover_in);
    om_tween_step(&scr->text_in);
    om_tween_step(&scr->bar);
    scr->marquee_frames++;
    if (scr->film_notice > 1u) scr->film_notice--;
    {
        uint16_t drawing_from = om_ut_frc();
        om_v1_begin();
        om_v1_set_safe(&g_om_safe);                      /* the loading screen follows the Safe area */
        om_v2_set_safe(&g_om_safe);
        load_draw_cover(scr);
        frame_mark(scr, 2, t0);
        load_draw_text(scr);
        om_v1_set_safe(NULL);
        om_v2_set_safe(NULL);
        frame_mark(scr, 3, t0);
        if ((uint32_t)frc_us_since(drawing_from) > scr->out->draw_us && !scr->crc_frame)
            scr->out->draw_us = (uint32_t)frc_us_since(drawing_from);
    }
    {
        uint32_t us = (uint32_t)frc_us_since(t0);
        if (us > scr->out->frame_us && !scr->crc_frame) scr->out->frame_us = us;
    }
    diag_lines(scr);
}

void om_loading_run(const om_load_game *game, const om_launch_bufs *bufs, const om_load_env *env, om_load_out *out)
{
    static load_screen scr;
    int i;
    memset(&scr, 0, sizeof scr);
    memset(out, 0, sizeof *out);
    memset(&g_film, 0, sizeof g_film);
    memset(s_mark_max, 0, sizeof s_mark_max);
    scr.game = game; scr.bufs = bufs; scr.env = env; scr.out = out;
    scr.launcher.fd = -1;
    scr.failed_step = -1;
    scr.state = LOAD_WAIT_FILM;
    scr.tool = game->label != NULL;
    scr.marquee = env->anim != OM_ANIM_OFF;
    scr.txt = env->sty->txt;
    scr.acc = env->sty->acc;
    scr.acc2 = env->sty->acc2;
    scr.err = env->sty->err;
    if (LOAD_DIAG)                                      /* the menu's own diagnostic rows */
        for (i = 24; i < 28; i++) om_text_put(0, i, "", 40);
    load_texts_lost();
    {
        uint32_t v0 = om_v2_vblanks();
        while (g_preload.phase == PRELOAD_READING && om_v2_vblanks() - v0 < 120u) {
            preload_step(15000, om_ut_frc());
            if (film_try_start()) load_papers();
            if (g_film.started || g_film.dead) break;
        }
    }
    om_tween_jump(&scr.cover_in, OM_Q);
    load_shadow(&scr);
    film_try_start();
    if (!g_film.started) film_none();
    load_papers();
    load_texts(&scr);
    load_reflection(game);
    om_tween_run(&scr.cover_in, 0, OM_Q, om_anim_frames(300, env->anim, 0, env->fps));
    om_tween_run(&scr.text_in, 0, 256, om_anim_frames(200, env->anim, 0, env->fps));
    om_tween_jump(&scr.bar, 0);
    scr.min_shown = env->fps == 5000u ? MIN_SHOWN_PAL : MIN_SHOWN_NTSC;
    scr.work_q12 = OM_Q / 20;                           /* a sliver: the screen is up, nothing done yet */
    {
        uint32_t v0 = om_v2_vblanks();
        while (g_film.started && !g_film.dead && g_preload.phase == PRELOAD_READING && !film_entry_read() &&
               om_v2_vblanks() - v0 < 60u)
            preload_step(15000, om_ut_frc());
        film_first_frame();
    }
    om_v1_begin();
    slSynch();                                           /* the setup ended mid-frame: start the loop on a V-blank */
    scr.fade_vbl = om_v2_vblanks();
    om_fade_in(LOAD_FADE_MASK, LOAD_FADE_MS, env->anim, load_frame, &scr);
    scr.shown_vbl = om_v2_vblanks();                          /* fully faded up: the minimum time starts */
    if (!scr.shown_vbl) scr.shown_vbl = 1;
    while (!scr.leaving) {
        load_frame(&scr);
        slSynch();
    }
    if (out->result != OM_LOAD_HANDOFF)                  /* a hand-off keeps the eye up: LAUNCHER.BIN continues it */
        om_fade_out(LOAD_FADE_MASK, LOAD_FADE_MS, env->anim, load_frame, &scr);
    out->bg_frames = g_film.frames_shown;
    out->bg_wraps = g_film.loops;
    out->bg_held = g_film.frames_held;
    out->bg_rc = g_film.rc;
    out->bg_late = g_film.vblanks_late;
    out->pre_vbl = g_preload.phase == PRELOAD_DONE ? g_preload.took_vbl : 0;
    if (g_preload.phase == PRELOAD_READING) preload_fail(OM_E_FIELD);          /* never leave the file open */
    if (LOAD_DIAG)                                      /* the menu's header shows again: its rows are cleared */
        for (i = 0; i < 3; i++) om_text_put(0, i, "", 40);
    slZoomNbg1(toFIXED(1.0), toFIXED(1.0));              /* the menu's NBG1 is 1:1 */
    load_reflection_off(); /* sprite color calculation off: the menu's VDP2 state */
    if (film_bitmaps_end() != OM_OK && out->result != OM_LOAD_CANCEL) {   /* level 0 still writing: */
        out->result = OM_LOAD_FAILED;                    /* never hand off over it */
        out->rc = OM_LBG_E_DMA;
        om_msg_rc(out->msg, sizeof out->msg, "LAUNCH STOPPED: BACKGROUND ", om_strerror(OM_LBG_E_DMA), OM_LBG_E_DMA);
    }
    if (out->result == OM_LOAD_HANDOFF) preload_publish();   /* the file for LAUNCHER.BIN (loadbg.h om_lbp), or none */
}
