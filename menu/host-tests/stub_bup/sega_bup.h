/* menu/host-tests/stub_bup/sega_bup.h -- the backup library as launcher/bram.c calls it, for test_bram.c. BSD-3-Clause. */
#ifndef STUB_SEGA_BUP_H
#define STUB_SEGA_BUP_H
#include <stdint.h>
typedef int32_t Sint32;
typedef uint32_t Uint32;
typedef uint16_t Uint16;
typedef uint8_t Uint8;
typedef struct { Uint8 filename[12], comment[11], language; Uint32 date, datasize; Uint16 blocksize; } BupDir;
typedef struct { Uint32 totalsize, totalblock, blocksize, freesize, freeblock, datanum; } BupStat;
typedef struct { Uint16 unit_id, partition; } BupConfig;
#define BUP_MAIN_UNIT 1
#define BUP_LIB_ADDRESS 0x1000u
#define OFF 0
void BUP_Init(volatile Uint32 *lib, Uint32 *work, BupConfig *conf);
Sint32 BUP_Stat(Uint32 dev, Uint32 size, BupStat *s);
Sint32 BUP_Dir(Uint32 dev, Uint8 *name, Uint16 cap, BupDir *out);
Sint32 BUP_Read(Uint32 dev, Uint8 *name, volatile Uint8 *data);
Sint32 BUP_Write(Uint32 dev, BupDir *d, volatile Uint8 *data, Uint8 keep);
Sint32 BUP_Verify(Uint32 dev, Uint8 *name, volatile Uint8 *data);
Sint32 BUP_Delete(Uint32 dev, Uint8 *name);
#endif
