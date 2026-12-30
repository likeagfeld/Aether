/* menu/launcher/bram.c -- see bram.h. BSD-3-Clause. */
#include <stddef.h>
#include <string.h>
#include "sega_bup.h"
#include "bram.h"
#include "om_fmt.h"
#include "smpcpad.h"

/* om_bup_dir is passed straight to BUP_Dir/BUP_Write: its layout must be BupDir's */
_Static_assert(sizeof(om_bup_dir) == sizeof(BupDir), "om_bup_dir size != BupDir");
_Static_assert(offsetof(om_bup_dir, comment) == offsetof(BupDir, comment), "comment");
_Static_assert(offsetof(om_bup_dir, language) == offsetof(BupDir, language), "language");
_Static_assert(offsetof(om_bup_dir, date) == offsetof(BupDir, date), "date");
_Static_assert(offsetof(om_bup_dir, datasize) == offsetof(BupDir, datasize), "datasize");
_Static_assert(offsetof(om_bup_dir, blocks) == offsetof(BupDir, blocksize), "blocks");
_Static_assert(sizeof(om_bram_info) == sizeof(BupStat), "om_bram_info != BupStat");
_Static_assert(sizeof(om_bram_unit) == sizeof(BupConfig), "om_bram_unit != BupConfig");

#define GUARD_WORD 0xCAFE5A5Au
#define DEV_BUILTIN 0u                 /* device 0: built-in memory (ST-162-R1 BUP_Init table) */
#define FIND_MAX 8u                    /* BUP_Dir hits kept when looking one name up (prefix matches) */

static BupConfig s_conf[3];
static uint32_t s_entry, s_ok, s_dev;    /* s_dev: the device the calls below use (om_bram_use) */
static uint32_t s_name[3];             /* 12 B, 4-aligned */
static BupDir s_find[FIND_MAX];
static const om_bup_dir *s_all;         /* the device's last listing, 0 once it may differ from the device */
static uint32_t s_nall;
static BupStat s_stat;

static const uint8_t *nm(const char name[12])
{   /* the name, NUL-padded, in a 4-aligned copy; NULL for a bad name (om_bup_name_norm) */
    return om_bup_name_norm((char *)s_name, name) ? (const uint8_t *)s_name : 0;
}

/* The reset button's mode is read once, before the first RESDISA (om_smpc_resd: SMPC status OREG0 bit 6,
 * SMPC_Manual.txt:1536-1550), and restored after every guarded call: RESENAB only if it was enabled. */
static int s_resd = -1;              /* 0 enabled, 1 disabled, < 0 not read */
static int reset_off(void) { return om_smpc_cmd_b(OM_SMPC_RESDISA) ? OM_BRAM_E_SMPC : 0; }
static int reset_on(int rc)
{
    int r = s_resd == 0 ? om_smpc_cmd_b(OM_SMPC_RESENAB) : 0;
    return rc ? rc : r ? OM_BRAM_E_SMPC : 0;
}

int om_bram_reset_mode(void) { return s_resd; }

const om_bram_unit *om_bram_units(void) { return (const om_bram_unit *)s_conf; }
uint32_t om_bram_lib_entry(void) { return s_entry; }

int om_bram_init(uint8_t *lib, uint8_t *work)
{
    volatile uint32_t *lg = (volatile uint32_t *)(lib + OM_BRAM_LIB_BYTES);
    volatile uint32_t *wg = (volatile uint32_t *)(work + OM_BRAM_WORK_BYTES);
    int rc;
    s_ok = 0;
    s_all = 0;
    s_dev = DEV_BUILTIN;
    s_entry = BUP_LIB_ADDRESS;
    if (!s_entry || (s_entry & 1u))
        return OM_BRAM_E_NOLIB;
    memset(lib, 0, OM_BRAM_LIB_BYTES);                 /* as Kai's buplib_init does before BUP_Init */
    memset(work, 0, OM_BRAM_WORK_BYTES);
    memset(s_conf, 0, sizeof s_conf);
    *lg = GUARD_WORD;
    *wg = GUARD_WORD;
    s_resd = om_smpc_resd();
    if ((rc = reset_off()) != 0)
        return rc;
    BUP_Init((volatile Uint32 *)lib, (Uint32 *)work, s_conf);
    if ((rc = reset_on(0)) != 0)
        return rc;
    if (*lg != GUARD_WORD || *wg != GUARD_WORD)
        return OM_BRAM_E_OVERRUN;
    if (s_conf[0].unit_id != BUP_MAIN_UNIT)
        return OM_BRAM_E_NOUNIT;
    s_ok = 1;
    return BUP_Stat(DEV_BUILTIN, 0, &s_stat);
}

int om_bram_use(uint32_t dev)
{
    if (!s_ok) return OM_BRAM_E_NOINIT;
    if (dev > 2u || (dev && !s_conf[dev].unit_id)) return OM_BRAM_E_NOUNIT;
    if (s_dev != dev) s_all = 0;
    s_dev = dev;
    return BUP_Stat(s_dev, 0, &s_stat);
}

int om_bram_info_get(uint32_t datasize, om_bram_info *i)
{
    if (!s_ok) return OM_BRAM_E_NOINIT;
    return BUP_Stat(s_dev, datasize, (BupStat *)i);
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
    Sint32 r;
    *n = 0;
    if (!s_ok) return OM_BRAM_E_NOINIT;
    if (cap > 0xFFFFu) cap = 0xFFFFu;
    memset(s_name, 0, sizeof s_name);                  /* "": every record */
    r = BUP_Dir(s_dev, (Uint8 *)s_name, (Uint16)cap, (BupDir *)out);
    s_all = r < 0 ? 0 : out;
    s_nall = (uint32_t)r;
    if (r < 0) {
        *n = (uint32_t)-r;
        return OM_E_TABLESIZE;
    }
    *n = (uint32_t)r;
    return 0;
}

/* one with something behind its name's end only when there is no other: the library reads the other */
static int find_among(const om_bup_dir *entry, uint32_t n, const uint8_t *name, om_bup_dir *d)
{
    char got[12];
    uint32_t k, half = n;
    for (k = 0; k < n && memcmp(entry[k].name, name, 11); k++)
        if (half == n && om_bup_name_norm(got, entry[k].name) && !memcmp(got, name, 12)) half = k;
    if (k == n) k = half;
    if (k == n) return OM_BUP_NOTFOUND;
    memcpy(d, &entry[k], sizeof *d);
    memcpy(d->name, name, 12);
    return 0;
}

static int find(const uint8_t *name, om_bup_dir *d)
{   /* BUP_Dir matches forward (a prefix); with more hits than fit, the listing knows */
    Sint32 r = BUP_Dir(s_dev, (Uint8 *)name, (Uint16)FIND_MAX, s_find);
    if (r >= 0) return find_among((const om_bup_dir *)s_find, (uint32_t)r, name, d);
    if (!find_among((const om_bup_dir *)s_find, FIND_MAX, name, d)) return 0;
    return s_all ? find_among(s_all, s_nall, name, d) : OM_E_TABLESIZE;
}

int om_bram_read(const char name[12], uint8_t *buf, uint32_t cap, om_bup_dir *d)
{
    const uint8_t *n;
    int rc;
    if (!s_ok) return OM_BRAM_E_NOINIT;
    if (!(n = nm(name))) return OM_E_FIELD;
    if ((rc = find(n, d)) != 0) return rc;
    if (s_dev == DEV_BUILTIN && d->datasize > OM_BRAM_IMAGE) return OM_BUP_BROKEN;      /* longer than its memory */
    if (cap < d->datasize) return OM_E_FULL;
    if (cap > d->datasize) buf[d->datasize] = 0xA5;
    rc = BUP_Read(s_dev, (Uint8 *)n, buf);
    if (!rc && cap > d->datasize && buf[d->datasize] != 0xA5)
        return OM_BRAM_E_OVERRUN;
    return rc;
}

int om_bram_write(const om_bup_dir *d, const uint8_t *data)
{
    const uint8_t *n;
    int rc;
    BupDir w;
    if (!s_ok) return OM_BRAM_E_NOINIT;
    if (!(n = nm(d->name))) return OM_E_FIELD;
    memcpy(&w, d, sizeof w);                           /* BUP_Write takes all but blocksize as input */
    memcpy(w.filename, n, 12);
    if ((rc = reset_off()) != 0) return rc;
    s_all = 0;
    rc = reset_on(BUP_Write(s_dev, &w, (volatile Uint8 *)data, OFF));
    if (rc) return rc;
    return BUP_Verify(s_dev, (Uint8 *)n, (volatile Uint8 *)data);
}

int om_bram_delete(const char name[12])
{
    const uint8_t *n;
    int rc;
    if (!s_ok) return OM_BRAM_E_NOINIT;
    if (!(n = nm(name))) return OM_E_FIELD;
    if ((rc = reset_off()) != 0) return rc;
    s_all = 0;
    return reset_on(BUP_Delete(s_dev, (Uint8 *)n));
}

int om_bram_image(uint8_t out[OM_BRAM_IMAGE])
{
    const volatile uint8_t *chip = (const volatile uint8_t *)0x20180001u;       /* a byte-wide chip at odd addresses */
    uint32_t i;
    for (i = 0; i < OM_BRAM_IMAGE; i++) out[i] = chip[2u * i];
    for (i = 0; i < OM_BRAM_IMAGE; i++) if (out[i] != chip[2u * i]) return OM_BRAM_E_UNSTEADY;
    return 0;
}

#ifdef OM_SV_POPUP
static void raw_head(uint32_t dev, uint8_t out[OM_BUP_RAW])
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(dev ? 0x24000000u : 0x20180000u);
    uint32_t i;
    for (i = 0; i < OM_BUP_RAW; i++) out[i] = p[i];   /* byte reads: the devices are byte-wide */
}

int om_bram_raw_blank(uint32_t dev)
{
    static uint8_t a[OM_BUP_RAW], b[OM_BUP_RAW];
    if (!s_ok || dev > 1u || (dev && !s_conf[1].unit_id)) return 0;
    raw_head(dev, a);
    raw_head(dev, b);
    return om_bup_raw_blank(a, b);
}

int om_bram_format_blank(uint32_t dev)
{
    int rc = om_bram_use(dev);                         /* BUP_Stat of that device, now */
    if (rc != OM_BUP_UNFORMAT) return rc ? rc : OM_BRAM_E_FORMATTED;
    if (!om_bram_raw_blank(dev)) return OM_BRAM_E_FORMATTED;
    if ((rc = reset_off()) != 0) return rc;
    rc = reset_on(BUP_Format(s_dev));                 /* 0 or BUP_WRITE_PROTECT */
    if (rc) return rc;
    return BUP_Stat(s_dev, 0, &s_stat);
}
#endif

#ifdef OM_L1_HARNESS
int om_bram_format(void)
{   /* bramtest.c calls this only under the L1 harness's flag, on an emulator's unformatted backup RAM */
    int rc;
    if (!s_ok) return OM_BRAM_E_NOINIT;
    if ((rc = reset_off()) != 0) return rc;
    rc = reset_on(BUP_Format(s_dev));
    if (rc) return rc;
    return BUP_Stat(s_dev, 0, &s_stat);
}
#endif
