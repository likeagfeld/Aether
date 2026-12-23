/* cover.h - a Lite disc's COVER.BIN (mkdisc.py's slot, filled by the Card Manager): the game's cover for its screens.
 * Copyright (c) 2026 Farkus, BSD-3-Clause, docs/licences.md (Aether's notice). */
#ifndef SB_COVER_H
#define SB_COVER_H

#include <stdint.h>

#define COVER_SLOT  53248u                          /* mkdisc.py COVER_SIZE */
/* The whole read's limit, 1.5 s: three times a good read (30 fields), and with the clean-up's 4 x 0.25 s well inside the
 * helper's PRESENT_S (sbhelper.py, 4.0 s of silence: this Saturn is gone). */
#define COVER_FRAMES(fps) ((fps) * 3u / 2u)
#define COVER_BYTES (16u + 160u * 160u * 2u)        /* the header and the larger hero (128x200 is the same) */

/* dir[0..len): directory records; the root's file COVER.BIN of COVER_SLOT bytes -> its lba and size */
int cover_find(const uint8_t* dir, uint32_t len, uint32_t* lba, uint32_t* size);
/* the header: AECV, then the width and height (u16 BE) of one of the menu's two hero sizes */
int cover_ok(const uint8_t* h, uint16_t* w, uint16_t* ht);
/* reads COVER.BIN from the disc in the drive into VDP1 VRAM at vram (byte offset, 8-aligned, COVER_SLOT free);
 * 1 with its size when it holds a cover. now: the caller's frame clock, fps: its rate; the read gives up after
 * COVER_FRAMES. Only for a disc booted from a drive (no Satiator API, no game running), with no helper reply due. */
int cover_load(uint32_t vram, uint16_t* w, uint16_t* ht, uint32_t (*now)(void), uint32_t fps);
/* cover_load cleans up after itself, twice if need be. Still not clean: cover_left is the step that failed (< 0), and
 * each cover_clean tries again, 0.5 s at most. Both 0: the CD block is as a launch expects it. */
int cover_left(void);
int cover_clean(uint32_t (*now)(void), uint32_t fps);

#endif
