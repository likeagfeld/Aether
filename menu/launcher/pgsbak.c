/* menu/launcher/pgsbak.c -- the backup of the console's memory, see pgsbak.h. BSD-3-Clause. */
#include <string.h>
#include "om_fmt.h"
#include "pgsbak.h"
#include "pgsutil.h"
#include "yield.h"

#define SEQ_MAX 99999u
static const om_pgs_env *s_env;

/* --- names -------------------------------------------------------------------------------------------------------- */
int om_pgs_bak_name(char *out, uint32_t cap, uint32_t seq, const char *date, const char *ext)
{
    char name[48], *o;
    if (!seq || seq > SEQ_MAX || strlen(date) > 15u || strlen(ext) > 4u) return OM_E_FIELD;
    o = put_num(name, seq, 5);
    if (date[0]) o = put_text(put_text(o, "-"), date);
    put_text(o, ext);
    if (strlen(name) + 1 > cap) return OM_E_FULL;
    strcpy(out, name);
    return OM_OK;
}

uint32_t om_pgs_bak_seq(const char *f, int *complete)
{
    uint32_t v = 0, k = 0, n = (uint32_t)strlen(f);
    *complete = 0;
    while (f[k] >= '0' && f[k] <= '9' && k < 5) v = v * 10u + (uint32_t)(f[k++] - '0');
    if (k != 5 || !v || n < 9) return 0;
    if (f[k] != '-' && f[k] != '.') return 0;
    if (ends_with(f, ".bkp")) *complete = 1;
    else if (!ends_with(f, ".tmp")) return 0;
    return v;
}

static uint8_t s_relative;
void om_pgs_backup_rel(int on) { s_relative = (uint8_t)(on != 0); }
static const char *backup_path(const char *abs) { return s_relative ? abs + ROOT_LEN : abs; }

/* a hundred backups a folder */
static void shard_path(char *out, uint32_t shard)
{
    put_num(put_text(put_text(out, backup_path(OM_PGS_BAK_DIR)), "/"), shard, 3);
}

void om_pgs_bar(char *out, uint32_t width, uint32_t done, uint32_t total)
{
    uint32_t i, fill = total ? (uint32_t)((uint64_t)done * width / total) : 0;
    uint32_t percent = total ? (uint32_t)((uint64_t)done * 100u / total) : 0;
    if (fill > width) fill = width;
    if (percent > 100) percent = 100;
    for (i = 0; i < width; i++) out[i] = i < fill ? '#' : '-';
    out[width] = ' ';
    out[width + 1] = percent >= 100 ? '1' : ' ';
    out[width + 2] = percent >= 10 ? (char)('0' + percent / 10 % 10) : ' ';
    out[width + 3] = (char)('0' + percent % 10);
    out[width + 4] = '%';
    out[width + 5] = 0;
}

/* --- the memory's records ----------------------------------------------------------------------------------------- */
/* what goes into the file: which listed records, the length and CRC of their part of it; the marker is listed too */
static struct { uint32_t n; int listed[OM_PGS_LIST]; uint32_t len, crc; int marker; } s_body;
static uint8_t s_save_hdr[OM_BUP_HDR];
static const uint8_t k_pad[4] = { 0, 0, 0, 0 };
static uint32_t pad_of(uint32_t size) { return (4u - (size & 3u)) & 3u; }

/* the save file of a record just read into chk: its header, its data and the padding */
static uint32_t save_crc(uint32_t crc, const om_bup_dir *d)
{
    om_bup_encode_hdr(d, s_save_hdr);
    return om_crc32(om_crc32(crc, s_save_hdr, OM_BUP_HDR), s_env->chk, d->datasize);
}

static void put_table_entry(uint8_t *t, const char name[12], const om_bup_dir *d)
{
    memset(t, 0, OM_PGS_BAK_ENT);
    memcpy(t, name, 12);
    memcpy(t + 12, d->comment, 11);
    t[23] = d->language;
    om_put32(t + 24, d->date);
    om_put32(t + 28, d->datasize);
}

/* every readable record but Aether's marker into s_body, its table into rec behind the header's place */
static int collect(om_pgs_bak *r)
{
    char name[12];
    uint32_t n, i;
    int rc;
    om_bup_dir d;
    memset(&s_body, 0, sizeof s_body);
    om_yield();
    if ((rc = om_bram_list(s_env->list, OM_PGS_LIST, &n)) != 0) return rc;
    for (i = 0; i < n; i++) {
        if (!om_bup_name_norm(name, s_env->list[i].name)) continue;
        if (!strcmp(name, OM_PGS_MARKER)) { s_body.marker = 1; continue; }
        rc = record_read(name, s_env->chk, OM_PGS_REC, &d);
        if (rc == OM_BUP_BROKEN || rc == OM_BUP_NOTFOUND) { r->torn++; continue; }
        if (rc) return rc;
        if (OM_PGS_BAK_HDR + (s_body.n + 1u) * OM_PGS_BAK_ENT > OM_PGS_REC) return OM_E_TABLESIZE;
        put_table_entry(s_env->rec + OM_PGS_BAK_HDR + s_body.n * OM_PGS_BAK_ENT, name, &d);
        s_body.crc = om_crc32(save_crc(s_body.crc, &d), k_pad, pad_of(d.datasize));
        s_body.len += OM_BUP_HDR + d.datasize + pad_of(d.datasize);
        s_body.listed[s_body.n++] = (int)i;
    }
    return 0;
}

static int put_header(uint32_t seq, const char *date)
{
    uint8_t *h = s_env->rec;
    char name[12], marker[40];
    uint32_t k;
    int rc;
    om_bup_dir d;
    memset(h, 0, OM_PGS_BAK_HDR);
    memcpy(h, OM_PGS_BAK_MAGIC, 8);
    om_put16(h + 8, 1);
    om_put16(h + 10, (uint16_t)s_body.n);
    om_put32(h + 12, s_body.len);
    om_put32(h + 16, s_body.crc);
    om_put32(h + 20, seq);
    memcpy(h + 24, date, strlen(date) < 15 ? strlen(date) : 15);
    memset(name, 0, 12);
    memcpy(name, OM_PGS_MARKER, 11);
    memset(marker, 0, sizeof marker);
    om_yield();
    rc = om_bram_read(name, (uint8_t *)marker, sizeof marker - 1, &d);
    if (rc && s_body.marker) rc = record_read(name, (uint8_t *)marker, sizeof marker - 1, &d);
    if (rc && rc != OM_BUP_NOTFOUND && rc != OM_BUP_BROKEN && rc != OM_E_FULL) return rc;
    for (k = 0; !rc && k < 23 && marker[k] && marker[k] != '\n'; k++) h[40 + k] = (uint8_t)marker[k];
    return 0;
}

/* The file as om_sdw_write_src asks for it: header and table from rec, then of each record, read once more into chk,
 * its save header, its data and the padding. */
enum { PART_TABLE, PART_RECORD, PART_HEADER, PART_DATA, PART_PAD };      /* what `at` points into; RECORD: to be read */
typedef struct { const uint8_t *at; uint32_t left, record, size, crc; int part, rc; } source;

static void start_part(source *s, int part, const uint8_t *at, uint32_t size)
{
    s->part = part;
    s->at = at;
    s->left = size;
}

static int start_record(source *s)
{
    char name[12];
    om_bup_dir d;
    int rc;
    if (!om_bup_name_norm(name, s_env->list[s_body.listed[s->record]].name)) return OM_E_FIELD;
    if ((rc = record_read(name, s_env->chk, OM_PGS_REC, &d)) != 0) return rc;
    s->crc = save_crc(s->crc, &d);
    s->size = d.datasize;
    start_part(s, PART_HEADER, s_save_hdr, OM_BUP_HDR);
    return 0;
}

static int32_t file_bytes(void *ctx, uint8_t *dst, uint32_t cap)
{
    source *s = (source *)ctx;
    uint32_t n;
    while (!s->left) {
        if (s->part == PART_PAD) s->record++;
        if (s->part == PART_TABLE || s->part == PART_PAD) s->part = PART_RECORD;
        if (s->record >= s_body.n) return 0;
        if (s->part == PART_RECORD) {
            if ((s->rc = start_record(s)) != 0) return -1;      /* the library's codes are above 0, as a length is */
        } else if (s->part == PART_HEADER)
            start_part(s, PART_DATA, s_env->chk, s->size);
        else {
            start_part(s, PART_PAD, k_pad, pad_of(s->size));
            s->crc = om_crc32(s->crc, k_pad, s->left);
        }
    }
    n = s->left < cap ? s->left : cap;
    memcpy(dst, s->at, n);
    s->at += n;
    s->left -= n;
    return (int32_t)n;
}

/* --- the backups on the card -------------------------------------------------------------------------------------- */
/* of one folder: the highest number, the newest whole one and its name, the highest folder of a hundred (-1: none) */
typedef struct { uint32_t last, whole; int shard; char name[32]; } backups;

static int is_digit(char c) { return c >= '0' && c <= '9'; }
static int add_backup(void *ctx, uint32_t len)
{
    backups *b = (backups *)ctx;
    const char *name = ENTRY->name;
    int complete, shard;
    uint32_t seq;
    if (ENTRY_IS_DIR) {
        if (len == 3 && is_digit(name[0]) && is_digit(name[1]) && is_digit(name[2])) {
            shard = (name[0] - '0') * 100 + (name[1] - '0') * 10 + (name[2] - '0');
            if (shard > b->shard) b->shard = shard;
        }
        return 0;
    }
    if (len >= sizeof b->name || !(seq = om_pgs_bak_seq(name, &complete))) return 0;
    if (seq > b->last) b->last = seq;
    if (complete && seq > b->whole) { b->whole = seq; memcpy(b->name, name, len + 1); }
    return 0;
}

static int list_backups(const char *path, backups *b)
{
    memset(b, 0, sizeof *b);
    b->shard = -1;
    return card_each(path, add_backup, b);
}

/* The newest backup lies in the last folder, or just below it when a cut left only a ".TMP" there. all: last and whole
 * over every folder read; newest: the whole one's path, "" for none. */
static int find_newest(backups *all, char newest[PATHMAX])
{
    char dir[PATHMAX];
    backups in;
    int rc, shard, k;
    newest[0] = 0;
    if ((rc = list_backups(backup_path(OM_PGS_BAK_DIR), all)) != 0) return rc;
    if (all->whole) put_path(newest, backup_path(OM_PGS_BAK_DIR), all->name);
    for (shard = all->shard, k = 0; shard >= 0 && k < 4; shard--, k++) {
        shard_path(dir, (uint32_t)shard);
        if ((rc = list_backups(dir, &in)) != 0) return rc;
        if (in.last > all->last) all->last = in.last;
        if (in.whole > all->whole) { all->whole = in.whole; put_path(newest, dir, in.name); }
        if (in.whole) break;
    }
    return 0;
}

/* the backup at path holds the memory as it is now */
static int is_same(const char *path)
{
    uint32_t head[OM_PGS_BAK_HDR / 4u];
    const uint8_t *h = (const uint8_t *)head;
    if (card_read_head(path, head, OM_PGS_BAK_HDR) || memcmp(h, OM_PGS_BAK_MAGIC, 8)) return 0;
    return om_be16(h + 10) == s_body.n && om_be32(h + 12) == s_body.len && om_be32(h + 16) == s_body.crc;
}

/* ".TMP" first, then renamed: a cut never leaves a short ".BKP" */
static int write_backup(uint32_t seq, const backups *there, const char *date)
{
    char dir[PATHMAX], tmp[PATHMAX], path[PATHMAX], name[40];
    source s;
    int rc;
    shard_path(dir, seq / 100u);
    if (there->shard < 0 && !there->last
        && ((rc = card_mkdir(backup_path(OM_PGS_SAVES))) != 0 || (rc = card_mkdir(backup_path(OM_PGS_BAK_DIR))) != 0))
        return rc;
    if ((int)(seq / 100u) != there->shard && (rc = card_mkdir(dir)) != 0) return rc;
    if ((rc = om_pgs_bak_name(name, sizeof name, seq, date, ".TMP")) != 0) return rc;
    put_path(tmp, dir, name);
    if ((rc = put_header(seq, date)) != 0) return rc;
    memset(&s, 0, sizeof s);
    start_part(&s, PART_TABLE, s_env->rec, OM_PGS_BAK_HDR + s_body.n * OM_PGS_BAK_ENT);
    if ((rc = om_sdw_write_src(tmp, file_bytes, &s, 1, s_env->scr, s_env->gap, 0)) != 0) return s.rc ? s.rc : rc;
    if (s.crc != s_body.crc) return OM_E_CRC;           /* the memory changed between the two reads */
    om_pgs_bak_name(name, sizeof name, seq, date, ".BKP");
    put_path(path, dir, name);
    return card_rename(tmp, path);
}

static int back_up(const char *date, om_pgs_bak *r)
{
    char newest[PATHMAX];
    backups there;
    int rc;
    if ((rc = collect(r)) != 0) return rc;
    if ((rc = find_newest(&there, newest)) != 0) return rc;
    r->records = (uint16_t)s_body.n;
    if (newest[0] && is_same(newest)) { r->same = 1; r->seq = there.whole; return 0; }
    if (there.last >= SEQ_MAX) return OM_E_FULL;
    r->seq = there.last + 1u;
    if ((rc = write_backup(r->seq, &there, date)) != 0) return rc;
    r->written = 1;
    return 0;
}

int om_pgs_backup(const om_pgs_env *e, const char *date, om_pgs_bak *r, char notice[OM_PGS_MSG])
{
    s_env = e;
    memset(r, 0, sizeof *r);
    notice[0] = 0;
    r->rc = back_up(date, r);
    if (r->rc) put_int(put_text(notice, "SAVES: BRAM BACKUP FAILED rc="), r->rc);
    return 0;
}
