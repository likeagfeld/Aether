/* menu/pop/psaveimport.c -- Settings > Manage saves: the import from Rings and Kai, its scan, its picker and its run.
 * BSD-3-Clause. */
#include "psave.h"
#include <string.h>
#include "psaveparts.h"

void om_ps_import_lend(om_ps *saves, om_ps_iwork *import, int (*pump)(void), void (*gap)(void))
{
    saves->import = import;
    saves->pump = pump;
    saves->import_gap = gap;
}

/* --- the frames while the card works --- */
static om_ps *s_importing;                              /* its callbacks carry no context */

static int import_pump(void)
{   /* a stop once asked stays asked: it is taken between two files, and the frames go on until then */
    if (s_importing->pump && s_importing->pump()) s_importing->stop_asked = 1;
    return s_importing->stop_asked;
}

static void import_begin(om_ps *saves)
{
    memset(&saves->import->progress, 0, sizeof saves->import->progress);
    saves->stop_asked = 0;
    s_importing = saves;
}

static int scan_progress(const char *path, uint32_t done, uint32_t total)
{
    om_pgs_prog *progress = &s_importing->import->progress;
    const char *slash = strrchr(path, '/');
    progress->games_done = done;
    progress->games_total = total;
    progress->game[0] = 0;
    strncat(progress->game, slash ? slash + 1 : path, sizeof progress->game - 1);
    return import_pump();
}

static void import_progress(const om_pgs_prog *progress)
{
    s_importing->import->progress = *progress;
    (void)import_pump();
}

static int import_stopped(void) { return import_pump(); }

/* --- the scan, then the picker --- */
static void picked_count(om_ps *saves)
{
    uint32_t i;
    saves->n_picked = saves->picked_saves = 0;
    for (i = 0; i < saves->n_games; i++) {
        const om_isc_row *game = &saves->import->rows[i];
        if (!game->on) continue;
        saves->n_picked++;
        saves->picked_saves += game->n;
    }
}

static void run_scan(om_ps *saves)
{
    om_ps_iwork *import = saves->import;
    uint32_t n = 0, i;
    int rc;
    import_begin(saves);
    rc = om_isc_scan(import->rows, OM_PS_IROWS, &n, import->u.scan.names, 256, import->u.scan.path_words,
                     import->u.scan.stat_words, scan_progress);
    s_importing = 0;
    if (rc == OM_ISC_E_STOP) {
        saves->page = OM_PS_GAMES;
        ps_say(saves, OM_PSM_OK, "Import stopped: nothing was copied", 0);
        return;
    }
    saves->import_step = OM_PSI_PICK;
    saves->pick_row = saves->pick_top = 0;
    saves->n_games = rc ? 0 : (uint16_t)n;
    if (rc) ps_say(saves, OM_PSM_ERR, om_sv_why(rc), 0);
    for (i = 0; i < saves->n_games; i++) om_ps_title(saves, import->rows[i].key, import->u.scan.title[i]);
    picked_count(saves);
}

/* --- the import --- */
static void skipped_name(const char *path, char out[48])
{   /* the end of its path: its folder and file, else the file, never cut inside a name */
    const char *file = strrchr(path, '/'), *from = file;
    out[0] = 0;
    if (!path[0]) return;
    while (from && from > path && from[-1] != '/') from--;
    if (from && from > path) strcat(out, "\xE2\x80\xA6/");
    else from = path;
    if (strlen(from) + strlen(out) >= 48u) {
        from = file ? file + 1 : path;
        out[0] = 0;
    }
    strncat(out, from, 48u - 1u - strlen(out));
}

static void run_import(om_ps *saves)
{
    om_ps_iwork *import = saves->import;
    om_pgs_env env = *saves->sv->e;
    char note[OM_PGS_NOTICE];
    uint32_t crc;
    int len = om_isel_fmt(import->rows, saves->n_games, import->picked, sizeof import->picked, &crc);
    if (len < 0) {
        saves->import_step = OM_PSI_PICK;
        ps_say(saves, OM_PSM_ERR, "Too many games ticked: untick some", 0);
        return;
    }
    env.prog = import_progress;
    env.cancel = import_stopped;
    env.gap = saves->import_gap;
    env.say = 0;
    import_begin(saves);
    om_pgs_import_pick(&env, import->u.work, import->picked, (uint32_t)len, &import->result, note);
    s_importing = 0;
    skipped_name(om_pgs_import_first_skip(), import->first_skipped);
    saves->import_step = OM_PSI_DONE;
    ps_list_folders(saves);                             /* the import made new ones */
    if (saves->folder_names) ps_name_folders(saves);
    if (saves->folder_row > saves->n_folders) saves->folder_row = 0;
    if (saves->folder_top > saves->folder_row) saves->folder_top = saves->folder_row;
}

void ps_import_run(om_ps *saves)
{
    if (saves->import_step == OM_PSI_SCAN) run_scan(saves);
    else if (saves->import_step == OM_PSI_RUN) run_import(saves);
}

/* --- its keys --- */
static uint32_t import_start(om_ps *saves)
{
    if (!saves->n_picked) ps_say(saves, OM_PSM_ERR, "Tick a game first", 0);
    else if (saves->sv->journal) ps_say(saves, OM_PSM_ERR, om_sv_why(OM_SVR_JOURNAL), 0);
    else {
        saves->msg_kind = OM_PSM_NONE;
        saves->import_step = OM_PSI_RUN;
        saves->pending = 1;
    }
    return OM_PS_OK;
}

static uint32_t import_leave(om_ps *saves)
{
    saves->page = OM_PS_GAMES;
    saves->msg_kind = OM_PSM_NONE;
    return OM_PS_BACK;
}

static uint32_t key_picker(om_ps *saves, uint16_t keys)
{
    int on_import = !saves->pick_row;
    if (keys & PS_UP_DOWN) {
        if (saves->msg_kind == OM_PSM_ERR) saves->msg_kind = OM_PSM_NONE;
        return ps_cursor(&saves->pick_row, &saves->pick_top, saves->n_games + 1u, saves->shown, keys);
    }
    if ((keys & OM_PS_K_S) || ((keys & OM_PS_K_A) && on_import)) return saves->n_games ? import_start(saves) : 0;
    if ((keys & OM_PS_K_A) && saves->pick_row <= saves->n_games) {
        om_isc_row *game = &saves->import->rows[saves->pick_row - 1u];
        game->on = (uint8_t)!game->on;
        saves->msg_kind = OM_PSM_NONE;
        picked_count(saves);
        return OM_PS_OK;
    }
    return (keys & OM_PS_K_B) ? import_leave(saves) : 0;
}

uint32_t ps_key_import(om_ps *saves, uint16_t keys)
{
    if (saves->import_step == OM_PSI_PICK) return key_picker(saves, keys);
    if (saves->import_step == OM_PSI_DONE && (keys & (OM_PS_K_A | OM_PS_K_B))) return import_leave(saves);
    return 0;
}
