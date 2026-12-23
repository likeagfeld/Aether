/* coversay.h - cover_load's line to the helper, sent by launch.c with the other stages' (patches/common/cdfail.h):
 *   C92sccdd  HIRQ:CR1  CR2:CR3  CR4:frames
 * s: the step that failed (cover.h; 5: no sector seen in time; 0: read whole; F: never tried). cc: reads that worked.
 * dd: its low digit 1 when the slot held a cover to draw, its high digit the clean-up step that failed (cover_left). HIRQ and CR1-CR4 long after the last command: with s 5 a CR4 of 1 or more is
 * a sector the read never saw. frames: how long the whole read took (FFFF: not
 * measured; LOADING to HELLO in the helper's log shows it). */
#ifndef COVERSAY_H
#define COVERSAY_H
#include "../cdsay.h"
#include "cover.h"

static void cd_say_cover(const cover_said_t *s)
{
    cdf_line(0xC9000000ul | CDF_LAUNCH_IP << 20 | (unsigned long)(s->tried ? s->step : 15u) << 16 | s->reads << 8 | s->left << 4 | s->drawn,
             CD_PAIR(s->hirq, s->cr[0]), CD_PAIR(s->cr[1], s->cr[2]), CD_PAIR(s->cr[3], s->frames));
}

#endif
