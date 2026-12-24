/* cdsay.h - a stage's lines to the helper (patches/common/cdfail.h), sent after its last CD command. */
#ifndef CDSAY_H
#define CDSAY_H
#include "cdread.h"
#include "../patches/common/cdfail.h"

#define CD_PAIR(a, b) ((unsigned long)(uint16_t)(a) << 16 | (uint16_t)(b))

static void cd_say_fail(uint32_t file, const cd_fail_t *f)
{
    cdf_line(0xCD000000ul | file << 20 | f->step << 16 | f->op << 8 | f->tries, CD_PAIR(f->hirq, f->cr[0]),
             CD_PAIR(f->cr[1], f->cr[2]), CD_PAIR(f->cr[3], f->left));
}

static void cd_say(uint32_t file, const cd_said_t *s)
{
    unsigned long what = file << 20 | s->last.step << 16 | s->op << 8 | s->tries;
    cdf_line(0xCA000000ul | what, CD_PAIR(s->pre[0], s->pre[1]), CD_PAIR(s->pre[2], s->pre[3]), CD_PAIR(s->pre[4], s->ready));
    cdf_line(0xCB000000ul | what, CD_PAIR(s->abort[0], s->abort[2]), CD_PAIR(s->abort[3], s->reset[0]),
             CD_PAIR(s->reset[2], s->reset[3]));
    cdf_line(0xCC000000ul | what, CD_PAIR(s->play[0], s->play[1]), CD_PAIR(s->play[2], s->play[3]), s->slow);
    if (s->first.step) cd_say_fail(file, &s->first);
    if (s->last.step) cd_say_fail(file, &s->last);
    cdf_line(0xCE000000ul | what, CD_PAIR(s->early[0], s->early[1]), CD_PAIR(s->ans[0], s->ans[1]),
             CD_PAIR(s->early_n, s->busy_n));
}

#endif
