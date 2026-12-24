/* menu/app/libupd.c -- LIBUPD.BIN. BSD-3-Clause. */
#include <string.h>
#include "libupd.h"
#include "browse.h"                                /* om_bk_name: the online buckets */
#include "libfix.h"
#include "msort.h"
#include "omlayout.h"
#include "satfs.h"
#include "satiator.h"
#include "sd.h"
#include "sdwrite.h"
#include "yield.h"

#ifdef __sh__
#define STAGE ((uint8_t *)OM_CT(OM_LW_STAGE))
extern char __lu_img_len[], __lu_bss_start[], __lu_bss_end[];
__attribute__((section(".luhdr"), used)) const om_lu_hdr om_lu_header = {
    OM_LU_MAGIC, OM_LU_VERSION, (uint32_t)__lu_img_len, (uint32_t)__lu_bss_start, (uint32_t)__lu_bss_end,
    om_libupd_run };
#else
static uint8_t s_stage[OM_LW_STAGE_MAX] __attribute__((aligned(8)));
#define STAGE s_stage
int om_lu_fail_load;                       /* tests: the menu's load of LIBUPD.BIN fails with this rc (libupdld.c) */
int om_libupd(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    return om_lu_fail_load ? om_lu_fail_load : om_libupd_run(c, b, st, ctx);
}
#endif

om_lu_stats om_lu_last;

/* OM_LW_STAGE: the products (0..32K), the stale index's keep bytes (32K..40K), the new root names' listing
 * (40K..60K), then the new names' scan (60K.., or b->lib past the stale index when that has more room); before the scan
 * the root names' pointers and sort use 60K.. . A whole scan: the products, what the stale index knew of each game
 * (32K..40K), its titles (40K..112K). */
#define PROD_MAX  2048u
#define KEEP_OFF  0x8000u
#define KEEP_MAX  0x2000u
#define LIST_OFF  0xA000u
#define NEW_OFF   0xF000u
#define IPOOL_OFF 0x1A000u                  /* the changed rows' names (8 KB), then USEREDIT.INI's strings (12 KB) */
#define UPOOL_OFF 0x1C000u
#define NEW_END   IPOOL_OFF
#define KNEW_OFF  KEEP_OFF
#define TITLE_OFF (KNEW_OFF + 4u * OM_SCAN_MAXENT)
#define FALLBACK  1                         /* incremental(): do a whole card scan instead */
#define OM_PATH_USEREDIT "/aether/USEREDIT.INI"   /* the Card Manager's edits (read here: [DISCSETS], [MATCH]) */
typedef char lu_list_fits[(LIST_OFF + sizeof(om_listing) <= NEW_OFF) ? 1 : -1];

typedef struct { uint32_t crc; char product[12]; } prod_rec;
typedef struct { const om_scan_fs *base; const om_listing *root; uint32_t nprod; int filter; } wctx;
static int w_list(void *ctx, const char *path, om_listing *out);

/* a whole scan's: a word for each game of the stale index: its path's CRC, the low bits what that index knew of it */
#define KN_KEY    1u                        /* its GAMES.DB key */
#define KN_SET    2u                        /* its disc set */
#define KN_DISCS  4u                        /* its discs' number */
#define KN_UNREAD 8u                        /* it did not read in this scan */
#define KN_BITS   15u
#define s_knew ((uint32_t *)(void *)(STAGE + KNEW_OFF))
static uint32_t s_nknew, s_tused;           /* s_tused: bytes of titles, each a CRC, the path, the title, to 4 bytes */

static void knew_unread(const char *path)
{
    uint32_t i, crc;
    if (!s_nknew) return;
    crc = om_crc32(0, path, (uint32_t)strlen(path)) & ~KN_BITS;
    for (i = 0; i < s_nknew; i++) if ((s_knew[i] & ~KN_BITS) == crc) s_knew[i] |= KN_UNREAD;
}

static int w_sysid(void *ctx, const char *path, om_sysid *out)
{   /* the IP.BIN read the scan makes anyway: its product number kept for the disc sets (DiscSets.cs Items) */
    wctx *w = (wctx *)ctx;
    int rc = w->base->sysid(w->base->ctx, path, out);
    if (!rc && w->nprod < PROD_MAX) {
        prod_rec *r = (prod_rec *)(void *)STAGE + w->nprod++;
        r->crc = om_crc32(0, path, (uint32_t)strlen(path));
        memcpy(r->product, out->product, 11);
        r->product[11] = 0;
    }
    if (rc) knew_unread(path);
    return rc;
}

static int w_cue(void *ctx, const char *path, char *out, uint32_t cap)
{
    wctx *w = (wctx *)ctx;
    return w->base->cue_files ? w->base->cue_files(w->base->ctx, path, out, cap) : 0;
}

static void w_progress(void *ctx, uint32_t dirs, uint32_t images)
{
    wctx *w = (wctx *)ctx;
    if (w->base->progress) w->base->progress(w->base->ctx, dirs, images);
}

static int has_user_data(const om_libidx *l)
{   /* a title (only LIBRARY.IDX holds it) or a disc set: never lost by writing a scan over them */
    uint32_t i;
    for (i = 0; i < l->count; i++)
        if (om_be16(l->table + 32 * i + 0x1A) & (uint16_t)~OM_LIB_BOX) return 1;
    return 0;
}

static uint32_t knew_of(const uint8_t *r)
{
    static const uint8_t none[16];
    return (memcmp(r, none, 16) ? KN_KEY : 0) | (om_be16(r + 0x1A) >> 4 ? KN_SET : 0) | (r[0x11] > 1 ? KN_DISCS : 0);
}

/* What a whole scan cannot find again, kept before it writes over the stale index: the titles. 0: no room for all. */
static int keep_titles(const om_libidx *l)
{
    uint32_t i, all = l->count <= OM_SCAN_MAXENT;
    for (i = 0; i < l->count && i < OM_SCAN_MAXENT; i++) {
        const uint8_t *r = l->table + 32 * i;
        const char *path = l->pool + om_be32(r + 0x14), *title = l->pool + om_be32(r + 0x1C);
        uint32_t pn = (uint32_t)strlen(path) + 1, tn = (uint32_t)strlen(title) + 1, crc = om_crc32(0, path, pn - 1);
        uint8_t *d = STAGE + TITLE_OFF + s_tused;
        s_knew[s_nknew++] = (crc & ~KN_BITS) | knew_of(r);
        if (!(om_be16(r + 0x1A) & OM_LIB_TITLE)) continue;
        if (s_tused + 4 + pn + tn + 3 > UPOOL_OFF - TITLE_OFF) { all = 0; continue; }
        memcpy(d, &crc, 4);
        memcpy(d + 4, path, pn);
        memcpy(d + 4 + pn, title, tn);
        s_tused += (4 + pn + tn + 3) & ~3u;
    }
    return (int)all;
}

static const char *kept_title(const char *path)
{
    uint32_t o = 0, crc, k;
    if (!s_tused) return NULL;
    crc = om_crc32(0, path, (uint32_t)strlen(path));
    while (o < s_tused) {
        const char *p = (const char *)STAGE + TITLE_OFF + o, *t = p + 4 + strlen(p + 4) + 1;
        memcpy(&k, p, 4);
        if (k == crc && !strcmp(p + 4, path)) return t;
        o += (uint32_t)(t + strlen(t) + 1 - p + 3) & ~3u;
    }
    return NULL;
}

/* a game that did not read has less in the new index than in the stale one: its path there, NULL when there is none */
static const char *lost_some(const om_libidx *l)
{
    uint32_t i, j;
    for (i = 0; i < s_nknew; i++) {
        if (!(s_knew[i] & KN_UNREAD)) continue;
        for (j = 0; j < l->count; j++) {
            const uint8_t *r = l->table + 32 * j;
            const char *path = l->pool + om_be32(r + 0x14);
            if ((om_crc32(0, path, (uint32_t)strlen(path)) & ~KN_BITS) != (s_knew[i] & ~KN_BITS)) continue;
            if (s_knew[i] & (KN_KEY | KN_SET | KN_DISCS) & ~knew_of(r)) return path;
        }
    }
    return NULL;
}

/* a titled game the new index does not have */
static int title_gone(const om_libidx *l)
{
    uint32_t o = 0, j;
    while (o < s_tused) {
        const char *p = (const char *)STAGE + TITLE_OFF + o, *t = p + 4 + strlen(p + 4) + 1;
        for (j = 0; j < l->count && strcmp(l->pool + om_be32(l->table + 32 * j + 0x14), p + 4); j++) ;
        if (j == l->count) return 1;
        o += (uint32_t)(t + strlen(t) + 1 - p + 3) & ~3u;
    }
    return 0;
}

static uint32_t align4(uint32_t n) { return (n + 7u) & ~7u; }   /* 8: the host's pointers too */

#define U_MAX 512u
#define M_MAX 256u
#define s_upool ((char *)(STAGE + UPOOL_OFF))
#define UPOOL_CAP (OM_LW_STAGE_MAX - UPOOL_OFF)
static uint32_t s_uused, s_nuser, s_nset, s_nmatch, s_split;
static om_ds_user s_user[U_MAX];
static const char *s_setname[U_MAX + 1];
static uint16_t s_uord[U_MAX], s_utmp[U_MAX];
static struct { const char *path, *key; } s_match[M_MAX];
static char s_line[1024];
static uint8_t s_ubuf[2048] __attribute__((aligned(4)));

static char *trim(char *s)
{   /* .NET Trim, for the ASCII white space */
    char *e;
    while (*s == ' ' || (*s >= '\t' && *s <= '\r')) s++;
    for (e = s + strlen(s); e > s && (e[-1] == ' ' || (e[-1] >= '\t' && e[-1] <= '\r')); e--) ;
    *e = 0;
    return s;
}

static const char *keep_str(const char *s)
{
    uint32_t n = (uint32_t)strlen(s) + 1;
    char *d;
    if (s_uused + n > UPOOL_CAP) { om_lu_last.user_full = 1; return NULL; }
    d = s_upool + s_uused;
    memcpy(d, s, n);
    s_uused += n;
    return d;
}

static int ieq_ascii(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

static int user_has(const char *path)
{
    uint32_t i;
    for (i = 0; i < s_nuser; i++) if (!strcmp(s_user[i].path, path)) return 1;
    return 0;
}

static void user_line(char *line, int sec)
{   /* sec 1: [DISCSETS], 2: [MATCH] */
    char *eq = strrchr(line, '='), *path, *v;
    if (!eq || (sec == 1 && eq == line)) return;
    *eq = 0;
    path = trim(line);
    v = trim(eq + 1);
    if (sec == 2) {                                          /* path=key, the last line for a path wins */
        uint32_t i;
        if (!*path || !*v) return;
        for (i = 0; i < s_nmatch && strcmp(s_match[i].path, path); i++) ;
        if (i == s_nmatch) {
            if (i == M_MAX || !(s_match[i].path = keep_str(path))) { om_lu_last.user_full = 1; return; }
            s_nmatch++;
        }
        s_match[i].key = keep_str(v);
        return;
    }
    if (!*path || user_has(path)) return;                    /* an image is in one set only: the first line wins */
    if (s_nuser == U_MAX) { om_lu_last.user_full = 1; return; }
    if (!strcmp(v, "0")) {                                   /* "Split up": in no set */
        if (!s_split) { s_split = ++s_nset; s_setname[s_split] = ""; }
        s_user[s_nuser].set = (uint16_t)s_split;
        s_user[s_nuser].disc = 0;
        s_user[s_nuser].alt = 0;
    } else {
        char *sp = strchr(v, ' '), *name, *o, *q;
        size_t nl;
        uint32_t k, d = 0;
        int alt;
        if (!sp) return;
        *sp = 0;
        for (o = q = sp + 1; *q; q++)                        /* CleanName: no control characters, '=' or DEL */
            if ((unsigned char)*q >= ' ' && *q != '=' && *q != 0x7f) *o++ = *q;
        *o = 0;
        name = trim(sp + 1);
        nl = strlen(v);
        alt = nl && v[nl - 1] == 'a';
        if (alt) v[--nl] = 0;
        if (!*name || !nl) return;
        for (q = v; *q; q++) {
            if (*q < '0' || *q > '9') return;
            if (d < 100) d = d * 10 + (uint32_t)(*q - '0');
        }
        if (d < 1 || d > 9) return;
        for (k = 1; k <= s_nset && (k == s_split || !ieq_ascii(s_setname[k], name)); k++) ;
        if (k > s_nset) {
            if (!(s_setname[k] = keep_str(name))) return;
            s_nset = k;
        }
        s_user[s_nuser].set = (uint16_t)k;
        s_user[s_nuser].disc = (uint8_t)d;
        s_user[s_nuser].alt = (uint8_t)alt;
    }
    if (!(s_user[s_nuser].path = keep_str(path))) return;
    s_nuser++;
}

static int u_cmp(const void *ctx, uint16_t a, uint16_t b) { (void)ctx; return strcmp(s_user[a].path, s_user[b].path); }

static int s_ue_read, s_ue_bad;             /* bad: it is on the card and did not read: the user's sets are not known */
static void read_useredit(void)
{
    uint32_t size, off = 0, ll = 0, i;
    int fd, sec = 0;
    if (s_ue_read) return;
    s_ue_read = 1;
    s_ue_bad = 0;
    s_uused = s_nuser = s_nset = s_nmatch = s_split = 0;
    if ((fd = om_sd_size(OM_PATH_USEREDIT, &size)) < 0 || (fd = om_sd_open(OM_PATH_USEREDIT)) < 0) {
        s_ue_bad = fd != OM_SD_NOFILE && fd != om_sd_err(-5);   /* FR_NO_PATH: no /aether */
        return;
    }
    while (off < size) {
        uint32_t n = size - off > sizeof s_ubuf - 4 ? (uint32_t)sizeof s_ubuf - 4 : size - off;
        if (om_sd_read_at(fd, off, s_ubuf, n)) { s_ue_bad = 1; break; }
        for (i = 0; i <= n; i++) {
            int end = i == n ? off + n >= size : s_ubuf[i] == '\n';
            if (i < n && !end) { if (ll < sizeof s_line - 1) s_line[ll++] = (char)s_ubuf[i]; continue; }
            if (!end) break;
            s_line[ll] = 0;
            ll = 0;
            {
                char *t = trim(s_line);
                size_t tl = strlen(t);
                if (!tl || t[0] == '#') continue;
                if (t[0] == '[' && t[tl - 1] == ']') {
                    t[tl - 1] = 0;
                    t = trim(t + 1);
                    sec = !strcmp(t, "DISCSETS") ? 1 : !strcmp(t, "MATCH") ? 2 : 0;
                    continue;
                }
                if (sec) user_line(t, sec);
            }
        }
        off += n;
    }
    s_close(fd);
    for (i = 0; i < s_nuser; i++) s_uord[i] = (uint16_t)i;
    om_msort(s_uord, s_nuser, s_utmp, u_cmp, NULL);
}

static int in_user(const char *path)
{
    uint32_t lo = 0, hi = s_nuser;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        int d = strcmp(s_user[s_uord[mid]].path, path);
        if (!d) return 1;
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return 0;
}

static void match_keys(const om_libidx *l)
{
    uint32_t i, j;
    for (i = 0; s_nmatch && i < l->count; i++) {
        uint8_t *r = (uint8_t *)(uintptr_t)(l->table + 32 * i);
        const char *path = l->pool + om_be32(r + 0x14);
        for (j = 0; j < s_nmatch; j++)
            if (s_match[j].key && !strcmp(s_match[j].path, path)) {
                size_t k = strlen(s_match[j].key);
                memset(r, 0, 16);
                memcpy(r, s_match[j].key, k > 16 ? 16 : k);
                break;
            }
    }
}

/* The merge into the work area, copied into b->lib (c->lib opened on it). nprods: the scan's IP.BIN
 * products (STAGE). */
static int merge(om_card *c, const om_card_bufs *b, const om_libidx *old, const uint8_t *keep, const om_libidx *nw,
                 uint32_t nprods, int root_box, uint32_t *len, int *same)
{
    uint8_t *w = (uint8_t *)b->work, *arena, *kdisc = NULL;
    uint32_t no = old ? old->count : 0, k = nw ? nw->count : 0, i, j, cap, off, touched = 0;
    const char **np, **kprod = NULL;
    char (*kstore)[12];
    om_lf_in in;
    int rc;
    memset(&in, 0, sizeof in);
    cap = 64 + 32 * (no + k) + 8 * (1 + (old ? old->nfolders : 0) + (nw ? nw->nfolders : 0)) +
          (old ? old->pool_size : 0) + (nw ? nw->pool_size : 0) + (old ? 0 : s_tused) + 8;
    /* the merged index can be no bigger */
    if (cap > b->lib_cap - 4) cap = b->lib_cap - 4;
    off = align4(cap);
    np = (const char **)(void *)(w + off);
    off += align4((uint32_t)sizeof *np * k + 8);
    kprod = (const char **)(void *)(w + off);
    off += align4((uint32_t)sizeof *kprod * no + 8);
    kdisc = w + off;
    off += align4(2 * no + 8);
    kstore = (char (*)[12])(void *)(w + off);
    off += align4(12 * no + 8);
    if (off + 8192 > sizeof *b->work) return OM_E_FULL;
    for (i = 0; i < k; i++) {
        const char *path = nw->pool + om_be32(nw->table + 32 * i + 0x14);
        uint32_t crc = om_crc32(0, path, (uint32_t)strlen(path));
        const prod_rec *r = (const prod_rec *)(const void *)STAGE;
        uint8_t t = nw->table[32 * i + 0x11];
        np[i] = "";
        for (j = 0; j < nprods; j++)
            if (r[j].crc == crc) { np[i] = r[j].product; break; }
        if (np[i][0] > ' ' && t >= 2 && t <= 9) touched |= 1u << t;
    }
    for (i = 0; i < no; i++) {
        uint8_t t = old->table[32 * i + 0x11];
        if (!keep[i] && t >= 2 && t <= 9) touched |= 1u << t;
    }
    for (i = 0; i < no; i++) {
        const uint8_t *r = old->table + 32 * i;
        const char *path = old->pool + om_be32(r + 0x14);
        om_sysid sid;
        kprod[i] = NULL;
        if (!keep[i] || !((touched >> r[0x11]) & 1u || in_user(path))) continue;
        if (om_satfs()->sysid(om_satfs()->ctx, path, &sid) == 0) {
            memcpy(kstore[i], sid.product, 11);
            kstore[i][11] = 0;
            kdisc[2 * i] = sid.disc; kdisc[2 * i + 1] = sid.disc_total;
        } else {
            kstore[i][0] = 0;
            kdisc[2 * i] = kdisc[2 * i + 1] = 1;            /* unreadable: disc 1 of 1, as the scan has it */
        }
        kprod[i] = kstore[i];
        om_lu_last.reread++;
    }
    {   /* an image scanned again (its folder changed) keeps its title (CardRebuilder: titles by path) */
        const char **nt = (const char **)(void *)(w + off);
        off += align4((uint32_t)sizeof *nt * k + 8);
        for (i = 0; i < k; i++) {
            const char *path = nw->pool + om_be32(nw->table + 32 * i + 0x14);
            nt[i] = old ? NULL : kept_title(path);
            for (j = 0; j < no; j++) {
                const uint8_t *r = old->table + 32 * j;
                if (!keep[j] && (om_be16(r + 0x1A) & OM_LIB_TITLE) && !strcmp(old->pool + om_be32(r + 0x14), path)) {
                    nt[i] = old->pool + om_be32(r + 0x1C);
                    break;
                }
            }
        }
        in.ntitle = nt;
    }
    arena = w + off;
    in.old = old; in.keep = keep; in.nw = nw; in.nprod = np; in.root_box = root_box; in.fp = c->card_fp;
    in.kprod = no ? kprod : NULL; in.kdisc = kdisc; in.user = s_user; in.nuser = s_nuser;
    if ((rc = om_lf_merge(&in, w, cap, len, arena, (uint32_t)sizeof *b->work - off)) != OM_OK) return rc;
    *same = old && *len == om_be32(b->lib + 0x38) + 4 && !memcmp(w, b->lib, *len);
    if (*same) return OM_OK;                               /* b->lib and c->lib as they were */
    memcpy(b->lib, w, *len);
    return om_libidx_open(&c->lib, b->lib, *len);
}

static void save(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx, uint32_t len)
{
    om_sdw_stats ws;
    if (c->db_rc || c->scan.list_errors || s_ue_bad) return;
    st(ctx, "Saving LIBRARY.IDX");
    memset(&ws, 0, sizeof ws);
    c->idx_wr_rc = om_sdw_replace(OM_PATH_LIBIDX, b->lib, len, STAGE, om_sd_gap, &ws);
    om_lu_last.wrote = !c->idx_wr_rc;
    om_lu_last.write_rc = c->idx_wr_rc;
    om_lu_last.len = len;
}

static uint32_t s_dir[76];                 /* 4-aligned: s_stat's answer */
static int is_dir(const char *name)
{
    char p[260];
    int rc;
    p[0] = '/';
    strncpy(p + 1, name, 258);
    p[259] = 0;
    om_yield();
    rc = s_stat(om_sd_path(p), (s_stat_t *)s_dir, (int)sizeof s_dir - 4);
    return rc >= 0 && (((s_stat_t *)s_dir)->attrib & AM_DIR);
}

typedef struct { const char *const *nm; } rn_ctx;
static int rn_cmp(const void *ctx, uint16_t a, uint16_t b)
{
    const rn_ctx *r = (const rn_ctx *)ctx;
    return strcmp(r->nm[a], r->nm[b]);
}

/* the card root's names, as om_satfs_root_fp left them in the work area (om_fpacc; it ends them with an empty name),
 * sorted into idx; -1 when they are not the listing whose fingerprint is the card's */
static int32_t root_names(const om_card *c, const om_card_bufs *b, const char **nm, uint16_t *idx, uint16_t *tmp,
                          uint32_t max)
{
    om_fpacc a;
    uint32_t n = 0, pos = 0, i, crc = 0;
    rn_ctx r;
    om_fpacc_init(&a, b->work, (uint32_t)sizeof *b->work);
    while (pos < a.cap && a.buf[pos]) {
        if (n >= a.max || n >= max || a.off[n] != pos) return -1;
        nm[n++] = a.buf + pos;
        pos += (uint32_t)strlen(a.buf + pos) + 1;
    }
    r.nm = nm;
    for (i = 0; i < n; i++) idx[i] = (uint16_t)i;
    om_msort(idx, n, tmp, rn_cmp, &r);
    for (i = 0; i < n; i++) {
        if (i) crc = om_crc32(crc, "\n", 1);
        crc = om_crc32(crc, nm[idx[i]], (uint32_t)strlen(nm[idx[i]]));
    }
    return crc == c->card_fp ? (int32_t)n : -1;
}

static int find_top(const char *const *nm, const uint16_t *idx, uint32_t n, const char *path)
{   /* the root name path starts with (its first component), by binary search over the sorted names */
    const char *sl = strchr(path, '/');
    size_t tl = sl ? (size_t)(sl - path) : strlen(path);
    uint32_t lo = 0, hi = n;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        const char *s = nm[idx[mid]];
        int d = strncmp(s, path, tl);
        if (!d) d = s[tl] ? 1 : 0;
        if (!d) return idx[mid];
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return -1;
}

/* A folder whose names differ is scanned again with its games (only its IP.BIN reads), the rest of the
 * index kept as it is. */
#define OM_PATH_LIBCHK "/aether/LIBCHK.BIN"
#define INC_MAX 64u
#define SUB_LATE 8u                         /* the buckets' subfolders a late start-up lists: 8, from where the last
                                             * late one stopped (LIBCHK.BIN's second word) */
static const char *s_inc[INC_MAX];          /* rows scanned again (they changed), and rows gone from the card */
static const char *s_gone[INC_MAX];
static uint32_t s_ninc, s_ngone;
/* A changed row is scanned again in part: only the names added in it ("d" or "f" + name, NUL-separated);
 * the names gone from it are dropped with all inside them; what stays is kept as it is. */
#define s_ipool ((char *)(STAGE + IPOOL_OFF))
#define IPOOL_CAP (UPOOL_OFF - IPOOL_OFF)
static uint32_t s_iused;
static struct { const char *add, *rem; uint16_t nadd, nrem; uint8_t full, box, calls; } s_ix[INC_MAX];

#ifdef __sh__
#include "boottime.h"
#include "text.h"
#include "vdp2theme.h"
#define LU_BUDGET_NTSC (30u + 240u - 90u)
#define LU_BUDGET_PAL  (30u + 200u - 75u)
static uint32_t s_deadline;
static void lu_clock(void) { s_deadline = om_boot_timing_get()->start_vbl + (om_tv_is_pal() ? LU_BUDGET_PAL : LU_BUDGET_NTSC); }
static int lu_late(void) { return (int32_t)(om_v2_vblanks() - s_deadline) >= 0; }
#else
uint32_t (*om_lu_now)(void);               /* tests: a clock and its deadline (no clock: no limit) */
uint32_t om_lu_deadline;
static void lu_clock(void) { }
static int lu_late(void) { return om_lu_now && (int32_t)(om_lu_now() - om_lu_deadline) >= 0; }
#endif

static int under(const char *path, const char *dir)
{   /* path is dir or inside it */
    size_t n = strlen(dir);
    return !strncmp(path, dir, n) && (!path[n] || path[n] == '/');
}

static int in_any(const char *path, const char *const *list, uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n; i++) if (under(path, list[i])) return 1;
    return 0;
}

static int lu_is_image(const char *n)
{
    size_t k = strlen(n);
    if (k < 4 || n[k - 4] != '.') return 0;
    return ((n[k - 3] | 32) == 'c' && (n[k - 2] | 32) == 'u' && (n[k - 1] | 32) == 'e')
        || ((n[k - 3] | 32) == 'i' && (n[k - 2] | 32) == 's' && (n[k - 1] | 32) == 'o');
}

static int lu_ieq(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

typedef struct { const char *name; uint16_t len, fold; } child;
typedef struct { const child *c; } ch_ctx;
static int ch_cmp(const void *ctx, uint16_t a, uint16_t b)
{
    const child *x = ((const ch_ctx *)ctx)->c + a, *y = ((const ch_ctx *)ctx)->c + b;
    uint16_t n = x->len < y->len ? x->len : y->len;
    int d;
    if (x->fold != y->fold) return x->fold < y->fold ? -1 : 1;
    if ((d = memcmp(x->name, y->name, n)) != 0) return d;
    return x->len == y->len ? 0 : x->len < y->len ? -1 : 1;
}

static const char *fold_path(const om_libidx *l, uint32_t f) { return l->pool + om_be32(l->fold + 8 * f); }

static int ipool_add(char kind, const char *name, size_t nl)
{
    if (s_iused + nl + 2 > IPOOL_CAP) return 0;
    s_ipool[s_iused++] = kind;
    memcpy(s_ipool + s_iused, name, nl);
    s_ipool[s_iused + nl] = 0;
    s_iused += (uint32_t)nl + 1;
    return 1;
}

/* row f's listing against its children in the index (ch[lo..hi), by name): 1 changed (s_ix[x] filled), 0 the same */
static int row_changed(const om_libidx *l, uint32_t f, const om_listing *li, const child *ch, uint16_t *ci, uint32_t lo,
                       uint32_t hi, uint8_t *seen, char *cue, uint32_t cue_cap, uint32_t x)
{
    const char *fp = fold_path(l, f), *q;
    uint32_t i, depth = 1, ncue = 0, dirs = 0, imgs = 0, at = s_iused;
    int cues_read = 0, ok = 1, box = 0;
    for (q = fp; *q; q++) depth += *q == '/';
    memset(seen + lo, 0, hi - lo);
    memset(&s_ix[x], 0, sizeof s_ix[x]);
    s_ix[x].add = s_ipool + s_iused;
    for (i = 0; i < li->n; i++) {
        const char *nm = om_listing_name(li, i);
        int dir = om_listing_isdir(li, i);
        uint32_t a = lo, z = hi;
        size_t nl = strlen(nm);
        if (!dir && !strcmp(nm, "BOX.TGA")) box = 1;
        if (om_is_hidden_name(nm, 0) || (!dir && !lu_is_image(nm))) continue;
        while (a < z) {                                      /* the name among the row's children (by name) */
            uint32_t mid = (a + z) / 2;
            const child *c = &ch[ci[mid]];
            int d = memcmp(c->name, nm, c->len < nl ? c->len : nl);
            if (!d) d = c->len == nl ? 0 : c->len < nl ? -1 : 1;
            if (d < 0) a = mid + 1; else z = mid;
        }
        if (a < hi && ch[ci[a]].len == nl && !memcmp(ch[ci[a]].name, nm, nl)) {
            for (; a < hi && ch[ci[a]].len == nl && !memcmp(ch[ci[a]].name, nm, nl); a++) seen[a] = 1;   /* all of its */
            if (dir) dirs++; else imgs++;
            continue;
        }
        if (dir) {
            if (depth >= OM_SCAN_MAXDEPTH) continue;         /* past the scan's depth: not scanned */
        } else {
            if (!cues_read) {                                /* an image a .cue of this folder names is its data */
                uint32_t k;
                char path[260];
                cues_read = 1;
                for (k = 0; k < li->n; k++) {
                    const char *cn = om_listing_name(li, k);
                    size_t cl = strlen(cn);
                    int got;
                    if (om_listing_isdir(li, k) || cl < 4 || !lu_ieq(cn + cl - 4, ".cue")) continue;
                    if (strlen(fp) + 1 + cl > 255 || ncue + 260 > cue_cap) continue;
                    strcpy(path, fp); strcat(path, "/"); strcat(path, cn);
                    if ((got = om_satfs()->cue_files(om_satfs()->ctx, path, cue + ncue, cue_cap - ncue)) > 0) {
                        const char *r = cue;
                        r = cue + ncue;
                        while (got-- > 0) r += strlen(r) + 1;
                        ncue = (uint32_t)(r - cue);
                    }
                }
            }
            {
                const char *r = cue;
                int ref = 0;
                while (r < cue + ncue && !ref) { ref = lu_ieq(r, nm); r += strlen(r) + 1; }
                if (ref) continue;
            }
            if (lu_ieq(nm + nl - 4, ".cue")) s_ix[x].full = 1;
        }
        if (dir) dirs++; else imgs++;
        ok &= ipool_add(dir ? 'd' : 'f', nm, nl);
        s_ix[x].nadd++;
    }
    s_ix[x].rem = s_ipool + s_iused;
    for (i = lo; i < hi; i++)
        if (!seen[i]) { ok &= ipool_add('-', ch[ci[i]].name, ch[ci[i]].len); s_ix[x].nrem++; }
    if (!s_ix[x].nadd && !s_ix[x].nrem) { s_iused = at; return 0; }
    if (!ok || (!dirs && imgs <= 1)) s_ix[x].full = 1;
    s_ix[x].box = (uint8_t)box;
    return 1;
}

/* one folder row listed and compared: changed into s_inc, gone into s_gone */
static void check_row(const om_libidx *l, uint32_t f, om_listing *li, child *ch, uint16_t *ci, const uint16_t *lo,
                      uint8_t *seen, char *cue)
{
    int rc;
    om_yield();                                              /* a frame between path commands (the loading screen) */
    rc = om_satfs()->list(om_satfs()->ctx, fold_path(l, f), li);
    om_lu_last.checked++;
    if (rc == OM_SD_NOFILE || rc == om_sd_err(-5)) {         /* FR_NO_PATH: the folder is gone */
        s_gone[s_ngone++] = fold_path(l, f);
        return;
    }
    if (rc || li->overflow) return;                          /* cannot tell this time */
    om_listing_sort(li);                                     /* (om_listing_name reads the sorted order) */
    if (row_changed(l, f, li, ch, ci, lo[f], lo[f + 1], seen, cue, 4096, s_ninc) > 0) s_inc[s_ninc++] = fold_path(l, f);
}

/* every folder row of the index (but the root), from the cursor on, until the clock's deadline (at least one row):
 * changed rows into s_inc, rows gone into s_gone; keep[] (entries then rows) as before */
static void check_rows(om_card *c, const om_card_bufs *b, const uint8_t *keep)
{
    const om_libidx *l = &c->lib;
    uint32_t nf = l->nfolders, ne = l->count, n = 0, i, j, f, start = 0, done = 0, late = 0;
    uint8_t *pool = (uint8_t *)b->work->pool, *p = pool;
    child *ch = (child *)(void *)p;
    uint16_t *ci, *tmp, *lo;
    uint8_t *seen, *order;
    char *cue;
    om_listing *li = &b->work->b;
    uint32_t cur[3] = { 0, 0, 0 }, len, sub0;   /* LIBCHK.BIN: the round robin's next row, the buckets' subfolders' (8 B;
                                                 * 4 B from an older menu: the second 0); 12: om_sd_read_all's room */
    ch_ctx cc;
    s_ninc = s_ngone = 0;
    s_iused = 0;
    lu_clock();
    if (nf < 2) return;
    p += (uint32_t)sizeof *ch * (ne + nf);
    ci = (uint16_t *)(void *)p; p += 2 * (ne + nf);
    tmp = (uint16_t *)(void *)p; p += 2 * (ne + nf);
    lo = (uint16_t *)(void *)p; p += 2 * (nf + 1);
    seen = p; p += ne + nf;
    order = p; p += nf;
    cue = (char *)p;
    if (p + 4096 > pool + sizeof b->work->pool) return;    /* (an index this large has a full pool: not checked) */
    for (i = 0; i < ne; i++) {                               /* each entry: the name it has in its row's folder */
        const uint8_t *r = l->table + 32 * i;
        uint16_t f = om_be16(r + 0x18);
        const char *path = l->pool + om_be32(r + 0x14), *rel = path, *sl;
        if (!keep[i] || f >= nf) continue;
        if (f) rel = path + strlen(fold_path(l, f)) + 1;
        sl = strchr(rel, '/');
        ch[n].name = rel; ch[n].len = (uint16_t)(sl ? (size_t)(sl - rel) : strlen(rel)); ch[n].fold = f;
        ci[n] = (uint16_t)n; n++;
    }
    for (i = 1; i < nf; i++) {                               /* each row: its name in its parent's folder */
        uint16_t par = om_be16(l->fold + 8 * i + 4);
        const char *path = fold_path(l, i);
        if (!keep[ne + i] || par >= nf) continue;
        ch[n].name = par ? path + strlen(fold_path(l, par)) + 1 : path;
        ch[n].len = (uint16_t)strlen(ch[n].name); ch[n].fold = par;
        ci[n] = (uint16_t)n; n++;
    }
    cc.c = ch;
    om_msort(ci, n, tmp, ch_cmp, &cc);
    for (i = 0, j = 0; i <= nf; i++) {                       /* lo[f]..lo[f+1]: row f's children */
        while (j < n && ch[ci[j]].fold < i) j++;
        lo[i] = (uint16_t)j;
    }
    if (om_sd_read_all(OM_PATH_LIBCHK, cur, sizeof cur, &len) == 0 && len >= 4) start = cur[0] % (nf - 1);
    sub0 = cur[1] % (nf - 1);
    memset(order, 0, nf);
    for (f = 1; f < nf; f++) {                               /* the online buckets first, the deadline or not (2026-12-10:
                                                              * SBLINK waited ~32 late start-ups for its row's turn, and
                                                              * Aether Online could not load it); not counted for the cut */
        int k;
        const char *fp = fold_path(l, f);
        for (k = 0; k < OM_BK_COUNT && strcmp(fp, om_bk_name(k)); k++)
            ;
        if (k == OM_BK_COUNT || !keep[ne + f] || s_ninc >= INC_MAX || s_ngone >= INC_MAX) continue;
        order[f] = 1;
        check_row(l, f, li, ch, ci, lo, seen, cue);
    }
    for (j = 0; j < nf - 1; j++) {                           /* then their direct subfolders (2026-12-18: a disc put by hand
                                                              * in one waited for its row's turn): in time they are only
                                                              * listed earlier; late each costs its own listing: at
                                                              * most SUB_LATE, and the next late start-up goes on with
                                                              * the one this stopped at (2026-12-22: always the first 8
                                                              * left a 26th folder to the round robin, 27 start-ups) */
        uint16_t par;
        f = 1 + (sub0 + j) % (nf - 1);
        par = om_be16(l->fold + 8 * f + 4);
        if (par >= nf || order[par] != 1 || order[f] || !keep[ne + f] || s_ninc >= INC_MAX || s_ngone >= INC_MAX) continue;
        if (lu_late() && late++ == SUB_LATE) { cur[1] = f - 1; break; }
        order[f] = 2;
        check_row(l, f, li, ch, ci, lo, seen, cue);
    }
    for (j = 0; j < nf - 1 && s_ninc < INC_MAX && s_ngone < INC_MAX; j++) {
        f = 1 + (start + j) % (nf - 1);                      /* every other row in turn */
        if (order[f] || !keep[ne + f]) continue;
        if (done && lu_late()) { om_lu_last.cut = 1; break; }
        order[f] = 1;
        cur[0] = (start + j + 1) % (nf - 1);
        check_row(l, f, li, ch, ci, lo, seen, cue);
        done++;
    }
    if (om_lu_last.cut) {                                    /* the rest at the next start-up, from here: the one write
                                                              * a late start-up made before, now with both places (rows
                                                              * left unlisted mean a cut, so the 8's place is never lost;
                                                              * no cut: every row was listed, nothing to keep) */
        om_lu_last.next = cur[0];
        om_sd_write_buf(OM_PATH_LIBCHK, cur, 8);
    }
    om_lu_last.changed = s_ninc;
    om_lu_last.gone = s_ngone;
}

static int w_list(void *ctx, const char *path, om_listing *out)
{
    wctx *w = (wctx *)ctx;
    uint32_t i, k;
    size_t pl = strlen(path);
    if (!w->filter) return w->base->list(w->base->ctx, path, out);
    for (i = 0; i < s_ninc && strcmp(s_inc[i], path); i++) ;
    if (i < s_ninc) {
        const char *a = s_ix[i].add;
        if (s_ix[i].full || !s_ix[i].calls++) return w->base->list(w->base->ctx, path, out);
        om_listing_reset(out);
        for (k = 0; k < s_ix[i].nadd; k++, a += strlen(a) + 1) om_listing_add(out, a + 1, a[0] == 'd');
        if (s_ix[i].box) om_listing_add(out, "BOX.TGA", 0);
        return 0;
    }
    if (in_any(path, s_inc, s_ninc)) return w->base->list(w->base->ctx, path, out);
    for (i = 0; i < s_ninc && (pl ? strncmp(s_inc[i], path, pl) || s_inc[i][pl] != '/' : 0); i++) ;
    if (pl && i == s_ninc) return w->base->list(w->base->ctx, path, out);
    if (!pl && w->root) memcpy(out, w->root, sizeof *out); else om_listing_reset(out);
    for (i = 0; i < s_ninc; i++) {
        const char *rest = s_inc[i] + (pl ? pl + 1 : 0), *sl;
        char comp[256];
        size_t cl;
        if (pl && (strncmp(s_inc[i], path, pl) || s_inc[i][pl] != '/')) continue;
        sl = strchr(rest, '/');
        cl = sl ? (size_t)(sl - rest) : strlen(rest);
        if (cl > 255) continue;
        memcpy(comp, rest, cl); comp[cl] = 0;
        for (k = 0; k < out->n && strcmp(out->buf + out->off[k], comp); k++) ;
        if (k == out->n) om_listing_add(out, comp, 1);
    }
    return 0;
}

/* an entry's or row's path inside a changed row: dropped when the row is scanned again in full, or when the name it
 * has in that row (its first component there) is gone from it; else kept as it is */
static int dropped(const char *p)
{
    uint32_t i, k;
    for (i = 0; i < s_ngone; i++) if (under(p, s_gone[i])) return 1;
    for (i = 0; i < s_ninc; i++) {
        size_t fl = strlen(s_inc[i]), cl;
        const char *rest, *sl, *r = s_ix[i].rem;
        if (!under(p, s_inc[i])) continue;
        if (s_ix[i].full) return 1;
        if (!p[fl]) continue;                                /* the row itself: kept (the scan's copy is the same row) */
        rest = p + fl + 1;
        sl = strchr(rest, '/');
        cl = sl ? (size_t)(sl - rest) : strlen(rest);
        for (k = 0; k < s_ix[i].nrem; k++, r += strlen(r) + 1)
            if (strlen(r + 1) == cl && !memcmp(r + 1, rest, cl)) return 1;
    }
    return 0;
}

/* The index brought up to date: the root names it does not know (a stale index: root_changed), the rows
 * whose folders changed inside (check_rows), the rest kept as it is. More new root names than one listing holds: *from
 * is the next one (in name order) for another pass over the index this one made, 0 when none is left. */
static int update_pass(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx, int root_changed, uint32_t *from,
                       uint32_t *out_len, int *changed)
{
    const om_libidx *old = &c->lib;
    uint8_t *keep = STAGE + KEEP_OFF, *known;
    om_listing *add = (om_listing *)(void *)(STAGE + LIST_OFF);
    const char **nm = (const char **)(void *)(STAGE + NEW_OFF);
    uint32_t maxn = (uint32_t)((NEW_END - NEW_OFF) / (sizeof(char *) + 5u)), n, i, len = 0, nlen = 0;
    uint32_t first = *from, olen = align4(om_be32(b->lib + 0x38) + 4), ncap = NEW_END - NEW_OFF;
    uint8_t *nbuf = STAGE + NEW_OFF;        /* the new names' index */
    uint16_t *idx = (uint16_t *)(void *)(nm + maxn), *tmp = idx + maxn;
    int32_t got;
    int root_box = -1, rc, same = 0;
    om_libidx nw;
    wctx w;
    om_scan_fs fs;
    known = (uint8_t *)(tmp + maxn);
    *from = 0;
    if (olen < b->lib_cap && b->lib_cap - olen > ncap) { nbuf = b->lib + olen; ncap = b->lib_cap - olen; }
    if (old->count + old->nfolders > KEEP_MAX) return root_changed ? FALLBACK : OM_OK;
    om_listing_reset(add);
    memset(keep, 1, old->count + old->nfolders);
    if (root_changed) {
        if ((got = root_names(c, b, nm, idx, tmp, maxn)) < 0) return FALLBACK;
        n = (uint32_t)got;
        root_box = 0;
        memset(known, 0, n);
        for (i = 0; i < old->count + old->nfolders; i++) {   /* the stale index's entries and folders still on the card */
            const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                           : old->pool + om_be32(old->fold + 8 * (i - old->count));
            int r = i == old->count ? -2 : find_top(nm, idx, n, p);   /* the root folder is always kept */
            keep[i] = r != -1;
            if (r >= 0) known[r] = 1;
            else if (r == -1 && i < old->count) om_lu_last.removed++;
        }
        for (i = 0; i < n; i++) if (!strcmp(nm[i], "BOX.TGA")) root_box = 1;
        for (i = first; i < n; i++) {                         /* the names the stale index does not know: scanned */
            const char *s = nm[idx[i]];
            if (known[idx[i]]) continue;
            if (add->n >= OM_SCAN_MAXNAMES || add->used + strlen(s) + 1 > OM_SCAN_NAMEBUF) { *from = i; break; }
            if (om_listing_add(add, s, is_dir(s)) != 0 || add->overflow) return FALLBACK;
            om_lu_last.added++;
        }
    }
    if (first) s_ninc = s_ngone = 0;                         /* the first pass checked them */
    else check_rows(c, b, keep);
    if (!root_changed && !s_ninc && !s_ngone) return OM_OK;  /* every row listed as the index has it: nothing to do */
    for (i = 0; i < old->count + old->nfolders; i++) {       /* rows changed or gone: scanned again, or dropped */
        const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                       : old->pool + om_be32(old->fold + 8 * (i - old->count));
        if (i != old->count && dropped(p)) keep[i] = 0;
    }
    memset(&w, 0, sizeof w);
    w.base = om_satfs();
    w.root = root_changed ? add : NULL;
    w.filter = 1;
    fs.ctx = &w; fs.list = w_list; fs.sysid = w_sysid; fs.progress = w_progress; fs.cue_files = w_cue;
    if (add->n || s_ninc) {
        st(ctx, "LIBRARY.IDX: scanning the new games");
        rc = om_scan(&fs, c->db_rc ? NULL : &c->db, b->work, 0, nbuf, ncap, &nlen, &c->scan);
        if (rc == OM_E_FULL) return root_changed ? FALLBACK : OM_OK;
        if (rc) return root_changed ? rc : OM_OK;
        if ((rc = om_libidx_open(&nw, nbuf, nlen)) != OM_OK) return root_changed ? rc : OM_OK;
        read_useredit();
        match_keys(&nw);
        om_lu_last.scanned += nw.count;
    }
    read_useredit();
    st(ctx, "LIBRARY.IDX: updating");
    rc = merge(c, b, old, keep, (add->n || s_ninc) ? &nw : NULL, w.nprod, root_box, &len, &same);
    if (rc == OM_E_FULL) return root_changed ? FALLBACK : OM_OK;
    if (rc) return root_changed ? rc : OM_OK;
    *out_len = len;
    if (!same) *changed = 1;
    return OM_OK;
}

static int incremental(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx, int root_changed)
{
    uint32_t from = 0, len = 0, errs = 0, fp;
    int rc, changed = 0;
    for (;;) {
        memset(&c->scan, 0, sizeof c->scan);
        if ((rc = update_pass(c, b, st, ctx, root_changed, &from, &len, &changed)) != OM_OK) return rc;
        errs += c->scan.list_errors;
        if (!from) break;
        if ((rc = om_satfs_root_fp(b->work, &fp)) < 0) return rc;   /* the root's names again: the scan used their room */
    }
    c->scan.list_errors = errs;
    if (!changed) return OM_OK;                              /* the same index after all: nothing written */
    om_lu_last.incremental = 1;
    om_lu_last.kept = c->lib.count - om_lu_last.scanned;
    c->lib_source = OM_LIB_UPDATED;
    save(c, b, st, ctx, len);
    return OM_OK;
}

static int full(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx, int user)
{
    uint32_t len;
    int rc, same, all = 1;
    const char *lost;
    wctx w;
    om_scan_fs fs;
    om_libidx nw;
    if (user) all = keep_titles(&c->lib);
    c->lib_source = c->idx_rc ? OM_LIB_SCAN_MISSING : OM_LIB_SCAN_STALE;
    st(ctx, c->idx_rc ? "LIBRARY.IDX missing or bad: scanning card" : "LIBRARY.IDX stale: scanning card");
    memset(&w, 0, sizeof w);
    w.base = om_satfs();
    fs.ctx = &w; fs.list = w_list; fs.sysid = w_sysid; fs.progress = w_progress; fs.cue_files = w_cue;
    memset(&c->lib, 0, sizeof c->lib);                     /* the scan writes over b->lib, which c->lib pointed into */
    rc = om_scan(&fs, c->db_rc ? NULL : &c->db, b->work, 0, b->lib, b->lib_cap, &len, &c->scan);
    if (rc == OM_E_FULL && !c->idx_rc) {
        /* A stale index still lists the card: kept, and named in the menu's status line. */
        c->lib_source = OM_LIB_IDX_KEPT;
        st(ctx, "Too big to rescan: stale LIBRARY.IDX");
        if ((rc = om_sd_read_all(OM_PATH_LIBIDX, b->lib, b->lib_cap, &len)) != 0)
            return rc;
        return om_libidx_open(&c->lib, b->lib, len);
    }
    if (rc || (rc = om_libidx_open(&nw, b->lib, len)) != OM_OK)
        return rc;
    read_useredit();
    match_keys(&nw);
    c->lib = nw;
    om_lu_last.scanned = nw.count;
    /* the disc sets, as the card builders add them, and the stale index's titles; the list is shown either way, written
     * only when it loses nothing */
    if (merge(c, b, NULL, NULL, &nw, w.nprod, 0, &len, &same) != OM_OK) {
        c->lib = nw;
        all = 0;
    }
    if ((c->scan.skipped_folders || c->scan.truncated) && title_gone(&c->lib)) all = 0;   /* maybe in what it left out */
    if (user && (!all || om_lu_last.user_full))              /* saved: titles or sets lost. The PC has the room */
        c->lib_source = OM_LIB_SCAN_PC;
    else if (user && (lost = lost_some(&c->lib), c->db_rc || c->scan.list_errors || s_ue_bad || lost)) {
        c->lib_source = OM_LIB_SCAN_UNREAD;                  /* tried again at the next start-up */
        c->ue_unread = s_ue_bad;                             /* named in the status line (card.c: the menu's own text,
                                                              * this image is gone by then) */
        c->unread = lost;
    } else if (all)
        save(c, b, st, ctx, len);
    return OM_OK;
}

int om_libupd_run(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    uint32_t len;
    int rc, user = 0;
    memset(&om_lu_last, 0, sizeof om_lu_last);
    s_ue_read = s_ue_bad = 0;
    s_nknew = s_tused = 0;
    if (!c->idx_rc && c->lib.fingerprint == c->card_fp)   /* the index fits the card's root: its rows checked */
        return incremental(c, b, st, ctx, 0);
    if (c->idx_rc == OM_SD_NOFILE && om_sdw_read_file(OM_PATH_LIBIDX, b->lib, b->lib_cap, &len) == 0 &&
        om_libidx_open(&c->lib, b->lib, len) == OM_OK) {
        /* a save cut between its unlink and its rename: LIBRARY.IDX.NEW is the whole new file (sdwrite.h); renamed now */
        char from[sizeof OM_PATH_LIBIDX + 4];
        strcpy(from, OM_PATH_LIBIDX);
        strcat(from, ".NEW");
        om_yield();
        s_rename(from, OM_PATH_LIBIDX);
        om_lu_last.recovered = 1;
        c->idx_rc = OM_OK;
        if (c->lib.fingerprint == c->card_fp) {
            c->lib_source = OM_LIB_FROM_IDX;
            return incremental(c, b, st, ctx, 0);
        }
    }
    if (!c->idx_rc) {
        user = has_user_data(&c->lib);
        c->lib_source = OM_LIB_SCAN_STALE;
        if ((rc = incremental(c, b, st, ctx, 1)) != FALLBACK)
            return rc;
        om_lu_last.fallback = 1;                           /* c->lib: still the stale index, or with some of the new games */
    }
    return full(c, b, st, ctx, user);
}
