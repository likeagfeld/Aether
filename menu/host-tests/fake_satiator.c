/* menu/host-tests/fake_satiator.c -- host stand-in for libsatiator over a directory ($FAKE_SD_ROOT), FatFs semantics.
 * A read or write over 2048 B, or an unaligned buffer or name, aborts the test; s_rename's names may be unaligned. */
#include <dirent.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "satiator.h"
#include "bupfile.h"

#define MAXFD 8
static FILE *s_fds[MAXFD];
static DIR *s_dir;
static char s_dirpath[1100];
int fake_reads, fake_max_read;
/* the next s_stat(NULL,...) returns SAT_ETIMEDOUT, once: a timeout in a folder listing */
int fake_force_timeout;
int fake_dir_end;                                  /* s_stat(NULL,...) at a folder's end: FR_OK and no name */

/* Hooks. fake_log: a letter per call (O open to write, o to read, W S K C N U M). fake_fail_*: call skip+1 of that op
 * and the next times-1 return rc ('T' = a named s_stat). fake_cut_*: after it all calls fail until fake_reboot. */
char fake_log[8192];
int fake_rename_overwrites;
int fake_open_now, fake_open_max;
/* every call that makes the Satiator resolve a path (s_open, a named s_stat, s_opendir) walks the card's directories
 * from the root, O(root names), so a test can count them */
int fake_paths;
/* the save swap's cost (test_pgscost.c): every command by kind (fake_paths: an open, a named stat, an opendir) */
int fake_c_open, fake_c_stat, fake_c_dirent, fake_c_opendir, fake_c_write, fake_c_rename, fake_c_unlink, fake_c_close;
int fake_c_chdir;
long fake_rbytes, fake_wbytes;
int fake_trace;                                    /* 1: every path command printed (test_pgscost PGSCOST_TRACE) */
#define TRACE(k, f) do { if (fake_trace) printf("        %s %s\n", k, f); } while (0)
/* a virtual clock of the Satiator's time: a read costs its length at 296 KB/s (measured, firmware 163), every other
 * command FAKE_CMD_US (unmeasured; a model) */
#define FAKE_READ_BPS 296000u
#define FAKE_CMD_US   1000u
uint64_t fake_us;
int fake_fail_op, fake_fail_skip, fake_fail_times, fake_fail_rc;
int fake_cut_op, fake_cut_skip, fake_dead;
long fake_corrupt_at = -1;
/* one count over every change on the card and in fake_bram.c, so a test can hit any step of a save swap: call
 * fake_mut_fail does nothing but return fake_mut_fail_rc; after call fake_mut_cut all calls fail until fake_reboot */
int fake_mut_n, fake_mut_cut = -1, fake_mut_fail = -1, fake_mut_fail_rc;
int fake_mutate(void)
{
    int k = ++fake_mut_n;
    if (k == fake_mut_fail) return fake_mut_fail_rc;
    return k == fake_mut_cut ? 1 : 0;
}
/* the fake_fault_at-th command (1: the next) does nothing and answers fake_fault_rc, one of the backup library
 * (fake_bram.c) fake_fault_lib; and the fake_fault_more after it. fake_fault_kind: only commands of that letter count */
int fake_cmd_n, fake_fault_at, fake_fault_more, fake_fault_rc = -FR_DISK_ERR, fake_fault_lib = OM_BUP_NON;
char fake_fault_kind;
int fake_fault(char kind, int library)
{
    int k;
    if (fake_fault_kind && kind != fake_fault_kind) return 0;
    k = ++fake_cmd_n;
    if (!fake_fault_at || k < fake_fault_at || k > fake_fault_at + fake_fault_more) return 0;
    return library ? fake_fault_lib : fake_fault_rc;
}
#define FAULT(kind) do { int _f = fake_fault(kind, 0); if (_f) return _f; } while (0)
#define MUT(dead_after) do { int _m = fake_mutate(); if (_m < 0) return _m; if (_m) dead_after = 1; } while (0)

static void logf_(const char *tok, long v)
{
    size_t n = strlen(fake_log);
    if (n + 24 < sizeof fake_log)
        snprintf(fake_log + n, sizeof fake_log - n, v < 0 ? "%s " : "%s%ld ", tok, v);
}

static int inject(int op)
{
    if (fake_fail_op != op) return 0;
    if (fake_fail_skip > 0) { fake_fail_skip--; return 0; }
    if (fake_fail_times > 0) { fake_fail_times--; return fake_fail_rc; }
    return 0;
}

static void cut_after(int op)
{
    if (fake_cut_op != op) return;
    if (fake_cut_skip > 0) { fake_cut_skip--; return; }
    fake_dead = 1;
    fake_cut_op = 0;
}

#include "fake_keep.h"

/* 1: a name under a missing folder gives FR_NO_PATH, as the real FatFs does; 0 (default): FR_NO_FILE for every
 * missing name */
int fake_nopath;
static int missing(const char *p)
{
    char d[1400];
    struct stat sb;
    char *sl;
    if (!fake_nopath) return -FR_NO_FILE;
    snprintf(d, sizeof d, "%s", p);
    if ((sl = strrchr(d, '/')) != NULL) *sl = 0;
    return stat(d, &sb) || !S_ISDIR(sb.st_mode) ? -FR_NO_PATH : -FR_NO_FILE;
}

static void aligned(const void *p, const char *what)
{
    if ((uintptr_t)p & 3) { printf("FAIL fake_satiator: unaligned %s %p\n", what, p); exit(3); }
}

/* the working folder, "/" or "/a/b": a name without a leading '/' is resolved from it, which the launcher's
 * s_emulate("out.desc") after s_chdir relies on. A reboot starts again at the root. */
static char s_cwd[600] = "/";
int fake_chdir_fails;                              /* 1: s_chdir answers -FR_NO_PATH (the fallback's test) */
/* the fake_chdir_at-th s_chdir (counted in fake_c_chdir) answers fake_chdir_rc instead, after moving when
 * fake_chdir_moves (a timeout that took effect) */
int fake_chdir_at, fake_chdir_rc, fake_chdir_moves;
/* s_opendir(""): FatFs opens the working folder (0, the default); 1: the firmware refuses it (-FR_INVALID_NAME);
 * 2: it lists the card's root instead -- the save swap must notice both and keep absolute names */
int fake_empty_dir;
long fake_chdir_deep;                              /* chdirs that took into a folder below /aether */
/* what the paths cost (fake_cost_on): the components of every path, and the folder entries the card scans to find
 * them; the root counts as fake_root_names entries when that is more */
int fake_cost_on, fake_root_names;
long fake_comps, fake_scanned;

static long dir_entries(const char *abs)
{
    DIR *d = opendir(abs);
    struct dirent *e;
    long n = 0;
    if (!d) return 0;
    while ((e = readdir(d)))
        if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) n++;
    closedir(d);
    return n;
}

/* the card-relative absolute form of p ("/a/b"), from the working folder for a relative name */
static void card_path(char *out, size_t cap, const char *p)
{
    if (p[0] == '/') snprintf(out, cap, "%s", p);
    else if (!strcmp(s_cwd, "/")) snprintf(out, cap, "/%s", p);
    else snprintf(out, cap, "%s/%s", s_cwd, p);
}

static void cost(const char *p)
{
    const char *r = getenv("FAKE_SD_ROOT");
    char at[1400], comp[300];
    const char *c = p;
    int root = p[0] == '/';
    if (!fake_cost_on) return;
    if (root || !strcmp(s_cwd, "/")) snprintf(at, sizeof at, "%s", r ? r : ".");
    else snprintf(at, sizeof at, "%s%s", r ? r : ".", s_cwd);
    while (*c) {
        const char *e;
        size_t k;
        long n;
        while (*c == '/') c++;
        if (!*c) break;
        for (e = c; *e && *e != '/'; e++) ;
        k = (size_t)(e - c);
        if (k >= sizeof comp) k = sizeof comp - 1;
        memcpy(comp, c, k);
        comp[k] = 0;
        n = dir_entries(at);
        if (root && n < fake_root_names) n = fake_root_names;   /* the user's card root */
        root = 0;
        fake_comps++;
        fake_scanned += n;
        if (strlen(at) + k + 2 < sizeof at) { strcat(at, "/"); strcat(at, comp); }
        c = e;
    }
}

static void full(char *out, const char *p)
{
    const char *r = getenv("FAKE_SD_ROOT");
    char cp[900];
    cost(p);
    card_path(cp, sizeof cp, p);
    snprintf(out, 1100, "%s/%s", r ? r : ".", cp + 1);
}

int s_chdir(const char *f)
{
    char cp[600], abs[1100];
    struct stat sb;
    aligned(f, "chdir name");
    if (fake_dead) return -FR_NOT_READY;
    FAULT('h');
    fake_paths++;
    fake_c_chdir++;
    TRACE("chdir", f);
    fake_us += FAKE_CMD_US;
    if (fake_chdir_fails) return -FR_NO_PATH;
    if (fake_chdir_at && fake_c_chdir == fake_chdir_at && !fake_chdir_moves) return fake_chdir_rc;
    full(abs, f);
    if (stat(abs, &sb) || !S_ISDIR(sb.st_mode)) return -FR_NO_PATH;
    card_path(cp, sizeof cp, f);
    {   /* no trailing '/', but the root's */
        size_t n = strlen(cp);
        while (n > 1 && cp[n - 1] == '/') cp[--n] = 0;
    }
    strcpy(s_cwd, cp);
    if (!strncmp(cp, "/aether/", 8)) fake_chdir_deep++;
    if (fake_chdir_at && fake_c_chdir == fake_chdir_at) return fake_chdir_rc;   /* moved, and said it failed */
    return 0;
}
/* the test's view of the working folder */
const char *fake_cwd(void) { return s_cwd; }

int s_open(const char *f, int flags)
{
    char p[1100];
    int i, r, cut = 0;
    aligned(f, "filename");
    if (fake_dead) return -FR_NOT_READY;
    FAULT('o');
    fake_paths++;
    fake_c_open++;
    TRACE((flags & FA_WRITE) ? "open-w" : "open", f);
    fake_us += FAKE_CMD_US;
    full(p, f);
    if ((flags & FA_WRITE) && (r = inject('O')) != 0) return r;
    if (flags & FA_WRITE) MUT(cut);
    for (i = 0; i < MAXFD && s_fds[i]; i++) ;
    if (i == MAXFD) return -FR_TOO_MANY_OPEN_FILES;
    if ((flags & FA_WRITE) && (flags & FA_CREATE_ALWAYS)) {
        struct stat sb;
        if (!stat(p, &sb) && (sb.st_size || fake_addonly)) r1_check(p, "overwrite");
    } else if ((flags & FA_WRITE) && fake_addonly) {
        struct stat sb;
        if (!stat(p, &sb)) r1_check(p, "write into");
    }
    s_fds[i] = fopen(p, (flags & FA_WRITE) ? ((flags & FA_CREATE_ALWAYS) ? "wb" : "r+b") : "rb");
    if (!s_fds[i] && (flags & FA_OPEN_ALWAYS)) s_fds[i] = fopen(p, "w+b");
    if (!s_fds[i]) return missing(p);
    if (++fake_open_now > fake_open_max) fake_open_max = fake_open_now;
    logf_((flags & FA_WRITE) ? "O" : "o", -1);
    if (flags & FA_WRITE) cut_after('O');
    if (cut) fake_dead = 1;
    return i;
}

/* the power cut is over: every handle is dropped (what was already written stays on the "card") */
void fake_reboot(void)
{
    int i;
    for (i = 0; i < MAXFD; i++)
        if (s_fds[i]) { fclose(s_fds[i]); s_fds[i] = NULL; }
    fake_open_now = 0;
    fake_dead = 0;
    strcpy(s_cwd, "/");                            /* a fresh boot: the firmware starts at the root */
}

int s_rename(const char *old, const char *new)
{
    char a[1100], b[1100];
    struct stat sb;
    int r, cut = 0;
    if (fake_dead) return -FR_NOT_READY;
    FAULT('n');
    fake_c_rename++;
    TRACE("rename", old);
    if ((r = inject('N')) != 0) return r;
    MUT(cut);
    full(a, old);
    full(b, new);
    if (stat(a, &sb)) return missing(a);
    if (fake_addonly && !S_ISDIR(sb.st_mode)) r1_check(a, "move");
    if (!stat(b, &sb)) {
        if (fake_addonly) r1_check(b, "rename over");
        if (!fake_rename_overwrites) return -FR_EXIST;
        if (!fake_addonly) r1_check(b, "rename over");
        remove(b);
    }
    if (rename(a, b)) return -FR_DENIED;
    logf_("N", -1);
    cut_after('N');
    if (cut) fake_dead = 1;
    return 0;
}

int s_unlink(const char *f)
{
    char p[1100];
    struct stat sb;
    int r, cut = 0;
    aligned(f, "unlink name");
    if (fake_dead) return -FR_NOT_READY;
    FAULT('u');
    fake_c_unlink++;
    TRACE("unlink", f);
    if ((r = inject('U')) != 0) return r;
    MUT(cut);
    full(p, f);
    if (stat(p, &sb)) return missing(p);
    if (!S_ISDIR(sb.st_mode)) r1_check(p, "unlink");
    if (S_ISDIR(sb.st_mode) ? rmdir(p) : remove(p)) return -FR_DENIED;   /* FatFs: a non-empty directory is denied */
    logf_("U", -1);
    cut_after('U');
    if (cut) fake_dead = 1;
    return 0;
}

int fake_mkdir_calls;                              /* every s_mkdir, made or not (the import's cost test) */
int s_mkdir(const char *f)
{
    char p[1100];
    struct stat sb;
    int cut = 0, r;
    fake_mkdir_calls++;
    TRACE("mkdir", f);
    aligned(f, "mkdir name");
    if (fake_dead) return -FR_NOT_READY;
    FAULT('m');
    full(p, f);
    if (!stat(p, &sb)) return -FR_EXIST;
    if ((r = inject('M')) != 0) return r;          /* mkdir can fail */
    MUT(cut);
    if (mkdir(p, 0755)) return -FR_NO_PATH;
    logf_("M", -1);
    if (cut) fake_dead = 1;
    return 0;
}

/* one-shot faults for sd.c's write path: the next s_sync / s_close returns this FRESULT-style negative code;
 * fake_syncs counts s_sync calls */
int fake_fail_sync, fake_fail_close, fake_syncs;

int s_close(int fd)
{
    int f = fake_fail_close;
    if (fake_dead) return -FR_NOT_READY;
    if (!f) f = fake_fault('c', 0);                /* closed all the same */
    if (fd < 0 || fd >= MAXFD || !s_fds[fd]) return -FR_INVALID_OBJECT;
    fake_us += FAKE_CMD_US;
    fake_c_close++;
    if (!f) f = inject('C');
    fclose(s_fds[fd]);
    s_fds[fd] = NULL;
    fake_open_now--;
    fake_fail_close = 0;
    logf_("C", -1);
    cut_after('C');
    return f ? f : 0;
}

int s_sync(int fd)
{
    int f = fake_fail_sync;
    if (fake_dead) return -FR_NOT_READY;
    FAULT('y');
    if (fd < 0 || fd >= MAXFD || !s_fds[fd]) return -FR_INVALID_OBJECT;
    fake_syncs++;
    fake_fail_sync = 0;
    if (!f) f = inject('S');
    if (f) return f;
    fflush(s_fds[fd]);
    logf_("S", -1);
    cut_after('S');
    return (int)ftell(s_fds[fd]);
}

/* FatFs f_truncate (cheatfile.c's append): the file ends at the current position; fake_truncates counts */
int fake_truncates;
int s_truncate(int fd)
{
    int r, cut = 0;
    if (fake_dead) return -FR_NOT_READY;
    if (fd < 0 || fd >= MAXFD || !s_fds[fd]) return -FR_INVALID_OBJECT;
    if ((r = inject('U')) != 0) return r;          /* 'U': a fault on the truncate */
    MUT(cut);
    fake_us += FAKE_CMD_US;
    fake_truncates++;
    fflush(s_fds[fd]);
    if (ftruncate(fileno(s_fds[fd]), ftell(s_fds[fd]))) return -FR_INT_ERR;
    logf_("T", -1);
    cut_after('U');
    if (cut) fake_dead = 1;
    return 0;
}

int s_seek(int fd, int off, int whence)
{
    if (fake_dead) return -FR_NOT_READY;
    FAULT('k');
    fake_us += FAKE_CMD_US;
    if (whence == C_SEEK_SET) logf_("K", off);
    if (fseek(s_fds[fd], off, whence == C_SEEK_SET ? SEEK_SET : whence == C_SEEK_CUR ? SEEK_CUR : SEEK_END)) return -FR_INT_ERR;
    return (int)ftell(s_fds[fd]);
}

int s_read(int fd, void *buf, int len)
{
    if (fake_dead) return -FR_NOT_READY;
    FAULT('r');
    if (len > S_MAXBUF || len < 0) return -FR_INVALID_PARAMETER;
    aligned(buf, "read buffer");
    fake_reads++;
    fake_us += (uint64_t)len * 1000000u / FAKE_READ_BPS;
    if (len > fake_max_read) fake_max_read = len;
    {
        int got = (int)fread(buf, 1, (size_t)len, s_fds[fd]);
        fake_rbytes += got;                         /* what came back (the Satiator sends only that) */
        return got;
    }
}

int s_write(int fd, const void *buf, int len)
{
    long at;
    int r, cut = 0;
    if (fake_dead) return -FR_NOT_READY;
    FAULT('w');
    if (len > S_MAXBUF || len < 0) return -FR_INVALID_PARAMETER;
    aligned(buf, "write buffer");
    if ((r = inject('W')) != 0) return r;
    MUT(cut);
    fake_c_write++;
    fake_wbytes += len;
    at = ftell(s_fds[fd]);
    logf_("W", len);
    if (fake_corrupt_at >= at && fake_corrupt_at < at + len) {
        static uint8_t tmp[S_MAXBUF];
        memcpy(tmp, buf, (size_t)len);
        tmp[fake_corrupt_at - at] ^= 0x5A;
        buf = tmp;
    }
    r = (int)fwrite(buf, 1, (size_t)len, s_fds[fd]);
    cut_after('W');
    if (cut) fake_dead = 1;
    return r;
}

int s_opendir(const char *f)
{
    aligned(f, "dirname");
    if (fake_dead) return -FR_NOT_READY;
    FAULT('p');
    fake_paths++;
    fake_c_opendir++;
    TRACE("opendir", f);
    fake_us += FAKE_CMD_US;
    if (!f[0] && fake_empty_dir == 1) return -FR_INVALID_NAME;      /* a firmware that refuses "" */
    if (!f[0] && fake_empty_dir == 2) {                              /* one that opens the root for it */
        const char *r = getenv("FAKE_SD_ROOT");
        snprintf(s_dirpath, sizeof s_dirpath, "%s", r ? r : ".");
    } else
        full(s_dirpath, f);
    if (s_dir) closedir(s_dir);
    s_dir = opendir(s_dirpath);
    return s_dir ? 0 : -FR_NO_PATH;
}

int s_stat(const char *f, s_stat_t *st, int sz)
{
    struct stat sb;
    char p[1400];
    const char *name;
    size_t n;
    aligned(st, "stat buffer");
    if (fake_dead) return -FR_NOT_READY;
    fake_us += FAKE_CMD_US;
    if (!f) {
        struct dirent *d;
        int f_rc;
        fake_c_dirent++;
        if (fake_force_timeout) { fake_force_timeout = 0; return SAT_ETIMEDOUT; }
        if ((f_rc = fake_fault('d', 0)) != 0) {
            if (s_dir) closedir(s_dir);
            s_dir = NULL;                          /* FatFs: after an error the next entry reads as the end */
            return f_rc;
        }
        d = s_dir ? readdir(s_dir) : NULL;
        if (!d) return fake_dir_end;
        snprintf(p, sizeof p, "%s/%s", s_dirpath, d->d_name);
        name = d->d_name;
    } else {
        int r;
        FAULT('s');
        aligned(f, "stat name");
        fake_paths++;
        fake_c_stat++;
        TRACE("stat", f);
        if ((r = inject('T')) != 0) return r;
        full(p, f);
        name = strrchr(f, '/') ? strrchr(f, '/') + 1 : f;
    }
    if (stat(p, &sb)) return f ? missing(p) : -FR_NO_FILE;
    st->size = (uint32_t)sb.st_size;
    st->date = st->time = 0;
    st->attrib = S_ISDIR(sb.st_mode) ? AM_DIR : 0;
    n = strlen(name);
    if ((int)n > sz - 9) n = (size_t)(sz - 9);
    memcpy(st->name, name, n);
    return (int)n;
}
