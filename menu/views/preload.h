/* menu/views/preload.h -- LOADBG.BIN read ahead, piece by piece, see preload.c; the rest of its functions, the ones a
 * panel or a launch calls, are in loading.h (om_loading_preload_*). BSD-3-Clause. */
#ifndef OM_PRELOAD_H
#define OM_PRELOAD_H
#include <stdint.h>
#include "omlayout.h"
#include "uitext.h"

#define READ_PIECE 2048u                                /* one s_read (S_MAXBUF) */
#define STAGE_LEN  16384u
#define FILE_HEAD_MIN 592u                              /* LOADBG.BIN's header and palette */
/* the file's LWRAM part (loadbg.h): written and checked past the cache, decoded through it after a cache_purge */
#define FILE_LWRAM        ((uint8_t *)(uintptr_t)OM_CT(OM_LW_LBG))
#define FILE_LWRAM_CACHED ((const uint8_t *)(uintptr_t)OM_LW_LBG)

enum { PRELOAD_IDLE, PRELOAD_READING, PRELOAD_DONE, PRELOAD_FAILED };
typedef struct {
    uint8_t *arena;                                     /* all of it: pixels, stage, tables, the file's HWRAM part */
    uint8_t *file, *pixels, *stage;                     /* file: its first hwram_len bytes; stage: STAGE_LEN */
    uint32_t *rows_table, *stage_table;                 /* the SCU's: a frame's rows to a bitmap; sound RAM to stage */
    uint32_t arena_len, file_len, got, hwram_len;       /* got: read so far */
    uint32_t width, height;                             /* a frame's */
    uint32_t began_vbl, took_vbl;
    uint8_t *bounce;                                    /* 2 KB on the way to sound RAM (playback uses the stage) */
    int32_t last_step_us;
    int fd, rc;
    uint32_t file_pos;                                  /* where fd is: read in order, no seek a piece (sd.h) */
    uint8_t phase;                                      /* PRELOAD_* */
    uint8_t sound_borrowed;                             /* the music's sound RAM is ours (om_audio_sndram_borrow) */
    uint8_t early;                                      /* a panel's read ahead, not yet a launch */
    uint32_t early_bytes;                               /* what such a read had brought in by the launch */
    uint32_t lwram_hash;                                /* the LWRAM part so far, hashed as read */
    uint32_t lwram_lost;                                /* times it was found overwritten */
    uint32_t copied, copied_hash;                       /* the LWRAM part's copy for the launcher (loadbg.h om_lbp) */
    uint8_t copy_failed;
} preload;
extern preload g_preload;

static inline int32_t frc_us_since(uint16_t frc) { return (int32_t)om_ut_frc_us((uint16_t)(om_ut_frc() - frc)); }
void preload_step(int32_t budget_us, uint16_t t0);      /* reads until budget_us after t0 (om_ut_frc) */
void preload_copy_step(int32_t budget_us, uint16_t t0); /* the same for the copy */
void preload_fail(int rc);
void preload_publish(void);                             /* the hand-off: where LAUNCHER.BIN finds the file, or none */
#endif
