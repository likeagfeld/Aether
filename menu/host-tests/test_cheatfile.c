/* menu/host-tests/test_cheatfile.c -- menu/src/cheatfile.c's append (SPEC §5.15 version 2) under power cuts and card
 * faults, over fake_satiator.c: a cut after every mutating Satiator call of om_cf_put -- on a version 2 file with an
 * earlier entry, a 0.1 (version 1) file, a lone CHEATS.PAK.NEW, no file -- leaves the game's record as before or as
 * saved, never another game's changed, and the next save works; a failed check of CHEATS.PAK.NEW never puts an empty
 * file in front of it; a torn entry longer than the next save is cut away, and a clean save sends no truncate (the
 * review's cut sweep, made a gate). BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "cheatpak.h"
#include "cheatfile.h"
#include "om_fmt.h"
#include "cheats.h"

extern int fake_mut_n, fake_mut_cut, fake_truncates;
extern int fake_fail_op, fake_fail_skip, fake_fail_times, fake_fail_rc;
void fake_reboot(void);
static char root[] = "/tmp/omsat_cheatfile_XXXXXX";
static uint32_t arena32[OM_CF_SCRATCH / 4 + 4], stage32[OM_CP_STAGE / 4 + 4];
static om_ch_file base, x, y, z, g, other0, h2;

static void pth(char *p, const char *n) { snprintf(p, 600, "%s/aether/%s", root, n); }
static void put_named(const char *n, const uint8_t *d, uint32_t len)
{
    char p[600];
    FILE *f;
    pth(p, n);
    f = fopen(p, "wb");
    fwrite(d, 1, len, f);
    fclose(f);
}
static void rm(const char *n) { char p[600]; pth(p, n); unlink(p); }
static long fsize(const char *n) { char p[600]; struct stat st; pth(p, n); return stat(p, &st) ? -1L : (long)st.st_size; }
static int rd(const char *k, om_ch_file *o)
{   /* both readers, which must agree */
    int a = om_cheats_load(k, (uint8_t *)stage32, sizeof stage32, o);
    int b = om_cf_load(k, (uint8_t *)stage32, sizeof stage32, &h2);
    if (a != b || (a == 1 && memcmp(o, &h2, sizeof h2))) return -999;
    return a;
}
static void add(om_ch_file *r, const char *nm, uint32_t a)
{
    om_ch_cheat *c = &r->cheat[r->ncheats++];
    int i;
    memset(c->name, 0, sizeof c->name);
    strncpy(c->name, nm, OM_CH_MAX_NAME);
    c->flags = OM_CH_ON | OM_CH_USER;
    c->first = r->ncodes;
    c->count = 4;
    for (i = 0; i < 4; i++) {
        r->code[r->ncodes].addr = a + 2u * (uint32_t)i;
        r->code[r->ncodes].value = 1;
        r->code[r->ncodes].cmd = 1;
        r->ncodes++;
    }
}
static void bigify(om_ch_file *r, const char *tag)
{   /* past one 2,044 B chunk: the cut lands between chunks too */
    char nm[40];
    int i;
    for (i = 0; r->ncheats < 120; i++) {
        snprintf(nm, sizeof nm, "%s LONG CHEAT NAME %03d", tag, i);
        add(r, nm, 0x06070000u + 64u * (uint32_t)i);
    }
}

/* scen: 0 a version 2 base plus one earlier entry, 1 a version 1 file, 2 a lone CHEATS.PAK.NEW, 3 no file */
static int sweep(int scen, const uint8_t *fx, uint32_t nfx, const uint8_t *v1, uint32_t nv1, int big)
{
    int k, bad = 0;
    for (k = 1; k < 200; k++) {
        int r, a, okx, oky, oth, r2, a2, okz, prev = scen != 3, cutdone;
        rm("CHEATS.PAK"); rm("CHEATS.PAK.NEW"); fake_reboot(); fake_mut_cut = -1;
        if (scen == 0) put_named("CHEATS.PAK", fx, nfx);
        if (scen == 1) put_named("CHEATS.PAK", v1, nv1);
        if (scen == 2) put_named("CHEATS.PAK.NEW", fx, nfx);
        if (scen == 0) {
            x = base;
            add(&x, "PRIOR", 0x06060000u);
            if (big) bigify(&x, "X");
            CHECK_INT(om_cf_put("GS-9001", &x, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
        } else if (scen == 3)
            memset(&x, 0, sizeof x);
        else
            x = base;
        y = x;
        add(&y, "NEWONE", 0x06050000u);
        if (big) bigify(&y, "Y");
        fake_mut_n = 0;
        fake_mut_cut = k;
        r = om_cf_put("GS-9001", &y, (uint8_t *)arena32, sizeof arena32, NULL);
        cutdone = fake_mut_n < k;                       /* the save finished before the k-th mutation: done */
        fake_mut_cut = -1;
        fake_reboot();
        a = rd("GS-9001", &g);
        okx = prev ? (a == 1 && !memcmp(&g, &x, sizeof g)) : (a == 0 || a == OM_SDW_NOFILE);
        oky = a == 1 && !memcmp(&g, &y, sizeof g);
        oth = scen == 3 ? 1 : (rd("T-8113H", &g) == 1 && !memcmp(&g, &other0, sizeof g));
        z = oky ? y : x;
        add(&z, "THIRD", 0x06040000u);
        r2 = om_cf_put("GS-9001", &z, (uint8_t *)arena32, sizeof arena32, NULL);
        a2 = rd("GS-9001", &g);
        okz = r2 == OM_OK && a2 == 1 && !memcmp(&g, &z, sizeof g);
        if (!(okx || oky) || !oth || !okz) {
            printf("  scen %d big %d cut %d: rc %d, after %d (old %d new %d), other %d, next save %d read %d\n", scen, big,
                   k, r, a, okx, oky, oth, r2, a2);
            bad++;
        }
        if (cutdone) {
            printf("scen %d big %d: %d cut points, %d bad\n", scen, big, k - 1, bad);
            CHECK(k > 1);
            break;
        }
    }
    return bad;
}

int main(void)
{
    uint32_t nfx, nv1;
    char p[600];
    int s, big, rc;
    long n0;
    uint8_t *fx = th_load(FIX("tiny.cheats.pak"), &nfx), *v1 = th_load(FIX("tiny.cheats.v1.pak"), &nv1);
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root);
    mkdir(p, 0755);
    put_named("CHEATS.PAK", fx, nfx);
    CHECK_INT(rd("GS-9001", &base), 1);
    CHECK_INT(rd("T-8113H", &other0), 1);

    /* the cut sweep: no cut point loses the record or touches another game's, and the next save always works */
    for (big = 0; big < 2; big++)
        for (s = 0; s < 4; s++)
            CHECK_INT(sweep(s, fx, nfx, v1, nv1, big), 0);

    /* a clean save sends no truncate; a torn entry longer than the next save is cut away */
    rm("CHEATS.PAK"); rm("CHEATS.PAK.NEW"); fake_reboot();
    put_named("CHEATS.PAK", fx, nfx);
    x = base;
    bigify(&x, "T");
    fake_truncates = 0;
    CHECK_INT(om_cf_put("GS-9001", &x, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
    CHECK_INT(fake_truncates, 0);
    n0 = fsize("CHEATS.PAK");
    snprintf(p, sizeof p, "%s/aether/CHEATS.PAK", root);
    CHECK(truncate(p, (off_t)(n0 - 8)) == 0);                       /* the big entry torn */
    y = base;
    add(&y, "SHORT", 0x06030000u);
    CHECK_INT(om_cf_put("GS-9001", &y, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
    CHECK_INT(fake_truncates, 1);
    {
        uint32_t len = 0;
        static uint8_t rec[OM_CP_MAX_REC];
        CHECK_INT(om_cp_encode(&y, rec, sizeof rec, &len), OM_OK);
        CHECK_INT(fsize("CHEATS.PAK"), (long)(nfx + OM_CP_TAIL_HDR + len));   /* nothing of the torn entry left */
    }
    CHECK_INT(rd("GS-9001", &g), 1);
    CHECK_INT(memcmp(&g, &y, sizeof g), 0);

    /* only CHEATS.PAK.NEW, and its check fails once: the save fails, no empty CHEATS.PAK appears in front of it */
    rm("CHEATS.PAK"); rm("CHEATS.PAK.NEW"); fake_reboot();
    put_named("CHEATS.PAK.NEW", fx, nfx);
    y = base;
    y.cheat[1].flags ^= OM_CH_ON;
    fake_fail_op = 'T'; fake_fail_skip = 1; fake_fail_times = 1; fake_fail_rc = -3;
    rc = om_cf_put("GS-9001", &y, (uint8_t *)arena32, sizeof arena32, NULL);
    fake_fail_op = 0;
    CHECK(rc < 0);
    CHECK_INT(fsize("CHEATS.PAK"), -1L);
    CHECK_INT(rd("T-8113H", &g), 1);                                  /* the user's file still reads */
    CHECK_INT(om_cf_put("GS-9001", &y, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);   /* and saves after */
    CHECK_INT(rd("T-8113H", &g), 1);

    free(fx); free(v1);
    return th_done("test_cheatfile");
}
