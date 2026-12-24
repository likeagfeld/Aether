/* Host build of vf2save.h over patches/common/lssave.h for test_mkvf2.py. stdin, one command per line:
 *   file LEN HEX | cart LEN HEX        VFIGHTER_ON in this console's own backup RAM / on its cartridge (none at first)
 *   stage N OWN LEN HEX                a staged block (N: session or not; HEX is padded to LEN), then vf2_take
 *   boot | save HEX                    the game's boot (state 0), call by call as in AAAVF2.BIN; its later write
 *   write NAME HEX | read NAME probe|game | getdate | setdate | stat
 *                                      one vf2_bup call on device 0; prints "= ret" (a game read prints the bytes)
 *   title | end                        the title init's vf2_title; the session ends (S.seats 0)
 *   quiet                              no "R" lines from here
 *   dump                               "S len own name data(0/1) datahex8"
 *   own                                "F len hex8": the file in this console's own backup RAM
 * Every call passed to the console's own backup RAM prints "R op" ("new" for a write that may not overwrite). */
#include <stdio.h>
#include <string.h>

#define MAX 0x2CA8
static struct { int seats; } S;         /* lsnet.h's, for a mutated LS_SAVE_ON() */
static unsigned long head[11], stage[(44 + MAX + 0x100) / 8], data[MAX / 8 + 2], game[MAX / 8 + 2];
static unsigned char file[2][MAX];      /* the console's devices: internal backup RAM, cartridge */
static int flen[2], cart, quiet;        /* cart: there is one */

static long real(long op, long a, long b, long c, long d)
{
    const unsigned char *dir = (const unsigned char *)b;
    unsigned long *tb = (unsigned long *)c;

    if (!quiet)
        printf("R %ld%s\n", op, op == 4 && d ? " new" : "");
    if (op == 9)
        return 0x77;
    if (a < 0 || a > cart)
        return 1;
    if (op == 3) {
        tb[5] = 1;
        return 0;
    }
    if (op == 4) {
        if (strncmp((const char *)dir, "VFIGHTER_ON", 11))
            return 4;
        if (flen[a] && d)
            return 6;
        flen[a] = dir[30] << 8 | dir[31];
        memcpy(file[a], (const void *)c, (size_t)flen[a]);
        return 0;
    }
    if (op == 5 || op == 6) {
        if (!flen[a] || strncmp((const char *)dir, "VFIGHTER_ON", 11))
            return 5;
        if (op == 5)
            memcpy((void *)c, file[a], (size_t)flen[a]);
        else
            flen[a] = 0;
    }
    return 0;
}

#define LS_SAVE_AT   ((unsigned long)head)
#define LS_SAVE_REAL(op, a, b, c, d) real(op, a, b, c, d)
#define LS_BE32(p)   ((unsigned long)(p)[0] << 24 | (unsigned long)(p)[1] << 16 | (p)[2] << 8 | (p)[3])
#define VF2_DATA_AT  ((unsigned long)data)
#define VF2_SAVE_BUF ((unsigned long)game)
#include "vf2save.h"

static void bupdir(unsigned char *d, const char *name, unsigned long size)
{
    memset(d, 0, 36);
    strncpy((char *)d, name, 11);
    d[28] = size >> 24, d[29] = size >> 16, d[30] = size >> 8, d[31] = size;
}

static int hex(const char *h, unsigned char *out)
{
    unsigned v;
    int n;

    for (n = 0; h[2 * n] && sscanf(h + 2 * n, "%2x", &v) == 1; n++)
        out[n] = (unsigned char)v;
    return n;
}

static void show(const char *what, const void *p)
{
    const unsigned char *b = p;

    printf("%s %02x%02x%02x%02x\n", what, b[0], b[1], b[2], b[3]);
}

/* AAAVF2.BIN's save module and its boot (state 0, 0x06004500-0x0600463A): the same calls on the same conditions, its
   variables by their addresses' last three digits (0x0609F8xx, 0x060AECxx). */
static int v874, v884, v888, v88c, v890, v892, vC60[3], vCB8[3], vCF4[3];
static unsigned char low[MAX];

static long bup(const char *what, long a, long b, long c, long d, long op)
{
    long r = vf2_bup(a, b, c, d, op);

    printf("%s %ld = %ld\n", what, a, r);
    return r;
}

static long rd(const char *what, long dev, const char *name, void *to)      /* 0x0603765C */
{
    unsigned char dir[36];

    bupdir(dir, name, 0);
    return bup(what, dev, (long)dir, (long)to, 0, LS_B_READ);
}

static void defaults(void)                                                  /* 0x06036DF0, and 0x0603356C */
{
    memset(game, 0, MAX);
    memcpy(game, "\xde\xfa\x17\x01", 4);
}

static void wr(void)                                                        /* 0x06037270 */
{
    unsigned char dir[36];

    if (!v892) {
        v88c = 10;
        return;
    }
    bupdir(dir, VF2_SAVE_NAME, MAX);
    v88c = (int)bup("write", v874, (long)dir, (long)game, 0, LS_B_WRITE);
}

static void stats(void)                                                     /* 0x06036F54 */
{
    unsigned long tb[6];
    int i;

    for (i = 0; i < 3; i++) {
        tb[5] = 0;
        vC60[i] = !bup("stat", i, MAX, (long)tb, 0, LS_B_STAT);
        vCB8[i] = vC60[i] && tb[5];
    }
}

static void probe(void)                                                     /* 0x06037038 */
{
    int i;

    v884 = v888 = v88c = 0;
    for (i = 0; i < 3; i++)
        vCF4[i] = vC60[i] && !(v884 = (int)rd("probe", i, VF2_SAVE_NAME, data));
    for (i = 0; i < 3; i++)
        if (vCF4[i]) {
            v874 = i;
            return;
        }
    for (i = 0; i < 3 && !vCB8[i]; i++)
        ;
    if (i == 3) {
        v890 = 9;
        return;
    }
    v874 = i;
    defaults();
    wr();
    if (!v88c)
        vCF4[v874] = 1;
}

static void load(void)                                                      /* 0x06037194 */
{
    if (v892 && !v890)
        v888 = (int)rd("read", v874, VF2_SAVE_NAME, game);
}

static int check(void)                                                      /* 0x060372FC: 1 shows the save message */
{
    unsigned char dir[36];

    if (!v892)
        return 0;
    v892 = !v890 && !v888 && !v88c;
    if (v892)
        return 0;
    if (v890)
        return 1;
    if (!v888)
        return v88c != 0;
    v892 = 1;
    bupdir(dir, VF2_SAVE_NAME, 0);
    bup("delete", v874, (long)dir, 0, 0, LS_B_DELETE);
    defaults();
    wr();
    if (!v88c)
        v888 = 0;
    return 1;
}

static void boot(void)                                                      /* 0x06004500 */
{
    int message;

    v874 = v884 = v888 = v88c = v890 = 0;
    v892 = 1;
    rd("debug", v874, "VF2_VWM__GZ", low);                                  /* 0x060371F0 */
    defaults();
    stats();
    probe();
    load();
    if (vCF4[0] && vCF4[1]) {
        printf("device choice\n");                                          /* state 35 */
        return;
    }
    load();
    message = check();
    show(message ? "boots, message, plays" : "boots, plays", game);
}

int main(void)
{
    char cmd[16], name[16], where[8], h[8192];
    static unsigned char buf[0x3000], dir[36];
    struct ls_save *st = (struct ls_save *)stage;
    unsigned long tb[6];
    int n, own, len;

    while (scanf("%15s", cmd) == 1) {
        if (!strcmp(cmd, "file") || !strcmp(cmd, "cart")) {
            n = cmd[0] == 'c';
            cart |= n;
            (void)!scanf("%d %8191s", &flen[n], h);
            memset(file[n], 0, MAX);
            hex(h, file[n]);
        } else if (!strcmp(cmd, "stage")) {
            (void)!scanf("%d %d %d %8191s", &S.seats, &own, &len, h);
            memset(stage, 0x5a, sizeof(stage));
            st->magic = LS_SAVE_MAGIC;
            st->own = (unsigned short)own;
            st->len = (unsigned short)len;
            if (len) {                          /* with no save the switchboard writes no more than this */
                bupdir(st->dir, VF2_SAVE_NAME, (unsigned long)len);
                memset(st->data, 0, MAX);
                hex(h, st->data);
            }
            memset(data, 0, sizeof(data));      /* hook_boot zeroes the high RAM before it takes the save */
            vf2_take(st, S.seats);
            printf("T %d\n", st->magic == LS_SAVE_MAGIC);
        } else if (!strcmp(cmd, "boot"))
            boot();
        else if (!strcmp(cmd, "write")) {
            (void)!scanf("%15s %8191s", name, h);
            n = hex(h, buf);
            bupdir(dir, name, (unsigned long)n);
            n = (int)vf2_bup(0, (long)dir, (long)buf, 0, LS_B_WRITE);
            printf("= %d\n", n);
        } else if (!strcmp(cmd, "save")) {      /* the game's own later write: the image, whole, after 4 new bytes */
            (void)!scanf("%8191s", h);
            hex(h, (unsigned char *)game);
            wr();
        } else if (!strcmp(cmd, "read")) {
            (void)!scanf("%15s %7s", name, where);
            bupdir(dir, name, 0);
            memset(game, 0, 8);
            n = (int)vf2_bup(0, (long)dir, strcmp(where, "game") ? (long)data : (long)game, 0, LS_B_READ);
            printf("= %d", n);
            if (!strcmp(where, "game"))
                show("", game);
            else
                printf("\n");
        } else if (!strcmp(cmd, "getdate"))
            printf("= %ld\n", vf2_bup(0x12345678, (long)buf, 0, 0, VF2_B_GETDATE));
        else if (!strcmp(cmd, "setdate"))
            printf("= %ld\n", vf2_bup(0, 0, 0, 0, LS_B_SETDATE));
        else if (!strcmp(cmd, "stat"))
            printf("= %ld\n", vf2_bup(0, MAX, (long)tb, 0, LS_B_STAT));
        else if (!strcmp(cmd, "title"))
            vf2_title();
        else if (!strcmp(cmd, "end"))
            S.seats = 0;
        else if (!strcmp(cmd, "quiet"))         /* no "R" lines: what the game sees */
            quiet = 1;
        else if (!strcmp(cmd, "dump")) {
            printf("S %d %u %.11s %d", LS_SAVE->magic == LS_SAVE_MAGIC ? LS_SAVE->len : -1, LS_SAVE->own,
                   (const char *)LS_SAVE->dir, vf2_save_data != 0);
            show("", data);
        } else if (!strcmp(cmd, "own")) {
            printf("F %d", flen[0]);
            show("", file[0]);
        }
        fflush(stdout);
    }
    return 0;
}
