/* menu/app/onidxscan.c -- ONLINE.IDX's lines, streamed (onglue.h om_idx_*): "ID SEATS MIN PER DIR<tab>TITLE", then
 * perhaps <tab>SHOWN and <tab>CWX. BSD-3-Clause. */
#include "onglue.h"
#include <string.h>

#define PIECE 64u                                       /* read at a time */

/* --- one line --- */
static uint32_t number_at(char **p, int hex)
{
    uint32_t v = 0;
    char ch;
    while (**p == ' ') (*p)++;
    while ((ch = **p) && ch != ' ' && ch != '\t') {
        v = hex ? v * 16u + (uint32_t)(ch <= '9' ? ch - '0' : (ch | 0x20) - 'a' + 10) : v * 10u + (uint32_t)(ch - '0');
        (*p)++;
    }
    return v;
}

static char *column_end(char *p, int *more)
{   /* p's column ended with a 0; the next one's start. more: there is one */
    while (*p && *p != '\t' && *p != '\r') p++;
    *more = *p == '\t';
    *p = 0;
    return p + *more;
}

static int line_parse(char *p, om_idx_line *line)
{   /* 0: no disc */
    int more;
    line->id = number_at(&p, 1);
    line->g.seats = (uint8_t)number_at(&p, 0);
    line->g.min_players = (uint8_t)number_at(&p, 0);
    line->g.per_saturn = (uint8_t)number_at(&p, 0);
    while (*p == ' ') p++;
    line->dir = p;
    while (*p && *p != '\t') p++;
    if (*p != '\t' || !line->id || !line->g.seats) return 0;
    *p++ = 0;
    line->title = line->display = p;
    line->cwx = 0;
    p = column_end(p, &more);
    if (more) {
        line->display = p;
        p = column_end(p, &more);
        line->cwx = more && !strncmp(p, "CWX", 3);
    }
    if (!*line->display) line->display = line->title;
    return 1;
}

/* --- the file --- */
typedef struct {
    uint32_t buf[(OM_IDX_LINE + PIECE) / 4u];
    uint32_t have, off;                                 /* buf holds that many bytes of the file from off */
    int skip;                                           /* in a line longer than any: dropped to its newline */
} reader;

static void reader_drop(reader *r, uint32_t n)
{
    char *text = (char *)r->buf;
    r->have -= n;
    r->off += n;
    memmove(text, text + n, r->have);
}

static int reader_line(reader *r, om_idx_read_fn read, uint32_t size, char **end)
{   /* 1: a line is whole, *end its newline or the file's end; 0: no more; < 0: a read failed */
    char *text = (char *)r->buf;
    while (!(*end = memchr(text, '\n', r->have))) {
        uint32_t at = (r->have + 3u) & ~3u, left = size - r->off - r->have, n = left < PIECE ? left : PIECE;
        if (r->off + r->have >= size) {
            *end = text + r->have;
            return r->have && !r->skip;
        }
        if (at + PIECE > sizeof r->buf) {
            reader_drop(r, r->have);
            r->skip = 1;
            continue;
        }
        if (read(r->off + r->have, text + at, n) < 0) return -1;   /* a 4-aligned place, then moved down */
        if (at != r->have) memmove(text + r->have, text + at, n);
        r->have += n;
    }
    return 1;
}

int om_idx_scan(om_idx_read_fn read, uint32_t size, uint32_t off, uint16_t number,
                int (*each)(const om_idx_line *line, void *ctx), void *ctx)
{
    reader r;
    om_idx_line line;
    char *end;
    int rc;
    r.have = 0;
    r.off = off;
    r.skip = 0;
    while ((rc = reader_line(&r, read, size, &end)) > 0) {
        uint32_t n = (uint32_t)(end - (char *)r.buf) + 1u;
        *end = 0;
        if (!r.skip && line_parse((char *)r.buf, &line)) {
            line.next = r.off + n;
            line.k = number++;
            if (each(&line, ctx)) return 0;
        }
        r.skip = 0;
        if (n > r.have) return 0;                       /* the last line, with no newline */
        reader_drop(&r, n);
    }
    return rc;
}

/* --- the discs by number --- */
typedef struct { om_idx_cur *cur; int number; } wanted;

void om_idx_cur_init(om_idx_cur *cur, om_idx_read_fn read, uint32_t size)
{
    memset(cur, 0, sizeof *cur);
    cur->rd = read;
    cur->size = size;
    cur->at = -1;
}

static int cur_take(const om_idx_line *line, void *ctx)
{
    const wanted *want = (const wanted *)ctx;
    om_idx_cur *cur = want->cur;
    if (line->k != want->number) return 0;
    cur->id = line->id;
    strncpy(cur->title, line->title, OM_IDX_TITLE - 1u);
    cur->title[OM_IDX_TITLE - 1u] = 0;
    cur->next = line->next;
    cur->k = (uint16_t)(line->k + 1u);
    cur->at = (int16_t)line->k;
    return 1;
}

const char *om_idx_at(om_idx_cur *cur, int i, uint32_t *id)
{
    wanted want = { cur, i };
    if (i != cur->at) {
        if (i < cur->k) cur->next = cur->k = 0;
        cur->at = -1;
        cur->id = 0;
        cur->title[0] = 0;
        if (om_idx_scan(cur->rd, cur->size, cur->next, cur->k, cur_take, &want) < 0 || cur->at != i)
            cur->next = cur->k = 0;
    }
    *id = cur->id;
    return cur->title;
}
