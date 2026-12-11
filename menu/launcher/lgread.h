/* menu/launcher/lgread.h -- the loading screen's reads of LOADBG.BIN. BSD-3-Clause. */
#ifndef OM_LGREAD_H
#define OM_LGREAD_H
#include <stdint.h>
#include "loadbg.h"

typedef struct {
    uint8_t *file;                  /* the file's home in RAM, word-aligned: offset k is at file + k */
    int fd;                         /* the open file, < 0 none */
    uint32_t size;                  /* the file's length */
    uint32_t rp;                    /* the next byte to read */
    uint32_t s1, e1;                /* [s1, e1) is in: from where the reads started (0, or an adopted frame's entry) */
    uint32_t e0;                    /* after the wrap, [ws, e0) is in too (the part before s1) */
    uint32_t wrap;                  /* 1 once the reads went back to the head */
    uint32_t w0;
    uint32_t ws;                    /* where it started (set at the wrap) */
} om_lgr;

/* one read of up to cap bytes from rp up to end, at file + rp; rp is first taken down to a word boundary (and the
 * file seeked there). The bytes read (> 0), else < 0. */
int om_lgr_read(om_lgr *c, uint32_t end, uint32_t cap);
/* read on from off (an adopted frame's entry): s1 = e1 = rp = off taken down to a word boundary, the file seeked
 * there. 0, else < 0. */
int om_lgr_from(om_lgr *c, uint32_t off);
/* The next read of the whole file (lgfx's pump): to the end, then (after an adopted start) the part
 * between the head -- or w0, taken down to a word -- and s1. */
int om_lgr_some(om_lgr *c, uint32_t cap);
/* Once the wrap has reached s1 the two parts join, so an entry across s1 (the frame before an adopted one,
 * when s1 was taken down to a word) is in too. */
int om_lgr_has(const om_lgr *c, uint32_t head, uint32_t off, uint32_t len);

/* The launch adopts the menu's last frame with nothing of the file after it in RAM. */
#define OM_LGR_AHEAD      3u
#define OM_LGR_SHARE      50u
#define OM_LGR_CREDIT_MAX 14000
/* the credit (us of SD time the eye may spend reading; a read takes its time off, so it can go below 0) after
 * elapsed_us more of the launch */
int32_t om_lgr_credit(int32_t credit, uint32_t elapsed_us);
/* the frames after `frame` (the one on screen) whose entries are in RAM, in play order, counted up to max */
uint32_t om_lgr_ahead(const om_lgr *c, const om_lbg *g, uint32_t frame, uint32_t max);
/* LATER: return (a later pump flips) */
enum { OM_LGR_LATER, OM_LGR_FLIP, OM_LGR_WAIT };
#define OM_LGR_LATE_US   20000u
int om_lgr_flip(uint32_t us, uint32_t period, int vblank);

/* The swap's own chances (yield.h, CHANCE) then flip a ready frame in a V-blank and start a DMA; they
 * decode (and may wait for a V-blank) only a frame already late (OM_LGR_CHANCE_LATE_US, below). */
enum { OM_LGR_PUMP, OM_LGR_CHANCE, OM_LGR_HOOK };
#define OM_LGR_DEC_US    4000u          /* a pump's decoding budget (lgfx.c) */
#define OM_LGR_SLICE_US  1000u
#define OM_LGR_BATCH     16u
#define OM_LGR_CHANCE_LATE_US 8000u
/* ... and flips it: in a V-blank, or by waiting for one that starts within OM_LGR_CHANCE_NEAR_US (from the last V-blank
 * the pumps saw: om_lgr_vb_left), or, like a pump, once it is OM_LGR_LATE_US late */
#define OM_LGR_CHANCE_NEAR_US 3000u
#define OM_LGR_VB_US          16683u     /* a V-blank period (NTSC); the bound only shortens on PAL */
/* the most us to the next V-blank's start, since_seen us after a pump last saw one under way (~0u: none seen for 0.5 s) */
uint32_t om_lgr_vb_left(uint32_t since_seen);
/* the decoding budget of a call in mode, us (0: none now), us_since_flip since the last flip */
uint32_t om_lgr_dec_budget(int mode, uint32_t us_since_flip, uint32_t period);
/* the flip of a ready frame in mode (om_lgr_flip's answers; CHANCE and HOOK never WAIT) */
int om_lgr_flip_in(int mode, uint32_t us, uint32_t period, int vblank, uint32_t vb_left);
#endif
