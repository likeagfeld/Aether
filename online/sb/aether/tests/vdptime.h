/* vdptime.h - VDP1 against the clock for the host tests: vdptime.c follows the command list as VDP1 does (jumps and all)
 * and, once vt_start() gave it the memory, sees every store screen.c makes there. */

#ifndef VDPTIME_H
#define VDPTIME_H

#include <stdint.h>
#include <saturn_vdp1/host.h>

#define VT_LINE  64                                  /* ticks, about a microsecond each */
#define VT_FIELD (263 * VT_LINE)

/* The list VDP1 draws from this memory, copied to out without its jumps for the library's renderer. read: a byte a VRAM
 * word, set for the commands and tables it takes (0: not wanted). 0: it never ends. */
int vt_list(const uint16_t* vram, saturn_vdp1_host_t* out, uint8_t* read);

uint16_t vt_tvstat(void);                            /* reading either takes time once vt_start() ran */
uint16_t vt_edsr(void);

typedef struct {
    int store_cost, draw_time;                       /* ticks a VRAM store takes; ticks VDP1 needs for a list */
    int change_late;                                 /* ticks from the V-blank's end to the frame change */
    /* a page, from vt_page_begin() to vt_page_end() */
    uint64_t was, now;                               /* the whole pictures before and after it */
    int stores, live, live_last;                     /* VRAM stores; those the live list would read; the last was the one */
    int strays;                                      /* outside the lists and tables */
    int torn;                                        /* the picture was neither at some point between two stores */
    int left;                                        /* stores into the list drawn since the last frame change */
    int64_t began, first, ended;                     /* its first store */
    /* called at every frame change with the picture drawn from here, and at each field's first and last line with the
     * picture on the screen */
    void (*drawn)(uint64_t picture);
    void (*shown)(uint64_t picture);
} vt_t;
extern vt_t vt;

void    vt_start(saturn_vdp1_host_t* v1);
int64_t vt_now(void);
void    vt_pass(int ticks);                          /* the program does something else */
uint64_t vt_on_screen(void);                         /* the two frame buffers' pictures */
uint64_t vt_drawn_last(void);
void    vt_page_begin(void);
void    vt_page_end(void);

#endif
