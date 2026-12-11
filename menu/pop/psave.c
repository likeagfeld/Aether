/* menu/pop/psave.c -- see psave.h. BSD-3-Clause. */
#include <string.h>
#include "match.h"
#include "pgeom.h"
#include "psave.h"

static const char *const k_act[OM_PSA_N] = { "Copy to the card", "Copy to the console", "Copy to the cartridge",
                                             "Back up now", "Delete\xE2\x80\xA6" };

/* a list cursor: a fresh press wraps, a held repeat stops at the ends; top keeps the row in the vis rows shown */
static int step(uint16_t *row, uint16_t *top, uint16_t n, uint16_t vis, int dir, int rep)
{
    uint16_t r = *row;
    if (!n) return 0;
    if (dir < 0) r = r ? (uint16_t)(r - 1u) : rep ? r : (uint16_t)(n - 1u);
    else r = r + 1u < n ? (uint16_t)(r + 1u) : rep ? r : 0;
    if (r == *row) return 0;
    *row = r;
    if (vis) {
        if (*row < *top) *top = *row;
        if (*row >= *top + vis) *top = (uint16_t)(*row - vis + 1u);
    }
    return 1;
}

static void clamp(om_ps *p)
{
    if (p->row >= p->nrow) p->row = p->nrow ? (uint16_t)(p->nrow - 1u) : 0;
    if (p->top > p->row) p->top = p->row;
    if (p->vis && p->row >= p->top + p->vis) p->top = (uint16_t)(p->row - p->vis + 1u);
    if (p->top + p->vis > p->nrow) p->top = p->nrow > p->vis ? (uint16_t)(p->nrow - p->vis) : 0;   /* a row deleted */
}

static void build_sets(om_ps *p)
{
    om_sv *v = p->v;
    uint32_t i, k;
    p->nsets = 0;
    for (i = 0; i < v->nset && p->nsets < 2u * OM_SV_SETS; i++) {    /* every main set, even an empty one */
        om_ps_set *s = &p->sets[p->nsets++];
        memset(s, 0, sizeof *s);
        s->set = (uint8_t)i;
        s->loaded = (uint8_t)(om_sv_set_loaded(v, i) != 0);
    }
    for (i = 0; i < v->n; i++) {
        const om_sv_item *x = &v->it[i];
        om_ps_set *s = 0;
        for (k = 0; k < p->nsets; k++)
            if (p->sets[k].set == x->set && p->sets[k].alt == x->alt) { s = &p->sets[k]; break; }
        if (!s) {
            if (p->nsets >= 2u * OM_SV_SETS) continue;
            s = &p->sets[p->nsets++];
            memset(s, 0, sizeof *s);
            s->set = x->set;
            s->alt = x->alt;
        }
        s->n++;
        if (x->d.date > s->newest) s->newest = x->d.date;
    }
    for (i = 1; i < p->nsets; i++) {                              /* newest first; equal: the set order */
        om_ps_set t = p->sets[i];
        for (k = i; k > 0; k--) {
            const om_ps_set *a = &p->sets[k - 1];
            int before = t.newest > a->newest ||
                         (t.newest == a->newest && (t.set < a->set || (t.set == a->set && t.alt < a->alt)));
            if (!before) break;
            p->sets[k] = p->sets[k - 1];
        }
        p->sets[k] = t;
    }
}

static void relist(om_ps *p)
{
    om_sv *v = p->v;
    uint32_t i;
    uint8_t cs = 0, ca = 0;
    if (p->sdlev && p->cur_set < p->nsets) { cs = p->sets[p->cur_set].set; ca = p->sets[p->cur_set].alt; }
    p->nrow = 0;
    p->list_rc = om_sv_list(v, p->tab);
    if (p->list_rc) v->n = 0;
    if (p->tab != OM_SV_SD) {
        for (i = 0; i < v->n && i < OM_PS_ROWS; i++) p->map[p->nrow++] = (uint16_t)i;
    } else {
        build_sets(p);
        if (!p->sdlev) {
            for (i = 0; i < p->nsets; i++) p->map[p->nrow++] = (uint16_t)i;
        } else {
            p->cur_set = 0xFFFFu;
            for (i = 0; i < p->nsets; i++)
                if (p->sets[i].set == cs && p->sets[i].alt == ca) p->cur_set = (uint16_t)i;
            if (p->cur_set == 0xFFFFu) { p->sdlev = 0; p->cur_set = 0; relist(p); return; }   /* the set is gone */
            for (i = 0; i < v->n && p->nrow < OM_PS_ROWS; i++)
                if (v->it[i].set == cs && v->it[i].alt == ca) p->map[p->nrow++] = (uint16_t)i;
        }
    }
    clamp(p);
}

static void say(om_ps *p, uint8_t k, const char *a, const char *b)
{
    p->msgk = k;
    om_pd_keys(p->msg, OM_PS_MSG, a);
    if (b) strncat(p->msg, b, OM_PS_MSG - 1 - strlen(p->msg));
}

void om_ps_open(om_ps *p, om_sv *v, int global, char (*fold)[OM_PGS_DIR], uint32_t fcap, uint16_t vis)
{
    memset(p, 0, sizeof *p);
    p->v = v;
    p->vis = vis;
    p->global = (uint8_t)(global != 0);
    p->fold = fold;
    p->fcap = fcap;
    p->tab = OM_SV_CON;
    if (p->global) {
        p->page = OM_PS_GAMES;
        if (om_sv_folders(v, fold, fcap, &p->nfold)) p->nfold = 0;
        if (p->nfold > fcap) p->nfold = fcap;
        return;
    }
    relist(p);
}

void om_ps_row(const om_ps *p, uint16_t r, const om_sv_item **it, const om_ps_set **st)
{
    *it = 0;
    *st = 0;
    if (r >= p->nrow) return;
    if (p->tab == OM_SV_SD && !p->sdlev) *st = &p->sets[p->map[r]];
    else *it = &p->v->it[p->map[r]];
}

const char *om_ps_folder(const om_ps *p, uint16_t i) { return i < p->nfold ? p->fold[i] : 0; }

int om_ps_title(const om_ps *p, const char *code, char out[OM_PS_TITLE])
{
    const char *b = strchr(code, '[');
    char ar[12];
    uint32_t n = b ? (uint32_t)(b - code) : (uint32_t)strlen(code), k = 0;
    om_keysrc ks;
    om_match_result r;
    om_game g;
    if (!strcmp(code, "_GENERAL")) { strcpy(out, "General saves"); return 1; }
    if (b) for (b++; *b && *b != ']' && k + 1 < sizeof ar; b++) ar[k++] = *b;    /* "MK-81035[UT]": area "UT" */
    ar[k] = 0;
    out[0] = 0;
    if (p->db) {
        om_keysrc_gamesdb(&ks, p->db);
        if (om_match(&ks, code, n, ar, &r) && r.key[0] && om_gamesdb_find(p->db, r.key, &g) == 1 && g.title_en &&
            g.title_en[0]) {
            strncat(out, g.title_en, OM_PS_TITLE - 2);         /* byte OM_PS_TITLE - 1: names()' mark */
            return 1;
        }
    }
    strncat(out, code, OM_PS_TITLE - 2);
    return 0;
}

static void names(om_ps *p)
{   /* GAMES.DB's names at once (CPU only); a folder it cannot name reads by its code until om_ps_idle reads it */
    uint32_t i;
    for (i = 0; i < p->nfold; i++)                               /* the last byte: 1 = its save not read yet */
        p->fname[i][OM_PS_TITLE - 1] = (char)!om_ps_title(p, p->fold[i], p->fname[i]);
    p->hint = 0;
}

int om_ps_idle(om_ps *p)
{   /* one unnamed folder's first save a call (each listing can take seconds on a big card: never all at once) */
    char h[12], *o;
    if (!p->fname) return 0;
    for (; p->hint < p->nfold && p->fname[p->hint][OM_PS_TITLE - 1] != 1; p->hint++) ;
    if (p->hint >= p->nfold) return 0;
    o = p->fname[p->hint];
    o[OM_PS_TITLE - 1] = 0;
    if (!om_sv_folder_hint(p->v, p->fold[p->hint], h) && strlen(h) + strlen(p->fold[p->hint]) + 4 <= OM_PS_TITLE) {
        strcpy(o, h);                                            /* "DEATHTANK (CD0000001)" */
        strcat(o, " (");
        strcat(o, p->fold[p->hint]);
        strcat(o, ")");
    }
    p->hint++;
    return 1;
}

void om_ps_names(om_ps *p, const om_gamesdb *db, char (*fname)[OM_PS_TITLE])
{
    p->db = db;
    p->fname = fname;
    names(p);
}

const char *om_ps_folder_name(const om_ps *p, uint16_t i)
{
    if (i >= p->nfold) return 0;
    return p->fname ? p->fname[i] : p->fold[i];
}

const char *om_ps_act_label(const om_ps *p, uint16_t i)
{
    if (i >= p->nact) return "";
    if (i == p->act && p->armed) {
        static char b[sizeof "Press \1 again to delete"];     /* a code is one letter: the longest ask fits */
        om_pd_keys(b, sizeof b, p->acts[i] == OM_PSA_DELETE ? "Press \1 again to delete" : "\1 again replaces it");
        return b;
    }
    return k_act[p->acts[i]];
}

static void open_acts(om_ps *p, const om_sv_item *x)
{
    p->sel = *x;
    p->nact = 0;
    if (x->dev != OM_SV_SD) p->acts[p->nact++] = OM_PSA_TO_CARD;
    if (x->dev != OM_SV_CON) p->acts[p->nact++] = OM_PSA_TO_CON;
    if (x->dev != OM_SV_CART) p->acts[p->nact++] = OM_PSA_TO_CART;
    if (x->dev == OM_SV_CON) p->acts[p->nact++] = OM_PSA_BACKUP_ALL;
    p->acts[p->nact++] = OM_PSA_DELETE;
    p->act = 0;
    p->armed = 0;
    p->page = OM_PS_ACT;
}

int om_ps_pending(const om_ps *p) { return p->pending; }

void om_ps_import_lend(om_ps *p, om_ps_iwork *iw, int (*pump)(void), void (*gap)(void))
{
    p->iw = iw;
    p->pump = pump;
    p->igap = gap;
}

/* --- IMPORT ---------------------------------------------------------------------------------------------------- */
static void imp_count(om_ps *p)
{
    uint32_t i;
    p->ipicked = p->isaves = 0;
    for (i = 0; i < p->in; i++)
        if (p->iw->rows[i].on) { p->ipicked++; p->isaves += p->iw->rows[i].n; }
}

/* the import's callbacks (pgsbak.h om_pgs_env prog / cancel, impscan.h om_isc_prog_fn): the progress kept for the
 * view, the pump's frame; a stop asked once stays asked (the scan stops before its next listing, the import at its next
 * point between two files) */
static om_ps *s_ip;
static int pumped(void)
{   /* the frames go on after a stop is asked: the file in flight is finished first */
    if (s_ip->pump && s_ip->pump()) s_ip->istop = 1;
    return s_ip->istop;
}
static int scan_prog(const char *path, uint32_t done, uint32_t total)
{   /* the scan's progress (hardware 2026-11-27: a listing can take seconds on a big card): folder n of N, its name */
    om_pgs_prog *g = &s_ip->iw->ip;
    const char *b = strrchr(path, '/');
    g->games_done = done;
    g->games_total = total;
    g->game[0] = 0;
    strncat(g->game, b ? b + 1 : path, sizeof g->game - 1);
    return pumped();
}

static void imp_scan(om_ps *p)
{
    om_ps_iwork *w = p->iw;
    uint32_t n = 0;
    int rc;
    memset(&w->ip, 0, sizeof w->ip);
    p->istop = 0;
    s_ip = p;
    rc = om_isc_scan(w->rows, OM_PS_IROWS, &n, w->u.scan.names, 256, w->u.scan.al, w->u.scan.st, scan_prog);
    s_ip = 0;
    if (rc == OM_ISC_E_STOP) {                                   /* B while it read: back, nothing written */
        p->page = OM_PS_GAMES;
        say(p, OM_PSM_OK, "Import stopped: nothing was copied", 0);
        return;
    }
    p->ist = OM_PSI_PICK;
    p->irow = p->itop = 0;
    p->in = rc ? 0 : (uint16_t)n;
    if (rc) say(p, OM_PSM_ERR, om_sv_why(rc), 0);
    for (n = 0; n < p->in; n++) om_ps_title(p, w->rows[n].key, w->u.scan.title[n]);   /* the names are done with */
    imp_count(p);
}

static void imp_prog(const om_pgs_prog *g)
{
    s_ip->iw->ip = *g;
    (void)pumped();
}
static int imp_stop(void) { return pumped(); }

static void imp_go(om_ps *p)
{
    om_ps_iwork *w = p->iw;
    om_pgs_env e = *p->v->e;
    const char *f;
    char note[OM_PGS_NOTICE];
    uint32_t crc, n;
    int len = om_isel_fmt(w->rows, p->in, w->sel, sizeof w->sel, &crc);
    if (len < 0) { p->ist = OM_PSI_PICK; say(p, OM_PSM_ERR, "Too many games ticked: untick some", 0); return; }
    e.prog = imp_prog;
    e.cancel = imp_stop;
    e.gap = p->igap;
    e.say = 0;
    memset(&w->ip, 0, sizeof w->ip);
    p->istop = 0;
    s_ip = p;
    om_pgs_import_pick(&e, w->u.work, w->sel, (uint32_t)len, &w->ir, note);   /* the view says it from w->ir */
    s_ip = 0;
    f = om_pgs_import_first_skip();                              /* its folder and file, never cut mid-name: */
    w->skip[0] = 0;                                              /* ".../_BACKUP/ASTRA_SS_01.BUP" (hardware 2026-11-27: */
    if ((n = (uint32_t)strlen(f)) != 0) {                        /* the launcher showed "aves/_BACKUP/...") */
        const char *s = strrchr(f, '/');
        while (s && s > f && s[-1] != '/') s--;                  /* back to the folder's start */
        if (s && s > f) strcat(w->skip, "\xE2\x80\xA6/");
        if (!s || s == f) s = f;
        if (strlen(s) + strlen(w->skip) >= sizeof w->skip) { s = strrchr(f, '/'); s = s ? s + 1 : f; w->skip[0] = 0; }
        strncat(w->skip, s, sizeof w->skip - 1u - strlen(w->skip));
    }
    p->ist = OM_PSI_DONE;
    if (om_sv_folders(p->v, p->fold, p->fcap, &p->nfold)) p->nfold = 0;   /* the new folders listed */
    if (p->nfold > p->fcap) p->nfold = p->fcap;
    if (p->fname) names(p);
    if (p->grow > p->nfold) p->grow = 0;
    if (p->gtop > p->grow) p->gtop = p->grow;
}

static uint32_t imp_start(om_ps *p)
{
    if (!p->ipicked) { say(p, OM_PSM_ERR, "Tick a game first", 0); return OM_PS_OK; }
    if (p->v->journal) { say(p, OM_PSM_ERR, om_sv_why(OM_SVR_JOURNAL), 0); return OM_PS_OK; }
    p->msgk = OM_PSM_NONE;
    p->ist = OM_PSI_RUN;
    p->pending = 1;
    return OM_PS_OK;
}

static uint32_t key_imp(om_ps *p, uint16_t k)
{
    if (p->ist == OM_PSI_DONE) {
        if (!(k & (OM_PS_K_A | OM_PS_K_B))) return 0;
        p->page = OM_PS_GAMES;
        p->msgk = OM_PSM_NONE;
        return OM_PS_BACK;
    }
    if (p->ist != OM_PSI_PICK) return 0;
    if (k & (OM_PS_K_U | OM_PS_K_D)) {
        if (p->msgk == OM_PSM_ERR) p->msgk = OM_PSM_NONE;
        return step(&p->irow, &p->itop, (uint16_t)(p->in + 1u), p->vis, (k & OM_PS_K_U) ? -1 : 1,
                    (k & OM_PS_K_REP) != 0) ? OM_PS_MOVED : 0;
    }
    if ((k & OM_PS_K_S) || ((k & OM_PS_K_A) && !p->irow)) return p->in ? imp_start(p) : 0;
    if ((k & OM_PS_K_A) && p->irow <= p->in) {
        om_isc_row *r = &p->iw->rows[p->irow - 1u];
        r->on = (uint8_t)!r->on;
        p->msgk = OM_PSM_NONE;
        imp_count(p);
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) {                                         /* nothing written */
        p->page = OM_PS_GAMES;
        p->msgk = OM_PSM_NONE;
        return OM_PS_BACK;
    }
    return 0;
}

static const char *dev_name(int d) { return d == OM_SV_CON ? "the console" : d == OM_SV_CART ? "the cartridge" : "the card"; }

void om_ps_run(om_ps *p)
{
    om_sv *v = p->v;
    uint32_t seq = 0;
    int rc, same = 0, op;
    if (!p->pending) return;
    p->pending = 0;
    if (p->page == OM_PS_LIST) {                                 /* Format, asked twice (the list's one operation) */
        rc = om_sv_format(v, p->tab);
        p->armed = 0;
        if (rc) say(p, OM_PSM_ERR, om_sv_why(rc), 0);
        else say(p, OM_PSM_OK, p->tab == OM_SV_CON ? "Formatted: the console's save memory is empty"
                                                   : "Formatted: the cartridge is empty", 0);
        relist(p);
        return;
    }
    if (p->page == OM_PS_IMP) {
        if (p->ist == OM_PSI_SCAN) imp_scan(p);
        else if (p->ist == OM_PSI_RUN) imp_go(p);
        return;
    }
    op = p->acts[p->act];
    switch (op) {
    case OM_PSA_TO_CARD:
        rc = om_sv_backup(v, &p->sel, &seq);
        if (!rc) say(p, OM_PSM_OK, "Copied to the card (SAVES/_MANAGER)", 0);
        break;
    case OM_PSA_TO_CON:
    case OM_PSA_TO_CART:
        rc = om_sv_copy(v, &p->sel, op == OM_PSA_TO_CON ? OM_SV_CON : OM_SV_CART, p->armed);
        if (rc == OM_SV_ASK) {                                    /* that name is there: ask, then back up first */
            p->armed = 1;
            say(p, OM_PSM_ASK, op == OM_PSA_TO_CON ? "The console has it: \1 again replaces it" :
                                                     "The cartridge has it: \1 again replaces it", 0);
            return;
        }
        if (!rc) say(p, OM_PSM_OK, "Copied to ", op == OM_PSA_TO_CON ? dev_name(OM_SV_CON) : dev_name(OM_SV_CART));
        break;
    case OM_PSA_BACKUP_ALL:
        rc = om_sv_backup_all(v, &seq, &same);
        if (!rc) say(p, OM_PSM_OK, same ? "Already backed up: nothing changed" : "Console memory backed up", 0);
        break;
    default:
        rc = om_sv_delete(v, &p->sel);
        if (!rc) say(p, OM_PSM_OK, p->sel.dev == OM_SV_SD ? "Deleted (the older set keeps a copy)"
                                                          : "Deleted (a copy is on the card)", 0);
        break;
    }
    if (rc) say(p, OM_PSM_ERR, om_sv_why(rc), 0);
    p->armed = 0;
    if (!rc || op != OM_PSA_BACKUP_ALL) p->page = OM_PS_LIST;
    relist(p);
}

static uint32_t key_list(om_ps *p, uint16_t k)
{
    int rep = (k & OM_PS_K_REP) != 0;
    if (k & (OM_PS_K_U | OM_PS_K_D))
        return step(&p->row, &p->top, p->nrow, p->vis, (k & OM_PS_K_U) ? -1 : 1, rep) ? OM_PS_MOVED : 0;
    if (k & (OM_PS_K_L | OM_PS_K_R)) {
        p->tab = (uint8_t)((p->tab + ((k & OM_PS_K_L) ? OM_SV_NDEV - 1u : 1u)) % OM_SV_NDEV);
        p->sdlev = 0;
        p->armed = 0;
        p->row = p->top = 0;
        p->msgk = OM_PSM_NONE;
        relist(p);
        return OM_PS_MOVED;
    }
    if (k & OM_PS_K_A) {
        const om_sv_item *it;
        const om_ps_set *st;
        om_ps_row(p, p->row, &it, &st);
        p->msgk = OM_PSM_NONE;
        if (st) {
            p->cur_set = p->map[p->row];
            p->sdlev = 1;
            p->row = p->top = 0;
            relist(p);
            return OM_PS_OK;
        }
        if (it) { open_acts(p, it); return OM_PS_OK; }
        if (p->tab != OM_SV_SD && om_sv_unformatted(p->v, p->tab)) {   /* an unformatted device: Format, asks twice */
            if (!p->armed) {
                p->armed = 1;
                say(p, OM_PSM_ASK, p->tab == OM_SV_CON ? "Format the console's save memory? Press \1 again"
                                                       : "Format the cartridge? Press \1 again", 0);
                return OM_PS_OK;
            }
            p->pending = 1;
            return OM_PS_OK;
        }
        return 0;
    }
    if (k & OM_PS_K_B) {
        if (p->armed) { p->armed = 0; p->msgk = OM_PSM_NONE; return OM_PS_BACK; }
        p->msgk = OM_PSM_NONE;
        if (p->tab == OM_SV_SD && p->sdlev) {
            uint16_t s = p->cur_set, i;
            p->sdlev = 0;
            relist(p);
            for (i = 0; i < p->nrow; i++) if (p->map[i] == s) p->row = i;
            clamp(p);
            return OM_PS_BACK;
        }
        if (p->global) { p->page = OM_PS_GAMES; return OM_PS_BACK; }
        return OM_PS_CLOSE;
    }
    return 0;
}

static uint32_t key_act(om_ps *p, uint16_t k)
{
    if (k & (OM_PS_K_U | OM_PS_K_D)) {
        p->armed = 0;
        if (p->msgk == OM_PSM_ASK) p->msgk = OM_PSM_NONE;
        return step(&p->act, 0, p->nact, 0, (k & OM_PS_K_U) ? -1 : 1, (k & OM_PS_K_REP) != 0) ? OM_PS_MOVED : 0;
    }
    if (k & OM_PS_K_A) {
        if (p->acts[p->act] == OM_PSA_DELETE && !p->armed) {     /* asks twice */
            p->armed = 1;
            say(p, OM_PSM_ASK, "Delete asks twice and backs up first", 0);
            return OM_PS_OK;
        }
        p->pending = 1;
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) {
        if (p->armed) { p->armed = 0; p->msgk = OM_PSM_NONE; }
        else p->page = OM_PS_LIST;
        return OM_PS_BACK;
    }
    return 0;
}

static uint32_t key_games(om_ps *p, uint16_t k)
{
    if (k & (OM_PS_K_U | OM_PS_K_D))
        return step(&p->grow, &p->gtop, (uint16_t)(p->nfold + 1u), p->vis, (k & OM_PS_K_U) ? -1 : 1,
                    (k & OM_PS_K_REP) != 0) ? OM_PS_MOVED : 0;
    if ((k & OM_PS_K_A) && !p->grow) {                          /* row 0: the import (psave.h) */
        if (!p->iw) { say(p, OM_PSM_ERR, "Import: no memory", 0); return OM_PS_OK; }
        p->msgk = OM_PSM_NONE;
        p->page = OM_PS_IMP;
        p->ist = OM_PSI_SCAN;
        p->pending = 1;                                          /* the view says "Reading the card" first */
        return OM_PS_OK;
    }
    if ((k & OM_PS_K_A) && p->grow <= p->nfold) {
        p->msgk = OM_PSM_NONE;
        if (om_sv_set_folder(p->v, p->fold[p->grow - 1u])) { say(p, OM_PSM_ERR, om_sv_why(-1), 0); return OM_PS_OK; }
        p->page = OM_PS_LIST;
        p->tab = OM_SV_SD;
        p->sdlev = 0;
        p->row = p->top = 0;
        relist(p);
        return OM_PS_OK;
    }
    if (k & OM_PS_K_B) return OM_PS_CLOSE;
    return 0;
}

uint32_t om_ps_key(om_ps *p, uint16_t k)
{
    if (p->pending) return 0;                                    /* the view runs it first */
    switch (p->page) {
    case OM_PS_ACT:   return key_act(p, k);
    case OM_PS_GAMES: return key_games(p, k);
    case OM_PS_IMP:   return key_imp(p, k);
    default:          return key_list(p, k);
    }
}
