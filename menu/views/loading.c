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

#define LOAD_FADE_MASK     (NBG1ON | NBG2ON | SPRON | BACKON)   /* NBG0 stays: the fake build's counters */
#define LOAD_FADE_MS       250u
#define CARD_END_IDLE_US   12500                        /* the read-ahead's, while the film waits for its bytes */
#define FILM_NOTICE_FRAMES 180u                         /* a film's error stands in the cancel hint's place */
#define MIN_SHOWN_NTSC     240u
#define MIN_SHOWN_PAL      200u

/* --- `fakecard --diag`: three lines on NBG0 --- */
static void add(char *line, const char *name, int v)
{
    char n[12];
    strcat(strcat(line, name), om_itoa(n, v));
}

static void diag_lines(const load_screen *scr)
{
    char line[41];
    int from = (int)g_preload.began_vbl;
    if (!LOAD_DIAG) return;
    line[0] = 0;                                        /* the film's frame, V-blanks, misses, loops, costs, state */
    add(line, "LD F", (int)g_film.play.frame);
    add(line, " V", (int)om_v2_vblanks());
    add(line, " M", (int)scr->out->misses);
    if (scr->out->misses) add(line, "@S", scr->miss_state);
    add(line, " L", (int)g_film.loops);
    add(line, " C", (int)(scr->out->draw_us / 100u));
    add(line, "/", (int)(scr->out->frame_us / 100u));
    add(line, " S", scr->state);
    if (g_film.loops && !g_film.rc) strcat(line, " CRC OK");
    om_text_put(0, 0, line, 40);
    line[0] = 0;                                        /* bytes, V-blanks, rc, held; send, stage, decode; late */
    add(line, "LBG ", (int)g_preload.got);
    add(line, " B", (int)g_preload.took_vbl);
    add(line, " RC", g_film.rc);
    add(line, " H", (int)g_film.frames_held);
    add(line, " K", (int)(g_film.send_alone_us / 100u));
    add(line, " G", (int)(g_film.stage_us_max / 100u));
    add(line, " D", (int)(g_film.decode_us_max / 100u));
    add(line, " S", (int)g_film.decodes_split);
    add(line, "/", (int)g_film.vblanks_late);
    om_text_put(0, 1, line, 40);
    if (scr->state >= LOAD_SCREAMING) return;
    line[0] = 0;                                        /* since the launch: visible, up, the first flip */
    add(line, "T VIS", (int)scr->fade_vbl - from);
    add(line, " UP", scr->shown_vbl ? (int)scr->shown_vbl - from : -1);
    add(line, " ANIM", g_film.first_flip_vbl ? (int)g_film.first_flip_vbl - from : -1);
    add(line, " F", (int)g_film.frames_shown);
    add(line, " PRE", (int)(g_preload.early_bytes / 1024u));
    add(line, " W", (int)g_preload.lwram_lost);
    om_text_put(0, 2, line, 40);
}

/* --- a frame --- */
static void count_misses(load_screen *scr)
{
    uint32_t now = om_v2_vblanks(), missed = scr->last_vbl && now - scr->last_vbl > 1u ? now - scr->last_vbl - 1u : 0u;
    if (missed && scr->crc_frame) scr->out->crc_misses += missed;   /* the fake build's one long check, apart */
    else if (missed) {
        if (!scr->out->misses) scr->miss_state = scr->prev_state;
        scr->out->misses += missed;
    }
    scr->crc_frame = 0;
    scr->prev_state = scr->leaving ? 100 + scr->state : scr->state;
    scr->last_vbl = now;
    scr->out->frames++;
}

static void leave(load_screen *scr, int result)
{
    scr->out->result = result;
    scr->leaving = 1;
}

static void buttons(load_screen *scr)
{
    Uint16 pressed = om_pad_poll();
    int cancel = om_pad_soft_reset(om_pad_held());      /* A+B+C+Start */
    if (scr->leaving) return;
    if (scr->state == LOAD_STOPPED) {
        if (pressed || cancel) leave(scr, OM_LOAD_FAILED);
    } else if (scr->state < LOAD_COMMIT && cancel) {
        om_launch_abort(&scr->launcher);
        if (g_preload.phase == PRELOAD_READING) preload_fail(OM_E_FIELD);
        leave(scr, OM_LOAD_CANCEL);
    } else if (scr->state == LOAD_DONE)
        leave(scr, OM_LOAD_HANDOFF);
}

static void card_work(load_screen *scr, uint16_t t0)
{   /* before the film's, so the film never starves the launch */
    if (g_preload.phase == PRELOAD_READING) preload_step(film_busy() ? CARD_END_US : CARD_END_IDLE_US, t0);
    else if (!scr->leaving && scr->state != LOAD_STOPPED && scr->state != LOAD_DONE) load_step(scr, t0);
    if (g_preload.phase == PRELOAD_DONE && !scr->leaving) preload_copy_step(CARD_END_US, t0);
}

static void step_motion(load_screen *scr)
{
    if (g_film.rc && !scr->film_notice) scr->film_notice = FILM_NOTICE_FRAMES;
    if (scr->film_notice > 1u) scr->film_notice--;      /* at 1 it has been shown */
    om_tween_step(&scr->cover_in);
    om_tween_step(&scr->text_in);
    om_tween_step(&scr->bar);
    scr->marquee_frames++;
}

static void draw(load_screen *scr)
{
    uint16_t frc = om_ut_frc();
    uint32_t us;
    om_v1_begin();
    om_v1_set_safe(&g_om_safe);
    om_v2_set_safe(&g_om_safe);
    load_draw_cover(scr);
    load_draw_text(scr);
    om_v1_set_safe(NULL);
    om_v2_set_safe(NULL);
    us = (uint32_t)frc_us_since(frc);
    if (us > scr->out->draw_us && !scr->crc_frame) scr->out->draw_us = us;
}

static int film_will_check(void)
{   /* the fake build checks the first loop's CRC-32, some 10 ms, in this frame */
    return LOAD_DIAG && g_film.started && !g_film.loops && g_film.phase == FILM_DECODE &&
           om_lbg_next(&g_film.play, &g_film.file) == 0u;
}

static void load_frame(void *ctx)
{
    load_screen *scr = (load_screen *)ctx;
    uint16_t t0 = om_ut_frc();
    uint32_t us;
    count_misses(scr);
    if (film_try_start()) load_papers();
    scr->crc_frame = film_will_check();
    film_flip_step();                                   /* early: right after the V-blank */
    buttons(scr);
    card_work(scr, t0);
    if (scr->state != LOAD_STOPPED) load_pace(scr);
    if (!scr->raster_frame) film_work(LOAD_DIAG && g_film.loops == 0u, t0);
    scr->raster_frame = 0;
    step_motion(scr);
    draw(scr);
    us = (uint32_t)frc_us_since(t0);
    if (us > scr->out->frame_us && !scr->crc_frame) scr->out->frame_us = us;
    diag_lines(scr);
}

/* --- in and out --- */
static load_screen *screen_begin(const om_load_game *game, const om_launch_bufs *bufs, const om_load_env *env,
                                 om_load_out *out)
{
    static load_screen scr;
    memset(&scr, 0, sizeof scr);
    memset(out, 0, sizeof *out);
    memset(&g_film, 0, sizeof g_film);
    scr.game = game;
    scr.bufs = bufs;
    scr.env = env;
    scr.out = out;
    scr.launcher.fd = -1;
    scr.failed_step = -1;
    scr.state = LOAD_WAIT_FILM;
    scr.tool = game->label != NULL;
    scr.marquee = env->anim != OM_ANIM_OFF;
    scr.min_shown = env->fps == 5000u ? MIN_SHOWN_PAL : MIN_SHOWN_NTSC;
    scr.work_q12 = OM_Q / 20;                           /* a sliver: the screen is up, nothing done yet */
    scr.txt = env->sty->txt;
    scr.acc = env->sty->acc;
    scr.acc2 = env->sty->acc2;
    scr.err = env->sty->err;
    load_texts_lost();
    return &scr;
}

static void wait_for_film(void)
{   /* its still first frame, two seconds at most */
    uint32_t from = om_v2_vblanks();
    while (g_preload.phase == PRELOAD_READING && om_v2_vblanks() - from < 120u) {
        preload_step(15000, om_ut_frc());
        film_try_start();
        if (g_film.started || g_film.dead) break;
    }
}

static void wait_for_second_frame(void)
{   /* its bytes, a second at most; then it is decoded and sent, so the film moves with the first frame shown */
    uint32_t from = om_v2_vblanks();
    while (g_film.started && !g_film.dead && g_preload.phase == PRELOAD_READING && !film_entry_read() &&
           om_v2_vblanks() - from < 60u)
        preload_step(15000, om_ut_frc());
    film_first_frame();
}

static void set_up_while_black(load_screen *scr)
{
    const om_load_env *env = scr->env;
    om_tween_jump(&scr->cover_in, OM_Q);
    load_shadow(scr);                                   /* where the cover comes to rest */
    film_try_start();
    if (!g_film.started) film_none();
    load_papers();
    load_texts(scr);
    load_reflection(scr->game);
    om_tween_run(&scr->cover_in, 0, OM_Q, om_anim_frames(300, env->anim, 0, env->fps));
    om_tween_run(&scr->text_in, 0, 256, om_anim_frames(200, env->anim, 0, env->fps));
    om_tween_jump(&scr->bar, 0);
    wait_for_second_frame();
    om_v1_begin();
    slSynch();                                          /* the set-up ended mid-frame: the loop starts on a V-blank */
}

static void report(om_load_out *out)
{
    out->bg_frames = g_film.frames_shown;
    out->bg_wraps = g_film.loops;
    out->bg_held = g_film.frames_held;
    out->bg_rc = g_film.rc;
    out->bg_late = g_film.vblanks_late;
    out->pre_vbl = g_preload.phase == PRELOAD_DONE ? g_preload.took_vbl : 0;
}

static void restore_vdp2(om_load_out *out)
{
    slZoomNbg1(toFIXED(1.0), toFIXED(1.0));
    load_reflection_off();
    if (film_bitmaps_end() != OM_OK && out->result != OM_LOAD_CANCEL) {   /* DMA level 0 still writes: no hand-off */
        out->result = OM_LOAD_FAILED;
        out->rc = OM_LBG_E_DMA;
        om_msg_rc(out->msg, sizeof out->msg, "LAUNCH STOPPED: BACKGROUND ", om_strerror(OM_LBG_E_DMA), OM_LBG_E_DMA);
    }
}

static void diag_rows_clear(int first, int end)
{
    if (LOAD_DIAG)
        for (; first < end; first++) om_text_put(0, first, "", 40);
}

void om_loading_run(const om_load_game *game, const om_launch_bufs *bufs, const om_load_env *env, om_load_out *out)
{
    load_screen *scr = screen_begin(game, bufs, env, out);
    diag_rows_clear(24, 28);                            /* the menu's */
    wait_for_film();
    set_up_while_black(scr);
    scr->fade_vbl = om_v2_vblanks();
    om_fade_in(LOAD_FADE_MASK, LOAD_FADE_MS, env->anim, load_frame, scr);
    scr->shown_vbl = om_v2_vblanks();                   /* fully up: the minimum time starts */
    if (!scr->shown_vbl) scr->shown_vbl = 1;
    while (!scr->leaving) {
        load_frame(scr);
        slSynch();
    }
    if (out->result != OM_LOAD_HANDOFF)                 /* a hand-off keeps the film up: LAUNCHER.BIN goes on with it */
        om_fade_out(LOAD_FADE_MASK, LOAD_FADE_MS, env->anim, load_frame, scr);
    report(out);
    if (g_preload.phase == PRELOAD_READING) preload_fail(OM_E_FIELD);   /* never leave the file open */
    diag_rows_clear(0, 3);
    restore_vdp2(out);
    if (out->result == OM_LOAD_HANDOFF) preload_publish();
}
