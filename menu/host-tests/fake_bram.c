/* menu/host-tests/fake_bram.c -- host stand-in for menu/launcher/bram.c: the backup RAM as a record table. Block
 * counts differ from the planner's estimate on purpose; writes and deletes can fail or tear. BSD-3-Clause. */
#include <stdlib.h>
#include <string.h>
#include "bram.h"
#include "om_fmt.h"

#define MAXREC 600
#define TOTAL  512u
#define SYSBL  2u
typedef struct { om_bup_dir d; uint8_t *data; int broken; } rec;
static rec s_r[MAXREC], s_other[MAXREC];   /* s_other: the device not selected (om_bram_use) */
static int s_n, s_init, s_nother, s_dev;
int fake_bram_cart;             /* a cartridge is plugged in (device 1) */
int fake_bram_inits, fake_bram_calls, fake_bram_extra, fake_bram_unformat;
int fake_bram_cart_unformat, fake_bram_formats;   /* the cartridge unformatted; BUP_Format calls that formatted */
int fake_bram_lists, fake_bram_reads;   /* the save swap's cost (test_pgscost.c): listings and record reads */
int fake_bram_del_first;        /* BUP_Write deletes the old record before it finds no room (as Yabause's) */
int fake_bram_spoil;            /* so many writes land with a wrong byte, and BUP_Verify finds it */
int fake_bram_stat_rc;          /* BUP_Stat's failure */
int fake_bram_writes;           /* BUP_Write + BUP_Delete calls that reached the device (the backup's gate) */
/* the device's raw header; by default what BUP_Stat says. fake_bram_raw_sig[dev] = 1: the "BackUpRam Format"
 * signature is there even if BUP_Stat calls the device unformatted; fake_bram_raw_flaky[dev] = 1: two reads differ */
int fake_bram_raw_sig[2], fake_bram_raw_flaky[2];
extern int fake_dead;
int fake_mutate(void);
int fake_fault(char kind, int library);     /* fake_satiator.c: one count over the card's commands and these */
#define FAULT(kind) do { int _f = fake_fault(kind, 1); if (_f) return _f; } while (0)

static uint32_t blocks_of(uint32_t size) { return (size + 4u + 57u) / 58u + (uint32_t)fake_bram_extra; }

static uint32_t used(void)
{
    uint32_t u = SYSBL;
    int i;
    for (i = 0; i < s_n; i++) u += s_r[i].d.blocks;
    return u;
}

static int find(const char name[12])
{
    char a[12], b[12];
    int i;
    if (!om_bup_name_norm(a, name)) return -2;
    for (i = 0; i < s_n; i++)
        if (om_bup_name_norm(b, s_r[i].d.name) && !memcmp(b, s_r[i].d.name, 11) && !memcmp(a, b, 12)) return i;
    return -1;
}

/* one with something behind its name's end: BUP_Dir finds it by the name, and no other call does */
static int find_half(const char name[12])
{
    char b[12];
    int i;
    for (i = 0; i < s_n; i++) if (om_bup_name_norm(b, s_r[i].d.name) && !memcmp(name, b, 12)) return i;
    return -1;
}

void fake_bram_reset(void)
{
    int i;
    for (i = 0; i < s_n; i++) free(s_r[i].data);
    for (i = 0; i < s_nother; i++) free(s_other[i].data);
    s_n = s_nother = s_dev = 0;
    fake_bram_cart = 0;
    s_init = 0;
    fake_bram_inits = fake_bram_calls = fake_bram_extra = fake_bram_unformat = fake_bram_writes = 0;
    fake_bram_cart_unformat = fake_bram_formats = 0;
    memset(fake_bram_raw_sig, 0, sizeof fake_bram_raw_sig);
    memset(fake_bram_raw_flaky, 0, sizeof fake_bram_raw_flaky);
}

/* test setup: a record put straight in (no fault counting) */
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date)
{
    rec *r = &s_r[s_n++];
    memset(r, 0, sizeof *r);
    strncpy(r->d.name, name, 11);
    memcpy(r->d.comment, "TEST", 5);
    r->d.language = 1;
    r->d.date = date;
    r->d.datasize = size;
    r->d.blocks = (uint16_t)blocks_of(size);
    r->data = (uint8_t *)malloc(size ? size : 1);
    memcpy(r->data, data, size);
}

/* test setup: a record removed straight away (another menu's session; no fault counting) */
void fake_bram_del(const char *name)
{
    char n[12];
    int k;
    memset(n, 0, 12);
    strncpy(n, name, 11);
    if ((k = find(n)) < 0) return;
    free(s_r[k].data);
    memmove(&s_r[k], &s_r[k + 1], (size_t)(s_n - k - 1) * sizeof s_r[0]);
    s_n--;
}

int fake_bram_count(void) { return s_n; }
const om_bup_dir *fake_bram_dir(int i) { return &s_r[i].d; }
const uint8_t *fake_bram_data(int i, int *broken) { *broken = s_r[i].broken; return s_r[i].data; }
int fake_bram_find(const char *name)
{
    char n[12];
    memset(n, 0, 12);
    strncpy(n, name, 11);
    return find(n);
}

int om_bram_use(uint32_t dev)
{
    static rec t[MAXREC];
    int k;
    fake_bram_calls++;
    if (!s_init) return OM_BRAM_E_NOINIT;
    FAULT('U');
    if (dev > 1u || (dev && !fake_bram_cart)) return OM_BRAM_E_NOUNIT;
    if ((int)dev != s_dev) {                    /* swap the two record tables */
        memcpy(t, s_r, sizeof t); memcpy(s_r, s_other, sizeof t); memcpy(s_other, t, sizeof t);
        k = s_n; s_n = s_nother; s_nother = k;
        s_dev = (int)dev;
    }
    return (dev ? fake_bram_cart_unformat : fake_bram_unformat) ? OM_BUP_UNFORMAT : 0;   /* BUP_Stat's answer */
}

static void fake_raw(uint32_t dev, uint8_t out[OM_BUP_RAW], int second)
{   /* the signature on the odd bytes, as the console memory's data bytes sit on the bus */
    static const char sig[] = "BackUpRam Format";
    uint32_t i;
    memset(out, 0, OM_BUP_RAW);
    if (!(dev ? fake_bram_cart_unformat : fake_bram_unformat) || fake_bram_raw_sig[dev])
        for (i = 0; i < 64u; i++) out[2u * i + 1u] = (uint8_t)sig[i % 16u];
    if (second && fake_bram_raw_flaky[dev]) out[100] ^= 0x5Au;
}

/* bram.h om_bram_raw_blank: the real verdict (bupfile.c) over the fake device's raw header */
int om_bram_raw_blank(uint32_t dev)
{
    uint8_t a[OM_BUP_RAW], b[OM_BUP_RAW];
    if (!s_init || dev > 1u || (dev && !fake_bram_cart)) return 0;
    fake_raw(dev, a, 0);
    fake_raw(dev, b, 1);
    return om_bup_raw_blank(a, b);
}

/* bram.h om_bram_format_blank: only an unformatted device is formatted (its records gone, none there anyway), and only
 * with an unsigned raw header, as bram.c */
int om_bram_format_blank(uint32_t dev)
{
    int rc = om_bram_use(dev), i;
    if (rc != OM_BUP_UNFORMAT) return rc ? rc : OM_BRAM_E_FORMATTED;
    if (!om_bram_raw_blank(dev)) return OM_BRAM_E_FORMATTED;
    if ((rc = fake_mutate()) < 0) return rc;          /* an injected failure: nothing done */
    if (rc) { fake_dead = 1; return OM_BRAM_E_SMPC; }  /* a power cut */
    for (i = 0; i < s_n; i++) free(s_r[i].data);
    s_n = 0;
    if (dev) fake_bram_cart_unformat = 0; else fake_bram_unformat = 0;
    fake_bram_formats++;
    return 0;
}

int om_bram_init(uint8_t *lib, uint8_t *work)
{
    if (s_dev) om_bram_use(0);
    (void)lib; (void)work;
    fake_bram_inits++;
    fake_bram_calls++;
    if (fake_dead) return OM_BRAM_E_SMPC;
    FAULT('B');
    s_init = 1;
    return fake_bram_unformat ? OM_BUP_UNFORMAT : 0;
}

int om_bram_info_get(uint32_t datasize, om_bram_info *i)
{
    fake_bram_calls++;
    if (!s_init) return OM_BRAM_E_NOINIT;
    if (fake_dead) return OM_BUP_NON;
    FAULT('I');
    if (fake_bram_stat_rc) return fake_bram_stat_rc;
    memset(i, 0, sizeof *i);
    i->totalblock = TOTAL; i->blocksize = 64; i->totalsize = TOTAL * 64u;
    i->freeblock = TOTAL - used(); i->freesize = i->freeblock * 64u;
    i->datanum = datasize ? i->freeblock / blocks_of(datasize) : 0;
    return 0;
}

int om_bram_stat(uint32_t *free_blocks, uint32_t *block_size)
{
    om_bram_info i;
    int rc = om_bram_info_get(0, &i);
    if (rc) return rc;
    *free_blocks = i.freeblock;
    *block_size = i.blocksize;
    return 0;
}

int om_bram_list(om_bup_dir *out, uint32_t cap, uint32_t *n)
{
    int i;
    fake_bram_calls++;
    fake_bram_lists++;
    *n = 0;
    if (!s_init) return OM_BRAM_E_NOINIT;
    if (fake_dead) return OM_BUP_NON;
    FAULT('L');
    for (i = 0; i < s_n && (uint32_t)i < cap; i++) out[i] = s_r[i].d;
    *n = (uint32_t)s_n;
    return (uint32_t)s_n > cap ? OM_E_TABLESIZE : 0;
}

int om_bram_read(const char name[12], uint8_t *buf, uint32_t cap, om_bup_dir *d)
{
    int k;
    fake_bram_calls++;
    fake_bram_reads++;
    if (!s_init) return OM_BRAM_E_NOINIT;
    if (fake_dead) return OM_BUP_NON;
    FAULT('R');
    if ((k = find(name)) == -2) return OM_E_FIELD;
    if (k < 0 && (k = find_half(name)) < 0) return OM_BUP_NOTFOUND;
    *d = s_r[k].d;
    if (!s_dev && d->datasize > OM_BRAM_IMAGE) return OM_BUP_BROKEN;
    if (find(name) < 0) return OM_BUP_NOTFOUND;
    if (cap < d->datasize) return OM_E_FULL;
    if (s_r[k].broken) return OM_BUP_BROKEN;
    memcpy(buf, s_r[k].data, d->datasize);
    return 0;
}

int om_bram_write(const om_bup_dir *d, const uint8_t *data)
{
    int k, m;
    uint32_t need = blocks_of(d->datasize), have;
    rec *r;
    fake_bram_calls++;
    if (!s_init) return OM_BRAM_E_NOINIT;
    if (fake_dead) return OM_BUP_NON;
    FAULT('W');
    if ((k = find(d->name)) == -2) return OM_E_FIELD;
    have = TOTAL - used() + (k >= 0 ? s_r[k].d.blocks : 0u);
    if (need > have) {
        if (fake_bram_del_first && k >= 0) { free(s_r[k].data); s_r[k] = s_r[--s_n]; }
        return OM_BUP_NOMEM;
    }
    fake_bram_writes++;
    if ((m = fake_mutate()) < 0) return m;
    if (k < 0) { k = s_n++; memset(&s_r[k], 0, sizeof s_r[k]); }
    r = &s_r[k];
    free(r->data);
    r->d = *d;
    om_bup_name_norm(r->d.name, d->name);
    r->d.blocks = (uint16_t)need;
    r->data = (uint8_t *)malloc(d->datasize ? d->datasize : 1);
    memcpy(r->data, data, d->datasize);
    r->broken = 0;
    if (m) {                                   /* the power went during the write: a torn record */
        if (d->datasize) r->data[0] ^= 0x5A;
        r->broken = 1;
        fake_dead = 1;
        return OM_BUP_NON;
    }
    if (fake_bram_spoil && d->datasize) {
        fake_bram_spoil--;
        r->data[0] ^= 0x5A;
        return OM_BUP_NOMATCH;
    }
    return 0;
}

int om_bram_delete(const char name[12])
{
    int k, m;
    fake_bram_calls++;
    if (!s_init) return OM_BRAM_E_NOINIT;
    if (fake_dead) return OM_BUP_NON;
    FAULT('D');
    if ((k = find(name)) == -2) return OM_E_FIELD;
    if (k < 0) return OM_BUP_NOTFOUND;
    fake_bram_writes++;
    if ((m = fake_mutate()) < 0) return m;
    if (m) { s_r[k].broken = 1; fake_dead = 1; return OM_BUP_NON; }
    free(s_r[k].data);
    memmove(&s_r[k], &s_r[k + 1], (size_t)(s_n - k - 1) * sizeof s_r[0]);
    s_n--;
    return 0;
}

const om_bram_unit *om_bram_units(void) { static om_bram_unit u[3] = { { 1, 1 } }; return u; }
/* bram.h om_bram_image: not the chip's layout, but every record, damaged ones too, is in it */
int om_bram_image(uint8_t out[OM_BRAM_IMAGE])
{
    uint32_t at = 0;
    int i;
    FAULT('G');
    memset(out, 0, OM_BRAM_IMAGE);
    for (i = 0; i < s_n; i++) {
        const om_bup_dir *d = &s_r[i].d;
        if (at + sizeof *d + d->datasize > OM_BRAM_IMAGE) break;
        memcpy(out + at, d, sizeof *d);
        memcpy(out + at + sizeof *d, s_r[i].data, d->datasize);
        at += (uint32_t)sizeof *d + d->datasize;
    }
    return 0;
}

uint32_t om_bram_lib_entry(void) { return 0x7D600u; }
int om_bram_reset_mode(void) { return 1; }

/* a record whose head is spoiled: a size no save has, or a name that is no text */
void fake_bram_bad_size(const char *name)
{
    int k = fake_bram_find(name);
    if (k >= 0) { s_r[k].d.datasize = 0x65000064u; s_r[k].broken = 1; }
}
void fake_bram_bad_name(const char *name)
{
    int k = fake_bram_find(name);
    if (k >= 0) memcpy(s_r[k].d.name, "\x83\x91", 2);
}

void fake_bram_bad_tail(const char *name)
{   /* half of the name written: the library compares all 11 bytes, and no call can ask for these */
    int k = fake_bram_find(name);
    if (k >= 0) memcpy(s_r[k].d.name + 1, "\0\0X", 3);
}

/* a record torn in place (as a power cut during the game's own save), for the backup's tests */
void fake_bram_tear(const char *name)
{
    int k = fake_bram_find(name);
    if (k >= 0) s_r[k].broken = 1;
}
