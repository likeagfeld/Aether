/* menu/launcher/pgsimpfile.c -- the import's files compared and copied, see pgsimp.h. BSD-3-Clause. */
#include "pgsimp.h"

/* --- reading ------------------------------------------------------------------------------------------------------ */
static int read_part(const char *path, uint32_t off, uint32_t n, uint8_t *buf)
{
    int fd, r = 0;
    uint32_t got;
    om_yield();
    if ((fd = s_open(aligned_name(path), FA_READ | FA_OPEN_EXISTING)) < 0) return card_rc(fd);
    if (off && (r = s_seek(fd, (int)off, C_SEEK_SET)) < 0) { s_close(fd); return card_rc(r); }
    for (got = 0; got < n; got += (uint32_t)r) {
        uint32_t k = n - got > S_MAXBUF ? S_MAXBUF : n - got;
        om_yield();
        if ((r = s_read(fd, buf + got, (int)k)) <= 0) break;
    }
    s_close(fd);
    if (r < 0) return card_rc(r);
    return got == n ? 0 : OM_E_SHORT;
}

/* one file open at a time, so the two are read by turns */
#define COMPARED 32768u
int same_save(const char *a, const uint8_t *a_hdr, const char *b, const uint8_t *b_hdr)
{
    uint32_t size = om_be32(a_hdr + 0x2C), off, k;
    int rc;
    if (om_be32(a_hdr + 0x28) != om_be32(b_hdr + 0x28) || size != om_be32(b_hdr + 0x2C)) return 0;
    for (off = 0; off < size; off += k) {
        k = size - off > COMPARED ? COMPARED : size - off;
        if ((rc = read_part(a, OM_BUP_HDR + off, k, g_imp_env->rec)) != 0) return rc;
        if ((rc = read_part(b, OM_BUP_HDR + off, k, g_imp_env->chk)) != 0) return rc;
        if (memcmp(g_imp_env->rec, g_imp_env->chk, k)) return 0;
        progress_bytes(k);
    }
    return 1;
}

/* --- a folder's saves --------------------------------------------------------------------------------------------- */
static int add_save(void *ctx, uint32_t len)
{
    folder_saves *f = (folder_saves *)ctx;
    if (ENTRY_IS_DIR || !ends_with(ENTRY->name, ".bup")) return 0;
    if (f->n >= SAVES_MAX) { f->full = 1; return 0; }   /* nothing is copied there, but the import goes on */
    if (len >= OM_PGS_FNAME) f->file[f->n][0] = 0;      /* a name Aether never writes */
    else memcpy(f->file[f->n], ENTRY->name, len + 1);
    f->record[f->n][0] = 0;
    f->n++;
    return 0;
}

int folder_read(folder_saves *f, const char *path)
{
    char file[PATHMAX];
    uint32_t hdr[OM_BUP_HDR / 4u], i;
    om_bup_dir d;
    int rc;
    f->n = 0;
    f->read = 1;
    f->full = 0;
    if ((rc = card_each(path, add_save, f)) != 0) return rc;
    for (i = 0; i < f->n; i++) {
        if (!f->file[i][0]) continue;
        put_path(file, path, f->file[i]);
        if ((rc = card_read_head(file, hdr, OM_BUP_HDR)) == OM_E_SHORT) continue;
        if (rc) return rc;
        if (!om_bup_decode_hdr((const uint8_t *)hdr, OM_BUP_HDR + om_be32((const uint8_t *)hdr + 0x2C), &d))
            memcpy(f->record[i], d.name, 12);
    }
    return 0;
}

int folder_has(const folder_saves *f, const char *dir, const char name[12], const char *path, const uint8_t *hdr,
               int *any)
{
    char file[PATHMAX];
    uint32_t there[OM_BUP_HDR / 4u], i;
    int rc, same = 0;
    *any = 0;
    for (i = 0; i < f->n && !same; i++) {
        if (!f->record[i][0] || memcmp(f->record[i], name, 12)) continue;
        *any = 1;
        put_path(file, dir, f->file[i]);
        if ((rc = card_read_head(file, there, OM_BUP_HDR)) != 0) return rc;
        if ((same = same_save(path, hdr, file, (const uint8_t *)there)) < 0) return same;
    }
    return same;
}

/* --- copying ------------------------------------------------------------------------------------------------------ */
/* every folder of "/aether/SAVES/..." */
static int make_folders(const char *path)
{
    char part[PATHMAX];
    uint32_t i, n = (uint32_t)strlen(path);
    const char *made = g_imp->last_made;
    int rc;
    if (n >= PATHMAX) return OM_E_FIELD;
    for (i = ROOT_LEN; i <= n; i++) {
        if (path[i] != '/' && path[i]) continue;
        memcpy(part, path, i);
        part[i] = 0;
        if (!strncmp(made, part, i) && (made[i] == '/' || !made[i])) continue;
        if ((rc = card_mkdir(part)) != 0) return rc;
    }
    memcpy(g_imp->last_made, path, n + 1);
    return 0;
}

/* A new file is written as ".IMP" and read back, then renamed: a cut or a cancel leaves only whole saves. */
typedef struct { char file[OM_PGS_FNAME], path[PATHMAX], tmp[PATHMAX]; } new_save;

static int name_new(new_save *s, const folder_saves *f, const char *dir, const char name[12])
{
    int rc;
    if ((rc = make_folders(dir)) != 0) return rc;
    if ((rc = om_pgs_file_name(s->file, name, (const char (*)[OM_PGS_FNAME])f->file, f->n)) != 0) return rc;
    put_path(s->path, dir, s->file);
    put_text(put_text(s->tmp, s->path), ".IMP");
    return 0;
}

static int finish_new(const new_save *s, folder_saves *f, const char name[12])
{
    int rc;
    if ((rc = card_rename(s->tmp, s->path)) != 0) return rc;
    if (f->n == SAVES_MAX) return 0;
    strcpy(f->file[f->n], s->file);
    memcpy(f->record[f->n++], name, 12);
    return 0;
}

int copy_save(folder_saves *f, const char *dir, const char name[12], const char *from, uint32_t size)
{
    new_save s;
    int rc;
    if (size + 4u > OM_PGS_REC) return OM_E_FULL;
    if ((rc = read_part(from, 0, size, g_imp_env->rec)) != 0) return rc;
    if ((rc = name_new(&s, f, dir, name)) != 0) return rc;
    progress_copy(s.file, size);
    if ((rc = om_sdw_write_file(s.tmp, g_imp_env->rec, size, 1, g_imp_env->scr, g_imp_env->gap, 0)) != 0) return rc;
    progress_bytes(size);
    return finish_new(&s, f, name);
}

#define PIECE (32u * OM_SDW_CHUNK)                      /* 65,408 B: every chunk a multiple of 4 but the file's last */
static int copy_pieces(const char *from, const char *to, uint32_t size, uint32_t *crc)
{
    /* rec and chk lie side by side in the arena: one piece over both */
    uint32_t piece = g_imp_env->chk == g_imp_env->rec + OM_PGS_REC ? PIECE : PIECE / 2u, off, k;
    int rc;
    *crc = 0;
    for (off = 0; off < size || !off; off += k) {
        k = size - off > piece ? piece : size - off;
        if ((rc = read_part(from, off, k, g_imp_env->rec)) != 0) return rc;
        *crc = om_crc32(*crc, g_imp_env->rec, k);
        if ((rc = om_sdw_write_at(to, off, g_imp_env->rec, k, g_imp_env->scr, g_imp_env->gap, 0)) != 0) return rc;
        if (!k) break;
        progress_bytes(k);
    }
    return 0;
}

static int check_pieces(const char *path, uint32_t size, uint32_t want)
{
    uint32_t off, k, crc = 0;
    int rc;
    for (off = 0; off < size; off += k) {
        k = size - off > COMPARED ? COMPARED : size - off;
        if ((rc = read_part(path, off, k, g_imp_env->rec)) != 0) return rc;
        crc = om_crc32(crc, g_imp_env->rec, k);
        progress_bytes(k);
    }
    return crc == want ? 0 : OM_E_CRC;
}

int copy_big_save(folder_saves *f, const char *dir, const char name[12], const char *from, uint32_t size)
{
    new_save s;
    uint32_t crc;
    int rc;
    if ((rc = name_new(&s, f, dir, name)) != 0) return rc;
    progress_copy(from, 2u * size);                     /* copied, then read back */
    if ((rc = copy_pieces(from, s.tmp, size, &crc)) != 0) return rc;
    if ((rc = check_pieces(s.tmp, size, crc)) != 0) return rc;
    return finish_new(&s, f, name);
}
