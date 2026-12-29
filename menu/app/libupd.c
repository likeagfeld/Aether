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

/* the parts of OM_LW_STAGE; 0..32K: the products */
#define PROD_MAX  2048u
#define KEEP_OFF  0x8000u                   /* 32K..40K: the stale index's keep bytes */
#define KEEP_MAX  0x2000u
#define NEW_NAMES_OFF  0xA000u                   /* 40K..60K: the new root names' listing */
#define NEW_INDEX_OFF   0xF000u                   /* 60K..: their pointers and sort, then their scan (or bufs->lib past the
                                             * index, if larger) */
#define NAMES_OFF 0x1A000u                  /* the changed rows' names (8 KB), then USEREDIT.INI's strings (12 KB) */
#define STRINGS_OFF 0x1C000u
#define NEW_INDEX_END   NAMES_OFF
#define KNEW_OFF  KEEP_OFF                  /* a whole scan: what the stale index knew of each game */
#define TITLES_OFF (KNEW_OFF + 4u * OM_SCAN_MAXENT) /* ... and its titles, to 112K */
#define SCAN_WHOLE_CARD  1                         /* update_index: do a whole card scan instead */
#define OM_PATH_USEREDIT "/aether/USEREDIT.INI"   /* the Card Manager's edits (read here: [DISCSETS], [MATCH]) */
typedef char lu_list_fits[(NEW_NAMES_OFF + sizeof(om_listing) <= NEW_INDEX_OFF) ? 1 : -1];

typedef struct { uint32_t crc; char product[12]; } product_rec;
typedef struct { const om_scan_fs *base; const om_listing *root; uint32_t n_products; int on; } scan_filter;
static int filtered_list(void *ctx, const char *path, om_listing *out);

/* a whole scan's: a word for each game of the stale index: its path's CRC, the low bits what that index knew of it */
#define KNEW_KEY    1u                        /* its GAMES.DB key */
#define KNEW_SET    2u                        /* its disc set */
#define KNEW_DISCS  4u                        /* its discs' number */
#define KNEW_UNREAD 8u                        /* it did not read in this scan */
#define KNEW_BITS   15u
#define s_known ((uint32_t *)(void *)(STAGE + KNEW_OFF))
/* s_titles_used: bytes of titles, each a CRC, the path, the title, to 4 bytes */
static uint32_t s_n_known, s_titles_used;

static void note_unread(const char *path)
{
    uint32_t i, crc;
    if (!s_n_known) return;
    crc = om_crc32(0, path, (uint32_t)strlen(path)) & ~KNEW_BITS;
    for (i = 0; i < s_n_known; i++) if ((s_known[i] & ~KNEW_BITS) == crc) s_known[i] |= KNEW_UNREAD;
}

static int sysid_noted(void *ctx, const char *path, om_sysid *out)
{   /* the IP.BIN read the scan makes anyway: its product number kept for the disc sets (DiscSets.cs Items) */
    scan_filter *filter = (scan_filter *)ctx;
    int rc = filter->base->sysid(filter->base->ctx, path, out);
    if (!rc && filter->n_products < PROD_MAX) {
        product_rec *product = (product_rec *)(void *)STAGE + filter->n_products++;
        product->crc = om_crc32(0, path, (uint32_t)strlen(path));
        memcpy(product->product, out->product, 11);
        product->product[11] = 0;
    }
    if (rc) note_unread(path);
    return rc;
}

static int cue_files_passed(void *ctx, const char *path, char *out, uint32_t cap)
{
    scan_filter *filter = (scan_filter *)ctx;
    return filter->base->cue_files ? filter->base->cue_files(filter->base->ctx, path, out, cap) : 0;
}

static void progress_passed(void *ctx, uint32_t dirs, uint32_t images)
{
    scan_filter *filter = (scan_filter *)ctx;
    if (filter->base->progress) filter->base->progress(filter->base->ctx, dirs, images);
}

static int has_user_data(const om_libidx *index)
{   /* a title (only LIBRARY.IDX holds it) or a disc set: never lost by writing a scan over them */
    uint32_t i;
    for (i = 0; i < index->count; i++)
        if (om_be16(index->table + 32 * i + 0x1A) & (uint16_t)~OM_LIB_BOX) return 1;
    return 0;
}

static uint32_t row_facts(const uint8_t *row)
{
    static const uint8_t no_key[16];
    return (memcmp(row, no_key, 16) ? KNEW_KEY : 0) | (om_be16(row + 0x1A) >> 4 ? KNEW_SET : 0) | (row[0x11] > 1
                                                                      ? KNEW_DISCS : 0);
}

/* What a whole scan cannot find again, kept before it writes over the stale index: the titles. 0: no room for all. */
static int remember_index(const om_libidx *index)
{
    uint32_t i, all = index->count <= OM_SCAN_MAXENT;
    for (i = 0; i < index->count && i < OM_SCAN_MAXENT; i++) {
        const uint8_t *row = index->table + 32 * i;
        const char *path = index->pool + om_be32(row + 0x14), *title = index->pool + om_be32(row + 0x1C);
        uint32_t path_len = (uint32_t)strlen(path) + 1, title_len = (uint32_t)strlen(title) + 1,
            crc = om_crc32(0, path, path_len - 1);
        uint8_t *kept = STAGE + TITLES_OFF + s_titles_used;
        s_known[s_n_known++] = (crc & ~KNEW_BITS) | row_facts(row);
        if (!(om_be16(row + 0x1A) & OM_LIB_TITLE)) continue;
        if (s_titles_used + 4 + path_len + title_len + 3 > STRINGS_OFF - TITLES_OFF) { all = 0; continue; }
        memcpy(kept, &crc, 4);
        memcpy(kept + 4, path, path_len);
        memcpy(kept + 4 + path_len, title, title_len);
        s_titles_used += (4 + path_len + title_len + 3) & ~3u;
    }
    return (int)all;
}

static const char *kept_title(const char *path)
{
    uint32_t at = 0, crc, kept_crc;
    if (!s_titles_used) return NULL;
    crc = om_crc32(0, path, (uint32_t)strlen(path));
    while (at < s_titles_used) {
        const char *kept = (const char *)STAGE + TITLES_OFF + at, *title = kept + 4 + strlen(kept + 4) + 1;
        memcpy(&kept_crc, kept, 4);
        if (kept_crc == crc && !strcmp(kept + 4, path)) return title;
        at += (uint32_t)(title + strlen(title) + 1 - kept + 3) & ~3u;
    }
    return NULL;
}

/* a game that did not read has less in the new index than in the stale one: its path there, NULL when there is none */
static const char *game_that_lost(const om_libidx *index)
{
    uint32_t i, j;
    for (i = 0; i < s_n_known; i++) {
        if (!(s_known[i] & KNEW_UNREAD)) continue;
        for (j = 0; j < index->count; j++) {
            const uint8_t *row = index->table + 32 * j;
            const char *path = index->pool + om_be32(row + 0x14);
            if ((om_crc32(0, path, (uint32_t)strlen(path)) & ~KNEW_BITS) != (s_known[i] & ~KNEW_BITS)) continue;
            if (s_known[i] & (KNEW_KEY | KNEW_SET | KNEW_DISCS) & ~row_facts(row)) return path;
        }
    }
    return NULL;
}

/* a titled game the new index does not have */
static int a_title_is_gone(const om_libidx *index)
{
    uint32_t at = 0, j;
    while (at < s_titles_used) {
        const char *kept = (const char *)STAGE + TITLES_OFF + at, *title = kept + 4 + strlen(kept + 4) + 1;
        for (j = 0; j < index->count && strcmp(index->pool + om_be32(index->table + 32 * j + 0x14), kept + 4); j++) ;
        if (j == index->count) return 1;
        at += (uint32_t)(title + strlen(title) + 1 - kept + 3) & ~3u;
    }
    return 0;
}

static uint32_t round_up_8(uint32_t n) { return (n + 7u) & ~7u; }   /* 8: the host's pointers too */

#define USER_MAX 512u
#define MATCH_MAX 256u
#define s_strings ((char *)(STAGE + STRINGS_OFF))
#define STRINGS_CAP (OM_LW_STAGE_MAX - STRINGS_OFF)
static uint32_t s_strings_used, s_n_user, s_n_sets, s_n_matches, s_split_set;
static om_ds_user s_user[USER_MAX];
static const char *s_set_names[USER_MAX + 1];
static uint16_t s_user_order[USER_MAX], s_sort_tmp[USER_MAX];
static struct { const char *path, *key; } s_match[MATCH_MAX];
static char s_line[1024];
static uint8_t s_read_buf[2048] __attribute__((aligned(4)));

static char *trim(char *s)
{   /* .NET Trim, for the ASCII white space */
    char *e;
    while (*s == ' ' || (*s >= '\t' && *s <= '\r')) s++;
    for (e = s + strlen(s); e > s && (e[-1] == ' ' || (e[-1] >= '\t' && e[-1] <= '\r')); e--) ;
    *e = 0;
    return s;
}

static const char *keep_string(const char *s)
{
    uint32_t n = (uint32_t)strlen(s) + 1;
    char *d;
    if (s_strings_used + n > STRINGS_CAP) { om_lu_last.user_full = 1; return NULL; }
    d = s_strings + s_strings_used;
    memcpy(d, s, n);
    s_strings_used += n;
    return d;
}

static int ieq_ascii(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

static int already_listed(const char *path)
{
    uint32_t i;
    for (i = 0; i < s_n_user; i++) if (!strcmp(s_user[i].path, path)) return 1;
    return 0;
}

static void user_line(char *line, int section)
{   /* sec 1: [DISCSETS], 2: [MATCH] */
    char *eq = strrchr(line, '='), *path, *value;
    if (!eq || (section == 1 && eq == line)) return;
    *eq = 0;
    path = trim(line);
    value = trim(eq + 1);
    if (section == 2) {                                          /* path=key, the last line for a path wins */
        uint32_t i;
        if (!*path || !*value) return;
        for (i = 0; i < s_n_matches && strcmp(s_match[i].path, path); i++) ;
        if (i == s_n_matches) {
            if (i == MATCH_MAX || !(s_match[i].path = keep_string(path))) { om_lu_last.user_full = 1; return; }
            s_n_matches++;
        }
        s_match[i].key = keep_string(value);
        return;
    }
    if (!*path || already_listed(path)) return; /* an image is in one set only: the first line wins */
    if (s_n_user == USER_MAX) { om_lu_last.user_full = 1; return; }
    if (!strcmp(value, "0")) {                                   /* "Split up": in no set */
        if (!s_split_set) { s_split_set = ++s_n_sets; s_set_names[s_split_set] = ""; }
        s_user[s_n_user].set = (uint16_t)s_split_set;
        s_user[s_n_user].disc = 0;
        s_user[s_n_user].alt = 0;
    } else {
        char *space = strchr(value, ' '), *name, *out, *in;
        size_t number_len;
        uint32_t set, disc = 0;
        int alt;
        if (!space) return;
        *space = 0;
        for (out = in = space + 1; *in; in++)                        /* CleanName: no control characters, '=' or DEL */
            if ((unsigned char)*in >= ' ' && *in != '=' && *in != 0x7f) *out++ = *in;
        *out = 0;
        name = trim(space + 1);
        number_len = strlen(value);
        alt = number_len && value[number_len - 1] == 'a';
        if (alt) value[--number_len] = 0;
        if (!*name || !number_len) return;
        for (in = value; *in; in++) {
            if (*in < '0' || *in > '9') return;
            if (disc < 100) disc = disc * 10 + (uint32_t)(*in - '0');
        }
        if (disc < 1 || disc > 9) return;
        for (set = 1; set <= s_n_sets && (set == s_split_set || !ieq_ascii(s_set_names[set], name)); set++) ;
        if (set > s_n_sets) {
            if (!(s_set_names[set] = keep_string(name))) return;
            s_n_sets = set;
        }
        s_user[s_n_user].set = (uint16_t)set;
        s_user[s_n_user].disc = (uint8_t)disc;
        s_user[s_n_user].alt = (uint8_t)alt;
    }
    if (!(s_user[s_n_user].path = keep_string(path))) return;
    s_n_user++;
}

static int by_user_path(const void *ctx, uint16_t a, uint16_t b) { (void)ctx;
                                                                   return strcmp(s_user[a].path, s_user[b].path); }

static int s_user_read, s_user_unread; /* bad: it is on the card and did not read: the user's sets are not known */
static void read_useredit(void)
{
    uint32_t size, at = 0, line_len = 0, i;
    int fd, section = 0;
    if (s_user_read) return;
    s_user_read = 1;
    s_user_unread = 0;
    s_strings_used = s_n_user = s_n_sets = s_n_matches = s_split_set = 0;
    if ((fd = om_sd_size(OM_PATH_USEREDIT, &size)) < 0 || (fd = om_sd_open(OM_PATH_USEREDIT)) < 0) {
        s_user_unread = fd != OM_SD_NOFILE && fd != om_sd_err(-5);   /* FR_NO_PATH: no /aether */
        return;
    }
    while (at < size) {
        uint32_t n = size - at > sizeof s_read_buf - 4 ? (uint32_t)sizeof s_read_buf - 4 : size - at;
        if (om_sd_read_at(fd, at, s_read_buf, n)) { s_user_unread = 1; break; }
        for (i = 0; i <= n; i++) {
            int end = i == n ? at + n >= size : s_read_buf[i] == '\n';
            if (i < n && !end) { if (line_len < sizeof s_line - 1) s_line[line_len++] = (char)s_read_buf[i]; continue; }
            if (!end) break;
            s_line[line_len] = 0;
            line_len = 0;
            {
                char *text = trim(s_line);
                size_t text_len = strlen(text);
                if (!text_len || text[0] == '#') continue;
                if (text[0] == '[' && text[text_len - 1] == ']') {
                    text[text_len - 1] = 0;
                    text = trim(text + 1);
                    section = !strcmp(text, "DISCSETS") ? 1 : !strcmp(text, "MATCH") ? 2 : 0;
                    continue;
                }
                if (section) user_line(text, section);
            }
        }
        at += n;
    }
    s_close(fd);
    for (i = 0; i < s_n_user; i++) s_user_order[i] = (uint16_t)i;
    om_msort(s_user_order, s_n_user, s_sort_tmp, by_user_path, NULL);
}

static int user_placed(const char *path)
{
    uint32_t lo = 0, hi = s_n_user;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        int d = strcmp(s_user[s_user_order[mid]].path, path);
        if (!d) return 1;
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return 0;
}

static void apply_matches(const om_libidx *index)
{
    uint32_t i, j;
    for (i = 0; s_n_matches && i < index->count; i++) {
        uint8_t *row = (uint8_t *)(uintptr_t)(index->table + 32 * i);
        const char *path = index->pool + om_be32(row + 0x14);
        for (j = 0; j < s_n_matches; j++)
            if (s_match[j].key && !strcmp(s_match[j].path, path)) {
                size_t key_len = strlen(s_match[j].key);
                memset(row, 0, 16);
                memcpy(row, s_match[j].key, key_len > 16 ? 16 : key_len);
                break;
            }
    }
}

/* The merge into the work area, copied into bufs->lib (card->lib opened on it). n_products: the scan's IP.BIN
 * products (STAGE). */
static int merge(om_card *card, const om_card_bufs *bufs, const om_libidx *old, const uint8_t *keep,
                 const om_libidx *new_index,
                 uint32_t n_products, int root_box, uint32_t *len, int *same)
{
    uint8_t *work = (uint8_t *)bufs->work, *arena, *old_discs = NULL;
    uint32_t n_old = old ? old->count : 0, n_new = new_index ? new_index->count : 0, i, j, cap, off, touched = 0;
    const char **new_products, **old_products = NULL;
    char (*old_product_text)[12];
    om_lf_in in;
    int rc;
    memset(&in, 0, sizeof in);
    cap = 64 + 32 * (n_old + n_new) + 8 * (1 + (old ? old->nfolders : 0) + (new_index ? new_index->nfolders : 0)) +
          (old ? old->pool_size : 0) + (new_index ? new_index->pool_size : 0) + (old ? 0 : s_titles_used) + 8;
    /* the merged index can be no bigger */
    if (cap > bufs->lib_cap - 4) cap = bufs->lib_cap - 4;
    off = round_up_8(cap);
    new_products = (const char **)(void *)(work + off);
    off += round_up_8((uint32_t)sizeof *new_products * n_new + 8);
    old_products = (const char **)(void *)(work + off);
    off += round_up_8((uint32_t)sizeof *old_products * n_old + 8);
    old_discs = work + off;
    off += round_up_8(2 * n_old + 8);
    old_product_text = (char (*)[12])(void *)(work + off);
    off += round_up_8(12 * n_old + 8);
    if (off + 8192 > sizeof *bufs->work) return OM_E_FULL;
    for (i = 0; i < n_new; i++) {
        const char *path = new_index->pool + om_be32(new_index->table + 32 * i + 0x14);
        uint32_t crc = om_crc32(0, path, (uint32_t)strlen(path));
        const product_rec *r = (const product_rec *)(const void *)STAGE;
        uint8_t total = new_index->table[32 * i + 0x11];
        new_products[i] = "";
        for (j = 0; j < n_products; j++)
            if (r[j].crc == crc) { new_products[i] = r[j].product; break; }
        if (new_products[i][0] > ' ' && total >= 2 && total <= 9) touched |= 1u << total;
    }
    for (i = 0; i < n_old; i++) {
        uint8_t total = old->table[32 * i + 0x11];
        if (!keep[i] && total >= 2 && total <= 9) touched |= 1u << total;
    }
    for (i = 0; i < n_old; i++) {
        const uint8_t *r = old->table + 32 * i;
        const char *path = old->pool + om_be32(r + 0x14);
        om_sysid sid;
        old_products[i] = NULL;
        if (!keep[i] || !((touched >> r[0x11]) & 1u || user_placed(path))) continue;
        if (om_satfs()->sysid(om_satfs()->ctx, path, &sid) == 0) {
            memcpy(old_product_text[i], sid.product, 11);
            old_product_text[i][11] = 0;
            old_discs[2 * i] = sid.disc; old_discs[2 * i + 1] = sid.disc_total;
        } else {
            old_product_text[i][0] = 0;
            old_discs[2 * i] = old_discs[2 * i + 1] = 1;            /* unreadable: disc 1 of 1, as the scan has it */
        }
        old_products[i] = old_product_text[i];
        om_lu_last.reread++;
    }
    {   /* an image scanned again (its folder changed) keeps its title (CardRebuilder: titles by path) */
        const char **titles = (const char **)(void *)(work + off);
        off += round_up_8((uint32_t)sizeof *titles * n_new + 8);
        for (i = 0; i < n_new; i++) {
            const char *path = new_index->pool + om_be32(new_index->table + 32 * i + 0x14);
            titles[i] = old ? NULL : kept_title(path);
            for (j = 0; j < n_old; j++) {
                const uint8_t *r = old->table + 32 * j;
                if (!keep[j] && (om_be16(r + 0x1A) & OM_LIB_TITLE) && !strcmp(old->pool + om_be32(r + 0x14), path)) {
                    titles[i] = old->pool + om_be32(r + 0x1C);
                    break;
                }
            }
        }
        in.ntitle = titles;
    }
    arena = work + off;
    in.old = old; in.keep = keep; in.nw = new_index; in.nprod = new_products; in.root_box = root_box;
    in.fp = card->card_fp;
    in.kprod = n_old ? old_products : NULL; in.kdisc = old_discs; in.user = s_user; in.nuser = s_n_user;
    if ((rc = om_lf_merge(&in, work, cap, len, arena, (uint32_t)sizeof *bufs->work - off)) != OM_OK) return rc;
    *same = old && *len == om_be32(bufs->lib + 0x38) + 4 && !memcmp(work, bufs->lib, *len);
    if (*same) return OM_OK;                               /* bufs->lib and card->lib as they were */
    memcpy(bufs->lib, work, *len);
    return om_libidx_open(&card->lib, bufs->lib, *len);
}

static void save_index(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, uint32_t len)
{
    om_sdw_stats stats;
    if (card->db_rc || card->scan.list_errors || s_user_unread) return;
    st(ctx, "Saving LIBRARY.IDX");
    memset(&stats, 0, sizeof stats);
    card->idx_wr_rc = om_sdw_replace(OM_PATH_LIBIDX, bufs->lib, len, STAGE, om_sd_gap, &stats);
    om_lu_last.wrote = !card->idx_wr_rc;
    om_lu_last.write_rc = card->idx_wr_rc;
    om_lu_last.len = len;
}

static uint32_t s_stat_answer[76];                 /* 4-aligned: s_stat's answer */
static int root_name_is_folder(const char *name)
{
    char path[260];
    int rc;
    path[0] = '/';
    strncpy(path + 1, name, 258);
    path[259] = 0;
    om_yield();
    rc = s_stat(om_sd_path(path), (s_stat_t *)s_stat_answer, (int)sizeof s_stat_answer - 4);
    return rc >= 0 && (((s_stat_t *)s_stat_answer)->attrib & AM_DIR);
}

typedef struct { const char *const *names; } name_table;
static int by_name(const void *ctx, uint16_t a, uint16_t b)
{
    const name_table *table = (const name_table *)ctx;
    return strcmp(table->names[a], table->names[b]);
}

/* the card root's names, as om_satfs_root_fp left them in the work area (om_fpacc; it ends them with an empty name),
 * sorted into idx; -1 when they are not the listing whose fingerprint is the card's */
static int32_t read_root_names(const om_card *card, const om_card_bufs *bufs, const char **names, uint16_t *order,
                               uint16_t *tmp,
                          uint32_t max)
{
    om_fpacc root;
    uint32_t n = 0, pos = 0, i, crc = 0;
    name_table table;
    om_fpacc_init(&root, bufs->work, (uint32_t)sizeof *bufs->work);
    while (pos < root.cap && root.buf[pos]) {
        if (n >= root.max || n >= max || root.off[n] != pos) return -1;
        names[n++] = root.buf + pos;
        pos += (uint32_t)strlen(root.buf + pos) + 1;
    }
    table.names = names;
    for (i = 0; i < n; i++) order[i] = (uint16_t)i;
    om_msort(order, n, tmp, by_name, &table);
    for (i = 0; i < n; i++) {
        if (i) crc = om_crc32(crc, "\n", 1);
        crc = om_crc32(crc, names[order[i]], (uint32_t)strlen(names[order[i]]));
    }
    return crc == card->card_fp ? (int32_t)n : -1;
}

static int find_root_name(const char *const *names, const uint16_t *order, uint32_t n, const char *path)
{   /* the root name path starts with (its first component), by binary search over the sorted names */
    const char *slash = strchr(path, '/');
    size_t top_len = slash ? (size_t)(slash - path) : strlen(path);
    uint32_t lo = 0, hi = n;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        const char *name = names[order[mid]];
        int d = strncmp(name, path, top_len);
        if (!d) d = name[top_len] ? 1 : 0;
        if (!d) return order[mid];
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return -1;
}

/* A folder whose names differ is scanned again with its games (only its IP.BIN reads), the rest of the
 * index kept as it is. */
#define OM_PATH_LIBCHK "/aether/LIBCHK.BIN"
#define ROWS_MAX 64u
#define LATE_SUBFOLDERS 8u /* the buckets' subfolders a late start-up lists: 8, from where the last
                                             * late one stopped (LIBCHK.BIN's second word) */
static const char *s_changed[ROWS_MAX];          /* rows scanned again (they changed), and rows gone from the card */
static const char *s_gone[ROWS_MAX];
static uint32_t s_n_changed, s_n_gone;
/* A changed row is scanned again in part: only the names added in it ("d" or "f" + name, NUL-separated);
 * the names gone from it are dropped with all inside them; what stays is kept as it is. */
#define s_names ((char *)(STAGE + NAMES_OFF))
#define NAMES_CAP (STRINGS_OFF - NAMES_OFF)
static uint32_t s_names_used;
static struct { const char *added, *removed; uint16_t n_added, n_removed; uint8_t full, has_box, lists;
                } s_changes[ROWS_MAX];

#ifdef __sh__
#include "boottime.h"
#include "text.h"
#include "vdp2theme.h"
#define LU_BUDGET_NTSC (30u + 240u - 90u)
#define LU_BUDGET_PAL  (30u + 200u - 75u)
static uint32_t s_deadline;
static void clock_start(void) { s_deadline = om_boot_timing_get()->start_vbl + (om_tv_is_pal() ? LU_BUDGET_PAL
                                                                      : LU_BUDGET_NTSC); }
static int clock_late(void) { return (int32_t)(om_v2_vblanks() - s_deadline) >= 0; }
#else
uint32_t (*om_lu_now)(void);               /* tests: a clock and its deadline (no clock: no limit) */
uint32_t om_lu_deadline;
static void clock_start(void) { }
static int clock_late(void) { return om_lu_now && (int32_t)(om_lu_now() - om_lu_deadline) >= 0; }
#endif

static int is_under(const char *path, const char *dir)
{   /* path is dir or inside it */
    size_t n = strlen(dir);
    return !strncmp(path, dir, n) && (!path[n] || path[n] == '/');
}

static int is_under_any(const char *path, const char *const *list, uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n; i++) if (is_under(path, list[i])) return 1;
    return 0;
}

static int is_image_name(const char *n)
{
    size_t k = strlen(n);
    if (k < 4 || n[k - 4] != '.') return 0;
    return ((n[k - 3] | 32) == 'c' && (n[k - 2] | 32) == 'u' && (n[k - 1] | 32) == 'e')
        || ((n[k - 3] | 32) == 'i' && (n[k - 2] | 32) == 's' && (n[k - 1] | 32) == 'o');
}

static int same_ignoring_case(const char *a, const char *b)
{
    for (; *a && *b; a++, b++)
        if ((*a >= 'A' && *a <= 'Z' ? *a + 32 : *a) != (*b >= 'A' && *b <= 'Z' ? *b + 32 : *b)) return 0;
    return *a == *b;
}

typedef struct { const char *name; uint16_t len, row; } child;
typedef struct { const child *children; } child_table;
static int by_row_and_name(const void *ctx, uint16_t a, uint16_t b)
{
    const child *x = ((const child_table *)ctx)->children + a, *y = ((const child_table *)ctx)->children + b;
    uint16_t n = x->len < y->len ? x->len : y->len;
    int d;
    if (x->row != y->row) return x->row < y->row ? -1 : 1;
    if ((d = memcmp(x->name, y->name, n)) != 0) return d;
    return x->len == y->len ? 0 : x->len < y->len ? -1 : 1;
}

static const char *row_path(const om_libidx *l, uint32_t f) { return l->pool + om_be32(l->fold + 8 * f); }

static int add_name(char kind, const char *name, size_t nl)
{
    if (s_names_used + nl + 2 > NAMES_CAP) return 0;
    s_names[s_names_used++] = kind;
    memcpy(s_names + s_names_used, name, nl);
    s_names[s_names_used + nl] = 0;
    s_names_used += (uint32_t)nl + 1;
    return 1;
}

/* a row's listing against its children in the index (order[lo..hi), by name): 1 changed (s_changes[slot] filled), 0 the same */
static int row_changed(const om_libidx *index, uint32_t row, const om_listing *listing, const child *children,
                       uint16_t *order, uint32_t lo,
                       uint32_t hi, uint8_t *seen, char *cue, uint32_t cue_cap, uint32_t slot)
{
    const char *folder = row_path(index, row), *q;
    uint32_t i, depth = 1, cue_used = 0, dirs = 0, images = 0, names_were = s_names_used;
    int cues_read = 0, ok = 1, box = 0;
    for (q = folder; *q; q++) depth += *q == '/';
    memset(seen + lo, 0, hi - lo);
    memset(&s_changes[slot], 0, sizeof s_changes[slot]);
    s_changes[slot].added = s_names + s_names_used;
    for (i = 0; i < listing->n; i++) {
        const char *name = om_listing_name(listing, i);
        int dir = om_listing_isdir(listing, i);
        uint32_t from = lo, to = hi;
        size_t name_len = strlen(name);
        if (!dir && !strcmp(name, "BOX.TGA")) box = 1;
        if (om_is_hidden_name(name, 0) || (!dir && !is_image_name(name))) continue;
        while (from < to) {                                      /* the name among the row's children (by name) */
            uint32_t mid = (from + to) / 2;
            const child *c = &children[order[mid]];
            int d = memcmp(c->name, name, c->len < name_len ? c->len : name_len);
            if (!d) d = c->len == name_len ? 0 : c->len < name_len ? -1 : 1;
            if (d < 0) from = mid + 1; else to = mid;
        }
        if (from < hi && children[order[from]].len == name_len && !memcmp(children[order[from]].name, name, name_len)) {
            /* all of its */
            for (; from < hi && children[order[from]].len == name_len && !memcmp(children[order[from]].name, name,
                                                                      name_len); from++) seen[from] = 1;
            if (dir) dirs++; else images++;
            continue;
        }
        if (dir) {
            if (depth >= OM_SCAN_MAXDEPTH) continue;         /* past the scan's depth: not scanned */
        } else {
            if (!cues_read) {                                /* an image a .cue of this folder names is its data */
                uint32_t k;
                char path[260];
                cues_read = 1;
                for (k = 0; k < listing->n; k++) {
                    const char *cue_name = om_listing_name(listing, k);
                    size_t cue_len = strlen(cue_name);
                    int got;
                    if (om_listing_isdir(listing, k) || cue_len < 4 || !same_ignoring_case(cue_name + cue_len - 4,
                                                                      ".cue")) continue;
                    if (strlen(folder) + 1 + cue_len > 255 || cue_used + 260 > cue_cap) continue;
                    strcpy(path, folder); strcat(path, "/"); strcat(path, cue_name);
                    if ((got = om_satfs()->cue_files(om_satfs()->ctx, path, cue + cue_used, cue_cap - cue_used)) > 0) {
                        const char *r = cue;
                        r = cue + cue_used;
                        while (got-- > 0) r += strlen(r) + 1;
                        cue_used = (uint32_t)(r - cue);
                    }
                }
            }
            {
                const char *r = cue;
                int is_data = 0;
                while (r < cue + cue_used && !is_data) { is_data = same_ignoring_case(r, name); r += strlen(r) + 1; }
                if (is_data) continue;
            }
            if (same_ignoring_case(name + name_len - 4, ".cue")) s_changes[slot].full = 1;
        }
        if (dir) dirs++; else images++;
        ok &= add_name(dir ? 'd' : 'f', name, name_len);
        s_changes[slot].n_added++;
    }
    s_changes[slot].removed = s_names + s_names_used;
    for (i = lo; i < hi; i++)
        if (!seen[i]) { ok &= add_name('-', children[order[i]].name, children[order[i]].len);
                        s_changes[slot].n_removed++; }
    if (!s_changes[slot].n_added && !s_changes[slot].n_removed) { s_names_used = names_were; return 0; }
    if (!ok || (!dirs && images <= 1)) s_changes[slot].full = 1;
    s_changes[slot].has_box = (uint8_t)box;
    return 1;
}

/* one folder row listed and compared: changed into s_inc, gone into s_gone */
static void check_row(const om_libidx *index, uint32_t row, om_listing *listing, child *children, uint16_t *order,
                      const uint16_t *lo,
                      uint8_t *seen, char *cue)
{
    int rc;
    om_yield();                                              /* a frame between path commands (the loading screen) */
    rc = om_satfs()->list(om_satfs()->ctx, row_path(index, row), listing);
    om_lu_last.checked++;
    if (rc == OM_SD_NOFILE || rc == om_sd_err(-5)) {         /* FR_NO_PATH: the folder is gone */
        s_gone[s_n_gone++] = row_path(index, row);
        return;
    }
    if (rc || listing->overflow) return;                          /* cannot tell this time */
    om_listing_sort(listing);                                     /* (om_listing_name reads the sorted order) */
    if (row_changed(index, row, listing, children, order, lo[row], lo[row + 1], seen, cue, 4096, s_n_changed) > 0)
        s_changed[s_n_changed++] = row_path(index, row);
}

/* every folder row of the index (but the root), from the cursor on, until the clock's deadline (at least one row):
 * changed rows into s_inc, rows gone into s_gone; keep[] (entries then rows) as before */
static void check_rows(om_card *card, const om_card_bufs *bufs, const uint8_t *keep)
{
    const om_libidx *index = &card->lib;
    uint32_t n_rows = index->nfolders, n_entries = index->count, n = 0, i, j, f, start = 0, done = 0, n_late = 0;
    uint8_t *pool = (uint8_t *)bufs->work->pool, *p = pool;
    child *children = (child *)(void *)p;
    uint16_t *order, *tmp, *first_child;
    uint8_t *seen, *listed;
    char *cue;
    om_listing *listing = &bufs->work->b;
    uint32_t cursor[3] = { 0, 0, 0 }, len, sub_start;
    /* LIBCHK.BIN: the round robin's next row, the buckets' subfolders' (8 B;
                                                 * 4 B from an older menu: the second 0); 12: om_sd_read_all's room */
    child_table table;
    s_n_changed = s_n_gone = 0;
    s_names_used = 0;
    clock_start();
    if (n_rows < 2) return;
    p += (uint32_t)sizeof *children * (n_entries + n_rows);
    order = (uint16_t *)(void *)p; p += 2 * (n_entries + n_rows);
    tmp = (uint16_t *)(void *)p; p += 2 * (n_entries + n_rows);
    first_child = (uint16_t *)(void *)p; p += 2 * (n_rows + 1);
    seen = p; p += n_entries + n_rows;
    listed = p; p += n_rows;
    cue = (char *)p;
    if (p + 4096 > pool + sizeof bufs->work->pool) return;    /* (an index this large has a full pool: not checked) */
    for (i = 0; i < n_entries; i++) { /* each entry: the name it has in its row's folder */
        const uint8_t *r = index->table + 32 * i;
        uint16_t f = om_be16(r + 0x18);
        const char *path = index->pool + om_be32(r + 0x14), *rel = path, *sl;
        if (!keep[i] || f >= n_rows) continue;
        if (f) rel = path + strlen(row_path(index, f)) + 1;
        sl = strchr(rel, '/');
        children[n].name = rel; children[n].len = (uint16_t)(sl ? (size_t)(sl - rel) : strlen(rel));
        children[n].row = f;
        order[n] = (uint16_t)n; n++;
    }
    for (i = 1; i < n_rows; i++) {                               /* each row: its name in its parent's folder */
        uint16_t parent = om_be16(index->fold + 8 * i + 4);
        const char *path = row_path(index, i);
        if (!keep[n_entries + i] || parent >= n_rows) continue;
        children[n].name = parent ? path + strlen(row_path(index, parent)) + 1 : path;
        children[n].len = (uint16_t)strlen(children[n].name); children[n].row = parent;
        order[n] = (uint16_t)n; n++;
    }
    table.children = children;
    om_msort(order, n, tmp, by_row_and_name, &table);
    for (i = 0, j = 0; i <= n_rows; i++) {                       /* first_child[f] on: row f's children */
        while (j < n && children[order[j]].row < i) j++;
        first_child[i] = (uint16_t)j;
    }
    if (om_sd_read_all(OM_PATH_LIBCHK, cursor, sizeof cursor, &len) == 0 && len >= 4) start = cursor[0] % (n_rows - 1);
    sub_start = cursor[1] % (n_rows - 1);
    memset(listed, 0, n_rows);
    for (f = 1; f < n_rows; f++) { /* the online buckets first, the deadline or not: Aether
                                                              * Online needs their new discs; not in the cut */
        int k;
        const char *path = row_path(index, f);
        for (k = 0; k < OM_BK_COUNT && strcmp(path, om_bk_name(k)); k++)
            ;
        if (k == OM_BK_COUNT || !keep[n_entries + f] || s_n_changed >= ROWS_MAX || s_n_gone >= ROWS_MAX) continue;
        listed[f] = 1;
        check_row(index, f, listing, children, order, first_child, seen, cue);
    }
    for (j = 0; j < n_rows - 1; j++) { /* then their direct subfolders: late, at most LATE_SUBFOLDERS;
                                                              * the next late start-up goes on where this stopped */
        uint16_t parent;
        f = 1 + (sub_start + j) % (n_rows - 1);
        parent = om_be16(index->fold + 8 * f + 4);
        if (parent >= n_rows || listed[parent] != 1 || listed[f] || !keep[n_entries + f] || s_n_changed >= ROWS_MAX ||
            s_n_gone >= ROWS_MAX) continue;
        if (clock_late() && n_late++ == LATE_SUBFOLDERS) { cursor[1] = f - 1; break; }
        listed[f] = 2;
        check_row(index, f, listing, children, order, first_child, seen, cue);
    }
    for (j = 0; j < n_rows - 1 && s_n_changed < ROWS_MAX && s_n_gone < ROWS_MAX; j++) {
        f = 1 + (start + j) % (n_rows - 1);                      /* every other row in turn */
        if (listed[f] || !keep[n_entries + f]) continue;
        if (done && clock_late()) { om_lu_last.cut = 1; break; }
        listed[f] = 1;
        cursor[0] = (start + j + 1) % (n_rows - 1);
        check_row(index, f, listing, children, order, first_child, seen, cue);
        done++;
    }
    if (om_lu_last.cut) {                                    /* the next start-up goes on from here; no cut: every row
                                                              * was listed, nothing to keep */
        om_lu_last.next = cursor[0];
        om_sd_write_buf(OM_PATH_LIBCHK, cursor, 8);
    }
    om_lu_last.changed = s_n_changed;
    om_lu_last.gone = s_n_gone;
}

static int filtered_list(void *ctx, const char *path, om_listing *out)
{
    scan_filter *filter = (scan_filter *)ctx;
    uint32_t i, k;
    size_t path_len = strlen(path);
    if (!filter->on) return filter->base->list(filter->base->ctx, path, out);
    for (i = 0; i < s_n_changed && strcmp(s_changed[i], path); i++) ;
    if (i < s_n_changed) {
        const char *added = s_changes[i].added;
        if (s_changes[i].full || !s_changes[i].lists++) return filter->base->list(filter->base->ctx, path, out);
        om_listing_reset(out);
        for (k = 0; k < s_changes[i].n_added; k++, added += strlen(added) + 1)
            om_listing_add(out, added + 1, added[0] == 'd');
        if (s_changes[i].has_box) om_listing_add(out, "BOX.TGA", 0);
        return 0;
    }
    if (is_under_any(path, s_changed, s_n_changed)) return filter->base->list(filter->base->ctx, path, out);
    for (i = 0; i < s_n_changed && (path_len ? strncmp(s_changed[i], path, path_len) || s_changed[i][path_len] != '/'
                                    : 0); i++) ;
    if (path_len && i == s_n_changed) return filter->base->list(filter->base->ctx, path, out);
    if (!path_len && filter->root) memcpy(out, filter->root, sizeof *out); else om_listing_reset(out);
    for (i = 0; i < s_n_changed; i++) {
        const char *rest = s_changed[i] + (path_len ? path_len + 1 : 0), *slash;
        char component[256];
        size_t component_len;
        if (path_len && (strncmp(s_changed[i], path, path_len) || s_changed[i][path_len] != '/')) continue;
        slash = strchr(rest, '/');
        component_len = slash ? (size_t)(slash - rest) : strlen(rest);
        if (component_len > 255) continue;
        memcpy(component, rest, component_len); component[component_len] = 0;
        for (k = 0; k < out->n && strcmp(out->buf + out->off[k], component); k++) ;
        if (k == out->n) om_listing_add(out, component, 1);
    }
    return 0;
}

/* an entry's or row's path inside a changed row: dropped when the row is scanned again in full, or when the name it
 * has in that row (its first component there) is gone from it; else kept as it is */
static int is_dropped(const char *path)
{
    uint32_t i, k;
    for (i = 0; i < s_n_gone; i++) if (is_under(path, s_gone[i])) return 1;
    for (i = 0; i < s_n_changed; i++) {
        size_t row_len = strlen(s_changed[i]), component_len;
        const char *rest, *slash, *removed = s_changes[i].removed;
        if (!is_under(path, s_changed[i])) continue;
        if (s_changes[i].full) return 1;
        if (!path[row_len]) continue; /* the row itself: kept (the scan's copy is the same row) */
        rest = path + row_len + 1;
        slash = strchr(rest, '/');
        component_len = slash ? (size_t)(slash - rest) : strlen(rest);
        for (k = 0; k < s_changes[i].n_removed; k++, removed += strlen(removed) + 1)
            if (strlen(removed + 1) == component_len && !memcmp(removed + 1, rest, component_len)) return 1;
    }
    return 0;
}

/* The index brought up to date: the new root names (root_changed) and the rows whose folders changed are scanned, the
 * rest kept. *from: the next new name (in name order) for another pass if one listing cannot hold all, 0: none */
static int update_pass(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int root_changed,
                       uint32_t *from,
                       uint32_t *out_len, int *changed)
{
    const om_libidx *old = &card->lib;
    uint8_t *keep = STAGE + KEEP_OFF, *known;
    om_listing *new_names = (om_listing *)(void *)(STAGE + NEW_NAMES_OFF);
    const char **names = (const char **)(void *)(STAGE + NEW_INDEX_OFF);
    uint32_t max_names = (uint32_t)((NEW_INDEX_END - NEW_INDEX_OFF) / (sizeof(char *) + 5u)), n, i, len = 0,
        new_len = 0;
    uint32_t first = *from, old_len = round_up_8(om_be32(bufs->lib + 0x38) + 4),
        new_cap = NEW_INDEX_END - NEW_INDEX_OFF;
    uint8_t *new_buf = STAGE + NEW_INDEX_OFF;        /* the new names' index */
    uint16_t *order = (uint16_t *)(void *)(names + max_names), *tmp = order + max_names;
    int32_t got;
    int root_box = -1, rc, same = 0;
    om_libidx new_index;
    scan_filter filter;
    om_scan_fs fs;
    known = (uint8_t *)(tmp + max_names);
    *from = 0;
    if (old_len < bufs->lib_cap && bufs->lib_cap - old_len > new_cap) { new_buf = bufs->lib + old_len;
                                                                      new_cap = bufs->lib_cap - old_len; }
    if (old->count + old->nfolders > KEEP_MAX) return root_changed ? SCAN_WHOLE_CARD : OM_OK;
    om_listing_reset(new_names);
    memset(keep, 1, old->count + old->nfolders);
    if (root_changed) {
        if ((got = read_root_names(card, bufs, names, order, tmp, max_names)) < 0) return SCAN_WHOLE_CARD;
        n = (uint32_t)got;
        root_box = 0;
        memset(known, 0, n);
        for (i = 0; i < old->count + old->nfolders; i++) { /* the stale index's entries and folders still on the card */
            const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                           : old->pool + om_be32(old->fold + 8 * (i - old->count));
            int r = i == old->count ? -2 : find_root_name(names, order, n, p);   /* the root folder is always kept */
            keep[i] = r != -1;
            if (r >= 0) known[r] = 1;
            else if (r == -1 && i < old->count) om_lu_last.removed++;
        }
        for (i = 0; i < n; i++) if (!strcmp(names[i], "BOX.TGA")) root_box = 1;
        for (i = first; i < n; i++) {                         /* the names the stale index does not know: scanned */
            const char *s = names[order[i]];
            if (known[order[i]]) continue;
            if (new_names->n >= OM_SCAN_MAXNAMES || new_names->used + strlen(s) + 1 > OM_SCAN_NAMEBUF) { *from = i;
                                                                      break; }
            if (om_listing_add(new_names, s, root_name_is_folder(s)) != 0 || new_names->overflow)
                return SCAN_WHOLE_CARD;
            om_lu_last.added++;
        }
    }
    if (first) s_n_changed = s_n_gone = 0;                         /* the first pass checked them */
    else check_rows(card, bufs, keep);
    /* every row listed as the index has it: nothing to do */
    if (!root_changed && !s_n_changed && !s_n_gone) return OM_OK;
    for (i = 0; i < old->count + old->nfolders; i++) {       /* rows changed or gone: scanned again, or dropped */
        const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                       : old->pool + om_be32(old->fold + 8 * (i - old->count));
        if (i != old->count && is_dropped(p)) keep[i] = 0;
    }
    memset(&filter, 0, sizeof filter);
    filter.base = om_satfs();
    filter.root = root_changed ? new_names : NULL;
    filter.on = 1;
    fs.ctx = &filter; fs.list = filtered_list; fs.sysid = sysid_noted; fs.progress = progress_passed;
    fs.cue_files = cue_files_passed;
    if (new_names->n || s_n_changed) {
        st(ctx, "LIBRARY.IDX: scanning the new games");
        rc = om_scan(&fs, card->db_rc ? NULL : &card->db, bufs->work, 0, new_buf, new_cap, &new_len, &card->scan);
        if (rc == OM_E_FULL) return root_changed ? SCAN_WHOLE_CARD : OM_OK;
        if (rc) return root_changed ? rc : OM_OK;
        if ((rc = om_libidx_open(&new_index, new_buf, new_len)) != OM_OK) return root_changed ? rc : OM_OK;
        read_useredit();
        apply_matches(&new_index);
        om_lu_last.scanned += new_index.count;
    }
    read_useredit();
    st(ctx, "LIBRARY.IDX: updating");
    rc = merge(card, bufs, old, keep, (new_names->n || s_n_changed) ? &new_index : NULL, filter.n_products, root_box,
               &len, &same);
    if (rc == OM_E_FULL) return root_changed ? SCAN_WHOLE_CARD : OM_OK;
    if (rc) return root_changed ? rc : OM_OK;
    *out_len = len;
    if (!same) *changed = 1;
    return OM_OK;
}

static int update_index(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int root_changed)
{
    uint32_t from = 0, len = 0, list_errors = 0, fp;
    int rc, changed = 0;
    for (;;) {
        memset(&card->scan, 0, sizeof card->scan);
        if ((rc = update_pass(card, bufs, st, ctx, root_changed, &from, &len, &changed)) != OM_OK) return rc;
        list_errors += card->scan.list_errors;
        if (!from) break;
        /* the root's names again: the scan used their room */
        if ((rc = om_satfs_root_fp(bufs->work, &fp)) < 0) return rc;
    }
    card->scan.list_errors = list_errors;
    if (!changed) return OM_OK;                              /* the same index after all: nothing written */
    om_lu_last.incremental = 1;
    om_lu_last.kept = card->lib.count - om_lu_last.scanned;
    card->lib_source = OM_LIB_UPDATED;
    save_index(card, bufs, st, ctx, len);
    return OM_OK;
}

static int whole_scan(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int has_user)
{
    uint32_t len;
    int rc, same, lost_nothing = 1;
    const char *lost;
    scan_filter filter;
    om_scan_fs fs;
    om_libidx scanned;
    if (has_user) lost_nothing = remember_index(&card->lib);
    card->lib_source = card->idx_rc ? OM_LIB_SCAN_MISSING : OM_LIB_SCAN_STALE;
    st(ctx, card->idx_rc ? "LIBRARY.IDX missing or bad: scanning card" : "LIBRARY.IDX stale: scanning card");
    memset(&filter, 0, sizeof filter);
    filter.base = om_satfs();
    fs.ctx = &filter; fs.list = filtered_list; fs.sysid = sysid_noted; fs.progress = progress_passed;
    fs.cue_files = cue_files_passed;
    memset(&card->lib, 0, sizeof card->lib); /* the scan writes over bufs->lib, which card->lib pointed into */
    rc = om_scan(&fs, card->db_rc ? NULL : &card->db, bufs->work, 0, bufs->lib, bufs->lib_cap, &len, &card->scan);
    if (rc == OM_E_FULL && !card->idx_rc) {
        /* A stale index still lists the card: kept, and named in the menu's status line. */
        card->lib_source = OM_LIB_IDX_KEPT;
        st(ctx, "Too big to rescan: stale LIBRARY.IDX");
        if ((rc = om_sd_read_all(OM_PATH_LIBIDX, bufs->lib, bufs->lib_cap, &len)) != 0)
            return rc;
        return om_libidx_open(&card->lib, bufs->lib, len);
    }
    if (rc || (rc = om_libidx_open(&scanned, bufs->lib, len)) != OM_OK)
        return rc;
    read_useredit();
    apply_matches(&scanned);
    card->lib = scanned;
    om_lu_last.scanned = scanned.count;
    /* the disc sets, as the card builders add them, and the stale index's titles; the list is shown either way, written
     * only when it loses nothing */
    if (merge(card, bufs, NULL, NULL, &scanned, filter.n_products, 0, &len, &same) != OM_OK) {
        card->lib = scanned;
        lost_nothing = 0;
    }
    /* maybe in what it left out */
    if ((card->scan.skipped_folders || card->scan.truncated) && a_title_is_gone(&card->lib)) lost_nothing = 0;
    if (has_user && (!lost_nothing || om_lu_last.user_full)) /* saved: titles or sets lost. The PC has the room */
        card->lib_source = OM_LIB_SCAN_PC;
    else if (has_user && (lost = game_that_lost(&card->lib), card->db_rc || card->scan.list_errors || s_user_unread ||
                          lost)) {
        card->lib_source = OM_LIB_SCAN_UNREAD;                  /* tried again at the next start-up */
        card->ue_unread = s_user_unread; /* named in the status line (card.c: the menu's own text,
                                                              * this image is gone by then) */
        card->unread = lost;
    } else if (lost_nothing)
        save_index(card, bufs, st, ctx, len);
    return OM_OK;
}

int om_libupd_run(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx)
{
    uint32_t len;
    int rc, has_user = 0;
    memset(&om_lu_last, 0, sizeof om_lu_last);
    s_user_read = s_user_unread = 0;
    s_n_known = s_titles_used = 0;
    if (!card->idx_rc && card->lib.fingerprint == card->card_fp) /* the index fits the card's root: its rows checked */
        return update_index(card, bufs, st, ctx, 0);
    if (card->idx_rc == OM_SD_NOFILE && om_sdw_read_file(OM_PATH_LIBIDX, bufs->lib, bufs->lib_cap, &len) == 0 &&
        om_libidx_open(&card->lib, bufs->lib, len) == OM_OK) {
        /* a save cut between its unlink and its rename: LIBRARY.IDX.NEW is the whole new file (sdwrite.h); renamed now */
        char from[sizeof OM_PATH_LIBIDX + 4];
        strcpy(from, OM_PATH_LIBIDX);
        strcat(from, ".NEW");
        om_yield();
        s_rename(from, OM_PATH_LIBIDX);
        om_lu_last.recovered = 1;
        card->idx_rc = OM_OK;
        if (card->lib.fingerprint == card->card_fp) {
            card->lib_source = OM_LIB_FROM_IDX;
            return update_index(card, bufs, st, ctx, 0);
        }
    }
    if (!card->idx_rc) {
        has_user = has_user_data(&card->lib);
        card->lib_source = OM_LIB_SCAN_STALE;
        if ((rc = update_index(card, bufs, st, ctx, 1)) != SCAN_WHOLE_CARD)
            return rc;
        om_lu_last.fallback = 1; /* card->lib: still the stale index, or with some of the new games */
    }
    return whole_scan(card, bufs, st, ctx, has_user);
}
