/* menu/host-tests/stub_sgl/sgl.h -- the names of SGL that the menu uses, for `compiles` (host): its files are only
 * compiled against it, so the values mean nothing but the pad's. A new SGL call gets its line here. BSD-3-Clause. */
#ifndef OM_STUB_SGL_ALL_H
#define OM_STUB_SGL_ALL_H
#include <stdint.h>
typedef uint8_t Uint8;
typedef int8_t Sint8;
typedef uint16_t Uint16;
typedef int16_t Sint16;
typedef uint32_t Uint32;
typedef int32_t Sint32;
typedef int Bool;
typedef int32_t FIXED;
typedef struct { Uint16 Hsize, Vsize, CGadr, HVsize; } TEXTURE;
typedef struct {
    Uint16 CTRL, LINK, PMOD, COLR, SRCA, SIZE;
    Sint16 XA, YA, XB, YB, XC, YC, XD, YD;
    Uint16 GRDA, DMMY;
} SPRITE;
typedef struct { Uint8 id, ext; Uint16 data, push, pull; Uint32 *more; } PerDigital;
typedef struct { Uint16 year; Uint8 month, date, hour, minute, second, dummy; } SmpcDateTime;
typedef struct { Uint8 cond; SmpcDateTime rtc; Uint8 ctg, area; Uint16 system; Uint32 smem; } SmpcStatus;
extern PerDigital *Smpc_Peripheral;
extern SmpcStatus *Smpc_Status;
extern Uint8 Per_Connect1, Per_Connect2;
#define BACK_CRAM 0x25F00000
#define toFIXED(x) ((FIXED)((x) * 65536.0))

enum {
    OK, SMPC_RESENA, SMPC_RESDIS, SMPC_NO_WAIT, SMPC_MASK_RESD, SMPC_MASK_STE, SMPC_MASK_MONTH, TV_320x224, CRM16_1024,
    SMPC_AREA_JP, SMPC_AREA_AJ_NTSC, SMPC_AREA_NA, SMPC_AREA_SA_NTSC, SMPC_AREA_KO, SMPC_AREA_AJ_PAL, SMPC_AREA_EU_PAL,
    SMPC_AREA_SA_PAL,
    NBG0ON, NBG1ON, NBG2ON, NBG3ON, RBG0ON, BACKON, SPRON, NBG0OFF, NBG1OFF, NBG2OFF, NBG3OFF, RBG0OFF,
    COL_TYPE_16, COL_TYPE_256, COL_TYPE_32768, CHAR_SIZE_1x1, PL_SIZE_1x1, PNB_1WORD, CN_12BIT, BM_512x256,
    CC_RATE, CC_TOP, CC_PR_CN, ECdis, SPdis, CL16Look, CL256Bnk, CL32KRGB, CL_Gouraud
};

enum {                                                  /* SL_DEF.H's own values: test_padstart runs ui/pad.c */
    PER_DGT_TL = 1 << 3, PER_DGT_TZ = 1 << 4, PER_DGT_TY = 1 << 5, PER_DGT_TX = 1 << 6, PER_DGT_TR = 1 << 7,
    PER_DGT_TB = 1 << 8, PER_DGT_TC = 1 << 9, PER_DGT_TA = 1 << 10, PER_DGT_ST = 1 << 11,
    PER_DGT_KU = 1 << 12, PER_DGT_KD = 1 << 13, PER_DGT_KL = 1 << 14, PER_DGT_KR = 1 << 15
};

void slInitSystem(Uint16 tv, TEXTURE *tex, Sint8 framerate);
void slSynch(void);
void slIntFunction(void (*fn)(void));
Bool slGetStatus(void);
Bool slIntBackCancel(void);
Bool slSetPortMode2(Uint8 mode);
Bool slRequestCommand(Uint8 command, Uint8 wait);
Bool slSlaveOffWait(void);
Bool slSoundOff(void);
Bool slSystemReset(void);
void slCashPurge(void);
void slSetSprite(SPRITE *command, FIXED z);
void *slLocate(Uint16 x, Uint16 y);
void slPrint(char *text, void *where);
void slScrDisp(Uint32 planes);
void slScrCycleSet(Uint32 a0, Uint32 a1, Uint32 b0, Uint32 b1);
void slColRAMMode(Uint16 mode);
void slBack1ColSet(void *address, Uint16 colour);
void slBackColTable(void *table);
void slBitMapNbg0(Uint16 colours, Uint16 size, void *address);
void slCharNbg0(Uint16 colours, Uint16 size);
void slBitMapNbg1(Uint16 colours, Uint16 size, void *address);
void slBMPaletteNbg1(Uint16 palette);
void slCharNbg2(Uint16 colours, Uint16 size);
void slPageNbg2(void *cells, void *colours, Uint16 data);
void slPlaneNbg2(Uint16 size);
void slMapNbg2(void *a, void *b, void *c, void *d);
void slScrPosNbg1(FIXED x, FIXED y);
void slScrPosNbg2(FIXED x, FIXED y);
void slZoomNbg1(FIXED x, FIXED y);
void slPriorityNbg0(Uint16 n);
void slPriorityNbg1(Uint16 n);
void slPriorityNbg2(Uint16 n);
void slPrioritySpr0(Uint16 n);
void slPrioritySpr1(Uint16 n);
void slColOffsetOn(Uint16 planes);
void slColOffsetOff(Uint16 planes);
void slColOffsetAUse(Uint16 planes);
void slColOffsetBUse(Uint16 planes);
void slColOffsetA(Sint16 r, Sint16 g, Sint16 b);
void slColOffsetB(Sint16 r, Sint16 g, Sint16 b);
void slColorCalc(Uint16 flags);
void slColorCalcOn(Uint16 planes);
void slColRateNbg2(Uint16 rate);
void slColRateSpr0(Uint16 rate);
void slColRateSpr1(Uint16 rate);
void slColRateSpr2(Uint16 rate);
void slColRateSpr3(Uint16 rate);
void slSpriteCCalcCond(Uint16 condition);
void slSpriteCCalcNum(Uint16 priority);
#endif
