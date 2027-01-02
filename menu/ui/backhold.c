/* menu/ui/backhold.c -- see backhold.h. The picture is menu/launcher/lreturn.c's: a 512 x 256 RGB bitmap at VRAM's start and
 * a back screen color a line after it. BSD-3-Clause. */
#include "backhold.h"
#include "sgl.h"
#include "omlayout.h"
#include "onboot.h"

#define PICTURE   ((void *)0x25E00000)
#define ROWS_FROM 50u                   /* the logo, its orbit and the line: the rest of the picture is empty */
#define ROWS_TO   170u
#define SPARE     ((void *)0x25C40000)  /* VDP1's memory from its middle: nothing is there before the menu's textures */
#define SKY_TABLE ((void *)0x25E38000)
#define SKY_AT    (0x38000u / 4u)
#define CYC_RGB   0x4444EEEEu           /* a 32,768-color bitmap takes 4 reads; the CPU has the rest */
#define CYC_CPU   0xEEEEEEEEu

static uint8_t s_to;
static char s_line[OM_BACK_LINE + 1u];

int om_back_take(void)
{
    const volatile uint8_t *note = (const volatile uint8_t *)OM_CT(OM_WARM_NOTE);
    uint32_t i;
    s_to = note[0] <= OM_BACK_ROOM ? note[0] : OM_BACK_NONE;
    for (i = 0; i < OM_BACK_LINE && note[1 + i]; i++) s_line[i] = (char)note[1 + i];
    return s_to;
}

int om_back_to(void) { return s_to; }
const char *om_back_line(void) { return s_line; }

static void copy(void *to, const void *from)
{
    volatile Uint32 *d = (volatile Uint32 *)to;
    const volatile Uint32 *s = (const volatile Uint32 *)from;
    uint32_t i, y;
    for (y = ROWS_FROM; y < ROWS_TO; y++)
        for (i = 0; i < 160u; i++) d[y * 256u + i] = s[y * 256u + i];
    for (i = 0; i < 128u; i++) d[SKY_AT + i] = s[SKY_AT + i];
}

void om_back_save(void) { copy(SPARE, PICTURE); }

void om_back_hold(void)
{
    copy(PICTURE, SPARE);
    slScrCycleSet(CYC_RGB, CYC_RGB, CYC_CPU, CYC_CPU);
    slBitMapNbg0(COL_TYPE_32768, BM_512x256, PICTURE);
    slBackColTable(SKY_TABLE);
    slPriorityNbg0(7);
    slScrDisp(NBG0ON | NBG1OFF | NBG2OFF | NBG3OFF | RBG0OFF);
}

void om_back_release(void)
{
    slCharNbg0(COL_TYPE_256, CHAR_SIZE_1x1);
    slBack1ColSet((void *)BACK_CRAM, 0x0000);
}
