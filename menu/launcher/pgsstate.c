/* menu/launcher/pgsstate.c -- the save swap's state: JOURNAL.TXT, ACTIVE.TXT, GENLIST.TXT and the marker in the
 * console's memory, see pgsparts.h. BSD-3-Clause. */
#include "pgsparts.h"

/* --- the text files ----------------------------------------------------------------------------------------------- */
#define KEPT_CAP 2048u
static struct { const char *name; int rc; uint32_t len; uint8_t ok; uint32_t text[KEPT_CAP / 4]; } s_kept[2] = {
    { OM_PGS_ACTIVE, 0, 0, 0, { 0 } }, { OM_PGS_GENLIST, 0, 0, 0, { 0 } } };

static void state_forget(const char *name)
{
    uint32_t k;
    for (k = 0; k < 2; k++) if (!strcmp(name, s_kept[k].name)) s_kept[k].ok = 0;
}

void state_begin(void) { s_kept[0].ok = s_kept[1].ok = 0; g_last_nonce = 0; }

int state_read(const char *name, uint32_t *len)
{
    uint32_t k = !strcmp(name, s_kept[0].name) ? 0 : 1;
    int rc;
    if (s_kept[k].ok) {
        if (!s_kept[k].rc) { memcpy(g_env->chk, s_kept[k].text, s_kept[k].len); *len = s_kept[k].len; }
        return s_kept[k].rc;
    }
    rc = om_sdw_read_file(state_file(name), g_env->chk, OM_PGS_REC, len);
    if (rc == OM_SDW_NOFILE || (!rc && *len <= KEPT_CAP)) {
        s_kept[k].rc = rc;
        s_kept[k].len = rc ? 0 : *len;
        if (!rc) memcpy(s_kept[k].text, g_env->chk, *len);
        s_kept[k].ok = 1;
    }
    return rc;
}

static int state_replace(const char *name, const uint8_t *text, uint32_t len)
{
    state_forget(name);
    return om_sdw_replace(state_file(name), text, len, g_env->scr, g_env->gap, 0);
}

int state_delete(const char *name)
{   /* "<name>.NEW" first: with the file still there, a cut in between leaves the line that was current */
    char newer[PATHMAX];
    int rc;
    state_forget(name);
    put_text(put_text(newer, state_file(name)), ".NEW");
    if ((rc = card_unlink(newer)) != 0) return rc;
    return card_unlink(state_file(name));
}

/* --- the journal -------------------------------------------------------------------------------------------------- */
om_pgs_journal g_journal;

int journal_write(uint8_t op, uint8_t phase, uint8_t undo)
{
    char line[200];
    int n, rc;
    g_journal.op = op; g_journal.ph = phase; g_journal.undo = undo;
    if ((n = om_pgs_journal_fmt(line, sizeof line, &g_journal)) < 0) return n;
    card_chdir_home();
    if ((rc = card_mkdir_saves()) != 0) return rc;
    return state_replace(OM_PGS_JOURNAL, (const uint8_t *)line, (uint32_t)n);
}

/* --- the session: the marker and ACTIVE.TXT's first line ---------------------------------------------------------- */
uint32_t g_last_nonce;

int marker_read(session *m)
{
    uint8_t line[64];
    om_bup_dir d;
    char name[12];
    int rc;
    memset(m, 0, sizeof *m);
    bram_name(name, OM_PGS_MARKER);
    om_yield();
    rc = om_bram_read(name, line, sizeof line, &d);
    if (rc == OM_BUP_NOTFOUND) return 0;
    if (rc == OM_E_FULL || rc == OM_BUP_BROKEN) { m->has = 1; return OM_E_FIELD; }
    if (rc) return rc;
    m->has = 1;
    return om_pgs_marker_parse(line, d.datasize, m->gid, &m->slot, &m->nonce, NULL) ? OM_E_FIELD : 0;
}

/* g_env->chk's first line with its '\n', or all of it */
static uint32_t first_line(uint32_t len)
{
    uint32_t n;
    for (n = 0; n < len && g_env->chk[n] != '\n'; n++) ;
    return n < len ? n + 1 : len;
}

int active_read(session *a)
{
    uint32_t len = 0, fp;
    int rc;
    memset(a, 0, sizeof *a);
    rc = state_read(OM_PGS_ACTIVE, &len);
    if (rc == OM_SDW_NOFILE) return 0;
    if (rc) return rc;
    if (!len) return 0;                                 /* an interrupted first write: no ACTIVE.TXT */
    a->has = 1;
    return om_pgs_marker_parse(g_env->chk, first_line(len), a->gid, &a->slot, &a->nonce, &fp) ? OM_E_FIELD : 0;
}

static uint32_t new_nonce(uint32_t fp)
{
    static uint32_t count;
    uint32_t v[4], n;
    v[0] = g_env->nonce ? g_env->nonce() : 0u;
    v[1] = g_last_nonce;
    v[2] = fp;
    v[3] = ++count;
    n = om_crc32(0, v, sizeof v);
    return n ? n : 1u;
}

/* g_env->rec's first len1 bytes and the versions the memory holds now */
static int write_with_versions(const char *name, uint32_t len1)
{
    uint32_t len;
    int rc;
    if ((rc = versions_append(len1, 0, &len)) != 0) return rc;
    if ((rc = card_mkdir_saves()) != 0) return rc;
    return state_replace(name, g_env->rec, len);
}

int marker_write(const char *gid, uint8_t slot)
{
    char line[OM_GID_MAX + 24];
    om_bup_dir d;
    int n, rc;
    uint32_t nonce, fp;
    uint16_t records;
    if ((rc = bram_fingerprint(&fp, &records)) != 0) return rc;    /* the marker is reserved: not counted in it */
    nonce = new_nonce(fp);
    if ((n = om_pgs_marker_fmt(line, sizeof line, gid, slot, nonce)) < 0) return n;
    memset(&d, 0, sizeof d);
    memcpy(d.name, OM_PGS_MARKER, 11);
    memcpy(d.comment, "VIBEMENU", 8);
    d.language = 1;                                     /* English (ST-162-R1 BupDir language) */
    d.datasize = (uint32_t)n;
    if ((rc = bram_write(&d, (const uint8_t *)line)) != 0) return rc;
    g_last_nonce = nonce;
    if ((n = om_pgs_active_fmt(line, sizeof line, gid, slot, nonce, fp)) < 0) return n;
    memcpy(g_env->rec, line, (uint32_t)n);
    return write_with_versions(OM_PGS_ACTIVE, (uint32_t)n);
}

int marker_delete(void)
{
    char name[12];
    int rc;
    g_env->rec[0] = '\n';                               /* the general set was just loaded: its versions */
    if ((rc = write_with_versions(OM_PGS_GENLIST, 1)) != 0) return rc;
    bram_name(name, OM_PGS_MARKER);
    rc = bram_delete(name);
    if (rc && rc != OM_BUP_NOTFOUND) return rc;
    return state_delete(OM_PGS_ACTIVE);
}

/* The same game again: ACTIVE.TXT's first line kept, its versions (a deleted one stays deleted) and the memory's now;
 * written only when that differs from the file, or a cut replace left ACTIVE.TXT.NEW. */
int active_refresh(void)
{
    uint32_t len = 0, len1, n, now = 0;
    int rc;
    if ((rc = state_read(OM_PGS_ACTIVE, &len)) != 0) return rc;
    len1 = first_line(len);
    if (!len || g_env->chk[len1 - 1] != '\n') return 0;
    memcpy(g_env->rec, g_env->chk, len1);
    if ((rc = versions_append(len1, 1, &n)) != 0) return rc;
    if ((rc = card_exists(state_file(OM_PGS_ACTIVE ".NEW"))) < 0) return rc;
    if (!rc) {
        if ((rc = state_read(OM_PGS_ACTIVE, &now)) != 0) return rc;
        if (now == n && !memcmp(g_env->chk, g_env->rec, n)) return 0;
    }
    return state_replace(OM_PGS_ACTIVE, g_env->rec, n);
}
