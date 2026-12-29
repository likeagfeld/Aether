/* menu/src/onstamp.h -- an online disc's own ids: the 64-byte stamp at user-data byte 1024 of Track 01's sector 16.
 * Its spec is online/tools/roomdisc.py (STAMP_LBA, STAMP_AT, STAMP_SIZE; parse_stamp). BSD-3-Clause. */
#ifndef OM_ONSTAMP_H
#define OM_ONSTAMP_H
#include <stdint.h>
#define OM_STAMP_LBA     16u
#define OM_STAMP_AT      1024u
#define OM_STAMP_SIZE    64u
#define OM_STAMP_TRAILER 69u                /* ROOM_DO's bytes after its first 6: status, match id, the stamp */
/* the trailer's status byte */
enum { OM_DS_READ = 0,                      /* a whole, right stamp */
       OM_DS_NOSTAMP = 1,                   /* no valid stamp: the disc's ids are unknown ("update this disc") */
       OM_DS_SILENT = 2,                    /* the card did not answer */
       OM_DS_ABSENT = 3 };                  /* the game is not on this card */
/* never sent: a reader's "not yet" for a read nobody pressed for -- the card's games are still to be read, nothing
 * was asked of the card, ask again */
#define OM_DS_LATER 0xFFu
/* 1: s is a stamp as parse_stamp takes one: "AOID", version 1, length 60, zlib's CRC-32 of bytes 0-59 in 60-63, no
 * match id or sent CRC of 0. Anything else: the ids are unknown, never 0 and never some of them */
int om_stamp_ok(const uint8_t *s);
/* a card read's result (om_satfs_stamp's rc, and the 64 bytes when it is 0) as the status byte */
uint8_t om_stamp_status(int rc, const uint8_t *stamp);
/* the trailer: status, the match id of the game the menu looked up (big-endian), then the stamp as read -- zeros
 * unless the status is OM_DS_READ */
void om_stamp_trailer(uint8_t out[OM_STAMP_TRAILER], uint8_t status, uint32_t game, const uint8_t *stamp);
#endif
