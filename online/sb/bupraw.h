/* bupraw.h - one named save from the internal backup RAM, read straight from its blocks (never written).
 * Pure apart from the reader it is given, so the host tests build it too. */

#ifndef BUPRAW_H
#define BUPRAW_H

#include <stdint.h>

#define BUPRAW_DIR 36                /* SBL BupDir: name 12, comment 11, language, date, datasize, blocksize, pad */

/* rd(i): logical byte i of the device (64-byte blocks; the internal RAM keeps them on odd addresses).
 * Writes the save's BupDir then its data to out; returns their length, 0 when a formatted device has no such save, -1
 * for anything else (the save is broken or longer than max, the device not formatted). */
int bupraw_find(uint8_t (*rd)(uint32_t i), const char* name, uint8_t* out, int max);

/* The save this console offers a session: its own (n from bupraw_find), else the disc's default (BupDir and data,
 * deflen bytes), copied to save. Returns the length, 0 for none. */
int bupraw_share(uint8_t* save, int n, int max, const uint8_t* def, int deflen);

/* What a session uses of the save its helper gave (got bytes, -1: none): got when it is this disc's own (the name,
 * the BupDir's data size its own, at most max), else 0, no save. */
int bupraw_session(const uint8_t* save, int got, const char* name, int max);

/* Whether the game writes its save here: the session's save is this console's own (the helper's word), and its file is
 * the one that came (mine from bupraw_find now, got from the helper, each with its CRC) or there is none to lose. */
int bupraw_own(int mine, uint32_t mine_crc, int got, uint32_t got_crc, int own);

/* The hook's block for a session (lssave.h's struct ls_save) at out: always the magic, then the data length, own,
 * and the n bytes bupraw_session passed. Returns its length. */
int bupraw_block(uint8_t* out, const uint8_t* save, int n, int own);

/* The internal backup RAM at 0x00180000. */
uint8_t bupraw_internal(uint32_t i);

#endif
