/* The session's save (lssave.h) for hook.c and host_test.c: the header at LS_SAVE_AT, the data where the switchboard
 * staged it until BACK_CHK's boot Read. The includer defines LS_SAVE_AT and LS_SAVE_REAL(). */
#define LS_SAVE_MAX  0x74C
#define LS_SAVE_DATA       (rsg_save_data)
#define LS_SAVE_HAS_DATA() (rsg_save_data != 0)
#define LS_SAVE_GONE() (LS_SAVE->own = 0)   /* the game answers it with a fresh save: never over the host's */
static volatile unsigned char *rsg_save_data;
#include "lssave.h"
#define SAVE_HEAD 44                        /* magic, len, own, BupDir: the part of struct ls_save kept */

/* hook_boot: a session's valid staged block gives its header to LS_SAVE and keeps its data in place; returns how many
   bytes from stage the boot must not zero. */
static unsigned long rsg_take(volatile struct ls_save *stage, int session)
{
    LS_SAVE->magic = 0;
    rsg_save_data = 0;
    if (!session || stage->magic != LS_SAVE_MAGIC || stage->len > LS_SAVE_MAX)
        return 0;
    ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)stage, SAVE_HEAD);
    stage->magic = 0;                       /* a warm reset or a launch with no save must not find it again */
    if (LS_SAVE->len)                       /* no save: a Write must not land where the game loads */
        rsg_save_data = (volatile unsigned char *)stage + SAVE_HEAD;
    return (SAVE_HEAD + LS_SAVE_MAX + 3) & ~3UL;
}

/* Every BUP call the game makes in a session; the data goes after the first good Read, the save's own. */
long hook_bup(long a, long b, long c, long d, long op)
{
    long r = ls_bup(a, b, c, d, op);

    if (op == LS_B_READ && !r)
        rsg_save_data = 0;
    return r;
}
