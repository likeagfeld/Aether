/* menu/launcher/pgscard.c -- the save swap's names, folders and files on the card, see pgsparts.h. BSD-3-Clause. */
#include "pgsparts.h"

/* 1: files are named from the card's root (a failed chdir or check, or no env.rel); 0: from the working folder */
static uint8_t s_absolute = 1;
/* the working folder below /aether, "" for /aether itself; never by ".." (exFAT folders have no dot entries) */
static char s_here[OM_PGS_DIR];
static uint8_t s_saves_made;                            /* once a run, not before every journal line */
static char s_last_made[PATHMAX];
static enum { UNTRIED, LISTS_HERE, NO_USE } s_empty_name;   /* does "" list the working folder? */
struct scan g_scan;

/* --- names -------------------------------------------------------------------------------------------------------- */
const char *state_file(const char *name) { return s_absolute || s_here[0] ? name : name + ROOT_LEN; }

void card_path(char out[PATHMAX], const char *dir, const char *file)
{
    char below[PATHMAX];
    uint32_t n = (uint32_t)strlen(s_here);
    char *o = put_text(below, dir);
    if (file) put_text(put_text(o, "/"), file);
    if (!s_absolute && n && !strncmp(below, s_here, n) && below[n] == '/') { strcpy(out, below + n + 1); return; }
    put_text(put_text(out, s_absolute || n ? OM_CARD_ROOT : ""), below);
}

/* card_path's answer, back to the folder below /aether */
static int folder_of_path(const char *path, char out[OM_PGS_DIR])
{
    uint32_t n = (uint32_t)strlen(s_here);
    if (path[0] == '/') {
        if (strncmp(path, OM_CARD_ROOT, ROOT_LEN) || strlen(path) - ROOT_LEN >= OM_PGS_DIR) return OM_E_FIELD;
        strcpy(out, path + ROOT_LEN);
    } else if (n) {
        if (n + 1 + strlen(path) >= OM_PGS_DIR) return OM_E_FIELD;
        strcpy(put_text(put_text(out, s_here), "/"), path);
    } else {
        if (strlen(path) >= OM_PGS_DIR) return OM_E_FIELD;
        strcpy(out, path);
    }
    return 0;
}

/* --- the working folder ------------------------------------------------------------------------------------------- */
/* to: a save folder below /aether, or "" for /aether */
static void chdir_to(const char *to)
{
    static uint32_t name[(PATHMAX + 4) / 4];
    char *o = (char *)name;
    uint32_t here = (uint32_t)strlen(s_here), n = (uint32_t)strlen(to);
    int rc;
    if (s_absolute || !strcmp(s_here, to) || n >= OM_PGS_DIR) return;
    if (!n) strcpy(o, OM_CARD_DIR);
    else if (!here) strcpy(o, to);
    else if (!strncmp(to, s_here, here) && to[here] == '/') strcpy(o, to + here + 1);
    else put_text(put_text(o, OM_CARD_ROOT), to);
    om_yield();
    rc = s_chdir(o);
    if (rc == 0) { strcpy(s_here, to); return; }
    if (card_absent(rc)) return;                        /* no such folder: it stayed where it was */
    s_absolute = 1;                                     /* anything else: the working folder is not known */
    s_here[0] = 0;
    g_result->rel = 0;
}
void card_chdir_home(void) { chdir_to(""); }

void card_chdir_set(const char *dir, uint32_t files)
{
    uint32_t min = g_env->deep ? g_env->deep : 4u;
    char current[OM_PGS_DIR];
    if (files < min || min == 255u) return;
    (void)current_set(dir, current);                    /* looked up from here, before the chdir */
    chdir_to(dir);
}

static int stat_name(const char *path) { return s_stat(aligned_name(path), ENTRY, ENTRY_CAP); }

/* a stat named from /aether and one from the root, timed; no yield inside either */
static void time_names(void)
{
    uint32_t t0, t1;
    om_yield();
    t0 = g_env->now_us();
    stat_name("LAUNCHER.BIN");
    t1 = g_env->now_us();
    g_result->t_rel_us = t1 - t0;
    om_yield();
    t0 = g_env->now_us();
    stat_name(OM_CARD_ROOT "LAUNCHER.BIN");
    g_result->t_root_us = g_env->now_us() - t0;
}

void card_begin(void)
{
    s_absolute = 1;
    s_here[0] = 0;
    s_saves_made = 0;
    s_last_made[0] = 0;
    s_empty_name = UNTRIED;
    g_scan.ok = 0;
    current_sets_forget();
    if (!g_env->rel) return;
    om_yield();
    if (s_chdir(aligned_name(OM_CARD_DIR))) return;
    om_yield();
    if (stat_name("LAUNCHER.BIN") < 0) return;          /* the chdir's answer alone is not enough */
    s_absolute = 0;
    g_result->rel = 1;
    if (g_env->now_us) time_names();
}

/* --- single commands ---------------------------------------------------------------------------------------------- */
int card_exists(const char *path)
{
    int rc;
    om_yield();
    rc = stat_name(path);
    if (rc >= 0) return 1;
    return card_absent(rc) ? 0 : card_rc(rc);
}

int card_unlink(const char *path)
{
    int rc;
    om_yield();
    rc = s_unlink(aligned_name(path));
    return card_absent(rc) ? 0 : card_rc(rc);
}

int card_mkdir_saves(void)
{
    int rc;
    if (s_saves_made) return 0;
    if ((rc = card_mkdir(state_file(OM_PGS_SAVES))) == 0) s_saves_made = 1;
    return rc;
}

/* the first n characters of dir name path or a folder above it */
static int is_part_of(const char *path, const char *dir, uint32_t n)
{
    return !strncmp(path, dir, n) && (path[n] == '/' || !path[n]);
}

int card_mkdirs(const char *dir)
{
    char part[OM_PGS_DIR], path[PATHMAX];
    uint32_t i, n = (uint32_t)strlen(dir), here = (uint32_t)strlen(s_here);
    int rc;
    if (n >= OM_PGS_DIR) return OM_E_FIELD;
    for (i = 1; i <= n; i++) {
        if (dir[i] != '/' && dir[i]) continue;
        memcpy(part, dir, i);
        part[i] = 0;
        if (is_part_of(s_last_made, part, i) || (here >= i && is_part_of(s_here, part, i))) continue;
        card_path(path, part, 0);
        if ((rc = card_mkdir(path)) != 0) return rc;
    }
    strcpy(s_last_made, dir);
    return 0;
}

/* --- listings ----------------------------------------------------------------------------------------------------- */
static uint32_t entry_crc(uint32_t crc)
{
    crc = om_crc32(crc, ENTRY->name, (uint32_t)strlen(ENTRY->name) + 1u);
    return om_crc32(crc, &ENTRY->size, sizeof ENTRY->size);
}

/* the working folder listed as "": it must answer the n entries (crc) its absolute name just gave */
static void try_empty_name(uint32_t n, uint32_t crc)
{
    uint32_t found = 0, found_crc = 0, k = 0;
    int len;
    s_empty_name = NO_USE;
    om_yield();
    if (s_opendir(aligned_name("")) < 0) return;
    while ((len = card_next_entry()) > 0) {
        if (!(++k & 15u)) om_yield_draw();              /* inside a listing: a frame, no card command (yield.h) */
        if (is_dot_entry()) continue;
        found_crc = entry_crc(found_crc);
        found++;
    }
    if (len == SAT_ETIMEDOUT) return;
    if (found == n && found_crc == crc) s_empty_name = n ? LISTS_HERE : UNTRIED;
}

uint32_t g_entry_size[OM_PGS_ENTS];
int card_list(const char *dir, uint32_t *n)
{
    char path[PATHMAX];
    int len, rc, here = !s_absolute && s_here[0] && !strcmp(dir, s_here), try_empty = here && s_empty_name == UNTRIED;
    uint32_t crc = 0;
    card_path(path, dir, 0);
    *n = 0;
    g_scan.ok = 0;
    om_yield();
    if ((rc = s_opendir(aligned_name(here && s_empty_name == LISTS_HERE ? "" : path))) < 0)
        return card_absent(rc) ? 0 : card_rc(rc);
    while ((len = card_next_entry()) > 0) {
        om_pgs_ent *e;
        if (!(*n & 15u)) om_yield_draw();
        if (is_dot_entry()) continue;
        if ((uint32_t)len >= OM_PGS_ENAME) return OM_E_FIELD;
        if (*n >= OM_PGS_ENTS) return OM_E_TABLESIZE;
        g_entry_size[*n] = ENTRY->size;
        e = &g_env->ents[(*n)++];
        memcpy(e->name, ENTRY->name, (uint32_t)len + 1);
        e->isdir = ENTRY_IS_DIR;
        e->win = 0;
        if (try_empty) crc = entry_crc(crc);
    }
    if (len == SAT_ETIMEDOUT) return card_rc(len);      /* a timeout is never "no more entries" (satiator.h) */
    if (try_empty) try_empty_name(*n, crc);
    return 0;
}

/* --- files -------------------------------------------------------------------------------------------------------- */
int card_read(const char *path, uint8_t *buf, uint32_t *len)
{
    uint32_t got = 0;
    int fd, r = 0;
    om_yield();
    if ((fd = s_open(aligned_name(path), FA_READ | FA_OPEN_EXISTING)) < 0) return card_rc(fd);
    for (;;) {
        uint32_t n = OM_PGS_REC - got > S_MAXBUF ? S_MAXBUF : OM_PGS_REC - got;
        if (n) om_yield();
        if (!n || (r = s_read(fd, g_env->scr, (int)n)) <= 0) break;
        memcpy(buf + got, g_env->scr, (uint32_t)r);
        got += (uint32_t)r;
    }
    s_close(fd);
    if (got + 4u > OM_PGS_REC) return OM_E_FULL;        /* the file reached the buffer's slack: too big */
    if (r < 0) return card_rc(r);
    *len = got;
    return 0;
}

/* "<name>.TMP" first, read back, then renamed onto the absent name: a cut never leaves part of a ".BUP", and a ".TMP"
 * it left is written again */
int card_put_save(const char *dir, const char *file, uint32_t len)
{
    char path[PATHMAX], tmp[PATHMAX];
    uint32_t n;
    int rc;
    g_scan.ok = 0;
    card_path(path, dir, file);
    n = (uint32_t)strlen(path);
    memcpy(tmp, path, n - 4);
    memcpy(tmp + n - 4, ".TMP", 5);
    progress_file(file, len, 0);
    if ((rc = om_sdw_write_file(tmp, g_env->rec, len, 1, g_env->scr, g_env->gap, 0)) != 0) return rc;
    if ((rc = card_rename(tmp, path)) != 0) return rc;
    progress_file(file, len, 1);
    return 0;
}

/* --- a folder's current set --------------------------------------------------------------------------------------- */
om_gen_scr g_gen_scratch;
#define SETS_KEPT 6u
static struct { char dir[OM_PGS_DIR], current[OM_PGS_DIR]; } s_set[SETS_KEPT];
static uint32_t s_nset;
void current_sets_forget(void) { s_nset = 0; }

int current_set(const char *dir, char out[OM_PGS_DIR])
{
    char path[PATHMAX], found[PATHMAX];
    uint32_t k, generation;
    int rc;
    for (k = 0; k < s_nset; k++)
        if (!strcmp(s_set[k].dir, dir)) { strcpy(out, s_set[k].current); return 0; }
    card_path(path, dir, 0);
    if ((rc = om_gen_cur(path, found, &generation, &g_gen_scratch)) != 0) return rc;
    if ((rc = folder_of_path(found, out)) != 0) return rc;
    if (strlen(dir) < OM_PGS_DIR) {
        k = s_nset < SETS_KEPT ? s_nset++ : SETS_KEPT - 1u;
        strcpy(s_set[k].dir, dir);
        strcpy(s_set[k].current, out);
    }
    return 0;
}
