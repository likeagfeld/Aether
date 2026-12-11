/* menu/src/bupfile.h -- the per-game save file. BSD-3-Clause. */
#ifndef OM_BUPFILE_H
#define OM_BUPFILE_H
#include <stdint.h>

#define OM_BUP_HDR     64u
#define OM_BUP_MAGIC   "Vmem"
#define OM_BUP_NAME    12u           /* 11 characters + NUL (HWF-72) */
#define OM_BUP_COMMENT 11u           /* 10 characters + NUL, raw bytes (Shift-JIS in real files) */
#define OM_BUP_SLOTS   10u           /* slot 0..9 */

/* The library's return codes (HWF-72; SEGA_BUP.H:41-48), so portable code can name them */
#define OM_BUP_NON         1         /* not connected */
#define OM_BUP_UNFORMAT    2
#define OM_BUP_WPROTECT    3
#define OM_BUP_NOMEM       4         /* not enough memory: BUP_Write on a full device (SMPBUP1.C:389) */
#define OM_BUP_NOTFOUND    5
#define OM_BUP_FOUND       6         /* a same-name record exists (BUP_Write with owsw ON) */
#define OM_BUP_NOMATCH     7         /* BUP_Verify: the data differ */
#define OM_BUP_BROKEN      8

/* Field order and sizes are BupDir's. */
typedef struct { char name[12]; char comment[11]; uint8_t language; uint32_t date, datasize; uint16_t blocks; } om_bup_dir;

/* OM_E_FIELD when d->name fails om_bup_name_norm (the name is written NUL-padded). save_id/stats/unused are 0; the
 * date goes to 0x28 and 0x34. */
int om_bup_encode_hdr(const om_bup_dir *d, uint8_t out[OM_BUP_HDR]);
/* OM_E_MAGIC: not "Vmem" */
int om_bup_decode_hdr(const uint8_t *in, uint32_t len, om_bup_dir *d);
int om_bup_name_ok(const char name[12]);      /* 1: 1..11 printable ASCII (0x20-0x7E), then NUL to byte 11 */
/* A record listed by the BIOS goes through this before it is written anywhere. */
int om_bup_name_norm(char out[12], const char in[12]);

int om_bup_slot_path(char *out, uint32_t cap, const char *base, const char *folder, uint32_t slot,
                     const char name[12]);

/* SPEC §5.16: a reader keys a folder's files on the record name in their headers, never on the file name
 * (89 of the 326 files in Kai's release SAVES tree are named otherwise). */
int om_bup_prefer(const uint8_t *a, const char *fa, const uint8_t *b, const char *fb);

/* The launcher's error-screen line: "BRAM: NOT FORMATTED", "BRAM: FULL", ... for the codes above, else
 * "BRAM: <op> FAILED rc=<rc>". Always NUL-terminated within cap. */
void om_bup_msg(char *out, uint32_t cap, const char *op, int rc);
/* 1 only when both reads are identical and the signature is in none of three layouts -- the odd bytes, the
 * even bytes, every byte -- with 4 or more of a copy's 16 characters in place counting as present. */
#define OM_BUP_RAW 128u
int om_bup_raw_blank(const uint8_t a[OM_BUP_RAW], const uint8_t b[OM_BUP_RAW]);
uint32_t om_bup_mm_size(uint32_t bytes);
#endif
