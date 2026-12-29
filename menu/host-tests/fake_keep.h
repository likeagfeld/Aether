/* menu/host-tests/fake_keep.h -- fake_satiator.c's watch over the save files: what deletes or overwrites one without a
 * copy left on the card is counted. BSD-3-Clause. */
#ifndef FAKE_KEEP_H
#define FAKE_KEEP_H
/* a delete or an overwrite needs a copy of each record elsewhere on the card: the same data, or a later one */
int fake_r1_on, fake_r1_violations;
/* addonly: nothing deletes, overwrites or moves a save file, but Tidy (tidy_ok) one with an identical copy left */
int fake_addonly, fake_addonly_violations, fake_tidy_ok;

typedef struct { char name[12], comment[11]; uint8_t lang; uint32_t date, size; const uint8_t *data; } r1rec;

static uint8_t *r1_load(const char *p, long *n)
{
    FILE *f = fopen(p, "rb");
    uint8_t *b;
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    *n = ftell(f);
    fseek(f, 0, SEEK_SET);
    b = (uint8_t *)malloc((size_t)*n + 1);
    if (fread(b, 1, (size_t)*n, f) != (size_t)*n) { free(b); b = NULL; }
    fclose(f);
    return b;
}

static int r1_ext(const char *p, const char *e)
{
    size_t n = strlen(p);
    return n > 4 && p[n - 4] == '.' && (p[n - 3] | 32) == e[0] && (p[n - 2] | 32) == e[1] && (p[n - 1] | 32) == e[2];
}

/* the records of a file: a decodable .BUP (one), a whole .BKP (its count); -1 for neither */
static int r1_recs(const char *p, const uint8_t *b, long n, r1rec *out, int cap)
{
    om_bup_dir d;
    if (r1_ext(p, "bup")) {
        if (!b || om_bup_decode_hdr(b, (uint32_t)n, &d)) return -1;
        memcpy(out[0].name, d.name, 12); memcpy(out[0].comment, d.comment, 11); out[0].lang = d.language;
        out[0].date = d.date; out[0].size = d.datasize; out[0].data = b + 64;
        return 1;
    }
    if (r1_ext(p, "bkp") && b && n >= 64 && !memcmp(b, "OMSATBKP", 8)) {
        uint32_t cnt = ((uint32_t)b[10] << 8) | b[11], off = 64 + cnt * 32, k;
        int m = 0;
        for (k = 0; k < cnt && m < cap; k++) {
            if (off + 64 > (uint32_t)n || om_bup_decode_hdr(b + off, (uint32_t)n - off, &d)) return -1;   /* partial */
            memcpy(out[m].name, d.name, 12); memcpy(out[m].comment, d.comment, 11); out[m].lang = d.language;
            out[m].date = d.date; out[m].size = d.datasize; out[m].data = b + off + 64;
            m++;
            off += 64 + d.datasize + ((4 - (d.datasize & 3)) & 3);
        }
        return m;
    }
    return -1;
}

static unsigned r1_seq(const char *p)
{
    const char *b = strrchr(p, '/');
    unsigned v = 0;
    int k;
    b = b ? b + 1 : p;
    for (k = 0; k < 5 && b[k] >= '0' && b[k] <= '9'; k++) v = v * 10u + (unsigned)(b[k] - '0');
    return k == 5 ? v : 0;
}

static int r1_found;
static int r1_strict;
static void r1_walk(const char *dir, const char *self, const r1rec *r, int self_bkp, unsigned self_seq)
{
    DIR *d = opendir(dir);
    struct dirent *e;
    if (!d) return;
    while (!r1_found && (e = readdir(d))) {
        char p[1400];
        struct stat sb;
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        snprintf(p, sizeof p, "%s/%s", dir, e->d_name);
        if (stat(p, &sb)) continue;
        if (S_ISDIR(sb.st_mode)) { r1_walk(p, self, r, self_bkp, self_seq); continue; }
        if (!strcmp(p, self) || !(r1_ext(p, "bup") || r1_ext(p, "bkp"))) continue;
        {
            static r1rec c[600];
            long n = 0;
            uint8_t *b = r1_load(p, &n);
            int m = r1_recs(p, b, n, c, 600), k;
            int later_gen = self_bkp && r1_ext(p, "bkp") && r1_seq(p) > self_seq;
            for (k = 0; k < m && !r1_found; k++) {
                if (memcmp(c[k].name, r->name, 12) || memcmp(c[k].comment, r->comment, 11) || c[k].lang != r->lang) continue;
                if ((!r1_strict && (c[k].date > r->date || (later_gen && c[k].date == r->date))) ||
                    (c[k].date == r->date && c[k].size == r->size && !memcmp(c[k].data, r->data, r->size)))
                    r1_found = 1;
            }
            free(b);
        }
    }
    closedir(d);
}

static void r1_check(const char *p, const char *what)
{
    static r1rec recs[600];
    long n = 0;
    uint8_t *b;
    int m, k;
    const char *root = getenv("FAKE_SD_ROOT");
    if (!(r1_ext(p, "bup") || r1_ext(p, "bkp"))) return;
    if (fake_addonly && !(fake_tidy_ok && !strcmp(what, "unlink"))) {
        if (fake_addonly_violations++ < 8) printf("ADD-ONLY VIOLATION: %s %s\n", what, p);
        return;
    }
    if (!fake_r1_on && !fake_tidy_ok) return;
    b = r1_load(p, &n);
    m = r1_recs(p, b, n, recs, 600);
    r1_strict = fake_tidy_ok;
    if (fake_tidy_ok && m < 0 && r1_ext(p, "bup") && b && n >= 64) {      /* Tidy: a record file it cannot decode */
        if (fake_addonly_violations++ < 8) printf("TIDY VIOLATION: unlink of a non-record %s\n", p);
    }
    for (k = 0; k < m; k++) {
        r1_found = 0;
        r1_walk(root ? root : ".", p, &recs[k], r1_ext(p, "bkp"), r1_seq(p));
        if (!r1_found && fake_tidy_ok) {
            if (fake_addonly_violations++ < 8)
                printf("TIDY VIOLATION: unlink %s has no byte-identical copy of %.11s left\n", p, recs[k].name);
        } else if (!r1_found) {
            if (fake_r1_violations++ < 8)
                printf("R1 VIOLATION: %s %s drops the last card copy of %.11s (date %u, %u B)\n", what, p,
                       recs[k].name, recs[k].date, recs[k].size);
        }
    }
    free(b);
}
#endif
