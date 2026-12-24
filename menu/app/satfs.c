/* menu/app/satfs.c -- see satfs.h. Directory iteration = s_opendir + s_stat(NULL, ...) until it returns <= 0
 * (satiator-menu gui/filelist.c:20; HWF-22). Each listing is read in full before any other call (scan.c). BSD-3-Clause. */
#include <string.h>
#include "om_fmt.h"
#include "satiator.h"
#include "satfs.h"
#include "onstamp.h"
#include "sd.h"
#include "carddir.h"
#include "yield.h"

int om_card_old_folder;                        /* the Aether rename: the root still holds /vibemenu (satfs.h) */

static int old_folder_name(const char *n)
{   /* OM_CARD_OLD_NAME, ASCII case-insensitively (FAT names) */
    const char *p = OM_CARD_OLD_NAME;
    for (; *p; p++, n++)
        if ((*n >= 'A' && *n <= 'Z' ? *n + 32 : *n) != *p) return 0;
    return !*n;
}

static uint32_t s_dirent[76];                  /* 4-aligned s_stat_t buffer */
static uint32_t s_io32[(4096 + 4) / 4];
static char s_abs[300], s_track[300];

static const char *abs_path(const char *rel)
{
    size_t n = strlen(rel);
    if (n > 254) n = 254;
    s_abs[0] = '/';
    memcpy(s_abs + 1, rel, n);
    s_abs[n + 1] = 0;
    return s_abs;
}

/* A root-listing timeout must read as "SATIATOR: NO RESPONSE" in main.c, not a generic failure, so both
 * functions now propagate the real, om_sd_err()-mapped code instead. */
static int sat_list(void *ctx, const char *path, om_listing *l)
{
    s_stat_t *st = (s_stat_t *)s_dirent;
    int len;
    (void)ctx;
    om_listing_reset(l);
    if ((len = s_opendir(om_sd_path(abs_path(path)))) < 0)
        return om_sd_err(len);
    while ((len = s_stat(NULL, st, (int)sizeof s_dirent - 4)) > 0) {
        st->name[len] = 0;
        om_listing_add(l, st->name, (st->attrib & AM_DIR) != 0);
        om_yield_draw();        /* inside the listing: the loading screen's frame only, no SD command (yield.h) */
    }
    if (len == SAT_ETIMEDOUT)   /* satiator.h: a timeout is never a legitimate "no more entries" result */
        return om_sd_err(len);
    return 0;
}

static int read_prefix(const char *abs, void *dst, uint32_t want, uint32_t *got)
{
    uint32_t size;
    int fd, rc = om_sd_size(abs, &size);
    if (rc < 0) return rc;
    if (size < want) want = size;
    if ((fd = om_sd_open(abs)) < 0) return fd;
    rc = om_sd_read_at(fd, 0, dst, want);
    s_close(fd);
    *got = want;
    return rc;
}

static int is_cue(const char *path)
{
    size_t n = strlen(path);
    return n > 4 && (path[n - 3] | 32) == 'c' && (path[n - 2] | 32) == 'u' && (path[n - 1] | 32) == 'e';
}

/* the cue's text is in s_io32 (got bytes of it): its first FILE, in the cue's own folder, as s_track */
static int cue_track(const char *path, uint32_t got)
{
    char file[256];
    const char *base, *slash;
    size_t dl;
    int rc;
    if ((rc = om_cue_first_file((const char *)s_io32, got, file, sizeof file)) < 0) return rc;
    base = file;
    for (slash = file; *slash; slash++)                     /* cue2desc strips FILE path components */
        if (*slash == '/' || *slash == '\\') base = slash + 1;
    slash = strrchr(path, '/');
    dl = slash ? (size_t)(slash - path) : 0;
    if (dl + 2 + strlen(base) > 255) return OM_E_FIELD;
    s_track[0] = '/';
    memcpy(s_track + 1, path, dl);
    s_track[1 + dl] = 0;
    if (dl) strcat(s_track, "/");
    strcat(s_track, base);
    return OM_OK;
}

int om_satfs_sysid(const char *path, om_sysid *out)
{
    uint32_t got;
    const char *img = abs_path(path);
    int rc;
    if (is_cue(path)) {
        if ((rc = read_prefix(img, s_io32, 4096, &got)) < 0) return rc;
        if ((rc = cue_track(path, got)) < 0) return rc;
        img = s_track;
    }
    if ((rc = read_prefix(img, s_io32, 2352, &got)) < 0) return rc;
    return om_sysid_parse((const uint8_t *)s_io32, got, out);
}

/* The stamp's 64 bytes (onstamp.h), wherever the image keeps sector 16: one read at a raw image's sector 16, which
 * starts with the sync pattern there (the data 16 bytes in, 24 in Mode 2: sysid.c's rule); without it, or when the
 * file ends first, 2,048-byte sectors. No size is asked for and a cue is read once: its first FILE is in its first
 * 2,048 bytes. A command the card does not answer ends the read there -- the file's close would be a second timeout
 * (satiator.h) -- and the file is closed by the next call, which onnet.c makes only once the card has answered. */
static int s_sfd = -1;
/* the stamp's file let go; a close the card does not answer is owed too (rc: what the read came to) */
static int stamp_close(int fd, int rc)
{
    if (rc != OM_SD_TIMEOUT && s_close(fd) != SAT_ETIMEDOUT) return rc;
    s_sfd = fd;
    return rc;
}
/* one seek and one read into s_io32, no size asked first: a file that ends before len bytes is OM_E_SHORT (sd.c's
 * om_sd_read_seq would read on, into an address that is no longer 4-aligned) */
static int stamp_rd(int fd, uint32_t off, uint32_t len)
{
    int r = s_seek(fd, (int)off, C_SEEK_SET);
    if (r < 0) return om_sd_err(r);
    om_yield();
    r = s_read(fd, s_io32, (int)len);
    return r < 0 ? om_sd_err(r) : (uint32_t)r < len ? OM_E_SHORT : OM_OK;
}
int om_satfs_stamp(const char *path, uint8_t *out)
{
    static const uint8_t sync[12] = { 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0 };
    const uint8_t *b = (const uint8_t *)s_io32;
    const char *img = abs_path(path);
    int fd, rc;
    if (s_sfd >= 0) {
        fd = s_sfd;
        s_sfd = -1;
        if (s_close(fd) == SAT_ETIMEDOUT) { s_sfd = fd; return OM_SD_TIMEOUT; }
    }
    if (is_cue(path)) {
        if ((fd = om_sd_open(img)) < 0) return fd;
        om_yield();
        rc = s_read(fd, s_io32, S_MAXBUF);
        rc = stamp_close(fd, rc < 0 ? om_sd_err(rc) : rc);
        if (s_sfd >= 0) return OM_SD_TIMEOUT;              /* the read or the close unanswered: nothing more is sent */
        if (rc < 0) return rc;
        if ((rc = cue_track(path, (uint32_t)rc)) < 0) return rc;
        img = s_track;
    }
    if ((fd = om_sd_open(img)) < 0) return fd;
    rc = stamp_rd(fd, OM_STAMP_LBA * 2352u, 24u + OM_STAMP_AT + OM_STAMP_SIZE);
    if (rc == OM_OK && !memcmp(b, sync, sizeof sync))
        memcpy(out, b + (b[15] == 2 ? 24u : 16u) + OM_STAMP_AT, OM_STAMP_SIZE);
    else if (rc == OM_OK || rc == OM_E_SHORT) {
        rc = stamp_rd(fd, OM_STAMP_LBA * 2048u + OM_STAMP_AT, OM_STAMP_SIZE);
        if (rc == OM_OK) memcpy(out, b, OM_STAMP_SIZE);
    }
    return stamp_close(fd, rc);
}

static int sat_sysid(void *ctx, const char *path, om_sysid *out) { (void)ctx; return om_satfs_sysid(path, out); }

static int sat_cue_files(void *ctx, const char *path, char *out, uint32_t cap)
{
    uint32_t got;
    (void)ctx;
    if (read_prefix(abs_path(path), s_io32, 4096, &got) < 0) return 0;
    return om_cue_files((const char *)s_io32, got, out, cap);
}

static om_scan_fs s_fs = { NULL, sat_list, sat_sysid, NULL, sat_cue_files };
const om_scan_fs *om_satfs(void) { return &s_fs; }
void om_satfs_set_progress(void (*fn)(void *ctx, uint32_t dirs, uint32_t images)) { s_fs.progress = fn; }

int om_satfs_root_fp(om_scan_work *w, uint32_t *fp)
{
    s_stat_t *st = (s_stat_t *)s_dirent;
    om_fpacc a;
    int len;
    om_fpacc_init(&a, w, (uint32_t)sizeof *w);
    om_card_old_folder = 0;
    om_yield();
    if ((len = s_opendir(om_sd_path(abs_path("")))) < 0)
        return om_sd_err(len);
    for (;;) {                                  /* one Satiator command an entry: 702 on a 703-name root (sd.h) */
        om_yield();
        if ((len = s_stat(NULL, st, (int)sizeof s_dirent - 4)) <= 0)
            break;
        st->name[len] = 0;
        if ((st->attrib & AM_DIR) && old_folder_name(st->name)) om_card_old_folder = 1;   /* a folder, not a file */
        if (om_fpacc_add(&a, st->name) != OM_OK)
            return OM_E_FULL;
    }
    if (len == SAT_ETIMEDOUT)
        return om_sd_err(len);
    if (a.used < a.cap)
        a.buf[a.used] = 0;                      /* the names end here (LIBUPD.BIN reads them: libupd.c root_names) */
    *fp = om_fpacc_finish(&a);
    return OM_OK;
}
