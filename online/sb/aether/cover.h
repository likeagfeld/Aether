/* cover.h - a Lite disc's COVER.BIN (mkdisc.py's slot, filled by the Card Manager): the game's cover for its screens.
 * Copyright (c) 2026 Farkus, BSD-3-Clause, docs/licences.md (Aether's notice). */
#ifndef SB_COVER_H
#define SB_COVER_H

#include <stdint.h>

#define COVER_SLOT  53248u                          /* mkdisc.py COVER_SIZE */
#define COVER_FRAMES 90u                            /* the whole read's limit: three times a good read (30) */
#define COVER_BYTES (16u + 160u * 160u * 2u)        /* the header and the larger hero (128x200 is the same) */

/* dir[0..len): directory records; the root's file COVER.BIN of COVER_SLOT bytes -> its lba and size */
int cover_find(const uint8_t* dir, uint32_t len, uint32_t* lba, uint32_t* size);
/* the header: AECV, then the width and height (u16 BE) of one of the menu's two hero sizes */
int cover_ok(const uint8_t* h, uint16_t* w, uint16_t* ht);
/* reads COVER.BIN from the disc in the drive into VDP1 VRAM at vram (byte offset, 8-aligned, COVER_SLOT free);
 * 1 with its size when it holds a cover. now: the caller's frame clock; the whole read gives up after `frames` of it.
 * Only for a disc booted from a drive (no Satiator API, no game running), with no helper reply due. */
int cover_load(uint32_t vram, uint16_t* w, uint16_t* ht, uint32_t (*now)(void), uint32_t frames);


/* How cover_load's reads went, for the helper (cdfail.h, C9). step: read_sectors' failing step (1-7), COVER_STEP_NONE
 * (the reads worked, no cover file); 0: the slot was read. hirq, cr: the CD block after the reads.
 * frames: the whole read, by the caller's frame clock; COVER_NO_CLOCK: it has none. */
#define COVER_NO_CLOCK 0xFFFFu
#define COVER_STEP_NONE 8u
typedef struct {
    uint32_t tried, step, reads, drawn, frames;
    uint16_t hirq, cr[4];
} cover_said_t;
extern cover_said_t cover_said;

#endif
