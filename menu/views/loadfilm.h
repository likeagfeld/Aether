/* menu/views/loadfilm.h -- the loading screen's background film (LOADBG.BIN) on NBG1, see loadfilm.c. BSD-3-Clause. */
#ifndef OM_LOADFILM_H
#define OM_LOADFILM_H
#include <stdint.h>
#include "loadbg.h"
#include "omlayout.h"

/* what the film waits to do next: bring the next entry in, wait for that DMA, decode it, send the frame, wait */
enum { FILM_STAGE, FILM_STAGE_DMA, FILM_DECODE, FILM_SEND, FILM_SEND_DMA };
typedef struct {
    om_lbg file;
    om_lbg_play play;
    om_lbg_dec decoder;                                 /* the decode in progress */
    uint8_t opened, started, dead, decoding;
    uint8_t two_bitmaps, shown_bitmap, frame_ready;     /* frame_ready: the other bitmap holds the next frame */
    uint8_t phase;                                      /* FILM_* */
    const uint8_t *entry;                               /* the next frame's operations */
    uint32_t entry_len, stage_len;
    uint32_t vblank, flip_due, flipped_at, dma_vblank;  /* counted in frames of ours */
    uint16_t dma_frc;
    int rc;                                             /* why it is dead */
    uint32_t frames_shown, loops, frames_held, vblanks_late, decodes_split;
    uint32_t decode_us, stage_us, send_us, decode_us_max, stage_us_max, send_us_max, send_alone_us;
    uint32_t first_flip_vbl;                            /* the V-blank of the first animated flip (0: none yet) */
} film;
extern film g_film;

int film_try_start(void);                               /* 1: it has just started, its still first frame in place */
void film_none(void);                                   /* a plain dark backdrop in its place */
void film_first_frame(void);                            /* one frame decoded and sent before the screen fades up */
void film_flip_step(void);                              /* first in a frame: a finished one is flipped to */
void film_work(int check, uint16_t t0);                 /* then the next, in what the frame has left (check: its CRC) */
int film_busy(void);
int film_entry_read(void);                              /* the next frame's bytes are all in */
int film_bitmaps_end(void);                             /* the menu's NBG1 again; an rc if the DMA did not end */
uint16_t film_average(int x0, int y0, int x1, int y1);  /* the first frame's mean colour in a screen box */
#define FILM_DARK 0x04081Au                             /* the scrim: what the texts lie on without a film */
static inline volatile uint16_t *cram_word(uint32_t n) { return (volatile uint16_t *)(OM_CRAM + 2u * n); }
#endif
