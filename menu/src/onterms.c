/* menu/src/onterms.c -- see onterms.h. BSD-3-Clause. */
#include "onterms.h"
#include <string.h>

static const char k_names[] =             /* the terms' names, in TERMS.TXT's order, one after another */
    "Lobby\0Room\0Host\0Seat\0Ready\0Watching\0Private\0Ping\0Bars\0"
    "Input delay\0Adaptive delay\0Fixed delay\0Delay at breaks\0Host's save\0"
    "Other version\0End for all\0Leave\0Idle\0Online version\0Classic games\0"
    "Per player delay\0";                 /* last: a card with an older TERMS.TXT keeps every other line right */
#define N_TERMS 21u
static const char *name_at(uint8_t i)
{
    const char *p = k_names;
    while (i--) p += strlen(p) + 1;
    return p;
}

static char s_win[OM_TERMS_WIN][OM_TERMS_LINE];
static int16_t s_first = -1, s_want = -1;   /* the window's first term (-1: none read); the one asked for */
static uint8_t s_missing;
static om_term s_ret;

uint8_t om_term_count(void) { return (uint8_t)N_TERMS; }

static const char *line_of(uint8_t i)
{
    if (s_missing) return OM_TERMS_MISSING;
    if (s_first >= 0 && i >= s_first && i < s_first + OM_TERMS_WIN) return s_win[i - s_first];
    if (s_want < 0) s_want = i;
    return "";
}

const om_term *om_term_at(uint8_t i)
{
    if (i >= N_TERMS) return 0;
    s_ret.term = name_at(i);
    s_ret.line = line_of(i);
    return &s_ret;
}

const char *om_term_line(const char *term)
{
    uint8_t i;
    for (i = 0; i < N_TERMS; i++)
        if (!strcmp(name_at(i), term)) return line_of(i);
    return "";
}

int om_terms_want(void) { return s_missing ? -1 : s_want; }

int om_terms_load(int (*rd)(uint32_t off, void *dst, uint32_t len), uint32_t size, uint8_t first)
{
    uint32_t buf[16], off, n, k;
    uint8_t ln = 0, col = 0, tab = 0;
    memset(s_win, 0, sizeof s_win);
    s_first = first;
    s_want = -1;
    s_missing = !size;
    for (off = 0; off < size && ln < first + OM_TERMS_WIN; off += n) {
        n = size - off < sizeof buf ? size - off : sizeof buf;
        if (rd(off, buf, n) < 0) { s_missing = 1; break; }
        for (k = 0; k < n; k++) {
            char ch = ((const char *)buf)[k];
            if (ch == '\n') ln++, col = tab = 0;
            else if (!tab) tab = ch == '\t';
            else if (ln >= first && ln < first + OM_TERMS_WIN && col + 1u < OM_TERMS_LINE) s_win[ln - first][col++] = ch;
        }
    }
    return s_missing ? -1 : 0;
}
