/* The session's save (lssave.h) for hook.c and vf2save_host.c: the header at LS_SAVE_AT, the data at VF2_DATA_AT from
 * hook_boot to the title's init (the boot reads it twice). The includer defines LS_SAVE_AT, LS_SAVE_REAL() and
 * VF2_DATA_AT. */
#define LS_SAVE_MAX  0x2CA8
#define LS_SAVE_DATA       (vf2_save_data)
#define LS_SAVE_HAS_DATA() (vf2_save_data != 0)
#define LS_SAVE_ON() (LS_SAVE->magic == LS_SAVE_MAGIC)     /* past the session's end too: the image is the host's */
static volatile unsigned char *vf2_save_data;
static unsigned short vf2_own;          /* LS_SAVE->own from the title's init on; 0 until then */
static unsigned short vf2_new;          /* the host has no save: its boot may create one */
#include "lssave.h"

#define VF2_SAVE_NAME "VFIGHTER_ON"     /* mkvf2.py SAVE_NAME */
#ifndef VF2_SAVE_BUF
#define VF2_SAVE_BUF  0x0023C000        /* the game's save image (mkvf2.py SAVE_BUF) */
#endif
#define VF2_B_GETDATE 9
#define SAVE_HEAD 44                    /* magic, len, own, BupDir: the part of struct ls_save at LS_SAVE_AT */

/* hook_boot: a session's staged block gives its header to LS_SAVE and its data to VF2_DATA_AT. A save of another size
   than the game's is played but never written back; one too long to keep is no save. */
static void vf2_take(volatile struct ls_save *stage, int session)
{
    int i;

    LS_SAVE->magic = 0;
    vf2_save_data = 0;
    if (!session || stage->magic != LS_SAVE_MAGIC)
        return;
    ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)stage, SAVE_HEAD);
    stage->magic = 0;                   /* a warm reset must not find it again */
    vf2_own = LS_SAVE->own && (!LS_SAVE->len || LS_SAVE->len == LS_SAVE_MAX);
    vf2_new = vf2_own && !LS_SAVE->len;
    LS_SAVE->own = 0;
    if (LS_SAVE->len > LS_SAVE_MAX)
        LS_SAVE->len = 0;
    if (!LS_SAVE->len)
        for (i = 0; i < 36; i++)        /* not staged: each console's own leftover */
            LS_SAVE->dir[i] = 0;
    ls_save_copy((volatile unsigned char *)VF2_DATA_AT, stage->data, LS_SAVE->len);
    vf2_save_data = (volatile unsigned char *)VF2_DATA_AT;
}

/* The title's init: the fight loader takes VF2_DATA_AT, and from here on a write is the player's. */
static void vf2_title(void)
{
    vf2_save_data = 0;
    LS_SAVE->own = vf2_own;
}

/* Every BUP call in a session: only the online save exists, a write of any other file is refused alike on every
   console, GetDate stays the console's own. The game answers a failed Read into its image with Delete and a Write of
   its defaults, so the host's file is not written after one. */
LS_SAVE_ATTR long vf2_bup(long a, long b, long c, long d, long op)
{
    static const unsigned char want[] = VF2_SAVE_NAME;
    const unsigned char *n = (const unsigned char *)b;
    long r;
    int i;

    if (op == VF2_B_GETDATE)
        return LS_SAVE_REAL(op, a, b, c, d);
    if (op == LS_B_WRITE && LS_SAVE_ON())
        for (i = 0; i < (int)sizeof(want); i++)
            if (n[i] != want[i])
                return LS_BUP_FULL;
    r = ls_bup(a, b, c, d, op);
    if (op == LS_B_READ && r && (unsigned long)c == VF2_SAVE_BUF)
        LS_SAVE->own = vf2_own = vf2_new = 0;
    if (op == LS_B_WRITE && !r && vf2_save_data && vf2_new) {
        vf2_new = 0;
        if (LS_SAVE_REAL(op, a, b, c, 1))       /* 1: never over a file (the host's, not shared) */
            vf2_own = 0;
    }
    return r;
}
