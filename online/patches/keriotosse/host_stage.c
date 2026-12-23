/* host_stage.c: ker4_stage.h over a model of VRAM, work RAM and the kernel's GFS, driven by test_k4p.py (class Stage):
 *   host_stage STAGE.SPR GAMETTL.SPR < commands
 *   read <name> <sector> <dst> <size> <tries>   a read by the game; TRIES: one letter per try of the disc (the last one
 *     repeats): o read, O read but EXEC never says so, p the drive still seeking after the last byte, e an error half
 *     way, s silent from the start, h silent half way, n no handle. Prints: result, the tries, fields, picture reads
 *     by GFS_Load, whether the ninth's sector went to the picture, checksum of all memory outside the block, handles.
 *   dump <file>      the block's bytes */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define VRAM 0x25C00000UL
#define HRAM 0x06000000UL
#define BLOCK 0x25C63780UL
#define WORK 0x06018C80UL           /* the GFS work (0x06018C64 points at it) */
#define HANDLE 0x0601A000UL
#define FIELD 0x060FFC22UL

static unsigned char vram[0x80000], hram[0x100000], *file[2];
static long flen[2];
static const char *tries;
static int ntry, handles, loads, ninth, polls;
static long cur_f, cur_s, cur_n;
static unsigned long cur_d;

static unsigned char *mem(unsigned long a, int w)
{
    if (a & (unsigned long)(w - 1)) {
        printf("unaligned %lx\n", a);
        exit(3);
    }
    if (a >= VRAM && a + (unsigned long)w <= VRAM + sizeof vram)
        return vram + (a - VRAM);
    if (a >= HRAM && a + (unsigned long)w <= HRAM + sizeof hram)
        return hram + (a - HRAM);
    printf("bad address %lx\n", a);
    exit(3);
}

static unsigned long get(unsigned long a, int w)
{
    unsigned char *p = mem(a, w);
    unsigned long v = 0;

    while (w--)
        v = v << 8 | *p++;
    return v;
}

static void put(unsigned long a, int w, unsigned long v)
{
    unsigned char *p = mem(a, w);

    while (w--)
        p[w] = (unsigned char)v, v >>= 8;
}

static void disc(long f, long s, unsigned long dst, long n)
{
    if (s * 2048 + n > flen[f]) {
        printf("past the file\n");
        exit(3);
    }
    memcpy(mem(dst, 1), file[f] + s * 2048, (size_t)n);
    mem(dst + (unsigned long)n - 1, 1);
}

static long gfs_name(const char *n)
{
    return !strcmp(n, "STAGE.SPR") ? 0 : !strcmp(n, "GAMETTL.SPR") ? 1 : -1;
}

static long gfs_load(long f, long s, unsigned long dst, long n)
{
    loads += dst == BLOCK;
    if (n >= 0)
        disc(f, s, dst, n);
    return n < 0 ? 1234 : n;
}

static char now(void)
{
    int n = (int)strlen(tries);

    return tries[ntry <= n ? ntry - 1 : n - 1];
}

static unsigned long gfs_open(long f)
{
    ntry++;
    if (now() == 'n' || f < 0) {
        put(WORK + 0xC0, 4, (unsigned long)-10);
        return 0;
    }
    handles++;
    cur_f = f;
    polls = 0;
    put(HANDLE + 0xA0, 4, 0);
    return HANDLE;
}

static long gfs_seek(unsigned long g, long s, long from)
{
    cur_s = s;
    return g == HANDLE && !from ? s : -1;
}

static long gfs_nwread(unsigned long g, long sct, unsigned long dst, long n)
{
    cur_d = dst;
    cur_n = n;
    ninth |= cur_f == 0 && cur_s == 192 && dst == BLOCK;
    return g == HANDLE && sct == (n + 2047) / 2048 ? 0 : -1;
}

static long gfs_exec(unsigned long g)
{
    char c = now();
    long half = cur_n / 4096 * 2048;

    if (g != HANDLE)
        return -1;
    if (++polls % 4 == 0)
        put(FIELD, 2, get(FIELD, 2) + 1);
    if (polls == 20 && c != 's')
        disc(cur_f, cur_s, cur_d, half ? half : 512);
    if (c == 's' || c == 'h' || polls < 40)
        return 1;
    if (c == 'e') {
        put(WORK + 0xC0, 4, (unsigned long)-23);
        return -23;
    }
    if (polls == 40)
        disc(cur_f, cur_s, cur_d, cur_n);
    if (c == 'o')
        return 0;
    put(HANDLE + 0xA0, 4, 6);
    put(HANDLE + 0x54, 4, 20500);
    put(0x06018C6CUL, 4, c == 'O' ? 20499 : 20500);
    put(0x06018C70UL, 4, 2);
    return c == 'p' && polls >= 80 ? 0 : 1;
}

static void gfs_close(unsigned long g)
{
    handles -= g == HANDLE;
    memset(mem(HANDLE, 1), 0, 0x100);
    put(0x06018C6CUL, 4, 0);        /* the drive's place and status: every read leaves its own */
    put(0x06018C70UL, 4, 0);
}

#define KS_LOAD   gfs_load
#define KS_NAME   gfs_name
#define KS_OPEN   gfs_open
#define KS_SEEK   gfs_seek
#define KS_NWREAD gfs_nwread
#define KS_TRPARA(g, n) (void)((g) + (unsigned long)(n))
#define KS_EXEC   gfs_exec
#define KS_CLOSE  gfs_close
#define KS_FIELDS()   ((unsigned short)get(FIELD, 2))
#define KS_LD16(a)    ((unsigned)get(a, 2))
#define KS_ST16(a, v) put(a, 2, v)
#define KS_LD32(a)    get(a, 4)
#define KS_ST32(a, v) put(a, 4, v)
#include "ker4_stage.h"

static unsigned long sum(void)
{
    unsigned long h = 2166136261UL, i, a = BLOCK - VRAM;

    for (i = 0; i < sizeof vram; i++)
        if (i < a || i >= a + 0xBEC0)
            h = ((h ^ vram[i]) * 16777619UL) & 0xFFFFFFFFUL;
    for (i = 0; i < sizeof hram; i++)
        if (i != FIELD - HRAM && i != FIELD + 1 - HRAM)
            h = ((h ^ hram[i]) * 16777619UL) & 0xFFFFFFFFUL;
    return h;
}

int main(int argc, char **argv)
{
    char line[512], cmd[32], name[64], tr[64];
    unsigned long dst;
    long s, n, r;
    int i;
    unsigned f0;
    FILE *f;

    for (i = 0; i < 2 && i + 1 < argc; i++) {
        f = fopen(argv[i + 1], "rb");
        fseek(f, 0, SEEK_END);
        flen[i] = ftell(f);
        rewind(f);
        file[i] = malloc((size_t)flen[i]);
        if (fread(file[i], 1, (size_t)flen[i], f) != (size_t)flen[i])
            return 2;
        fclose(f);
    }
    while (fgets(line, sizeof line, stdin)) {
        sscanf(line, "%31s", cmd);
        if (!strcmp(cmd, "read") && sscanf(line, "%*s %63s %ld %lx %ld %63s", name, &s, &dst, &n, tr) == 5) {
            memset(vram, 0xA5, sizeof vram);
            memset(hram, 0x5A, sizeof hram);
            memset(mem(HANDLE, 1), 0, 0x100);
            put(0x06018C64UL, 4, WORK);
            put(0x06018C6CUL, 4, 0);
            put(0x06018C70UL, 4, 0);
            put(FIELD, 2, 0xFFF0);          /* the counter wraps */
            tries = tr;
            ntry = handles = loads = ninth = 0;
            r = ks_stage_read(gfs_name(name), s, dst, n);
            f0 = (unsigned)(get(FIELD, 2) - 0xFFF0) & 0xFFFF;
            printf("%ld %d %u %d %d %08lx %d\n", r, ntry, f0, loads, ninth, sum(), handles);
        } else if (!strcmp(cmd, "dump") && sscanf(line, "%*s %511s", line) == 1) {
            f = fopen(line, "wb");
            fwrite(mem(BLOCK, 1), 1, 0xBEC0, f);
            fclose(f);
            puts("ok");
        }
        fflush(stdout);
    }
    return 0;
}
