/* menu/app/onidxscan.c -- ONLINE.IDX's lines, streamed (onglue.h om_idx_*). BSD-3-Clause. */
#include "onglue.h"
#include <string.h>

static uint32_t idx_field(char **p, int hex)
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

int om_idx_scan(om_idx_read_fn read, uint32_t size, uint32_t off, uint16_t number,
                int (*each)(const om_idx_line *line, void *ctx), void *ctx)
{   /* the line in buf, the next 64 bytes read after it at a 4-aligned place and moved down to it */
    uint32_t buf[(OM_IDX_LINE + 64u) / 4u], have = 0, n;
    char *buf_text = (char *)buf, *end, *p;
    int skip = 0;
    om_idx_line line;
    for (;;) {
        end = memchr(buf_text, '\n', have);
        if (!end) {
            uint32_t pos = (have + 3u) & ~3u;
            if (off + have >= size) {                      /* the end: a last line with no newline is a line too */
                if (!have || skip) return 0;
                end = buf_text + have;
            } else if (pos + 64u > sizeof buf) {           /* longer than any line: dropped to its newline */
                off += have;
                have = 0;
                skip = 1;
                continue;
            } else {
                n = size - off - have < 64u ? size - off - have : 64u;
                if (read(off + have, buf_text + pos, n) < 0) return -1;
                if (pos != have) memmove(buf_text + have, buf_text + pos, n);
                have += n;
                continue;
            }
        }
        *end = 0;
        n = (uint32_t)(end - buf_text) + 1u;
        if (!skip) {
            p = buf_text;
            line.id = idx_field(&p, 1);
            line.g.seats = (uint8_t)idx_field(&p, 0);
            line.g.min_players = (uint8_t)idx_field(&p, 0);
            line.g.per_saturn = (uint8_t)idx_field(&p, 0);
            while (*p == ' ') p++;
            line.dir = p;
            while (*p && *p != '\t') p++;
            if (*p == '\t' && line.id && line.g.seats) {
                *p++ = 0;
                line.title = line.display = p;
                while (*p && *p != '\t' && *p != '\r') p++;   /* a third column: the display name */
                line.cwx = 0;
                if (*p == '\t') {
                    *p++ = 0;
                    line.display = p;
                    while (*p && *p != '\t' && *p != '\r') p++;
                    if (*p == '\t') { *p++ = 0; line.cwx = !strncmp(p, "CWX", 3); }
                }
                *p = 0;
                if (!*line.display) line.display = line.title;
                line.next = off + n;
                line.k = number++;
                if (each(&line, ctx)) return 0;
            }
        }
        skip = 0;
        if (n > have) return 0;                            /* the last line, with no newline */
        have -= n;
        memmove(buf_text, buf_text + n, have);
        off += n;
    }
}

void om_idx_cur_init(om_idx_cur *cur, om_idx_read_fn read, uint32_t size)
{
    memset(cur, 0, sizeof *cur);
    cur->rd = read;
    cur->size = size;
    cur->at = -1;
}

typedef struct { om_idx_cur *c; int i; } cur_want;

static int cur_take(const om_idx_line *line, void *ctx)
{
    cur_want *want = (cur_want *)ctx;
    if (line->k != want->i) return 0;
    want->c->id = line->id;
    strncpy(want->c->title, line->title, OM_IDX_TITLE - 1u);
    want->c->title[OM_IDX_TITLE - 1u] = 0;
    want->c->next = line->next;
    want->c->k = (uint16_t)(line->k + 1u);
    want->c->at = (int16_t)line->k;
    return 1;
}

const char *om_idx_at(om_idx_cur *cur, int i, uint32_t *id)
{
    cur_want want;
    want.c = cur;
    want.i = i;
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
