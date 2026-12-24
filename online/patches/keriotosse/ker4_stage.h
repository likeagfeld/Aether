/* ker4_stage.h: the VS stage select's disc reads (hook.c, host_stage.c). STAGE.SPR has pictures for stages 1-8 only, so
 * the ninth is drawn here. The includer defines the KS_ accessors and the kernel's calls (GFS, by their SBL names). */
#ifndef KER4_STAGE_H
#define KER4_STAGE_H

#define KS_BLOCK     0x25C63780UL    /* VDP1 VRAM: the sign's frames, then the picture. On screen during a read */
#define KS_SPARE     0x202E0000UL    /* work RAM-L: the next block until it is whole. Free once the select is up: the
                                        modules that use it (MENU.SPR, GAME.WIN) load it again, GAME.WIN lower */
#define KS_SIZE      0xBEC0L
#define KS_SIGN      0x6A60UL        /* bytes of sign frames */
#define KS_W         120
#define KS_H         90
#define KS_NINTH     (8 * 24)        /* STAGE.SPR's sector for stage 9: the board's graphics */
#define KS_GFS       0x06018C64UL    /* -> the kernel's GFS work */
#define KS_TITLE_SCT (8 * 7 + 5)     /* GAMETTL.SPR: stage 9's block, the sector with its English line */
#define KS_TITLE_AT  0x100UL         /* the line in that sector: 13 rows of 128 bytes, 88 the letters, 87 their shade */
#define KS_TITLE_H   13

#define KS_TRIES  2
#define KS_WAIT   300u               /* fields without a byte before a try ends: a seek can take over a second */

/* GFS_Load's own calls, but ended by the clock: the kernel's wait has no limit once a byte is in. 1: all read. */
static int ks_try(long fid, long sct, long size)
{
    unsigned short at = KS_FIELDS();
    unsigned long g = KS_OPEN(fid), n = 0, now;
    long r = -1;

    if (!g)
        return 0;
    if (KS_SEEK(g, sct, 0) >= 0 && KS_NWREAD(g, (size + 2047) >> 11, KS_SPARE, size) >= 0) {
        KS_TRPARA(g, 0x7FFFFFFFL);
        do {
            r = KS_EXEC(g);
            if (r > 0 && KS_LD32(g + 0xA0) == 6 &&              /* all of it transferred, and the drive not seeking */
                ((long)KS_LD32(0x06018C6CUL) < (long)KS_LD32(g + 0x54) || KS_LD32(0x06018C70UL) != 2))
                r = 0;
            now = KS_LD32(g + 0x74);                            /* the bytes moved so far */
            if (now != n) {
                n = now;
                at = KS_FIELDS();
            }
        } while (r > 0 && (unsigned short)(KS_FIELDS() - at) < KS_WAIT);
    }
    KS_CLOSE(g);
    return !r;
}

static int ks_load(long fid, long sct, long size)
{
    int n;

    for (n = 0; n < KS_TRIES; n++)
        if (ks_try(fid, sct, size))
            return 1;
    return 0;
}

/* The spare block to the screen's, once VDP1 has drawn this field's list and before it starts on the next. */
static void ks_show(void)
{
    unsigned long d = KS_BLOCK, s = KS_SPARE;
    unsigned short at = KS_FIELDS();
    int n;

    while (KS_FIELDS() == at)
        ;
    at = KS_FIELDS();
    for (n = 0; n < 200 && KS_DRAWN(); n++)                     /* the last list's end, until the buffers change */
        ;
    while (!KS_DRAWN() && KS_FIELDS() == at)
        ;
    for (; d != KS_BLOCK + KS_SIZE; d += 32, s += 32) {
        KS_ST32(d, KS_LD32(s));
        KS_ST32(d + 4, KS_LD32(s + 4));
        KS_ST32(d + 8, KS_LD32(s + 8));
        KS_ST32(d + 12, KS_LD32(s + 12));
        KS_ST32(d + 16, KS_LD32(s + 16));
        KS_ST32(d + 20, KS_LD32(s + 20));
        KS_ST32(d + 24, KS_LD32(s + 24));
        KS_ST32(d + 28, KS_LD32(s + 28));
    }
    for (; s != KS_SPARE; s -= 4)                               /* the same memory after a read that failed */
        KS_ST32(s - 4, 0);
}

/* A plain dark picture and an empty sign, over the spare block; TITLE: the line, from the block's first sector. */
static void ks_plain(int title)
{
    unsigned long a = KS_SPARE + KS_SIGN, i;
    int x, y, ty;
    unsigned v, t;

    for (y = 0; y < KS_H; y++) {
        ty = y - (KS_H - KS_TITLE_H) / 2;
        for (x = 0; x < KS_W; x++, a += 2) {
            v = 0;                                              /* transparent, as the other pictures' margin */
            if (x >= 4 && x < KS_W - 4 && y >= 4 && y < KS_H - 4)
                v = x == 4 || x == KS_W - 5 || y == 4 || y == KS_H - 5 ? 0xB129 : 0x9042;
            if (title && ty >= 0 && ty < KS_TITLE_H) {
                i = KS_TITLE_AT + (unsigned long)ty * 128 + (unsigned long)x + (128 - KS_W) / 2;
                t = KS_LD16(KS_SPARE + (i & ~1UL));
                t = i & 1 ? t & 0xFF : t >> 8;
                if (t)
                    v = t == 88 ? 0xFFFF : 0xB9CE;
            }
            KS_ST16(a, v);
        }
    }
    for (i = 0; i < KS_SIGN; i += 2)
        KS_ST16(KS_SPARE + i, 0);
}

/* In place of GFS_Load. A picture's read: the same answer and the same kernel error word however the disc behaved. */
static long ks_stage_read(long fid, long sct, unsigned long dst, long size)
{
    unsigned long err, e;

    if (dst != KS_BLOCK || size != KS_SIZE)
        return KS_LOAD(fid, sct, dst, size);
    err = KS_LD32(KS_GFS) + 0xC0;
    e = KS_LD32(err);
    if (sct == KS_NINTH)
        ks_plain(ks_load(KS_NAME("GAMETTL.SPR"), KS_TITLE_SCT, 2048));
    else if (!ks_load(fid, sct, size))
        ks_plain(0);
    ks_show();
    KS_ST32(err, e);
    return size;
}

#endif
