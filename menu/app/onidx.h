/* menu/app/onidx.h -- ONLINE.IDX read line by line (onidxscan.c), over any reader. BSD-3-Clause. */
#ifndef OM_ONIDX_H
#define OM_ONIDX_H
#include <stdint.h>
#include "onroom.h"

/* A line is a disc when its id and seats are not 0 and it has the tab */
#define OM_IDX_LINE  384u
#define OM_IDX_TITLE 33u                    /* a title kept (the payload's 32 and its end) */
typedef int (*om_idx_read_fn)(uint32_t off, void *dst, uint32_t len);
typedef struct {
    uint32_t id;
    om_game_rules g;
    const char *dir, *title, *display;      /* in the scan's buffer: until each() returns */
    uint32_t next;                          /* the next line's offset (a scan from there goes on) */
    uint16_t k;                             /* the disc's number (0 first, the lines that are no disc not counted) */
    uint8_t cwx;                            /* a fourth column "CWX": a room launch boots it with CWX, else JHL */
} om_idx_line;
/* each disc from offset off (number k there) to the end, or until each() returns non-zero: 0, < 0 a read failed */
int om_idx_scan(om_idx_read_fn rd, uint32_t size, uint32_t off, uint16_t k,
                int (*each)(const om_idx_line *l, void *ctx), void *ctx);
/* The discs by number, as sbc_my_games asks for them (in order, the same one again after a full body):
 * from where the last one ended, so once through the file; an earlier number reads from the start. */
typedef struct {
    om_idx_read_fn rd;
    uint32_t size, next, id;
    uint16_t k;                             /* the number at next */
    int16_t at;                             /* the number kept (-1: none) */
    char title[OM_IDX_TITLE];
} om_idx_cur;
void om_idx_cur_init(om_idx_cur *c, om_idx_read_fn rd, uint32_t size);
const char *om_idx_at(om_idx_cur *c, int i, uint32_t *id);   /* "" and id 0 past the last, or on a read error */
#endif
