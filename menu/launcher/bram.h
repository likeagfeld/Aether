/* menu/launcher/bram.h -- the console's internal backup RAM through the BIOS backup library. BSD-3-Clause. */
#ifndef OM_BRAM_H
#define OM_BRAM_H
#include <stdint.h>
#include "bupfile.h"

#define OM_BRAM_LIB_BYTES  16384u     /* "The size of the library is 16 Kbytes" */
#define OM_BRAM_WORK_BYTES 8192u      /* "A work area size of 8192 bytes is required" */
#define OM_BRAM_GUARD      4u         /* a canary word after each buffer, checked after BUP_Init */
/* the caller's buffers: 4-aligned, OM_BRAM_LIB_BYTES + OM_BRAM_GUARD and OM_BRAM_WORK_BYTES + OM_BRAM_GUARD */
#define OM_BRAM_BUF_BYTES  (OM_BRAM_LIB_BYTES + OM_BRAM_WORK_BYTES + 2u * OM_BRAM_GUARD)

#define OM_BRAM_E_NOLIB    -140        /* the BIOS's BUP_Init pointer (0x06000358) is 0 or odd */
#define OM_BRAM_E_OVERRUN  -141        /* the library wrote past a buffer (a guard word changed) */
#define OM_BRAM_E_NOINIT   -142        /* a call before a successful om_bram_init */
#define OM_BRAM_E_NOUNIT   -143        /* BupConfig[0] does not report the built-in memory (unit_id 1) */
#define OM_BRAM_E_SMPC     -144        /* the SMPC never took RESDISA/RESENAB (SF stayed set) */
#define OM_BRAM_E_FORMATTED -145       /* om_bram_format_blank: the device is formatted, so it is never formatted */

#define OM_BRAM_E_UNSTEADY  -146        /* asked twice, and the two answers differ */

typedef struct { uint32_t totalsize, totalblock, blocksize, freesize, freeblock, datanum; } om_bram_info;   /* BupStat */
typedef struct { uint16_t unit_id, partition; } om_bram_unit;                                               /* BupConfig */

int om_bram_init(uint8_t *lib, uint8_t *work);                 /* BUP_Init, then BUP_Stat(0): 0, OM_BUP_UNFORMAT, ... */
/* The save manager only. */
int om_bram_use(uint32_t dev);
/* out is looked at again by the reads up to the next write or delete */
int om_bram_list(om_bup_dir *out, uint32_t cap, uint32_t *n);  /* BUP_Dir(0, "", cap): OM_E_TABLESIZE when over cap,
                                                                  *n = the full count, cap entries filled */
int om_bram_stat(uint32_t *free_blocks, uint32_t *block_size);
int om_bram_info_get(uint32_t datasize, om_bram_info *i);      /* the whole BupStat; datanum for datasize */
/* d: the record's entry (BUP_Dir). OM_E_FULL when cap < datasize; with cap > datasize the byte after the data is a
 * guard (OM_BRAM_E_OVERRUN if the library wrote it) */
int om_bram_read(const char name[12], uint8_t *buf, uint32_t cap, om_bup_dir *d);
int om_bram_write(const om_bup_dir *d, const uint8_t *data);   /* BUP_Write (owsw OFF: overwrite), then BUP_Verify */
int om_bram_delete(const char name[12]);
#define OM_BRAM_IMAGE 32768u
/* the console's memory as its chip holds it, byte for byte: what an emulator keeps as a .BKR file */
int om_bram_image(uint8_t out[OM_BRAM_IMAGE]);
#ifdef OM_SV_POPUP
int om_bram_format_blank(uint32_t dev);
/* 1 only when the device's raw header, read twice straight from the bus (bupfile.h om_bup_raw_blank), has
 * no "BackUpRam Format"; 0 for a signature, an unsteady read, no device or no Init. */
int om_bram_raw_blank(uint32_t dev);
#endif
#ifdef OM_L1_HARNESS
int om_bram_format(void);                                      /* BUP_Format(0): erases every record. The L1 harness's
                                                                  launcher only; not in LAUNCHER.BIN */
#endif
const om_bram_unit *om_bram_units(void);                       /* BupConfig[3] from the last Init */
uint32_t om_bram_lib_entry(void);                              /* *(0x06000358) as read by the last Init */
int om_bram_reset_mode(void);                                  /* RESD read by the last Init: 0 enabled, 1 disabled,
                                                                  < 0 unread */
#endif
