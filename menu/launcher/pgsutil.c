/* menu/launcher/pgsutil.c -- see pgsutil.h. BSD-3-Clause. */
#include <string.h>
#include "om_fmt.h"
#include "pgsrun.h"
#include "pgsutil.h"
#include "yield.h"

#ifdef __sh__
_Static_assert(OM_PGS_ARENA <= 0x28000u, "launcher.ld's heap floor counts 0x28000 for the save swap's arena");
#endif

#define ALIGN4(p) ((uint8_t *)(((uintptr_t)(p) + 3u) & ~(uintptr_t)3u))
void om_pgs_arena_split(om_pgs_env *e, uint8_t *a)
{   /* each step rounded up to 4: at most 7 x 3 B, inside OM_PGS_ARENA's 64 spare bytes */
    e->lib = a;                           a = ALIGN4(a + OM_BRAM_LIB_BYTES + OM_BRAM_GUARD);
    e->work = a;                          a = ALIGN4(a + OM_BRAM_WORK_BYTES + OM_BRAM_GUARD);
    e->list = (om_bup_dir *)a;            a = ALIGN4(a + OM_PGS_LIST * sizeof(om_bup_dir));
    e->taken = (char (*)[OM_PGS_FNAME])a; a = ALIGN4(a + OM_PGS_LIST * OM_PGS_FNAME);
    e->ents = (om_pgs_ent *)a;            a = ALIGN4(a + OM_PGS_ENTS * sizeof(om_pgs_ent));
    e->rec = a;                           a = ALIGN4(a + OM_PGS_REC);
    e->chk = a;                           a = ALIGN4(a + OM_PGS_REC);
    e->scr = a;
}

/* --- text --------------------------------------------------------------------------------------------------------- */
char *put_text(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }

void put_cut(char *out, const char *s, uint32_t cap)
{
    uint32_t n = (uint32_t)strlen(s);
    if (n >= cap) n = cap - 1;
    memcpy(out, s, n);
    out[n] = 0;
}

void put_path(char *out, const char *dir, const char *file) { put_text(put_text(put_text(out, dir), "/"), file); }

char *put_num(char *o, uint32_t v, int width)
{
    char digits[12];
    int k = 0;
    do { digits[k++] = (char)('0' + v % 10u); v /= 10u; } while (v || k < width);
    while (k) *o++ = digits[--k];
    *o = 0;
    return o;
}

char *put_int(char *o, int v)
{
    if (v < 0) *o++ = '-';
    return put_num(o, v < 0 ? (uint32_t)-v : (uint32_t)v, 1);
}

char *put_hex8(char *o, uint32_t v)
{
    int shift;
    for (shift = 28; shift >= 0; shift -= 4) *o++ = "0123456789ABCDEF"[(v >> shift) & 15u];
    return o;
}

uint32_t first_line(const uint8_t *text, uint32_t len)
{
    uint32_t n;
    for (n = 0; n < len && text[n] != '\n'; n++) ;
    return n < len ? n + 1 : len;
}

/* --- the card ----------------------------------------------------------------------------------------------------- */
uint32_t g_entry[(300 + 4) / 4];

const char *aligned_name(const char *path)
{
    static uint32_t name[PATHMAX / 4];
    put_cut((char *)name, path, PATHMAX);
    return (const char *)name;
}

int card_absent(int rc) { return rc == -FR_NO_FILE || rc == -FR_NO_PATH; }
int card_rc(int rc) { return rc < 0 ? OM_SDW_ERR(rc) : 0; }

int card_exists(const char *path)
{
    int rc;
    om_yield();
    rc = s_stat(aligned_name(path), ENTRY, ENTRY_CAP);
    if (rc >= 0) return 1;
    return card_absent(rc) ? 0 : card_rc(rc);
}

int card_mkdir(const char *path)
{
    int rc;
    om_yield();                                      /* the launch's eye (yield.h): before each path command */
    rc = s_mkdir(aligned_name(path));
    return rc == -FR_EXIST ? 0 : card_rc(rc);
}

int card_rename(const char *from, const char *to)
{
    int rc;
    om_yield();
    rc = s_rename(from, to);
    if (!rc) return 0;
    return rc < 0 ? card_rc(rc) : -1;
}

int card_next_entry(void)
{
    int len = s_stat(NULL, ENTRY, ENTRY_CAP);
    if (len > 0) ENTRY->name[len] = 0;
    return len;
}
int is_dot_entry(void) { return !strcmp(ENTRY->name, ".") || !strcmp(ENTRY->name, ".."); }

int card_each(const char *path, entry_fn fn, void *ctx)
{
    int len, rc, end;
    uint32_t k = 0;
    om_yield();
    if ((rc = s_opendir(aligned_name(path))) < 0) return card_absent(rc) ? 0 : card_rc(rc);
    rc = 0;
    while ((len = card_next_entry()) > 0) {
        if (!(++k & 15u)) om_yield_draw();           /* inside a listing: a frame, no card command (yield.h) */
        if (!rc && !is_dot_entry()) rc = fn(ctx, (uint32_t)len);
    }
    if ((end = om_sdw_list_end(len)) != 0) return end;
    return rc;
}

int card_read_head(const char *path, void *buf, uint32_t n)
{
    int fd, got;
    om_yield();
    if ((fd = s_open(aligned_name(path), FA_READ | FA_OPEN_EXISTING)) < 0) return card_rc(fd);
    got = s_read(fd, buf, (int)n);
    s_close(fd);
    if (got < 0) return card_rc(got);
    return (uint32_t)got == n ? 0 : OM_E_SHORT;
}

int record_read(const char name[12], uint8_t *buf, uint32_t cap, om_bup_dir *d)
{
    int rc;
    om_yield();
    rc = om_bram_read(name, buf, cap, d);
    if (rc != OM_BUP_BROKEN && rc != OM_BUP_NOTFOUND) return rc;
    om_yield();
    return om_bram_read(name, buf, cap, d) == rc ? rc : OM_BRAM_E_UNSTEADY;
}

int record_there(const char name[12], om_bup_dir *d, int *there)
{
    uint8_t none[4];
    int rc;
    om_yield();
    rc = om_bram_read(name, none, 0, d);
    *there = rc != OM_BUP_NOTFOUND;
    return !*there || rc == OM_E_FULL || rc == OM_BUP_BROKEN ? 0 : rc;  /* there: as no byte is asked for */
}

int ends_with(const char *name, const char *ext)
{
    uint32_t n = (uint32_t)strlen(name);
    const char *x = name + n - 4;
    return n > 4 && x[0] == '.' && (x[1] | 32) == ext[1] && (x[2] | 32) == ext[2] && (x[3] | 32) == ext[3];
}

int file_version(const uint8_t *file, uint32_t len, uint32_t *id)
{
    char name[12];
    if (len < OM_BUP_HDR) return 0;
    memcpy(name, file + 0x10, 11);
    name[11] = 0;
    if (!om_bup_name_norm(name, name)) return 0;
    *id = om_pgs_rec_id(name, om_be32(file + 0x28), om_be32(file + 0x2C),
                        om_crc32(0, file + OM_BUP_HDR, len - OM_BUP_HDR));
    return 1;
}
