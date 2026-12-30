/* menu/launcher/svmgr.c -- see svmgr.h; svcard.c has the card's side. BSD-3-Clause. */
#include "bram.h"
#include "pgsbak.h"
#include "svparts.h"

#define JOURNAL  "SAVES/JOURNAL.TXT"
#define ACTIVE   "SAVES/ACTIVE.TXT"

const char *om_sv_why(int r)
{
    switch (r) {
    case 0:              return "Done";
    case OM_SVR_JOURNAL: return "A save swap is unfinished: launch a game first";
    case OM_SVR_KAI:     return "Pseudo Saturn Kai's saves are in console memory";
    case OM_SVR_OTHERSET:return "Console memory holds another game's saves: launch this one first";
    case OM_SVR_FOREIGN: return "Console saves changed outside Aether: launch a game first";
    case OM_SVR_NOROOM:  return "Not enough room there";
    case OM_SVR_RESERVED:return "A system record: left as it is";
    case OM_SVR_TOOBIG:  return "Over 93 KB: copy this save on a PC";
    case OM_SVR_NODEV:   return "Not there (no cartridge, or not formatted)";
    case OM_SVR_GENS:    return "This save folder is full: fix it on a PC";
    case OM_SVR_BAD:     return "This save file does not read";
    default:             return r <= -1000 ? "Console memory or cartridge error" : "Card error";
    }
}

/* --- the console and the cartridge -------------------------------------------------------------------------------- */
static uint32_t device_of(int dev) { return dev == OM_SV_CART ? 1u : 0u; }
static int library_rc(int rc) { return rc == OM_BRAM_E_UNSTEADY ? OM_SV_LIB(0) : rc > 0 ? OM_SV_LIB(rc) : rc; }

static int select_device(om_sv *v, int dev)
{
    if (dev == OM_SV_CART ? v->cart_rc : v->con_rc) return OM_SVR_NODEV;
    return om_bram_use(device_of(dev)) ? OM_SVR_NODEV : 0;
}

/* the marker counts only with its own ACTIVE.TXT, whose first line is the marker's; the loaded versions follow it */
static int is_foreign(om_sv *v, uint32_t nonce)
{
    uint8_t *line = v->e->chk, slot;
    char gid[OM_GID_MAX];
    uint32_t active_nonce, fp, len;
    if (om_sdw_read_head(ACTIVE, line, SAVE_HEAD, &len)
        || om_pgs_marker_parse(line, first_line(line, len), gid, &slot, &active_nonce, &fp) != OM_OK)
        return 1;
    return strcmp(gid, v->mgid) || slot != v->mslot || active_nonce != nonce;
}

/* whose saves the console's memory holds */
static int read_markers(om_sv *v)
{
    uint8_t *buf = v->e->rec;
    om_bup_dir d;
    uint32_t nonce;
    int rc, there;
    if ((rc = om_bram_use(0)) != 0) return rc;
    rc = om_bram_read(OM_PGS_MARKER, buf, OM_PGS_REC, &d);
    if (rc && rc != OM_BUP_NOTFOUND && rc != OM_BUP_BROKEN) return rc;
    if (rc == OM_BUP_BROKEN) v->foreign = 1;            /* as the save swap reads it (pgsrun.c) */
    if (!rc && om_pgs_marker_parse(buf, d.datasize, v->mgid, &v->mslot, &nonce, 0) == OM_OK) {
        v->marker = 1;
        v->foreign = (uint8_t)is_foreign(v, nonce);
    }
    if ((rc = record_there(OM_PGS_KAI_MARKER, &d, &there)) == 0) v->kai = (uint8_t)there;
    return rc;
}

/* the library's Init, both devices' state, the console's marker and Kai's */
static void open_devices(om_sv *v)
{
    v->marker = v->kai = v->foreign = 0;
    v->con_rc = om_bram_init(v->e->lib, v->e->work);
    v->cart_rc = v->con_rc ? v->con_rc : om_bram_use(1);
    if (!v->con_rc) v->con_rc = read_markers(v);
}

int om_sv_open(om_sv *v, const om_pgs_env *e, const char *gid, uint8_t *big, uint32_t bigcap, om_sv_item *items,
               uint32_t cap, const char *date)
{
    memset(v, 0, sizeof *v);
    v->e = e;
    v->big = big;
    v->bigcap = bigcap;
    v->it = items;
    v->cap = cap;
    v->date = date ? date : "";
    strncpy(v->gid, gid ? gid : "", sizeof v->gid - 1);
    /* as the swap reads it (sdwrite.h); one that can't be asked for counts as there */
    v->journal = (uint8_t)(card_exists(JOURNAL) != 0 || card_exists(JOURNAL ".NEW") != 0);
    open_devices(v);
    return om_sv_set_folder(v, "");
}

#ifdef OM_SV_POPUP
/* the cartridge only with a usable console memory: else cart_rc is the console's (open_devices) */
int om_sv_unformatted(const om_sv *v, int dev)
{
    if (dev == OM_SV_CON) return v->con_rc == OM_BUP_UNFORMAT && om_bram_raw_blank(0);
    return dev == OM_SV_CART && !v->con_rc && v->cart_rc == OM_BUP_UNFORMAT && om_bram_raw_blank(1);
}

int om_sv_format(om_sv *v, int dev)
{
    int rc;
    if (!om_sv_unformatted(v, dev)) return OM_SVR_BAD;
    if (v->journal) return OM_SVR_JOURNAL;             /* as every write here: a swap's resume expects this memory */
    rc = om_bram_format_blank(device_of(dev));
    open_devices(v);
    return library_rc(rc);
}
#endif

/* --- the list ----------------------------------------------------------------------------------------------------- */
static int list_device(om_sv *v, int dev)
{
    uint32_t n, i;
    int rc;
    if ((rc = select_device(v, dev)) != 0) return rc;
    if ((rc = om_bram_list(v->e->list, OM_PGS_LIST, &n)) != 0 && rc != OM_E_TABLESIZE) return rc;
    if (n > OM_PGS_LIST) n = OM_PGS_LIST;
    for (i = 0; i < n && v->n < v->cap; i++) {
        om_sv_item *x = &v->it[v->n];
        char name[12];
        if (!om_bup_name_norm(name, v->e->list[i].name) || om_pgs_reserved(name)) continue;
        memset(x, 0, sizeof *x);
        x->d = v->e->list[i];
        memcpy(x->d.name, name, 12);
        x->dev = (uint8_t)dev;
        x->mine = 1;
        v->n++;
    }
    return 0;
}

/* of a device's records only those whose names the game's sets on the card hold; the sets are listed behind them */
static int keep_own(om_sv *v)
{
    om_sv_item *all = v->it;
    uint32_t cap = v->cap, n = v->n, i, k, set;
    int rc = 0;
    for (i = 0; i < n; i++) all[i].mine = 0;
    v->it += n;
    v->cap -= n;
    v->n = 0;
    for (set = 0; set < v->nset && !rc; set++) rc = sv_list_set(v, set, 0);
    for (i = 0; i < n; i++)
        for (k = 0; k < v->n; k++) if (!memcmp(all[i].d.name, v->it[k].d.name, 12)) all[i].mine = 1;
    v->it = all;
    v->cap = cap;
    v->n = 0;
    for (i = 0; i < n && !rc; i++) if (all[i].mine) all[v->n++] = all[i];
    return rc;
}

/* the console holds the set of the game the manager was opened for */
static int holds_own_game(const om_sv *v) { return v->marker && !strcmp(v->mgid, v->gid); }

int om_sv_list(om_sv *v, int dev)
{
    uint32_t set;
    int rc = 0;
    v->n = 0;
    if (dev == OM_SV_SD) {
        for (set = 0; set < v->nset && !rc; set++) if (!(rc = sv_list_set(v, set, 0))) rc = sv_list_set(v, set, 1);
        return rc;
    }
    if ((rc = list_device(v, dev)) != 0) return rc;
    if (v->gid[0] && !(dev == OM_SV_CON && holds_own_game(v))) rc = keep_own(v);
    return rc;
}

/* --- copies made first -------------------------------------------------------------------------------------------- */
/* x as a whole save file in v->big */
static int load(om_sv *v, const om_sv_item *x, uint32_t *len, om_bup_dir *d)
{
    int rc;
    if (om_pgs_reserved(x->d.name)) return OM_SVR_RESERVED;
    if (x->dev == OM_SV_SD) return sv_read_save(v, x, len, d);
    if ((rc = select_device(v, x->dev)) != 0) return rc;
    if (x->d.datasize + OM_BUP_HDR + 4u > v->bigcap) return OM_SVR_TOOBIG;
    if ((rc = record_read(x->d.name, v->big + OM_BUP_HDR, v->bigcap - OM_BUP_HDR, d)) != 0)
        return rc == OM_E_FULL ? OM_SVR_TOOBIG : library_rc(rc);
    memcpy(d->name, x->d.name, 12);
    if ((rc = om_bup_encode_hdr(d, v->big)) != OM_OK) return rc;
    *len = OM_BUP_HDR + d->datasize;
    return 0;
}

int om_sv_backup(om_sv *v, const om_sv_item *x, uint32_t *seq)
{
    om_bup_dir d;
    uint32_t len, made = 0;
    int rc;
    if (v->journal) return OM_SVR_JOURNAL;
    if ((rc = load(v, x, &len, &d)) != 0) return rc;
    rc = sv_write_copy(v, len, &d, &made);
    if (seq) *seq = made;
    return rc;
}

/* the whole console memory as a backup generation (pgsbak.h); its own failure is r->rc */
static int back_up_console(om_sv *v, om_pgs_bak *r)
{
    char notice[OM_PGS_MSG];
    int rc;
    if ((rc = select_device(v, OM_SV_CON)) != 0) return rc;
    om_pgs_backup_rel(1);
    om_pgs_backup(v->e, v->date, r, notice);
    om_pgs_backup_rel(0);
    return 0;
}

int om_sv_backup_all(om_sv *v, uint32_t *seq, int *same)
{
    om_pgs_bak r;
    int rc;
    if (v->journal) return OM_SVR_JOURNAL;
    if ((rc = back_up_console(v, &r)) != 0) return rc;
    if (seq) *seq = r.seq;
    if (same) *same = r.same;
    return r.rc;
}

/* before a record is deleted or written over: the record itself, and of the console's the whole memory too */
static int keep_copy(om_sv *v, int dev, const char name[12])
{
    om_sv_item x;
    om_pgs_bak r;
    uint32_t seq;
    int rc;
    if (dev == OM_SV_CON) {
        if ((rc = back_up_console(v, &r)) != 0) return rc;
        if (r.rc) return r.rc;
    }
    memset(&x, 0, sizeof x);
    memcpy(x.d.name, name, 12);
    x.dev = (uint8_t)dev;
    return om_sv_backup(v, &x, &seq);
}

/* --- copying and deleting ----------------------------------------------------------------------------------------- */
static int has_record(om_sv *v, int dev, const char name[12], om_bup_dir *d, int *has)
{
    int rc;
    *has = 0;
    if ((rc = select_device(v, dev)) != 0) return rc;
    if ((rc = record_there(name, d, has)) != 0 || *has) return library_rc(rc);
    return library_rc(record_there(name, d, has));      /* "not there": written without a copy, so asked twice */
}

/* the console holds this set: its game folder and slot are the marker's */
static int is_loaded(om_sv *v, const om_sv_set *set)
{
    char folder[OM_PGS_DIR];
    if (!v->marker || set->general) return 0;
    if (sv_folder_of(v->mgid, folder) || strcmp(folder, v->folder)) return 0;
    return set->slot == v->mslot;
}

/* a save goes only into its own set; without a marker the console holds the general set, which takes any */
static int may_go_to_console(om_sv *v, const om_sv_item *x)
{
    if (v->kai) return OM_SVR_KAI;
    if (v->foreign) return OM_SVR_FOREIGN;
    if (!v->marker) return 0;
    if (x->dev == OM_SV_SD ? is_loaded(v, &v->set[x->set]) : v->gid[0] && holds_own_game(v)) return 0;
    return OM_SVR_OTHERSET;
}

int om_sv_copy(om_sv *v, const om_sv_item *x, int to, int confirm)
{
    om_bup_dir d, old;
    om_bram_info info;
    uint32_t len;
    int rc, has;
    if (to != OM_SV_CON && to != OM_SV_CART) return OM_E_FIELD;
    if (v->journal) return OM_SVR_JOURNAL;
    if (to == x->dev) return OM_E_FIELD;
    if (to == OM_SV_CON && (rc = may_go_to_console(v, x)) != 0) return rc;
    if ((rc = load(v, x, &len, &d)) != 0) return rc;
    if ((rc = has_record(v, to, d.name, &old, &has)) != 0) return rc;
    if (has) {
        if (!confirm) return OM_SV_ASK;
        if ((rc = keep_copy(v, to, d.name)) != 0) return rc;
        if ((rc = load(v, x, &len, &d)) != 0) return rc;          /* the copy went through the same buffers */
    } else {
        if ((rc = select_device(v, to)) != 0) return rc;
        if (om_bram_info_get(d.datasize, &info) == 0 && !info.datanum) return OM_SVR_NOROOM;
    }
    if ((rc = select_device(v, to)) != 0) return rc;
    rc = om_bram_write(&d, v->big + OM_BUP_HDR);
    return rc == OM_BUP_NOMEM ? OM_SVR_NOROOM : library_rc(rc);
}

int om_sv_delete(om_sv *v, const om_sv_item *x)
{
    int rc;
    if (v->journal) return OM_SVR_JOURNAL;
    if (om_pgs_reserved(x->d.name)) return OM_SVR_RESERVED;
    if (x->dev == OM_SV_SD) return x->set < v->nset ? sv_delete_from_card(v, x) : OM_E_FIELD;
    if (x->dev == OM_SV_CON && v->kai) return OM_SVR_KAI;
    if (x->dev == OM_SV_CON && v->foreign) return OM_SVR_FOREIGN;
    if ((rc = keep_copy(v, x->dev, x->d.name)) != 0) return rc;
    if ((rc = select_device(v, x->dev)) != 0) return rc;
    return library_rc(om_bram_delete(x->d.name));
}

int om_sv_set_loaded(om_sv *v, uint32_t si)
{
    if (si >= v->nset || v->con_rc) return 0;
    return v->marker ? is_loaded(v, &v->set[si]) : v->set[si].general;
}

int om_sv_in_console(om_sv *v, const om_sv_item *x, om_sv_item *con)
{
    om_bup_dir d;
    int has;
    if (x->dev != OM_SV_SD || !om_sv_set_loaded(v, x->set)) return 0;
    if (has_record(v, OM_SV_CON, x->d.name, &d, &has) || !has) return 0;
    memset(con, 0, sizeof *con);
    con->d = d;
    memcpy(con->d.name, x->d.name, 12);
    con->dev = OM_SV_CON;
    return 1;
}
