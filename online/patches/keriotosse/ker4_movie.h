/* ker4_movie.h: a pass of the intro movie's loop, in a session (hook.c, host_test.c; after lsnet.h). The includer
 * defines K4_PAD(), this console's pad for the next run. */
#ifndef KER4_MOVIE_H
#define KER4_MOVIE_H

static struct {
    unsigned long field, up;        /* the field of the last run; the run whose pad is up, plus 1 */
    int stop;
} k4_mv;

/* At most one run a field, and only once its bundle is in (asked for, never waited for): 1 when the run is due. FIELD
   counts on while a run is held. */
static int k4_movie_due(unsigned long field)
{
    ls_poll();
    if (field == k4_mv.field)
        return 0;
    if (k4_mv.up != S.run + 1) {
        S.local = K4_PAD();
        ls_offer();
        k4_mv.up = S.run + 1;
    }
    if (!ls_ask(field))
        return 0;
    k4_mv.field = field;
    return 1;
}

/* The run's buttons, every seat's: a Start stops the movie. LOGO asks twice, so the answer stays. */
static void k4_movie_took(unsigned long buttons)
{
    if (buttons & K4_START)
        k4_mv.stop = 1;
}

static int k4_movie_stop(void)
{
    return k4_mv.stop;
}

#endif
