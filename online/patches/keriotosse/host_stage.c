/* host_stage.c: ker4_stage.h over a model of VRAM, work RAM, the field clock and the kernel's GFS, driven by test_k4p.py
 * (class Stage):
 *   host_stage STAGE.SPR GAMETTL.SPR < commands
 *   read <name> <sector> <dst> <size> <tries>   a read by the game; TRIES: one letter per try of the disc (the last one
 *     repeats): o read, O read but EXEC never says so, p the drive still seeking after the last byte, d a sector every
 *     250 fields, e an error half way, s silent from the start, h silent half way, n no handle. Prints: result, the
 *     tries, fields, picture reads by GFS_Load, whether the ninth's sector was read, checksum of all memory outside the
 *     block, handles, then of the block on screen: how often a field found it changed, whether it was written before
 *     the last read had ended, whether while VDP1 drew; whether work RAM-L changed outside the spare block.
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
#define LRAM 0x20200000UL
#define SPARE 0x202E0000UL
#define SIZE 0xBEC0
#define CYCLES 477750UL             /* a field; VDP1 draws its list from DRAWS to DRAWN */
#define DRAWS 900UL
#define DRAWN 150000UL

static unsigned char vram[0x80000], hram[0x100000], lram[0x100000], seen[SIZE], *file[2];
static long flen[2];
static const char *tries;
static int ntry, handles, loads, ninth, polls, dirty, changes, early, torn;
static unsigned long phase, sent;   /* cycles into the field; the last VRAM write's cycles still to go */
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
    if (a >= LRAM && a + (unsigned long)w <= LRAM + sizeof lram)
        return lram + (a - LRAM);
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

static void look(void)
{
    if (dirty && memcmp(seen, vram + (BLOCK - VRAM), SIZE)) {
        memcpy(seen, vram + (BLOCK - VRAM), SIZE);
        changes++;
    }
    dirty = 0;
}

static void spend(unsigned long n)
{
    sent -= n < sent ? n : sent;
    for (phase += n; phase >= CYCLES; phase -= CYCLES) {
        put(FIELD, 2, get(FIELD, 2) + 1);
        look();
    }
}

/* The hook's own accesses, at the bus's rates: 7 cycles for 16 bits of work RAM-L, 9 for VDP1's, behind the CPU. */
static unsigned long load(unsigned long a, int w)
{
    spend(a >= LRAM && a < LRAM + sizeof lram ? 7UL * (unsigned long)(w / 2) : 8);
    return get(a, w);
}

static void store(unsigned long a, int w, unsigned long v)
{
    if (a >= VRAM && a < VRAM + sizeof vram) {
        spend(sent + 2);
        sent = 9UL * (unsigned long)(w / 2);
        if (a >= BLOCK && a < BLOCK + SIZE) {
            dirty = 1;
            early |= handles;
            torn |= phase >= DRAWS && phase < DRAWN;
        }
    } else
        spend(a >= LRAM && a < LRAM + sizeof lram ? 7UL * (unsigned long)(w / 2) : 2);
    put(a, w, v);
}

static int drawn(void)
{
    spend(20);
    return phase < DRAWS || phase >= DRAWN;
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
    early |= dirty || changes;
    if (now() == 'n' || f < 0) {
        put(WORK + 0xC0, 4, (unsigned long)-10);
        return 0;
    }
    handles++;
    cur_f = f;
    polls = 0;
    put(HANDLE + 0xA0, 4, 0);
    put(HANDLE + 0x74, 4, 0);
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
    ninth |= cur_f == 0 && cur_s == 192;
    return g == HANDLE && sct == (n + 2047) / 2048 ? 0 : -1;
}

static void bytes(long n)
{
    disc(cur_f, cur_s, cur_d, n);
    put(HANDLE + 0x74, 4, (unsigned long)n);
    if (cur_d == BLOCK)
        dirty = early = 1;
}

static long gfs_exec(unsigned long g)
{
    char c = now();
    long half = cur_n / 4096 * 2048, n;

    if (g != HANDLE)
        return -1;
    polls++;
    spend(CYCLES / 4);
    if (c == 'd') {
        n = polls / 1000 * 2048L;
        if (polls % 1000 == 0)
            bytes(n < cur_n ? n : cur_n);
        return n < cur_n;
    }
    if (polls == 20 && c != 's')
        bytes(half ? half : 512);
    if (c == 's' || c == 'h' || polls < 40)
        return 1;
    if (c == 'e') {
        put(WORK + 0xC0, 4, (unsigned long)-23);
        return -23;
    }
    if (polls == 40)
        bytes(cur_n);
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
#define KS_FIELDS()   ((unsigned short)load(FIELD, 2))
#define KS_DRAWN()    drawn()
#define KS_LD16(a)    ((unsigned)load(a, 2))
#define KS_ST16(a, v) store(a, 2, v)
#define KS_LD32(a)    load(a, 4)
#define KS_ST32(a, v) store(a, 4, v)
#include "ker4_stage.h"

static unsigned long sum(void)
{
    unsigned long h = 2166136261UL, i, a = BLOCK - VRAM;

    for (i = 0; i < sizeof vram; i++)
        if (i < a || i >= a + SIZE)
            h = ((h ^ vram[i]) * 16777619UL) & 0xFFFFFFFFUL;
    for (i = 0; i < sizeof hram; i++)
        if (i != FIELD - HRAM && i != FIELD + 1 - HRAM)
            h = ((h ^ hram[i]) * 16777619UL) & 0xFFFFFFFFUL;
    for (i = 0; i < sizeof lram; i++)
        h = ((h ^ lram[i]) * 16777619UL) & 0xFFFFFFFFUL;
    return h;
}

static int outside(void)
{
    unsigned long i, a = SPARE - LRAM;

    for (i = 0; i < sizeof lram; i++)
        if ((i < a || i >= a + SIZE) && lram[i] != 0x5A)
            return 1;
    return 0;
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
            memset(lram, 0x5A, sizeof lram);
            memset(seen, 0xA5, sizeof seen);
            memset(mem(HANDLE, 1), 0, 0x100);
            put(0x06018C64UL, 4, WORK);
            put(0x06018C6CUL, 4, 0);
            put(0x06018C70UL, 4, 0);
            put(FIELD, 2, 0xFFF0);          /* the counter wraps */
            tries = tr;
            ntry = handles = loads = ninth = dirty = changes = early = torn = 0;
            phase = CYCLES / 5 * 3;
            sent = 0;
            r = ks_stage_read(gfs_name(name), s, dst, n);
            f0 = (unsigned)(get(FIELD, 2) - 0xFFF0) & 0xFFFF;
            look();
            printf("%ld %d %u %d %d %08lx %d %d %d %d %d\n", r, ntry, f0, loads, ninth, sum(), handles, changes, early,
                   torn, outside());
        } else if (!strcmp(cmd, "dump") && sscanf(line, "%*s %511s", line) == 1) {
            f = fopen(line, "wb");
            fwrite(mem(BLOCK, 1), 1, SIZE, f);
            fclose(f);
            puts("ok");
        }
        fflush(stdout);
    }
    return 0;
}
