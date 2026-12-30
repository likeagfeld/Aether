/* menu/host-tests/test_bram.c -- launcher/bram.c over a library with a list of records: a record's size that no save
 * has, and names that begin others. BSD-3-Clause. */
#include "th.h"
#include "sega_bup.h"
#include "bram.h"
#include "om_fmt.h"

#define RECORDS 40
static BupDir s_record[RECORDS];
static int s_n, s_reads;

void BUP_Init(volatile Uint32 *lib, Uint32 *work, BupConfig *conf) { (void)lib; (void)work; conf[0].unit_id = conf[1].unit_id = 1; }
Sint32 BUP_Stat(Uint32 dev, Uint32 size, BupStat *s) { (void)dev; (void)size; memset(s, 0, sizeof *s); return 0; }
Sint32 BUP_Dir(Uint32 dev, Uint8 *name, Uint16 cap, BupDir *out)
{   /* every record whose name begins so; more than cap: their number, negative */
    int i, n = 0;
    (void)dev;
    for (i = 0; i < s_n; i++) {
        if (strncmp((char *)s_record[i].filename, (char *)name, strlen((char *)name))) continue;
        if (n < cap) out[n] = s_record[i];
        n++;
    }
    return n > cap ? -n : n;
}
Sint32 BUP_Read(Uint32 dev, Uint8 *name, volatile Uint8 *data) { (void)dev; (void)name; data[0] = 1; s_reads++; return 0; }
Sint32 BUP_Write(Uint32 dev, BupDir *d, volatile Uint8 *data, Uint8 keep) { (void)dev; (void)d; (void)data; (void)keep; return 0; }
Sint32 BUP_Verify(Uint32 dev, Uint8 *name, volatile Uint8 *data) { (void)dev; (void)name; (void)data; return 0; }
Sint32 BUP_Delete(Uint32 dev, Uint8 *name) { (void)dev; (void)name; return 0; }
int om_smpc_cmd_b(uint8_t cmd) { (void)cmd; return 0; }
int om_smpc_resd(void) { return 0; }

static void record(const char *name, uint32_t size)
{
    BupDir *r = &s_record[s_n++];
    memset(r, 0, sizeof *r);
    memcpy(r->filename, name, strlen(name));
    r->datasize = size;
}

static uint32_t lib[(OM_BRAM_LIB_BYTES + OM_BRAM_GUARD) / 4], work[(OM_BRAM_WORK_BYTES + OM_BRAM_GUARD) / 4];
static uint8_t data[70000];
static om_bup_dir listing[RECORDS];
static int read_(const char *name, uint32_t cap)
{
    char n[12];
    om_bup_dir d;
    memset(n, 0, sizeof n);
    strncpy(n, name, 11);
    return om_bram_read(n, data, cap, &d);
}

/* no save of the console is over its 32 KB; one of a cartridge may be */
static void sizes(void)
{
    s_n = 0;
    record("WHOLE", 32768);
    record("NONSENSE", 0x65000064u);
    record("JUST_OVER", 32769);
    CHECK_INT(read_("WHOLE", 32772), 0);
    s_reads = 0;
    CHECK_INT(read_("NONSENSE", 32772), OM_BUP_BROKEN);
    CHECK_INT(read_("NONSENSE", 0), OM_BUP_BROKEN);
    CHECK_INT(read_("JUST_OVER", sizeof data), OM_BUP_BROKEN);
    CHECK_INT(s_reads, 0);
    CHECK_INT(om_bram_use(1), 0);
    CHECK_INT(read_("JUST_OVER", sizeof data), 0);
    CHECK_INT(read_("NONSENSE", sizeof data), OM_E_FULL);
    CHECK_INT(om_bram_use(0), 0);
}

/* SAVE behind thirty that begin with it: found by the last listing of the same memory */
static void prefixes(void)
{
    char name[] = "SAVE_00";
    uint32_t n;
    int i;
    s_n = 0;
    for (i = 0; i < 30; i++) { name[5] = (char)('0' + i / 10); name[6] = (char)('0' + i % 10); record(name, 20); }
    record("SAVE", 20);
    CHECK_INT(read_("SAVE", 32), OM_E_TABLESIZE);
    CHECK_INT(om_bram_list(listing, RECORDS, &n), 0);
    CHECK_INT(n, 31);
    CHECK_INT(read_("SAVE", 32), 0);
    CHECK_INT(read_("SAV", 32), OM_BUP_NOTFOUND);
    CHECK_INT(om_bram_write(&listing[0], data), 0);
    CHECK_INT(read_("SAVE", 32), OM_E_TABLESIZE);       /* the listing is of the memory before the write */
}

/* half of "SAVE_2" written over an old block: SAVE, and the old name's end behind it. Only the whole name is SAVE */
static void half_a_name(void)
{
    om_bup_dir d;
    s_n = 0;
    record("SAVE", 100);
    memcpy(s_record[0].filename + 6, "XYZ", 3);
    record("SAVE", 20);
    CHECK_INT(om_bram_read("SAVE\0\0\0\0\0\0\0", data, 200, &d), 0);
    CHECK_INT(d.datasize, 20);
}

int main(void)
{
    CHECK_INT(om_bram_init((uint8_t *)lib, (uint8_t *)work), 0);
    sizes();
    prefixes();
    half_a_name();
    return th_done("test_bram");
}
