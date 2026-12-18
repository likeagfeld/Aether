/* menu/app/cheats.c -- see cheats.h. BSD-3-Clause. */
#include "cheats.h"
#include "om_fmt.h"
#include "satiator.h"
#include "sd.h"

static int rd(void *ctx, uint32_t off, uint8_t *dst, uint32_t len)
{
    int rc = om_sd_read_at(*(int *)ctx, off, dst, len);
    return rc < 0 ? rc : OM_OK;
}

/* 0.2 (SPEC §5.15 version 2): the base's index and record, then the console's appended tail (cheatpak.h om_cp_find).
 * The record is left in stage (*len its bytes): the count reads its rows, the load decodes it -- kept apart so the
 * menu, which only counts, links no decoder (0.2, the variant cheats' room; the popup links the load) */
static int lookup(const char *key, uint8_t *stage, uint32_t cap, int strict, uint32_t *len)
{
    int fd, rc;
    om_cp_hit h;
    if (cap < OM_CP_STAGE || ((uintptr_t)stage & 3))
        return OM_E_FIELD;
    const char *p = OM_PATH_CHEATPAK;
    uint32_t size = 0;
    if ((rc = om_sd_size(p, &size)) == OM_SD_NOFILE)
        rc = om_sd_size(p = OM_PATH_CHEATPAK ".NEW", &size);
    if (rc < 0)
        return rc;
    if (size < OM_HEADER_SIZE)
        return OM_SD_NOFILE;                            /* a cut while the console made its first file (cheatfile.c) */
    if ((fd = om_sd_open(p)) < 0)
        return fd;
    rc = om_cp_find(rd, &fd, size, key, stage, &h, strict);   /* a load (the editor builds on it) walks strictly;
                                                               * the Launch Options count only reads its own */
    s_close(fd);
    *len = h.len;
    return rc;
}

int om_cheats_count(const char *key, uint8_t *stage, uint32_t cap, uint32_t *on, uint32_t *n)
{
    uint32_t len = 0;
    int rc = lookup(key, stage, cap, 0, &len);
    if (rc <= 0)
        return rc;
    return (rc = om_cp_count(stage, len, on, n)) < 0 ? rc : 1;
}

int om_cheats_load(const char *key, uint8_t *stage, uint32_t cap, om_ch_file *f)
{
    uint32_t len = 0;
    int rc = lookup(key, stage, cap, 1, &len);
    if (rc <= 0)
        return rc;
    return (rc = om_cp_decode(stage, len, f)) < 0 ? rc : 1;
}
