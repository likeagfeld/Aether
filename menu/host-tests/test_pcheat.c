/* menu/host-tests/test_pcheat.c -- the Cheats popup's file side (menu/pop/pcheat.c) and the card file under it
 * (menu/src/cheatfile.c, SPEC §5.15 version 2) over fake_satiator.c: one record opened through the index and the tail
 * (never the whole file), a toggle saved as one appended entry with every other game's record unchanged, the shipped
 * set plus 50 of the user's own cheats on one game, the file growing past 0.1's 114,688 B cap, a full record refused
 * with the editor's limit, a torn append ignored and overwritten by the next save, a 0.1 (version 1) file upgraded in
 * place, a lone CHEATS.PAK.NEW taken over, a file that does not read opened read only and never written, and no file
 * at all (a new record, a new file). The menu's reader (app/cheats.c) and the launcher's (cheatfile.c) agree on every
 * record. BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "cheatpak.h"
#include "cheatfile.h"
#include "om_fmt.h"
#include "cheats.h"
#include "pcheat.h"
#include "sd.h"

static char root[] = "/tmp/omsat_pcheat_XXXXXX";
static uint32_t arena32[OM_PC_ARENA / 4 + 4];
static uint32_t stage32[OM_CP_STAGE / 4 + 4];
static om_ch_file f, g, h2;
static om_pc pc;
static char msg[64];

static void path(char *p, size_t n, const char *name) { snprintf(p, n, "%s/aether/%s", root, name); }
static void put_named(const char *name, const uint8_t *d, uint32_t n)
{
    char p[600];
    FILE *fp;
    path(p, sizeof p, name);
    fp = fopen(p, "wb");
    fwrite(d, 1, n, fp);
    fclose(fp);
}
static void put_file(const uint8_t *d, uint32_t n) { put_named("CHEATS.PAK", d, n); }
static uint8_t *get_file(uint32_t *n)
{
    char p[600];
    FILE *fp;
    uint8_t *b;
    long k;
    path(p, sizeof p, "CHEATS.PAK");
    if (!(fp = fopen(p, "rb"))) { *n = 0; return NULL; }
    fseek(fp, 0, SEEK_END); k = ftell(fp); fseek(fp, 0, SEEK_SET);
    b = malloc((size_t)k + 1);
    *n = (uint32_t)fread(b, 1, (size_t)k, fp);
    fclose(fp);
    return b;
}
static void rm_named(const char *name) { char p[600]; path(p, sizeof p, name); unlink(p); }
static void cut_file(uint32_t n) { char p[600]; path(p, sizeof p, "CHEATS.PAK"); CHECK(truncate(p, (off_t)n) == 0); }

/* both card readers: the menu's (app/cheats.c, sd.c) and the launcher's (cheatfile.c); they must agree */
static int read_both(const char *key, om_ch_file *x)
{
    int a = om_cheats_load(key, (uint8_t *)stage32, sizeof stage32, x);
    int b = om_cf_load(key, (uint8_t *)stage32, sizeof stage32, &h2);
    CHECK_INT(a, b);
    if (a == 1) CHECK_INT(memcmp(x, &h2, sizeof h2), 0);
    return a;
}

static void user_cheat(om_ch_file *r, const char *name, uint32_t addr, uint16_t v)
{
    om_ch_cheat *c = &r->cheat[r->ncheats++];
    strncpy(c->name, name, OM_CH_MAX_NAME);
    c->flags = OM_CH_ON | OM_CH_USER;
    c->first = r->ncodes;
    c->count = 1;
    r->code[r->ncodes].addr = addr;
    r->code[r->ncodes].value = v;
    r->code[r->ncodes].cmd = 1;
    r->ncodes++;
}

/* a largest record: 128 cheats of 4 codes (every code), long names */
static void big_record(om_ch_file *r, uint32_t seed)
{
    uint32_t i, k = 0;
    memset(r, 0, sizeof *r);
    for (i = 0; i < OM_CH_MAX_CODES / 4u; i++) {
        om_ch_cheat *c = &r->cheat[r->ncheats++];
        snprintf(c->name, sizeof c->name, "CHEAT %03u OF A LONG NAME %u", i, seed % 1000u);
        c->first = (uint16_t)k;
        c->count = 4;
        for (; k < c->first + 4u; k++) {
            r->code[k].addr = 0x06010000u + 2u * (k + seed);
            r->code[k].value = (uint16_t)(k * 3u + seed);
            r->code[k].cmd = 1;
        }
    }
    r->ncodes = (uint16_t)k;
}

int main(void)
{
    uint32_t n0, n1, nr, i;
    uint8_t *fixture = th_load(FIX("tiny.cheats.pak"), &n0), *v1, *repo = th_load("../../tools/data/cheats/CHEATS.PAK", &nr);
    uint8_t *before, *after;
    char p[600], key[17];
    uint32_t nv1;

    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root);
    mkdir(p, 0755);
    CHECK(OM_PC_ARENA <= 262068u);                                /* the menu's lent card-scan work area */
    CHECK(OM_PC_ARENA < 40u * 1024u);                             /* 0.2: one record's room, not the whole file */

    /* one record, toggled and saved: one entry appended, the base and the other games' records the same */
    put_file(fixture, n0);
    CHECK_INT(om_pc_open(&pc, "GS-9001", &f, (uint8_t *)arena32, sizeof arena32), 0);
    CHECK_STR(f.cheat[2].name, "MAX MONEY");
    {
        uint16_t row = 0;
        uint32_t on1 = 0, n1c = 0;
        while (row < f.ncheats && (f.cheat[row].flags & OM_CH_HEADER)) row++;
        pc.ed.row = row;
        i = f.cheat[row].flags & OM_CH_ON;
        CHECK_INT(om_ced_key(&pc.ed, OM_CK_A), 0);                   /* A: on/off */
        CHECK(pc.ed.dirty);
        CHECK_INT(om_ced_key(&pc.ed, OM_CK_B), 1);                   /* B on the list: done */
        CHECK_INT(om_pc_save(&pc, NULL, msg, sizeof msg), 0);
        CHECK_STR(msg, "Saved");
        after = get_file(&n1);
        CHECK(n1 > n0 && !memcmp(after, fixture, n0));             /* the base untouched: an append */
        CHECK(!memcmp(after + n0, "OMCT", 4));
        free(after);
        CHECK_INT(read_both("GS-9001", &g), 1);
        CHECK_INT(g.cheat[row].flags & OM_CH_ON, i ^ OM_CH_ON);
        CHECK_INT(read_both("T-8113H-50", &g), 1);                   /* shared the record before: still the old one */
        CHECK_INT(g.cheat[row].flags & OM_CH_ON, i);
        CHECK_INT(read_both("T-8113H", &g), 1);
        CHECK_INT(om_cheats_count("GS-9001", (uint8_t *)arena32, sizeof arena32, &on1, &n1c), 1);
        CHECK_INT(n1c, 3);                                            /* the Launch Options count follows the tail */
    }

    /* the shipped set plus 50 of the user's own cheats on one game, one save each; the file grows past 114,688 B */
    put_file(repo, nr);
    CHECK_INT(read_both("81035", &g), 1);
    n1 = g.ncheats;
    for (i = 0; i < 50; i++) {
        char nm[32];
        CHECK_INT(om_pc_open(&pc, "81035", &f, (uint8_t *)arena32, sizeof arena32), 0);
        snprintf(nm, sizeof nm, "MY CHEAT %02u", i);
        user_cheat(&f, nm, 0x06070000u + 2u * i, (uint16_t)i);
        pc.ed.dirty = 1;
        CHECK_INT(om_pc_save(&pc, NULL, msg, sizeof msg), 0);
    }
    CHECK_INT(read_both("81035", &g), 1);
    CHECK_INT(g.ncheats, n1 + 50u);
    CHECK_STR(g.cheat[g.ncheats - 1].name, "MY CHEAT 49");
    for (i = 0; i < 12; i++) {                                     /* 12 more games with the largest record */
        snprintf(key, sizeof key, "T-%05uG", i);
        big_record(&f, i);
        CHECK_INT(om_cf_put(key, &f, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
    }
    after = get_file(&n1);
    CHECK(n1 > 0x1C000u);                                          /* past 0.1's cap */
    free(after);
    CHECK_INT(read_both("T-00007G", &g), 1);
    big_record(&f, 7);
    CHECK_INT(memcmp(f.cheat, g.cheat, sizeof f.cheat), 0);
    CHECK_INT(read_both("81035", &g), 1);
    CHECK_STR(g.cheat[g.ncheats - 1].name, "MY CHEAT 49");
    CHECK_INT(read_both("MK81035-50", &g), 1);                     /* a game nobody touched: the base's record */
    /* a full record: the editor says so (its message names the limit, lcheat.c / pdraw.c) */
    big_record(&f, 3);
    om_ced_open(&pc.ed, &f, 0);
    CHECK_INT(om_ced_key(&pc.ed, OM_CK_X), 0);
    CHECK_INT(pc.ed.msg, OM_CEM_FILEFULL);

    /* a torn append (the power cut mid-write): ignored, the record before it read, the next save goes over it */
    put_file(fixture, n0);
    CHECK_INT(read_both("GS-9001", &g), 1);
    f = g;
    user_cheat(&f, "TORN", 0x06071000u, 7);
    CHECK_INT(om_cf_put("GS-9001", &f, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
    after = get_file(&n1);
    free(after);
    cut_file(n1 - 6u);
    CHECK_INT(read_both("GS-9001", &f), 1);
    CHECK_INT(memcmp(&f, &g, sizeof f), 0);                         /* the base's record again */
    user_cheat(&f, "AFTER", 0x06071004u, 8);
    CHECK_INT(om_cf_put("GS-9001", &f, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
    CHECK_INT(read_both("GS-9001", &g), 1);
    CHECK_STR(g.cheat[g.ncheats - 1].name, "AFTER");
    after = get_file(&n1);
    {
        om_ch_file tmp;
        uint32_t len = 0;
        static uint8_t rec[OM_CP_MAX_REC];
        CHECK_INT(om_cp_encode(&g, rec, sizeof rec, &len), OM_OK);
        CHECK_INT(n1, n0 + OM_CP_TAIL_HDR + len);                    /* the torn bytes are gone */
        (void)tmp;
    }
    free(after);

    /* a 0.1 card's file (version 1): it reads; a save makes it the current version and keeps every record */
    v1 = th_load(FIX("tiny.cheats.v1.pak"), &nv1);
    CHECK_INT(om_be16(v1 + 8), 1);
    put_file(v1, nv1);
    CHECK_INT(read_both("T-8113H", &g), 1);
    CHECK_INT(om_pc_open(&pc, "T-8113H", &f, (uint8_t *)arena32, sizeof arena32), 0);
    user_cheat(&f, "MINE", 0x06072000u, 1);
    pc.ed.dirty = 1;
    CHECK_INT(om_pc_save(&pc, NULL, msg, sizeof msg), 0);
    after = get_file(&n1);
    CHECK_INT(om_be16(after + 8), OM_CP_VERSION);
    CHECK(!memcmp(after + 10, v1 + 10, nv1 - 10));                 /* the base is byte for byte the 0.1 one */
    free(after);
    CHECK_INT(read_both("T-8113H", &g), 1);
    CHECK_STR(g.cheat[g.ncheats - 1].name, "MINE");
    CHECK_INT(read_both("GS-9001", &g), 1);
    CHECK_STR(g.cheat[3].name, "MY CODE");

    /* only CHEATS.PAK.NEW (an interrupted card write): read, and taken over by the next save */
    rm_named("CHEATS.PAK");
    put_named("CHEATS.PAK.NEW", fixture, n0);
    CHECK_INT(read_both("GS-9001", &g), 1);
    CHECK_INT(om_pc_open(&pc, "GS-9001", &f, (uint8_t *)arena32, sizeof arena32), 0);
    f.cheat[1].flags ^= OM_CH_ON;
    pc.ed.dirty = 1;
    CHECK_INT(om_pc_save(&pc, NULL, msg, sizeof msg), 0);
    path(p, sizeof p, "CHEATS.PAK.NEW");
    CHECK(access(p, F_OK) != 0);
    CHECK_INT(read_both("GS-9001", &g), 1);
    CHECK_INT(g.cheat[1].flags, f.cheat[1].flags);

    /* a file that does not read: read only, nothing written */
    put_file(fixture, 100);
    CHECK_INT(om_pc_open(&pc, "GS-9001", &f, (uint8_t *)arena32, sizeof arena32), 2);
    CHECK(pc.ed.ro);
    CHECK_INT(f.ncheats, 0);
    pc.ed.dirty = 1;
    before = get_file(&n0);
    CHECK(om_pc_save(&pc, NULL, msg, sizeof msg) < 0);
    after = get_file(&n1);
    CHECK_INT(n1, 100);
    CHECK_INT(memcmp(before, after, 100), 0);
    free(before); free(after);
    /* no key: read only */
    put_file(fixture, 100);
    CHECK_INT(om_pc_open(&pc, "", &f, (uint8_t *)arena32, sizeof arena32), 2);

    /* no file: a new record, a new file */
    rm_named("CHEATS.PAK");
    CHECK_INT(om_pc_open(&pc, "GS-9001", &f, (uint8_t *)arena32, sizeof arena32), 1);
    CHECK_INT(f.ncheats, 0);
    user_cheat(&f, "MY CHEAT", 0x06020000u, 0x1234);
    pc.ed.dirty = 1;
    CHECK_INT(om_pc_save(&pc, NULL, msg, sizeof msg), 0);
    CHECK_INT(om_pc_open(&pc, "GS-9001", &g, (uint8_t *)arena32, sizeof arena32), 0);
    CHECK_STR(g.cheat[0].name, "MY CHEAT");
    CHECK_INT(g.code[0].value, 0x1234);
    /* the game's last cheat deleted: an entry of length 0, no record */
    memset(&f, 0, sizeof f);
    CHECK_INT(om_cf_put("GS-9001", &f, (uint8_t *)arena32, sizeof arena32, NULL), OM_OK);
    CHECK_INT(read_both("GS-9001", &g), 0);

    free(fixture); free(v1); free(repo);
    printf("test_pcheat: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
