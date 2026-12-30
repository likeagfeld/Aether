/* menu/launcher/pgsvers.c -- the versions ACTIVE.TXT and GENLIST.TXT list, see pgsparts.h. A line is its letter and
 * " XXXXXXXX" an id: "R" loaded, "A" differences the player was told of, "B" (ACTIVE.TXT) put_back_read's, "I"
 * (GENLIST.TXT) imported. BSD-3-Clause. */
#include "pgsparts.h"

static uint32_t s_loaded[OM_PGS_LIST], s_nloaded;
static uint8_t s_have_list;
static enum { UNASKED, NONE_LEFT, SOME_LEFT } s_left;   /* loaded versions the memory still holds as they were */
static uint32_t s_told[TOLD_MAX], s_ntold;              /* by the sessions before */
static uint32_t s_told_now[TOLD_MAX], s_ntold_now;
static uint32_t s_imported[TOLD_MAX], s_nimported;      /* into _GENERAL and never loaded (pgsimp.c) */

static uint32_t s_back[TOLD_MAX], s_nback;

void versions_begin(void) { s_ntold_now = s_nback = 0; }

static int hex8(const uint8_t *d, uint32_t *v)
{
    int k;
    *v = 0;
    for (k = 0; k < 8; k++) {
        uint8_t c = d[k];
        if (c >= '0' && c <= '9') *v = *v << 4 | (uint32_t)(c - '0');
        else if (c >= 'A' && c <= 'F') *v = *v << 4 | (uint32_t)(c - 'A' + 10);
        else return 0;
    }
    return 1;
}

/* the ids of a line in g_env->chk, from `at` on; where they end */
static uint32_t read_ids(uint32_t at, uint32_t end, uint32_t *id, uint32_t cap, uint32_t *n)
{
    uint32_t v;
    for (; at + 9 <= end && g_env->chk[at] == ' ' && *n < cap; at += 9)
        if (hex8(g_env->chk + at + 1, &v)) id[(*n)++] = v;
    return at;
}
static uint32_t line_end(uint32_t at, uint32_t len)
{
    while (at < len && g_env->chk[at] != '\n') at++;
    return at;
}

/* the ids of every line of that letter, from the line at `at` on */
static void read_lines(uint8_t letter, uint32_t at, uint32_t len, uint32_t *id, uint32_t *n)
{
    uint32_t end;
    for (; at < len; at = end + 1) {
        end = line_end(at, len);
        if (end > at && g_env->chk[at] == letter) read_ids(at + 1, end, id, TOLD_MAX, n);
    }
}

void put_back_read(uint32_t len)
{
    s_nback = 0;
    read_lines('B', line_end(0, len) + 1, len, s_back, &s_nback);       /* the first line begins with a game */
}

int versions_load(const char *dir)
{
    int general = !strcmp(dir, OM_PGS_GENERAL), rc;
    const uint8_t *text = g_env->chk;
    uint32_t len = 0, at;                               /* at: the '\n' before the line looked at */
    s_nloaded = s_ntold = s_nimported = 0;
    s_have_list = 0;
    s_left = UNASKED;
    rc = state_read(general ? OM_PGS_GENLIST : OM_PGS_ACTIVE, &len);
    if (rc == OM_SDW_NOFILE) return 0;
    if (rc) return rc;
    if (general) {                                      /* its "R" line may follow its "I" line */
        read_lines('I', 0, len, s_imported, &s_nimported);
        for (at = 0; at + 1 < len && text[at + 1] != 'R'; ) at = line_end(at + 1, len);
    } else
        at = line_end(0, len);
    if (at + 3 > len || text[at + 1] != 'R' || (text[at + 2] != ' ' && text[at + 2] != '\n')) return 0;
    s_have_list = 1;
    at = line_end(read_ids(at + 2, len, s_loaded, OM_PGS_LIST, &s_nloaded), len);
    if (at + 2 < len && text[at + 1] == 'A') read_ids(at + 2, len, s_told, TOLD_MAX, &s_ntold);
    return 0;
}

static int holds(const uint32_t *id, uint32_t n, uint32_t want)
{
    uint32_t k;
    for (k = 0; k < n && id[k] != want; k++) ;
    return k < n;
}
int versions_listed(void) { return s_have_list; }
int version_was_loaded(uint32_t id) { return holds(s_loaded, s_nloaded, id); }

/* A memory without the marker is the one that was left only if a loaded save is still in it, unchanged: an empty one had
 * its battery die, or it is another console's. */
int version_was_deleted(uint32_t id, int *deleted)
{
    char name[12];
    uint32_t records, i;
    int rc;
    om_bup_dir d;
    *deleted = s_have_list && version_was_loaded(id);
    if (!*deleted || g_journal.s.has_marker) return 0;
    if (s_left == UNASKED && (rc = bram_list(&records)) != 0) return rc;
    for (i = 0; s_left == UNASKED && i < records; i++) {
        if (!bram_save_name(i, name)) continue;
        rc = bram_read(i, name, g_env->chk, OM_PGS_REC, &d);
        if (rc && rc != OM_BUP_BROKEN) return rc;
        if (!rc && version_was_loaded(om_pgs_rec_id(name, d.date, d.datasize, om_crc32(0, g_env->chk, d.datasize))))
            s_left = SOME_LEFT;
    }
    if (s_left == UNASKED) s_left = NONE_LEFT;
    *deleted = s_left == SOME_LEFT;
    if (!*deleted && !put_back_has(id) && s_nback < TOLD_MAX) s_back[s_nback++] = id;
    return 0;
}
int put_back_has(uint32_t id) { return holds(s_back, s_nback, id); }
void put_back_done(void) { s_nback = 0; }
int version_was_told(uint32_t id) { return holds(s_told, s_ntold, id); }
int version_was_imported(uint32_t id) { return holds(s_imported, s_nimported, id); }
void version_add_loaded(uint32_t id) { if (s_nloaded < OM_PGS_LIST) s_loaded[s_nloaded++] = id; }
void version_add_told(uint32_t id) { if (s_ntold < TOLD_MAX) s_told[s_ntold++] = id; }
void version_tell(uint32_t id) { if (s_ntold_now < TOLD_MAX) s_told_now[s_ntold_now++] = id; }

static uint32_t put_id(uint32_t at, uint32_t id)
{
    g_env->rec[at] = ' ';
    put_hex8((char *)g_env->rec + at + 1, id);
    return at + 9;
}

/* each id once, and only while there is room */
static uint32_t put_new_id(uint32_t from, uint32_t at, uint32_t id)
{
    uint32_t k, v;
    for (k = from; k < at; k += 9) if (hex8(g_env->rec + k + 1, &v) && v == id) return at;
    return at + 10 > OM_PGS_REC ? at : put_id(at, id);
}

static uint32_t put_line(uint32_t n, uint8_t letter, const uint32_t *id, uint32_t nid)
{
    uint32_t i;
    if (!nid || n + 2 + nid * 9u > OM_PGS_REC) return n;
    g_env->rec[n++] = letter;
    for (i = 0; i < nid; i++) n = put_id(n, id[i]);
    g_env->rec[n++] = '\n';
    return n;
}

int versions_append(uint32_t len1, int keep, uint32_t *len)
{
    uint8_t *text = g_env->rec;
    const uint32_t *told = keep ? s_told : s_told_now;
    uint32_t ntold = keep ? s_ntold : s_ntold_now, records, i, n = len1, from;
    char name[12];
    int rc;
    om_bup_dir d;
    if ((rc = bram_list(&records)) != 0) return rc;
    text[n++] = 'R';
    from = n;
    g_damaged_left = g_nameless = 0;
    for (i = 0; i < records; i++) {
        if (!bram_save_name(i, name)) { g_nameless += !om_pgs_reserved(g_env->list[i].name); continue; }
        rc = bram_read(i, name, g_env->chk, OM_PGS_REC, &d);
        if (rc == OM_BUP_BROKEN) { g_damaged_left++; continue; }        /* no version to list */
        if (rc) return rc;
        n = put_new_id(from, n, om_pgs_rec_id(name, d.date, d.datasize, om_crc32(0, g_env->chk, d.datasize)));
    }
    for (i = 0; keep && i < s_nloaded; i++) n = put_new_id(from, n, s_loaded[i]);
    text[n++] = '\n';
    n = put_line(n, 'A', told, ntold);
    *len = put_line(n, 'B', s_back, s_nback);
    return 0;
}
