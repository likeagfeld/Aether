/* menu/host-tests/test_keep.c -- the settings of a console with no card, in the save memory (app/keep.c), through the
 * menu's own persist.c. BSD-3-Clause. */
#include <stdlib.h>
#include <unistd.h>
#include "th.h"
#include "anim.h"
#include "card.h"
#include "drive.h"
#include "bram.h"
#include "keep.h"
#include "persist.h"
#include "sd.h"

void fake_bram_reset(void);
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date);
int fake_bram_find(const char *name);
const om_bup_dir *fake_bram_dir(int i);
const uint8_t *fake_bram_data(int i, int *broken);
extern int fake_bram_writes, fake_bram_extra, fake_bram_unformat, fake_bram_formats;
extern int fake_mut_cut, fake_mut_n;
void fake_reboot(void);

static const om_drive k_none = { "none", OM_DRV_KEEPS, 0, 0, 0, 0 };
const om_drive *om_drive_now = &k_none;
static om_scan_work s_work;
const om_card_bufs g_bufs = { .work = &s_work };
static uint32_t stage32[65536 / 4], in32[OM_SETTINGS_IN / 4], out32[OM_SETTINGS_MAX / 4];
static om_persist ps;
static om_libidx l;
static uint16_t order[4], tmp[4];

static void load(void) { om_persist_load(&ps, &l, order, tmp, (uint8_t *)stage32, sizeof stage32); }
static int save(void) { return om_persist_save_settings(&ps, (uint8_t *)in32, (char *)out32); }

int main(void)
{
    static const uint8_t root[8] = { 0, 0, 0, 0, 0xFF, 0xFF, 0, 0 };
    char root_dir[] = "/tmp/omsat_keep_XXXXXX", ini[32] __attribute__((aligned(4)));
    uint32_t n;
    static uint8_t game[100];
    const om_bup_dir *d;
    int broken;
    CHECK(mkdtemp(root_dir) != NULL);
    setenv("FAKE_SD_ROOT", root_dir, 1);                       /* an empty card: nothing may be written there */
    l.table = l.fold = root; l.nfolders = 1; l.pool = ""; l.pool_size = 1;
    fake_bram_reset();
    memset(game, 7, sizeof game);
    fake_bram_put("BOMBERMAN_1", game, sizeof game, 1000);

    /* nothing kept yet: the defaults, no error */
    load();
    CHECK_INT(ps.set_rc, OM_OK);
    CHECK_INT(ps.set.clock24, 0);
    CHECK_INT(fake_bram_writes, 0);

    /* a change is there after a power-off; the same settings again are not written again */
    ps.set.clock24 = 1;
    ps.set.anim = OM_ANIM_OFF;
    CHECK_INT(save(), 0);
    CHECK_INT(fake_bram_writes, 1);
    CHECK(fake_bram_find(OM_KEEP_SETTINGS) >= 0);
    d = fake_bram_dir(fake_bram_find(OM_KEEP_SETTINGS));
    CHECK_STR(d->comment, "Settings");
    printf("test_keep: the settings are %u bytes, %u blocks\n", (unsigned)d->datasize, (unsigned)d->blocks);
    CHECK(d->datasize > 0 && d->blocks <= 10);
    memset(&ps, 0xA5, sizeof ps);
    load();
    CHECK_INT(ps.set_rc, OM_OK);
    CHECK_INT(ps.set.clock24, 1);
    CHECK_INT(ps.set.anim, OM_ANIM_OFF);
    CHECK_INT(save(), 0);
    CHECK_INT(fake_bram_writes, 1);

    /* Online's file is a record of its own */
    CHECK_INT(om_keep_get(OM_KEEP_ONLINE, ini, sizeof ini, &n), OM_SD_NOFILE);
    CHECK_INT(n, 0);
    strcpy(ini, "at_start=1\npop_all=0\n");
    CHECK_INT(om_keep_put(OM_KEEP_ONLINE, ini, 21), 0);
    memset(ini, 0, sizeof ini);
    CHECK_INT(om_keep_get(OM_KEEP_ONLINE, ini, sizeof ini, &n), 0);
    CHECK_INT(n, 21);
    CHECK_STR(ini, "at_start=1\npop_all=0\n");
    CHECK_INT(fake_bram_writes, 2);

    /* full: refused and said, the kept ones stay */
    fake_bram_extra = 600;
    ps.set.clock24 = 0;
    CHECK_INT(save(), OM_BUP_NOMEM);
    CHECK_STR(om_keep_error(OM_BUP_NOMEM), "NOT SAVED: SAVE MEMORY FULL");
    load();
    CHECK_INT(ps.set.clock24, 1);
    fake_bram_extra = 0;

    /* unformatted: defaults and no error at start-up; a save says so and writes nothing */
    fake_bram_unformat = 1;
    load();
    CHECK_INT(ps.set_rc, OM_OK);
    CHECK_INT(ps.set.clock24, 0);
    CHECK_INT(save(), OM_BUP_UNFORMAT);
    CHECK_STR(om_keep_error(OM_BUP_UNFORMAT), "NOT SAVED: SAVE MEMORY UNFORMATTED");
    CHECK_INT(fake_bram_writes, 2);
    fake_bram_unformat = 0;

    /* the power goes during a write: the defaults and the error, then a clean record on the next save */
    ps.set.clock24 = 1;
    ps.set.anim = OM_ANIM_REDUCED;
    fake_mut_cut = fake_mut_n + 1;
    CHECK(save() != 0);
    fake_reboot();
    load();
    CHECK_INT(ps.set_rc, OM_BUP_BROKEN);
    CHECK_INT(ps.set.clock24, 0);
    ps.set.clock24 = 1;
    CHECK_INT(save(), 0);
    load();
    CHECK_INT(ps.set_rc, OM_OK);
    CHECK_INT(ps.set.clock24, 1);

    CHECK_INT(fake_bram_formats, 0);
    CHECK(!memcmp(fake_bram_data(fake_bram_find("BOMBERMAN_1"), &broken), game, sizeof game) && !broken);
    CHECK_INT(rmdir(root_dir), 0);
    return th_done("test_keep");
}
