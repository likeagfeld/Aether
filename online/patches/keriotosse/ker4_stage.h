/* ker4_stage.h: the VS stage select's disc reads (hook.c, host_stage.c). STAGE.SPR has pictures for stages 1-8 only, so
 * the ninth is drawn here. The includer defines the KS_ accessors and the kernel's calls (GFS, by their SBL names). */
#ifndef KER4_STAGE_H
#define KER4_STAGE_H

#define KS_BLOCK     0x25C63780UL    /* VDP1 VRAM: the sign's frames, then the picture */
#define KS_SIZE      0xBEC0L
#define KS_SIGN      0x6A60UL        /* bytes of sign frames */
#define KS_W         120
#define KS_H         90
#define KS_NINTH     (8 * 24)        /* STAGE.SPR's sector for stage 9: the board's graphics */
#define KS_GFS       0x06018C64UL    /* -> the kernel's GFS work */
#define KS_TITLE_SCT (8 * 7 + 5)     /* GAMETTL.SPR: stage 9's block, the sector with its English line */
#define KS_TITLE_AT  0x100UL         /* the line in that sector: 13 rows of 128 bytes, 88 the letters, 87 their shade */
#define KS_TITLE_H   13

#define KS_TRIES  3
#define KS_TRY    90u                /* fields for one try */
#define KS_ALL    180u               /* and for all of them */

/* GFS_Load's own calls, but ended by the clock: the kernel's wait has no limit once a byte is in. 1: all read. */
static int ks_try(long fid, long sct, unsigned long dst, long size, unsigned short start)
{
    unsigned short at = KS_FIELDS();
    unsigned long g = KS_OPEN(fid);
    long r = -1;

    if (!g)
        return 0;
    if (KS_SEEK(g, sct, 0) >= 0 && KS_NWREAD(g, (size + 2047) >> 11, dst, size) >= 0) {
        KS_TRPARA(g, 0x7FFFFFFFL);
        do {
            r = KS_EXEC(g);
            if (r > 0 && KS_LD32(g + 0xA0) == 6 &&              /* all of it transferred, and the drive not seeking */
                ((long)KS_LD32(0x06018C6CUL) < (long)KS_LD32(g + 0x54) || KS_LD32(0x06018C70UL) != 2))
                r = 0;
        } while (r > 0 && (unsigned short)(KS_FIELDS() - at) < KS_TRY &&
                 (unsigned short)(KS_FIELDS() - start) < KS_ALL);
    }
    KS_CLOSE(g);
    return !r;
}

static int ks_load(long fid, long sct, unsigned long dst, long size)
{
    unsigned short start = KS_FIELDS();
    int n;

    for (n = 0; n < KS_TRIES && (unsigned short)(KS_FIELDS() - start) < KS_ALL; n++)
        if (ks_try(fid, sct, dst, size, start))
            return 1;
    return 0;
}

/* A plain dark picture and an empty sign, over the whole block; TITLE: the line, from the block's first sector. */
static void ks_plain(int title)
{
    unsigned long a = KS_BLOCK + KS_SIGN, i;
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
                t = KS_LD16(KS_BLOCK + (i & ~1UL));
                t = i & 1 ? t & 0xFF : t >> 8;
                if (t)
                    v = t == 88 ? 0xFFFF : 0xB9CE;
            }
            KS_ST16(a, v);
        }
    }
    for (i = 0; i < KS_SIGN; i += 2)
        KS_ST16(KS_BLOCK + i, 0);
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
        ks_plain(ks_load(KS_NAME("GAMETTL.SPR"), KS_TITLE_SCT, KS_BLOCK, 2048));
    else if (!ks_load(fid, sct, dst, size))
        ks_plain(0);
    KS_ST32(err, e);
    return size;
}

#endif
