/* menu/src/cheatfile.c -- see cheatfile.h. BSD-3-Clause. */
#include <string.h>
#include "cheatfile.h"
#include "om_fmt.h"
#include "satiator.h"

static uint32_t s_path32[16];          /* libsatiator walks a name as uint32_t words: a 4-aligned copy */

static const char *name(int dotnew)
{
    char *d = (char *)s_path32;
    strcpy(d, OM_CF_PATH);
    if (dotnew) strcat(d, ".NEW");
    return d;
}

static int stat_size(int dotnew, uint32_t *size)
{
    uint32_t st32[64];
    int r = s_stat(name(dotnew), (s_stat_t *)(void *)st32, sizeof st32);
    if (r < 0)
        return OM_SDW_ERR(r);
    *size = ((s_stat_t *)(void *)st32)->size;
    return OM_OK;
}

static int rd(void *ctx, uint32_t off, uint8_t *dst, uint32_t len)
{
    int fd = *(int *)ctx, r;
    uint32_t got = 0;
    if ((r = s_seek(fd, (int)off, C_SEEK_SET)) < 0)
        return OM_SDW_ERR(r);
    while (got < len) {
        uint32_t n = len - got > S_MAXBUF ? S_MAXBUF : len - got;
        if ((r = s_read(fd, dst + got, (int)n)) < 0)
            return OM_SDW_ERR(r);
        if ((uint32_t)r != n)
            return OM_E_RANGE;
        got += n;
    }
    return OM_OK;
}

/* the reader's file (CHEATS.PAK, else .NEW), its size, then om_cp_find */
static int find(const char *key, uint8_t *stage, om_cp_hit *h, int *dotnew, int strict, uint32_t *psize)
{
    uint32_t size;
    int fd, rc;
    *dotnew = 0;
    if ((rc = stat_size(0, &size)) == OM_SDW_NOFILE) {
        *dotnew = 1;
        if ((rc = stat_size(1, &size)) < 0)
            return rc;
    } else if (rc < 0)
        return rc;
    if (size < OM_HEADER_SIZE)
        return OM_SDW_NOFILE;                           /* a cut while the empty base was written: nothing in it */
    if ((fd = s_open(name(*dotnew), FA_READ | FA_OPEN_EXISTING)) < 0)
        return OM_SDW_ERR(fd);
    rc = om_cp_find(rd, &fd, size, key, stage, h, strict);
    s_close(fd);
    if (psize) *psize = size;
    return rc;
}

int om_cf_load(const char *key, uint8_t *stage, uint32_t cap, om_ch_file *f)
{
    om_cp_hit h;
    int rc, dn;
    if (cap < OM_CP_STAGE || ((uintptr_t)stage & 3u))
        return OM_E_FIELD;
    if ((rc = find(key, stage, &h, &dn, 1, 0)) <= 0)   /* strict: what a save would build on (review 4) */
        return rc;
    return (rc = om_cp_decode(stage, h.len, f)) < 0 ? rc : 1;
}

static int write_at(uint32_t off, const uint8_t *d, uint32_t n, int truncate, om_sdw_gap_fn gap)
{
    uint32_t done = 0;
    int fd, r;
    if ((fd = s_open(name(0), FA_WRITE | FA_OPEN_EXISTING)) < 0)
        return OM_SDW_ERR(fd);
    if ((r = s_seek(fd, (int)off, C_SEEK_SET)) < 0) { s_close(fd); return OM_SDW_ERR(r); }
    while (done < n) {
        uint32_t w = n - done > OM_SDW_CHUNK ? OM_SDW_CHUNK : n - done;
        if (done && gap) gap();
        if ((r = s_write(fd, d + done, (int)w)) != (int)w || (r = s_sync(fd)) < 0) {
            s_close(fd);
            return r < 0 ? OM_SDW_ERR(r) : OM_E_SHORT;
        }
        done += w;
    }
    if (truncate && (r = s_truncate(fd)) < 0) { s_close(fd); return OM_SDW_ERR(r); }
    if ((r = s_close(fd)) < 0)
        return OM_SDW_ERR(r);
    return OM_OK;
}

int om_cf_put(const char *key, const om_ch_file *f, uint8_t *scratch, uint32_t cap, om_sdw_gap_fn gap)
{
    uint8_t *ent = scratch, *stage = scratch + OM_CP_TAIL_HDR + OM_CP_MAX_REC, *wr = stage + OM_CP_STAGE;
    uint32_t len = 0, size, k;
    om_cp_hit h;
    int rc, dn, fd;
    if (cap < OM_CF_SCRATCH || ((uintptr_t)scratch & 3u))
        return OM_E_FIELD;
    /* 0. the file the readers use, made CHEATS.PAK. Shorter than a header (a cut while the empty base was written):
     * it holds nothing, so it goes and the file is made again */
    if ((rc = stat_size(0, &size)) == OM_OK && size < OM_HEADER_SIZE) {
        if ((rc = s_unlink(name(0))) < 0)
            return OM_SDW_ERR(rc);
        rc = OM_SDW_NOFILE;
    }
    if (rc == OM_SDW_NOFILE) {
        int rn = stat_size(1, &size);
        if (rn != OM_OK && rn != OM_SDW_NOFILE)
            return rn;                                  /* never a new empty file over a .NEW not seen (review 1) */
        if (rn == OM_OK) {
            char from[64];
            strcpy(from, OM_CF_PATH ".NEW");
            memcpy(wr, from, strlen(from) + 1);                  /* 4-aligned copies of both names */
            if ((rc = s_rename((const char *)wr, name(0))) < 0)
                return OM_SDW_ERR(rc);
        } else {
            memset(wr, 0, OM_HEADER_SIZE);                      /* an empty version 2 base */
            memcpy(wr, "OMSATCHT", 8);
            om_put16(wr + 8, OM_CP_VERSION);
            om_put16(wr + 10, OM_HEADER_SIZE);
            om_put32(wr + 0x10, OM_HEADER_SIZE);
            om_put32(wr + 0x18, OM_HEADER_SIZE);
            om_sdw_stats st;
            memset(&st, 0, sizeof st);
            if ((rc = om_sdw_write_file(name(0), wr, OM_HEADER_SIZE, 1, stage, gap, &st)) < 0)
                return rc;
        }
    } else if (rc < 0)
        return rc;
    /* 1. where the entry goes */
    if ((rc = find(key, stage, &h, &dn, 1, &size)) < 0)
        return rc;
    /* 2. a 0.1 file: version 2 first (bytes 8-11: the version, then the unchanged header size) */
    if (h.version == 1) {
        om_put16(wr, OM_CP_VERSION);
        om_put16(wr + 2, OM_HEADER_SIZE);
        if ((rc = write_at(8, wr, 4, 0, gap)) < 0)
            return rc;
    }
    /* 3. the entry */
    if (f->ncheats && (rc = om_cp_encode(f, ent + OM_CP_TAIL_HDR, OM_CP_MAX_REC, &len)) < 0)
        return rc;
    om_cp_tail_hdr(ent, key, len, om_crc32(0, ent + OM_CP_TAIL_HDR, len));
    /* the file is cut after the entry only when a torn entry was past the tail's end (size > h.end) */
    if ((rc = write_at(h.end, ent, OM_CP_TAIL_HDR + len, size > h.end, gap)) < 0)
        return rc;
    /* 4. read back: the bytes, and the record through the readers' own path */
    if ((rc = stat_size(0, &size)) < 0)
        return rc;
    if (size != h.end + OM_CP_TAIL_HDR + len)
        return OM_E_CRC;
    if ((fd = s_open(name(0), FA_READ | FA_OPEN_EXISTING)) < 0)
        return OM_SDW_ERR(fd);
    for (k = 0, rc = OM_OK; rc == OM_OK && k < OM_CP_TAIL_HDR + len; k += 2048u) {
        uint32_t n = OM_CP_TAIL_HDR + len - k > 2048u ? 2048u : OM_CP_TAIL_HDR + len - k;
        if ((rc = rd(&fd, h.end + k, wr, n)) == OM_OK && memcmp(wr, ent + k, n))
            rc = OM_E_CRC;
    }
    s_close(fd);
    if (rc < 0)
        return rc;
    rc = find(key, stage, &h, &dn, 1, 0);
    if (f->ncheats ? (rc != 1 || h.len != len || memcmp(stage, ent + OM_CP_TAIL_HDR, len)) : rc != 0)
        return OM_E_CRC;
    return OM_OK;
}
