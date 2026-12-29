/* menu/host-tests/test_gamesdb.c -- GAMES.DB format version 2: the fixture, a file built here from the
 * spec, and every refusal (a v1 file, a truncated file, bad sizes and offsets) without an overrun. BSD-3-Clause. */
#include "th.h"
#include "gamesdb.h"
#include "libsort.h"
#include "title.h"

/* a v2 file (recsz 44; 64 with version 1 builds a v1-shaped file): 3 records A-1000 < B-1000 <
 * C-1000, genres {"Racing", "Shooter"}, one alias X-1000 -> B-1000 */
#define NREC 3u
static const char k_pool[] = "\0SEGA\0Panzer Dragoon\0Analog pad only\0Year Only";
static const char k_genres[] = "\0\x02Racing\0Shooter";          /* u16 count 2, then the names */

static uint32_t build(uint8_t *f, uint16_t version, uint32_t recsz)
{
    uint32_t t = 64, i, g, a, p;
    memset(f, 0, 1024);
    memcpy(f, "OMSATGDB", 8);
    om_put16(f + 8, version); om_put16(f + 10, 64);
    om_put32(f + 0x0C, NREC); om_put32(f + 0x10, t); om_put32(f + 0x14, NREC * recsz);
    for (i = 0; i < NREC; i++) {
        uint8_t *r = f + t + recsz * i;
        r[0] = (uint8_t)('A' + i); memcpy(r + 1, "-1000", 5);
        r[0x22] = 0xFF;
    }
    {   /* record 1 (B-1000): every field set */
        uint8_t *r = f + t + recsz;
        om_put32(r + 0x10, 6); om_put32(r + 0x14, 1); om_put32(r + 0x18, 19950722u); om_put32(r + 0x1C, 21);
        om_put16(r + 0x20, 0x0013); r[0x22] = 1; r[0x23] = 0x05; r[0x24] = 2;
        r[0x25] = OM_LH_CWX; r[0x26] = OM_CF_STICK | OM_CF_NOIGR; r[0x27] = 0x01; r[0x28] = OM_GU_TITLE;
    }
    {   /* record 2 (C-1000): year-only (v1's year folded in as year * 10000), title "Year Only" */
        uint8_t *r = f + t + 2 * recsz;
        om_put32(r + 0x10, 37); om_put32(r + 0x18, 19970000u);
    }
    g = t + NREC * recsz;
    memcpy(f + g, k_genres, sizeof k_genres);                    /* includes the final NUL */
    a = g + sizeof k_genres;
    memcpy(f + a, "X-1000", 6); memcpy(f + a + 16, "B-1000", 6);
    p = a + 32;
    memcpy(f + p, k_pool, sizeof k_pool);
    om_put32(f + 0x18, p); om_put32(f + 0x1C, sizeof k_pool);
    om_put32(f + 0x20, 20261203u);
    om_put32(f + 0x28, g); om_put32(f + 0x2C, sizeof k_genres);
    om_put32(f + 0x30, a); om_put32(f + 0x34, 32);
    om_put32(f + 0x38, p); om_put32(f + 0x3C, sizeof k_pool);
    om_put32(f + 0x24, om_crc32(0, f + t, NREC * recsz));
    return p + sizeof k_pool;
}

static void recrc(uint8_t *f) { om_put32(f + 0x24, om_crc32(0, f + 64, om_be32(f + 0x14))); }

int main(void)
{
    uint32_t n, len, i, rec;
    uint8_t *f = th_load(FIX("tiny.games.db"), &n), *m;
    uint8_t v2[1024];
    om_gamesdb db;
    om_game g;
    om_compat c;
    char canon[17];
    /* the contract fixture (the Python writer's, v2) */
    CHECK_INT(om_gamesdb_open(&db, f, n), OM_OK);
    CHECK_INT(db.count, 4);
    CHECK_INT(om_gamesdb_find(&db, "GS-9001", &g), 1);
    CHECK_STR(g.title_en, "Daytona USA");
    CHECK_STR(g.maker, "SEGA");
    CHECK_INT(g.region, 15); CHECK_INT(g.players, 1); CHECK_INT(g.periph, 19);
    CHECK_INT(g.date, 19950401u);
    CHECK_STR(om_gamesdb_genre(&db, g.genre), "Racing");
    CHECK_INT(om_gamesdb_find(&db, "GS-7103", &g), 1);
    CHECK_STR(om_gamesdb_genre(&db, g.genre), "Fighting 3D");
    CHECK_STR(g.maker, "");
    CHECK_INT(om_gamesdb_find(&db, "T-4507G", &g), 1);
    CHECK_INT(om_gamesdb_find(&db, "XX-0000", &g), 0);
    CHECK(om_gamesdb_genre(&db, 0xFF) == NULL);
    CHECK(om_gamesdb_genre(&db, 4) == NULL);
    CHECK_INT(om_gamesdb_alias(&db, "610-6342", canon), 1);
    CHECK_STR(canon, "GS-7103");
    CHECK_INT(om_gamesdb_alias(&db, "GS-7103", canon), 0);
    om_gamesdb_at(&db, 0, &g);
    CHECK_STR(g.key, "GS-7103");                                         /* table is sorted by key */
    CHECK_INT(om_gdb_compat(&db, 1, 0x04, &c), 1);                       /* GS-9001: JHL, flags 3, U only */
    CHECK_INT(c.hint, OM_LH_JHL); CHECK_INT(c.flags, 3);
    CHECK_STR(c.note, "JHL loader required");
    CHECK_INT(om_gdb_compat(&db, 1, 0x01, &c), 0);                       /* region mask U only, a J disc */
    CHECK_INT(om_gdb_compat(&db, 3, 0x1F, &c), 0);                       /* T-8113H: no compat row at all */
    free(f);

    /* a v2 file built here: every field at its offset */
    len = build(v2, 2, 44);
    m = th_dup(v2, len);                                                 /* exactly the file's length */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_OK);
    CHECK_INT(db.count, 3); CHECK_INT(db.ngenre, 2); CHECK_INT(db.nalias, 1);
    for (i = 0; i < 3; i++) {                                            /* the binary search finds every key */
        char k[8] = "A-1000";
        k[0] = (char)('A' + i);
        CHECK_INT(om_gamesdb_rec(&db, k, &rec), 1); CHECK_INT(rec, i);
    }
    CHECK_INT(om_gamesdb_rec(&db, "A-0999", &rec), 0);
    CHECK_INT(om_gamesdb_rec(&db, "B-10000", &rec), 0);
    CHECK_INT(om_gamesdb_rec(&db, "D-1000", &rec), 0);
    CHECK_INT(om_gamesdb_find(&db, "B-1000", &g), 1);
    CHECK_STR(g.key, "B-1000");
    CHECK_STR(g.title_en, "Panzer Dragoon"); CHECK_STR(g.maker, "SEGA");
    CHECK_INT(g.date, 19950722u); CHECK_INT(om_game_year(&g), 1995);
    CHECK_INT(g.periph, 0x13); CHECK_STR(om_gamesdb_genre(&db, g.genre), "Shooter");
    CHECK_INT(g.region, 0x05); CHECK_INT(g.players, 2); CHECK_INT(g.user, OM_GU_TITLE);
    CHECK_INT(om_gdb_compat(&db, 1, 0x01, &c), 1);
    CHECK_INT(c.hint, OM_LH_CWX); CHECK_INT(c.flags, OM_CF_STICK | OM_CF_NOIGR); CHECK_INT(c.regions, 0x01);
    CHECK_STR(c.note, "Analog pad only");
    CHECK_INT(om_gdb_compat(&db, 1, 0x04, &c), 0);                       /* the mask is J only */
    CHECK_INT(om_gdb_compat(&db, 0, 0x1F, &c), 0);                       /* A-1000: no compat data */
    CHECK_INT(om_gamesdb_alias(&db, "X-1000", canon), 1); CHECK_STR(canon, "B-1000");
    CHECK_INT(om_gamesdb_find(&db, "A-1000", &g), 1);                    /* an empty record: pool offset 0 = "" */
    CHECK_STR(g.title_en, ""); CHECK_STR(g.maker, ""); CHECK(om_gamesdb_genre(&db, g.genre) == NULL);
    CHECK_INT(g.user, 0); CHECK_INT(om_game_year(&g), 0);
    {   /* a year-only record (date MMDD 0000): the year sorts, and the details card shows the year alone */
        om_lib_entry e;
        char d[3][23];
        memset(&e, 0, sizeof e);
        CHECK_INT(om_gamesdb_find(&db, "C-1000", &g), 1);
        CHECK_STR(g.title_en, "Year Only");
        CHECK_INT(om_game_year(&g), 1997);
        om_details(&e, &g, NULL, NULL, d);
        CHECK_STR(d[2], "Disc 1/1  1997");
        g.date = 19970611u;
        om_details(&e, &g, NULL, NULL, d);
        CHECK_STR(d[2], "Disc 1/1  1997-06-11");
    }
    free(m);

    /* refusals: never parsed, never overrun (each buffer is exactly the file's length, under UBSan) */
    len = build(v2, 1, 64);                                              /* a v1 file (64-byte records) */
    m = th_dup(v2, len);
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_VERSION); free(m);
    len = build(v2, 1, 44);                                              /* v1 in the header over a v2 body */
    m = th_dup(v2, len);
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_VERSION); free(m);
    len = build(v2, 3, 44);
    m = th_dup(v2, len);
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_VERSION); free(m);
    len = build(v2, 2, 44);
    for (i = 1; i < len; i++) {                                          /* truncated at every length */
        m = th_dup(v2, i);
        CHECK(om_gamesdb_open(&db, m, i) != OM_OK);
        free(m);
    }
    m = th_dup(v2, len); om_put32(m + 0x14, 3 * 64);                     /* table size not count x 44 */
    CHECK(om_gamesdb_open(&db, m, len) != OM_OK); free(m);
    m = th_dup(v2, len); om_put32(m + 0x0C, 4);                          /* count 4, a 3-record table */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_TABLESIZE); free(m);
    m = th_dup(v2, len); m[64 + 44 + 0x22] = 2; recrc(m);               /* genre id 2 >= 2 genres */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_FIELD); free(m);
    for (i = 0x10; i < 0x20; i += 4) {                                   /* title, maker, note at the pool's end */
        if (i == 0x18) continue;
        m = th_dup(v2, len); om_put32(m + 64 + 44 + i, (uint32_t)sizeof k_pool); recrc(m);
        CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_FIELD); free(m);
    }
    m = th_dup(v2, len); om_put32(m + 64 + 44 + 0x18, 0xFFFFFFFFu); recrc(m);   /* a date is not an offset */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_OK); free(m);
    m = th_dup(v2, len); memcpy(m + 64 + 44, m + 64, 16); recrc(m);     /* a duplicate key */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_FIELD); free(m);
    m = th_dup(v2, len); m[len - 1] = 'x';                               /* pool not NUL-terminated */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_FIELD); free(m);
    m = th_dup(v2, len); om_put32(m + 0x10, 66); om_put32(m + 0x14, 0); om_put32(m + 0x0C, 0); recrc(m);
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_RANGE); free(m);       /* a table not at 64: unaligned records */
    m = th_dup(v2, len); m[64] ^= 1;                                     /* table CRC */
    CHECK_INT(om_gamesdb_open(&db, m, len), OM_E_CRC); free(m);
    {   /* count x 44 overflow: 44 * 1073741826 wraps mod 2^32 to 88, a CRC-valid 2-record table (artpak.c's fix) */
        uint8_t ov[155] = { 0 };
        memcpy(ov, "OMSATGDB", 8);
        om_put16(ov + 0x08, 2); om_put16(ov + 0x0A, 64);
        om_put32(ov + 0x0C, 1073741826u);
        om_put32(ov + 0x10, 67); om_put32(ov + 0x14, 88);
        om_put32(ov + 0x28, 64); om_put32(ov + 0x2C, 2);
        om_put32(ov + 0x30, 66); om_put32(ov + 0x34, 0);
        om_put32(ov + 0x38, 66); om_put32(ov + 0x3C, 1);
        memset(ov + 67, 0x01, 16); ov[67 + 0x22] = 0xFF;
        memset(ov + 111, 0x02, 16); ov[111 + 0x22] = 0xFF;
        om_put32(ov + 0x24, om_crc32(0, ov + 67, 88));
        CHECK_INT((uint32_t)(44u * 1073741826u), 88u);
        CHECK_INT(om_gamesdb_open(&db, ov, sizeof ov), OM_E_TABLESIZE);
    }
    return th_done("test_gamesdb");
}
