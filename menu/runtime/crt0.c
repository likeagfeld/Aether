/* The entry at 0x06004000 is SGL's own SGL_Start (LIBSGL.A, section SLSTART), which jumps to main(). main must not
 * carry a section attribute: SGL_Start must be alone in SLSTART. The rest is as SGL302 SAMPLE/COMMON/CINIT.C. */
#include "sgl.h"

#define SYSTEM_WORK 0x060ffc00                 /* per SGL302 SAMPLE/COMMON/CINIT.C */
#define SYSTEM_SIZE (0x06100000 - 0x060ffc00)

extern Uint32 _bstart, _bend;
extern void ss_main(void);

void main(void)
{
    Uint8 *p;
    for (p = (Uint8 *)&_bstart; p < (Uint8 *)&_bend; p++)
        *p = 0;
    for (p = (Uint8 *)SYSTEM_WORK; p < (Uint8 *)(SYSTEM_WORK + SYSTEM_SIZE); p++)
        *p = 0;
    ss_main();
    for (;;)
        ;
}
