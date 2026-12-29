/* menu/launcher/lgparts.h -- what the files of the launcher's screens share: lgfx.c plays the eye's film, lgfile.c has
 * the film's file (LOADBG.BIN), lgdraw.c the text and pictures over it. All run in .lui (launcher.ld). BSD-3-Clause. */
#ifndef OM_LGPARTS_H
#define OM_LGPARTS_H
#include <string.h>
#include "lgfx.h"
#include "lgread.h"
#include "loadbg.h"
#include "om_fmt.h"
#include "omlayout.h"

#define REG(o)     (*(volatile uint16_t *)(0x25F80000u + (o)))
#define TVSTAT     REG(0x004)
#define VRAM       0x25E00000u
#define VRAM16     ((volatile uint16_t *)VRAM)
#define CRAM16     ((volatile uint16_t *)0x25F00000u)
#define FILE8      ((uint8_t *)OM_LG_FILE)
#define PIX8       ((uint8_t *)OM_LG_PIX)
#define W          320
#define H          224
#define ROW        512u                                 /* a bitmap's row in VRAM, in dots */
#define BMP_B0     0x40000u                             /* the eye's bitmaps: the launcher's two, the menu's second */
#define BMP_B1     0x60000u
#define BMP_A1     0x20000u

#define OM_LG_RGB(rgb) \
    ((uint16_t)(0x8000u | (((rgb) >> 3 & 31u) << 10) | (((rgb) >> 11 & 31u) << 5) | ((rgb) >> 19 & 31u)))
#define OM_LG_NIGHT    OM_LG_RGB(0x04081A)               /* the loading screen's dark blue */

/* the free-running counter */
static inline uint16_t frc(void)
{
    uint8_t hi = *(volatile uint8_t *)0xFFFFFE12;
    uint8_t lo = *(volatile uint8_t *)0xFFFFFE13;
    return (uint16_t)((hi << 8) | lo);
}
static inline uint32_t frc_divider(void)
{
    static const uint32_t div[4] = { 8, 32, 128, 128 };
    return div[*(volatile uint8_t *)0xFFFFFE16 & 3u];
}
static inline uint32_t ticks_us(uint16_t t) { return (uint32_t)t * (frc_divider() * 125u) / 3359u; }

/* lgfx.c */
extern struct film {
    om_lbg file;                                        /* its head: size, palette and where each frame's entry is */
    om_lbg_play play;                                   /* the frame decoded last, in PIX8 */
    int ok;                                             /* 0: no film, or a frame that did not decode: nothing moves */
} g_film;
extern uint32_t g_cover_w, g_cover_h;                   /* the game's cover at OM_LG_COVER, 0: none */
static inline uint32_t phys(uint32_t a) { return a & 0x07FFFFFFu; }
static inline int dma_busy(void) { return (*(volatile uint32_t *)0x25FE007Cu & 0x00010030u) != 0u; }    /* level 0 */
void dma_start(uint32_t table, uint32_t add);           /* indirect mode; add: the register's address steps */
void dma_wait(void);

/* lgfile.c: the film's file, the menu's copy in memory or read from the card. Entry 0 is the keyframe, entry f + 1
 * leads to frame f */
void file_reset(void);
int file_open_copy(void);                               /* 0, or < 0: there is none */
int file_open_card(void);
int file_open_test(void);                               /* one the L1 harness put in memory */
int file_is_copy(void);
int file_adopt(void);                                   /* 1: the menu's last frame is a frame of it, now in PIX8 */
int file_has(uint32_t entry);
int file_read_keyframe(void);
int file_read_after_adopted(void);                      /* on from the next frame's entry */
int file_reading(void);                                 /* open on the card, and not all of it in */
int file_read_some(void);                               /* one read of 2 KB: 1, 0 all of it is in, or < 0 */
uint32_t file_frames_ahead(void);
void file_close(void);
/* the copy's part in sound RAM comes by DMA, an entry at a time */
void fetch_poll(void);                                  /* one that is done counts as in */
int fetch_running(void);                                /* a fetch, or the level is busy */
int fetch_start(uint32_t entry);                        /* 1, 0 the level is busy, < 0 not in the file */
void fetch_next(void);                                  /* with the level idle: the next entry in play order */
int fetch_now(uint32_t entry);                          /* waits for it */
#endif
