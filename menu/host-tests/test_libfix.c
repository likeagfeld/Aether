/* menu/host-tests/test_libfix.c -- the merge of a stale LIBRARY.IDX (libfix.h) gives the same file whatever its arena
 * held before. BSD-3-Clause. */
#include "th.h"
#include "libfix.h"
#include "libidx.h"

static uint32_t scan_of(const char *const *paths, uint32_t n, uint8_t *out, uint32_t cap)
{
    static om_lib_entry entries[8];
    static om_lib_folder folders[2];
    static uint16_t order[8];
    static char pool[256];
    om_libw w;
    om_lib_entry e;
    uint32_t i, len = 0;
    om_libw_init(&w, entries, 8, order, folders, 2, pool, sizeof pool);
    CHECK_INT(om_libw_folder(&w, "", 0xFFFF), 0);
    memset(&e, 0, sizeof e);
    e.disc = e.disc_total = 1;
    e.image_type = 2;
    for (i = 0; i < n; i++) {
        e.path = paths[i];
        CHECK_INT(om_libw_entry(&w, &e), OM_OK);
    }
    CHECK_INT(om_libw_finish(&w, 0, 1, 0, out, cap, &len), OM_OK);
    return len;
}

int main(void)
{
    /* one image listed twice, in a disc set of the player's own */
    static const char *const paths[] = { "d1.iso", "d1.iso", "d2.iso" };
    static const om_ds_user set[] = { { "d1.iso", 1, 1, 0 }, { "d2.iso", 1, 2, 0 } };
    static uint8_t scan[1024], out[2][1024];
    static uint32_t arena[16384];
    om_libidx scanned;
    om_lf_in in;
    uint32_t len[2];
    int i;
    CHECK_INT(om_libidx_open(&scanned, scan, scan_of(paths, 3, scan, sizeof scan)), OM_OK);
    memset(&in, 0, sizeof in);
    in.nw = &scanned;
    in.user = set;
    in.nuser = 2;
    in.root_box = -1;
    for (i = 0; i < 2; i++) {
        memset(arena, i ? 0xFF : 0, sizeof arena);
        CHECK_INT(om_lf_merge(&in, out[i], sizeof out[i], &len[i], (uint8_t *)arena, sizeof arena), OM_OK);
    }
    CHECK_INT(len[0], len[1]);
    CHECK(!memcmp(out[0], out[1], len[0]));
    return th_done("test_libfix");
}
