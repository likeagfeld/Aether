/* menu/src/omlayout.h -- memory and VRAM layout (docs/ledger.md "M2 memory plan"). BSD-3-Clause. */
#ifndef OMLAYOUT_H
#define OMLAYOUT_H
#define OM_CT(a)               ((a) | 0x20000000u)    /* cache-through alias, HWF-12 */
#define OM_HW_IMAGE_START      0x06004000u            /* 1st Read address, HWF-20 */
#define OM_HW_END_MAX          0x060F0000u            /* SGL work area start (menu/runtime/workarea.c), HWF-12 */
#define OM_LW_GAMESDB          0x00200000u            /* HWF-12 */
#define OM_LW_GAMESDB_MAX      0x00026000u
#define OM_LW_ONLINE           0x00226000u            /* ONLINE.BIN, the Aether Online overlay (tools/sbuild.py) */
#define OM_LW_ONLINE_MAX       0x00016000u
#define OM_LW_VRTILES          0x0023C000u            /* HWF-12; docs/ledger.md: VRTILES.BIN, with GAMES.DB */
#define OM_LW_VRTILES_MAX      0x00004000u            /* ends at OM_LW_ARTTAB; reloaded with it after a launch */
#define OM_LW_ARTTAB           0x00240000u            /* HWF-12 */
_Static_assert(OM_LW_GAMESDB + OM_LW_GAMESDB_MAX == OM_LW_ONLINE, "GAMES.DB runs into ONLINE.BIN");
_Static_assert(OM_LW_ONLINE + OM_LW_ONLINE_MAX == OM_LW_VRTILES, "ONLINE.BIN runs into VRTILES");
_Static_assert(OM_LW_VRTILES + OM_LW_VRTILES_MAX == OM_LW_ARTTAB, "VRTILES runs into the ART.PAK table");
#define OM_LW_ARTTAB_MAX       0x0001E000u            /* 0x20000 - the 8 KB BIGLOGO region above it */
#define OM_LW_BIGLOGO          0x0025E000u            /* HWF-12; docs/ledger.md: BIGLOGO.BIN, from the disc */
#define OM_LW_BIGLOGO_MAX      0x00002000u            /* ends at OM_LW_STAGE; read once a boot, never reloaded */
#define OM_LW_STAGE            0x00260000u            /* HWF-12 */
#define OM_LW_STAGE_MAX        0x0001F000u
#define OM_LW_LBG              0x00268800u            /* docs/ledger.md: LOADBG.BIN's LW region, the */
#define OM_LW_LBG_MAX          0x00016800u            /* stage's top 92,160 B (+0x8800..+0x1F000), checked by a hash */
#define OM_LW_HANDOFF          0x0027F000u            /* HWF-12 */
#define OM_LW_SNAPSHOT         0x00280000u            /* HWF-12 */
/* LWRAM 0x002FF000..0x002FFFF7 is the launcher's .cwxtail and what it stages (cwxplan.h), 0x002FFFF8..0x002FFFFF the
 * warm return's mark: OM_WARM_MAGIC and its complement. The menu reads the mark before its VDP1 snapshot covers both. */
#define OM_WARM_MARK           0x002FFFF8u
#define OM_WARM_MAGIC          0x4F4D5752u            /* "OMWR" */
#define OM_LAUNCHER_LOAD       0x00200000u            /* HWF-12 */
#define OM_LAUNCHER_MAX        0x0007F000u            /* load address .. hand-off block */
#define OM_LAUNCHER_BODY_CAP   (OM_LW_LBG - OM_LAUNCHER_LOAD)   /* the menu reads no body past LOADBG's LW */
#define OM_LAUNCHER_HOP_MIN    0x00201000u            /* get_mpeg_rom(2,2,0x200000) overwrites 4 KB, HWF-19 */
#define OM_LAUNCHER_STACK_TOP  0x0027F000u            /* HWF-12 */
#define OM_VDP1_VRAM           0x05C00000u            /* HWF-12 */
#define OM_VDP1_BYTES          0x00080000u            /* 512 KB, HWF-23 */
#define OM_VRAM_HERO_A         0x10000u               /* CGADDRESS, HWF-08 */
#define OM_VRAM_HERO_B         0x1C800u
#define OM_VRAM_JP_A           0x29000u
#define OM_VRAM_JP_B           0x29A00u
#define OM_VRAM_LUT            0x2A400u               /* 16 x 16-bit, HWF-04 */
#define OM_VRAM_PLACEHOLDER    0x2A420u               /* SENTINEL ONLY since review-13a: not uploaded; its range is now BOOTANIM, VERTAG, FOOTLOGO */
#define OM_VRAM_BOOTANIM       0x2A420u               /* Task 13b, boot only: 2 x 176x128 8 bpp = 45,056 B, ends 0x35420 */
#define OM_VRAM_SAVER          OM_VRAM_BOOTANIM
#define OM_VRAM_VERTAG_L       0x35420u               /* the startup tag (menu/ui/vertag.c): its LUT (32 B) */
#define OM_VRAM_VERTAG_T       0x35E10u               /* its two 4 bpp lines ("FARKUS & RUDGER", "0.3 BETA N"), 96 x 16 each, */
#define OM_VRAM_VERTAG_END     0x36410u
#define OM_VRAM_LOGO           0x35640u
/* Aether Online's name field (ondraw.c): the 37 name keys' title-face glyphs, uploaded once into the free gaps */
#define OM_VRAM_NAMEG_LUT      0x35440u
#define OM_VRAM_CONN           0x35460u               /* ondraw.c: the five connection tags' words, up to OM_VRAM_LOGO */
#define OM_VRAM_NAMEG_A        0x36410u
#define OM_VRAM_NAMEG_A_END    0x36950u
#define OM_VRAM_NAMEG_B        0x36C20u
#define OM_VRAM_NAMEG_B_END    0x37200u
#define OM_VRAM_FOOTLOGO       0x36950u               /* the loading footer's logo, 24x15 RGB555 = 720 B, ends 0x36C1F */
#define OM_VRAM_UI             0x37200u               /* Task 13a UI pool: text/icon textures + their LUTs (uitext.c) */
#define OM_VRAM_UI_END         0x60000u               /* 167,424 B; LUTs on 0x20 boundaries (VDP1_Manual.txt 5.2) */
#define OM_VRAM_GOUR           0x7FE00u
#define OM_VRAM_GOUR_N         32u
/* The cover cache's extra slots (menu/ui/art.c), each a 51,200 B hero + a 2,560 B JP bitmap, stacked down
 * from OM_VRAM_GOUR: C0 and C1 lie above the UI pool (0x60000) in free VRAM */
#define OM_VRAM_CACHE_SLOT     0xD200u                /* 51,200 + 2,560 */
#define OM_VRAM_CACHE0         0x72C00u               /* .. 0x7FDFF */
#define OM_VRAM_CACHE1         0x65A00u               /* .. 0x72BFF */
#define OM_VRAM_CACHE2         0x58800u               /* .. 0x659FF */
#define OM_VRAM_END            0x7FF00u               /* the menu ends here; SGL GouraudRAM 0x7FF00.. (HWF-08) untouched */
#define OM_HERO_PIXELS         25600u                 /* 160x160 = 128x200 */
#define OM_JP_CANVAS_W         160u
#define OM_JP_CANVAS_H         32u
#define OM_LOGO_W              40u
#define OM_LOGO_H              25u                    /* lost its circle; 25 = the header's rows 8..32 above the hairline */
#define OM_FOOTLOGO_W          24u                    /* 22x15 (layout.h LD_LOGO) + 2 transparent columns (HWF-06) */
#define OM_FOOTLOGO_H          15u
#define OM_SNDRAM              0x25A00000u            /* sound RAM, cache-through, 512 KB, 16-bit access (HWF-33) */
#define OM_CRAM                0x25F00000u            /* VDP2 colour RAM, word n at +2n (HWF-09, HWF-30) */
#define OM_V2_N2CEL            0x25E00000u            /* VRAM A0: NBG2 panel cells 0..2, 32 B each (plan D4, HWF-29) */
#define OM_V2_N2MAP            0x25E02000u            /* A0 + 0x2000: NBG2 map, one 1-word 64x64 page (HWF-09) */
#define OM_V2_BMP              0x25E40000u            /* VRAM B0: NBG1 512x256 8-bpp bitmap, 0x20000 B (HWF-28) */
#define OM_V2_BMP_PAL          1u                     /* bitmap palette 1 -> CRAM words 256..511 (HWF-30) */
#define OM_V2_N2PAL            2u                     /* NBG2 palette 2 -> CRAM words 32..47 (HWF-30) */
#define OM_V2_CYC_A0           0x26EEEEEEu            /* N2 PN, N2 CP, CPU (HWF-29) */
#define OM_V2_CYC_A1           0xEEEEEEEEu            /* HWF-29 */
#define OM_V2_CYC_B0           0x55EEEEEEu            /* N1 CP x2 (256 colours), CPU (HWF-29) */
#define OM_V2_CYC_B1           0x044EEEEEu            /* N0 PN, N0 CP x2: SGL's NBG0 is 256-colour (HWF-29 corrected, HWF-41) */
#endif
