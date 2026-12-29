/* menu/pop/psaveimport.c -- Settings > Manage saves: the import from Rings and Kai, its scan, its picker and its run.
 * BSD-3-Clause. */
#include "psave.h"
#include <string.h>
#include "psaveparts.h"

void om_ps_import_lend(om_ps *p, om_ps_iwork *import, int (*pump)(void), void (*gap)(void))
{
    p->import = import;
    p->pump = pump;
    p->import_gap = gap;
}

static void picked_count(om_ps *p)
{
    uint32_t i;
    p->n_picked = p->picked_saves = 0;
    for (i = 0; i < p->n_games; i++)
        if (p->import->rows[i].on) { p->n_picked++; p->picked_saves += p->import->rows[i].n; }
}

/* the import's callbacks: the progress for the view, the pump's frame. A stop asked once stays asked, and is taken at
 * the next point between two files */
static om_ps *s_importing;

static int import_pump(void)
{   /* the frames go on after a stop is asked: the file in flight is finished first */
    if (s_importing->pump && s_importing->pump()) s_importing->stop_asked = 1;
    return s_importing->stop_asked;
}

static int scan_progress(const char *path, uint32_t done, uint32_t total)
{   /* the scan's progress (a listing can take seconds on a big card): folder n of N, its name */
    om_pgs_prog *progress = &s_importing->import->progress;
    const char *slash = strrchr(path, '/');
    progress->games_done = done;
    progress->games_total = total;
    progress->game[0] = 0;
    strncat(progress->game, slash ? slash + 1 : path, sizeof progress->game - 1);
    return import_pump();
}

static void import_scan_run(om_ps *p)
{
    om_ps_iwork *import = p->import;
    uint32_t n = 0;
    int rc;
    memset(&import->progress, 0, sizeof import->progress);
    p->stop_asked = 0;
    s_importing = p;
    rc = om_isc_scan(import->rows, OM_PS_IROWS, &n, import->u.scan.names, 256, import->u.scan.path_words,
                     import->u.scan.stat_words, scan_progress);
    s_importing = 0;
    if (rc == OM_ISC_E_STOP) {                                   /* B while it read: back, nothing written */
        p->page = OM_PS_GAMES;
        ps_say(p, OM_PSM_OK, "Import stopped: nothing was copied", 0);
        return;
    }
    p->import_step = OM_PSI_PICK;
    p->pick_row = p->pick_top = 0;
    p->n_games = rc ? 0 : (uint16_t)n;
    if (rc) ps_say(p, OM_PSM_ERR, om_sv_why(rc), 0);
    /* the names are done with */
    for (n = 0; n < p->n_games; n++) om_ps_title(p, import->rows[n].key, import->u.scan.title[n]);
    picked_count(p);
}

static void import_progress(const om_pgs_prog *progress)
{
    s_importing->import->progress = *progress;
    (void)import_pump();
}

static int import_stopped(void) { return import_pump(); }

static void import_run(om_ps *p)
{
    om_ps_iwork *import = p->import;
    om_pgs_env env = *p->sv->e;
    const char *skipped;
    char note[OM_PGS_NOTICE];
    uint32_t crc, n;
    int len = om_isel_fmt(import->rows, p->n_games, import->picked, sizeof import->picked, &crc);
    if (len < 0) {
        p->import_step = OM_PSI_PICK;
        ps_say(p, OM_PSM_ERR, "Too many games ticked: untick some", 0);
        return;
    }
    env.prog = import_progress;
    env.cancel = import_stopped;
    env.gap = p->import_gap;
    env.say = 0;
    memset(&import->progress, 0, sizeof import->progress);
    p->stop_asked = 0;
    s_importing = p;
    /* the view says it from w->ir */
    om_pgs_import_pick(&env, import->u.work, import->picked, (uint32_t)len, &import->result, note);
    s_importing = 0;
    skipped = om_pgs_import_first_skip();                              /* its folder and file, never cut mid-name: */
    import->first_skipped[0] = 0;                                              /* ".../_BACKUP/ASTRA_SS_01.BUP" */
    if ((n = (uint32_t)strlen(skipped)) != 0) {
        const char *from = strrchr(skipped, '/');
        while (from && from > skipped && from[-1] != '/') from--;                  /* back to the folder's start */
        if (from && from > skipped) strcat(import->first_skipped, "\xE2\x80\xA6/");
        if (!from || from == skipped) from = skipped;
        if (strlen(from) + strlen(import->first_skipped) >= sizeof import->first_skipped) { from = strrchr(skipped,
                                                                      '/'); from = from ? from + 1 : skipped;
                                                                      import->first_skipped[0] = 0; }
        strncat(import->first_skipped, from, sizeof import->first_skipped - 1u - strlen(import->first_skipped));
    }
    p->import_step = OM_PSI_DONE;
    if (om_sv_folders(p->sv, p->folders, p->folders_cap, &p->n_folders)) p->n_folders = 0; /* the new folders listed */
    if (p->n_folders > p->folders_cap) p->n_folders = p->folders_cap;
    if (p->folder_names) ps_name_folders(p);
    if (p->folder_row > p->n_folders) p->folder_row = 0;
    if (p->folder_top > p->folder_row) p->folder_top = p->folder_row;
}
void ps_import_run(om_ps *p)
{
    if (p->import_step == OM_PSI_SCAN) import_scan_run(p);
    else if (p->import_step == OM_PSI_RUN) import_run(p);
}


static uint32_t import_start(om_ps *p)
{
    if (!p->n_picked) { ps_say(p, OM_PSM_ERR, "Tick a game first", 0); return OM_PS_OK; }
    if (p->sv->journal) { ps_say(p, OM_PSM_ERR, om_sv_why(OM_SVR_JOURNAL), 0); return OM_PS_OK; }
    p->msg_kind = OM_PSM_NONE;
    p->import_step = OM_PSI_RUN;
    p->pending = 1;
    return OM_PS_OK;
}

uint32_t ps_key_import(om_ps *p, uint16_t k)
{
    if (p->import_step == OM_PSI_DONE) {
        if (!(k & (OM_PS_K_A | OM_PS_K_B))) return 0;
        p->page = OM_PS_GAMES;
        p->msg_kind = OM_PSM_NONE;
        return OM_PS_BACK;
    }
    if (p->import_step != OM_PSI_PICK) return 0;
    if (k & (OM_PS_K_U | OM_PS_K_D)) {
        if (p->msg_kind == OM_PSM_ERR) p->msg_kind = OM_PSM_NONE;
        return ps_cursor(&p->pick_row, &p->pick_top, (uint16_t)(p->n_games + 1u), p->shown, (k & OM_PS_K_U) ? -1 : 1,
                    (k & OM_PS_K_REP) != 0) ? OM_PS_MOVED : 0;
    }
    if ((k & OM_PS_K_S) || ((k & OM_PS_K_A) && !p->pick_row)) return p->n_games ? import_start(p) : 0;
    if ((k & OM_PS_K_A) && p->pick_row <= p->n_games) {
        om_isc_row *game = &p->import->rows[p->pick_row - 1u];
        game->on = (uint8_t)!game->on;
        p->msg_kind = OM_PSM_NONE;
        picked_count(p);
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) {                                         /* nothing written */
        p->page = OM_PS_GAMES;
        p->msg_kind = OM_PSM_NONE;
        return OM_PS_BACK;
    }
    return 0;
}
