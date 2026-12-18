/* menu/host-tests/test_cheatpak.c -- contract/SPEC.md §5.15 CHEATS.PAK: the pure reader/encoder over
 * the fixture and the repo's own CHEATS.PAK, then om_cheats_load through the real menu/app/sd.c over fake_satiator.c
 * (2 KB per call, 4-aligned buffers), with damaged, truncated and interrupted-replace files. BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "cheatpak.h"
#include "cheats.h"
#include "om_fmt.h"
#include "pergame.h"
#include "sd.h"
#include "satiator.h"

extern int fake_reads, fake_paths;
extern uint64_t fake_us;

static om_ch_file f;
static uint32_t stage32[OM_CP_STAGE / 4 + 1];
static uint8_t enc[OM_CP_MAX_REC];
static char root[] = "/tmp/omsat_cheatpak_XXXXXX";

static void put_file(const char *rel, const uint8_t *d, uint32_t n)
{
    char p[600];
    FILE *fp;
    snprintf(p, sizeof p, "%s/%s", root, rel);
    fp = fopen(p, "wb");
    fwrite(d, 1, n, fp);
    fclose(fp);
}

static void rm_file(const char *rel)
{
    char p[600];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    unlink(p);
}

static int load(const char *key)
{
    return om_cheats_load(key, (uint8_t *)stage32, sizeof stage32, &f);
}

static void check_fixture_pure(const uint8_t *d, uint32_t n)
{
    om_cp_hdr h;
    const uint8_t *r1, *r2, *r3;
    uint32_t off, len, off2, len2, m;
    uint8_t rows8[4][8];
    static const uint8_t want0[8] = {0x06, 0x0D, 0xBC, 0xB0, 0xFF, 0xFF, 0x01, 0x00};
    static const uint8_t want2[8] = {0x06, 0x01, 0x23, 0x45, 0x00, 0xFF, 0x03, 0x00};
    CHECK_INT(om_cp_header(d, &h), OM_OK);
    CHECK_INT(h.count, 3);
    CHECK_INT(h.data_off, 64 + 3 * OM_CP_ROW);
    CHECK_INT(h.data_end, n);
    CHECK_INT(om_crc32(0, d + 64, 3 * OM_CP_ROW), h.table_crc);
    r1 = om_cp_scan(d + 64, h.count, "GS-9001");
    r2 = om_cp_scan(d + 64, h.count, "T-8113H-50");
    r3 = om_cp_scan(d + 64, h.count, "T-8113H");
    CHECK(r1 && r2 && r3 && r3 != r2);
    CHECK(om_cp_scan(d + 64, h.count, "T-8113") == NULL);           /* a prefix is not a key */
    CHECK(om_cp_scan(d + 64, h.count, "ABCDEFGHIJKLMNOPQ") == NULL); /* 17 bytes: no key is that long */
    CHECK_INT(om_cp_row(&h, r1, &off, &len), OM_OK);
    CHECK_INT(om_cp_row(&h, r2, &off2, &len2), OM_OK);
    CHECK_INT(off, off2);                                             /* GS-9001 and T-8113H-50 share one record */
    CHECK_INT(om_cp_decode(d + off, len, &f), OM_OK);
    {   /* 2026-11-25: the Launch Options count -- label rows not counted; its CRC checked as decode checks it */
        uint32_t on = 9, nn = 9, k, won = 0, wn = 0;
        for (k = 0; k < f.ncheats; k++)
            if (!(f.cheat[k].flags & OM_CH_HEADER)) { wn++; won += (f.cheat[k].flags & OM_CH_ON) != 0; }
        CHECK_INT(om_cp_count(d + off, len, &on, &nn), OM_OK);
        CHECK_INT(nn, wn); CHECK_INT(on, won); CHECK_INT(nn, 3);
        uint8_t *b = th_dup(d, n);
        b[off + 30] ^= 1; CHECK_INT(om_cp_count(b + off, len, &on, &nn), OM_E_CRC);
        CHECK_INT(om_cp_count(d + off, len - 1, &on, &nn), OM_E_FIELD);
    }
    CHECK_INT(f.master_addr, 0x06000914u); CHECK_INT(f.master_value, 0xC305u);
    CHECK_INT(f.flags, OM_CP_G_MASTER | OM_CP_G_CWX); CHECK_INT(f.location, 0x06002800u); CHECK_INT(f.cache4, 39);
    CHECK_INT(f.ncheats, 4); CHECK_INT(f.ncodes, 4);
    CHECK_STR(f.cheat[0].name, "PLAYER 1"); CHECK_INT(f.cheat[0].flags, OM_CH_HEADER); CHECK_INT(f.cheat[0].count, 0);
    CHECK_STR(f.cheat[1].name, "UNLIMITED LIVES"); CHECK_INT(f.cheat[1].flags, 0);
    CHECK_INT(f.cheat[1].first, 0); CHECK_INT(f.cheat[1].count, 1);
    CHECK_STR(f.cheat[2].name, "MAX MONEY"); CHECK_INT(f.cheat[2].flags, OM_CH_ON);
    CHECK_INT(f.cheat[2].first, 1); CHECK_INT(f.cheat[2].count, 2);
    CHECK_STR(f.cheat[3].name, "MY CODE"); CHECK_INT(f.cheat[3].flags, OM_CH_ON | OM_CH_USER);
    CHECK_INT(f.code[0].addr, 0x060DBCAAu); CHECK_INT(f.code[0].value, 3); CHECK_INT(f.code[0].cmd, 1);
    CHECK_INT(f.code[3].addr, 0x06012345u); CHECK_INT(f.code[3].value, 0xFF); CHECK_INT(f.code[3].cmd, 3);
    m = om_ch_enabled_codes(&f, rows8, 4);                            /* MAX MONEY's two codes, then MY CODE's */
    CHECK_INT(m, 3);
    CHECK_INT(memcmp(rows8[0], want0, 8), 0);
    CHECK_INT(memcmp(rows8[2], want2, 8), 0);
    CHECK_INT(om_ch_enabled_codes(&f, rows8, 1), 1);                  /* cap respected */
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_OK);
    CHECK_INT(m, len);
    CHECK_INT(memcmp(enc, d + off, len), 0);                          /* encode(decode(record)) is the record */
    CHECK_INT(om_cp_encode(&f, enc, len - 4, &m), OM_E_FULL);
    f.cheat[0].flags |= OM_CH_ON;                                     /* a header row may not be on */
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_E_FIELD);
    f.cheat[0].flags = OM_CH_HEADER;
    f.cheat[1].name[0] = 0;                                           /* nor a cheat have no name */
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_E_FIELD);
    CHECK_INT(om_cp_row(&h, r3, &off, &len), OM_OK);
    CHECK_INT(om_cp_decode(d + off, len, &f), OM_OK);
    CHECK_INT(f.flags, 0); CHECK_INT(f.ncheats, 1); CHECK_STR(f.cheat[0].name, "INVINCIBLE");
    CHECK_INT(f.code[0].cmd, 0x0D);
}

static void check_pure_rejects(const uint8_t *d, uint32_t n)
{
    om_cp_hdr h;
    uint8_t *b = th_dup(d, n);
    uint32_t off = om_be32(d + 64 + 16), len = om_be32(d + 64 + 20);
    b[0] = 'X'; CHECK_INT(om_cp_header(b, &h), OM_E_MAGIC); b[0] = d[0];
    b[9] = 4; CHECK_INT(om_cp_header(b, &h), OM_E_VERSION); b[9] = 0; CHECK_INT(om_cp_header(b, &h), OM_E_VERSION);
    b[9] = d[9];                                                    /* 1, 2 and 3 read (0.2) */
    b[0x17] ^= 0x18; CHECK_INT(om_cp_header(b, &h), OM_E_TABLESIZE); b[0x17] = d[0x17];
    b[0x30] = 1; CHECK_INT(om_cp_header(b, &h), OM_E_RANGE); b[0x30] = 0;
    b[off + 30] ^= 1; CHECK_INT(om_cp_decode(b + off, len, &f), OM_E_CRC); b[off + 30] = d[off + 30];
    CHECK_INT(om_cp_decode(b + off, len - 4, &f), OM_E_CRC);          /* a record cut short */
    CHECK_INT(om_cp_decode(b + off, len - 1, &f), OM_E_FIELD);        /* not a multiple of 4 */
    CHECK_INT(om_cp_header(b, &h), OM_OK);
    om_put32(b + 64 + 16, off + 2);                                   /* unaligned record offset */
    CHECK_INT(om_cp_row(&h, b + 64, &off, &len), OM_E_RANGE);
    om_put32(b + 64 + 16, h.data_end);                                /* past the data */
    CHECK_INT(om_cp_row(&h, b + 64, &off, &len), OM_E_RANGE);
    free(b);
}

/* Every record of the repo's own CHEATS.PAK decodes in C and re-encodes to the same bytes: the C reader and
 * tools/omsat/cheatpak.py agree on the whole shipped file, not only on the fixture. */
static void check_repo_pak(void)
{
    uint32_t n, i, off, len, m, cheats = 0, bad = 0;
    uint8_t *d = th_load("../../tools/data/cheats/CHEATS.PAK", &n);
    om_cp_hdr h;
    CHECK(n <= OM_CP_MAX_FILE);
    CHECK_INT(om_cp_header(d, &h), OM_OK);
    CHECK_INT(h.data_end, n);
    CHECK_INT(om_crc32(0, d + 64, h.count * OM_CP_ROW), h.table_crc);
    CHECK(h.count >= 100);                                          /* 111 in 0.1, 500 in 0.2 */
    for (i = 0; i < h.count; i++) {
        if (om_cp_row(&h, d + 64 + i * OM_CP_ROW, &off, &len) || om_cp_decode(d + off, len, &f)
            || om_cp_encode(&f, enc, sizeof enc, &m) || m != len || memcmp(enc, d + off, len)) {
            bad++;
            continue;
        }
        cheats += f.ncheats;
    }
    CHECK_INT(bad, 0);
    printf("repo CHEATS.PAK: %u B, %u games, %u cheat rows, all decoded and re-encoded byte-exact\n", n, h.count,
           cheats);
    free(d);
}

/* 0.2 (SPEC §5.15 version 2): the tail fixture through om_cp_find, as the card readers walk it -- GS-9001's appended
 * record wins, T-8113H's len-0 entry removes it, T-1234G is new, the entry with a bad CRC ends the tail (so the later
 * T-1234G removal is never reached), and the next append goes where the bad entry starts */
static const uint8_t *s_mem;
static uint32_t s_memn, s_mem_reads;
static int memrd(void *ctx, uint32_t off, uint8_t *dst, uint32_t len)
{
    (void)ctx;
    s_mem_reads++;
    if (off > s_memn || len > s_memn - off) return OM_E_RANGE;
    memcpy(dst, s_mem + off, len);
    return OM_OK;
}
static void check_tail_fixture(void)
{
    static uint32_t st32[OM_CP_STAGE / 4];
    uint8_t *st = (uint8_t *)st32;
    uint32_t n, nb, on = 0, cnt = 0;
    uint8_t *d = th_load(FIX("tiny.cheats.tail.pak"), &n), *b = th_load(FIX("tiny.cheats.pak"), &nb);
    om_cp_hit h;
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "GS-9001", st, &h, 1), 1);
    CHECK_INT(h.version, OM_CP_VERSION);
    CHECK_INT(om_cp_decode(st, h.len, &f), OM_OK);
    CHECK_INT(f.ncheats, 5);
    CHECK_STR(f.cheat[4].name, "MY SECOND");
    CHECK_INT(f.cheat[1].flags & OM_CH_ON, OM_CH_ON);
    CHECK_INT(om_cp_find(memrd, 0, n, "T-8113H-50", st, &h, 1), 1);    /* shared GS-9001's base record: unchanged */
    CHECK_INT(om_cp_count(st, h.len, &on, &cnt), OM_OK);
    CHECK_INT(cnt, 3);
    CHECK_INT(om_cp_find(memrd, 0, n, "T-8113H", st, &h, 1), 0);       /* removed */
    CHECK_INT(om_cp_find(memrd, 0, n, "T-1234G", st, &h, 1), 1);       /* the removal after the bad entry: never read */
    CHECK_INT(om_cp_find(memrd, 0, n, "NOPE", st, &h, 1), 0);
    CHECK(h.end > nb && h.end < n);                                 /* the next append: over the bad entry */
    {   /* a lookup (not strict) reads only the key's own entries whole: the same answers, fewer bytes */
        uint32_t r0;
        s_mem_reads = 0;
        CHECK_INT(om_cp_find(memrd, 0, n, "GS-9001", st, &h, 0), 1);
        CHECK_INT(om_cp_decode(st, h.len, &f), OM_OK);
        CHECK_STR(f.cheat[4].name, "MY SECOND");
        r0 = s_mem_reads;
        CHECK_INT(om_cp_find(memrd, 0, n, "T-8113H", st, &h, 0), 0);
        /* a bad entry with more after it is never what the editors leave (the next append goes over it and cuts the
         * rest): a lookup, reading only the key's own entries whole, walks past another game's bad entry */
        CHECK_INT(om_cp_find(memrd, 0, n, "T-1234G", st, &h, 0), 0);
        CHECK(r0 > 0);
    }
    CHECK_INT(om_cp_find(memrd, 0, n, "NOPE", st, &h, 1), 0);
    CHECK(!memcmp(d + h.end, "OMCT", 4));
    /* the base alone (version 2, no tail): every key as the index has it, the next append right after the data */
    s_mem = b; s_memn = nb;
    CHECK_INT(om_cp_find(memrd, 0, nb, "T-8113H", st, &h, 1), 1);
    CHECK_INT(h.end, nb);
    /* the 0.1 file (version 1): the same records, and bytes after its data are never a tail */
    free(d);
    d = th_load(FIX("tiny.cheats.v1.pak"), &n);
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "GS-9001", st, &h, 1), 1);
    CHECK_INT(h.version, 1);
    free(d); free(b);
}

/* a version 3 file from before the kind byte (make_fixtures.py tiny.cheats.legacy.pak: 81022 as a card built on
 * 2026-11-28 has it, and that console's append ticking a variant). Only the PC readers take the legacy block (a card
 * update rewrites the file in the current layout); this console refuses both records -- never reads them as current
 * (a misread block would arm other codes) */
static void check_legacy_refused(void)
{
    static uint32_t st32[OM_CP_STAGE / 4];
    uint8_t *st = (uint8_t *)st32;
    uint32_t n, on = 0, cnt = 0, off, len;
    uint8_t *d = th_load(FIX("tiny.cheats.legacy.pak"), &n);
    om_cp_hdr hd;
    om_cp_hit h;
    CHECK_INT(om_cp_header(d, &hd), OM_OK);
    CHECK_INT(om_cp_row(&hd, d + 64, &off, &len), OM_OK);          /* the base record */
    CHECK_INT(om_cp_count(d + off, len, &on, &cnt), OM_E_FIELD);
    CHECK_INT(om_cp_decode(d + off, len, &f), OM_E_FIELD);
    CHECK_INT(om_cp_count(d + hd.data_end + OM_CP_TAIL_HDR, len, &on, &cnt), OM_E_FIELD);   /* the appended one */
    CHECK_INT(om_cp_decode(d + hd.data_end + OM_CP_TAIL_HDR, len, &f), OM_E_FIELD);
    /* a record that does not check ends the tail (as read_tail): the lookup gives the base, the next append goes over
     * the legacy entry -- a card update (the PC merge) is what carries such a file forward */
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "81022", st, &h, 1), 1);
    CHECK(h.len == len && !memcmp(st, d + off, len));
    CHECK_INT(h.end, hd.data_end);
    free(d);
}

/* version 3: the variant cheats' fixture (make_fixtures.py _tiny_cheats_var) -- decoded, chosen, labelled, armed,
 * re-encoded byte-exact; the same reader still reads a version 2 file; a bad pool is refused */
static void refix(uint8_t *r, uint32_t len) { om_put32(r, om_crc32(0, r + 4, len - 4)); }
static void check_var_fixture(void)
{
    static uint32_t st32[OM_CP_STAGE / 4], bad32[OM_CP_STAGE / 4];
    uint8_t *st = (uint8_t *)st32, *bad = (uint8_t *)bad32, out8[30][8];
    char lb[OM_CH_MAX_NAME + 1];
    uint32_t n, m, on = 0, cnt = 0, len, pool, data, i, p;
    uint8_t *d = th_load(FIX("tiny.cheats.var.pak"), &n);
    om_cp_hit h;
    om_ch_code k;
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "GS-9010", st, &h, 1), 1);
    CHECK_INT(h.version, 3);
    len = h.len;
    CHECK_INT(om_cp_count(st, len, &on, &cnt), OM_OK);
    CHECK_INT(cnt, 5);
    CHECK_INT(on, 3);                                               /* PLAYER 1 IS, INFINITE HP (ticked), MY CODE */
    CHECK_INT(om_cp_decode(st, len, &f), OM_OK);
    CHECK_INT(f.ncheats, 6);
    CHECK_STR(f.cheat[1].name, "PLAYER 1 IS");
    CHECK_INT(f.cheat[1].nvar, 3);
    CHECK_INT(f.cheat[1].flags, OM_CH_ON);                          /* the file's VAR bit is not a RAM flag */
    CHECK_INT(f.code[f.cheat[1].first].value, 0x0000);              /* the code table: the first variant's */
    CHECK_INT(om_ch_ticked(&f, 1, 0), 0);
    CHECK_INT(om_ch_ticked(&f, 1, 1), 1);
    CHECK_INT(om_ch_nticked(&f, 1), 1);
    CHECK_INT(om_ch_nticked(&f, 3), 2);
    CHECK_INT(om_ch_nticked(&f, 4), 0);
    CHECK_INT(f.cheat[4].flags & OM_CH_ON, 0);
    CHECK_INT(om_ch_label(&f, 1, 0, lb), 1);
    CHECK_STR(lb, "RYU");
    CHECK_INT(om_ch_label(&f, 1, 2, lb), 1);
    CHECK_STR(lb, "SAGAT");
    CHECK_INT(om_ch_label(&f, 3, 2, lb), 0);                        /* numbered: no label */
    CHECK_INT(f.cheat[2].nvar, 0);
    CHECK_INT(f.cheat[5].nvar, 0);
    CHECK_INT(om_ch_tick(&f, 5, 0, 1), OM_E_FIELD);                 /* the user's cheat: no variants */
    CHECK_INT(om_ch_tick(&f, 1, 3, 1), OM_E_FIELD);
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_OK);       /* as read: byte-exact */
    CHECK_INT(m, len);
    CHECK(!memcmp(enc, st, len));
    /* a variant's codes: the address's low half and the value; a whole address */
    k = om_ch_code_of(&f, 1, 2, 0);
    CHECK_INT(k.addr, 0x0604F626u);
    CHECK_INT(k.value, 0x0B00);
    k = om_ch_code_of(&f, 3, 2, 0);
    CHECK_INT(k.addr, 0x0601110Cu + 0xA8u);
    CHECK_INT(k.value, 0x03E5);
    k = om_ch_code_of(&f, 3, 2, 1);
    CHECK_INT(k.addr, 0x0601110Eu + 0xA8u);
    CHECK_INT(k.value, 0x03E7);
    k = om_ch_code_of(&f, 4, 1, 0);
    CHECK_INT(k.addr, 0x06210004u);
    CHECK_INT(k.cmd, 0x03);
    /* armed: every ticked variant's codes, in the cheats' order; none of an unticked one */
    CHECK_INT(om_ch_enabled_codes(&f, out8, 30), 6);                /* KEN 1, HP #2 2, HP #4 2, MY CODE 1 */
    CHECK_INT(om_be16(out8[0] + 4), 0x0100);
    CHECK_INT(om_be32(out8[1]), 0x0601110Cu + 0x54u);
    CHECK_INT(om_be32(out8[3]), 0x0601110Cu + 0xFCu);
    CHECK_INT(om_be32(out8[5]), 0x06012345u);
    /* ticking: two of PLAYER 1 IS; none of BANK -> on; untick all -> off; saved and read back */
    CHECK_INT(om_ch_tick(&f, 1, 2, 1), OM_OK);
    CHECK_INT(om_ch_tick(&f, 4, 1, 1), OM_OK);
    CHECK_INT(f.cheat[4].flags & OM_CH_ON, OM_CH_ON);
    CHECK_INT(om_ch_tick(&f, 3, 1, 0), OM_OK);
    CHECK_INT(om_ch_tick(&f, 3, 3, 0), OM_OK);
    CHECK_INT(f.cheat[3].flags & OM_CH_ON, 0);
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_OK);
    CHECK_INT(om_cp_decode(enc, m, &f), OM_OK);
    CHECK_INT(om_ch_nticked(&f, 1), 2);
    CHECK_INT(om_ch_ticked(&f, 1, 2), 1);
    CHECK_INT(om_ch_nticked(&f, 3), 0);
    CHECK_INT(om_ch_ticked(&f, 4, 1), 1);
    CHECK_INT(f.code[f.cheat[1].first].value, 0x0000);              /* the template never moves */
    f.cheat[4].flags &= (uint8_t)~OM_CH_ON;                         /* on must be "a variant ticked" */
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_E_FIELD);
    CHECK_INT(om_cp_decode(st, len, &f), OM_OK);
    /* bad records: refused by the decoder AND by the Launch Options count (one check; CRC fixed, so it decides) */
    for (p = OM_CP_REC_HDR, i = 0; i < st[11]; i++) p += 3u + st[p + 2];
    pool = p + 8u * om_be16(st + 16);                               /* the pool's u16 length */
    data = pool + 2u;
    CHECK_INT(om_be16(st + data), 3);                               /* RYU, KEN, SAGAT */
    p = data + 2u + 4u + 4u + 6u;                                   /* PLAYER 1 IS's block: nvar, a mask, the ticks */
    CHECK_INT(st[p], 3);
    CHECK_INT(st[p + 3], 0x02);                                     /* nvar, kind, a mask, the ticks */
#define BAD(stmt, why) do { memcpy(bad, st, len); stmt; refix(bad, len); \
        CHECK_INT(om_cp_decode(bad, len, &f), OM_E_FIELD); CHECK_INT(om_cp_count(bad, len, &on, &cnt), OM_E_FIELD); } while (0)
    BAD(bad[p + 3] = 0x0A, "a tick past the 3 variants");
    BAD(bad[p + 3] = 0x00, "nothing ticked, the row says on");
    BAD(bad[10] &= (uint8_t)~OM_CP_G_VAR, "a variant row without the pool");
    BAD(om_put16(bad + pool, (uint16_t)(om_be16(st + pool) + 1u)), "the pool's length past its bytes");
    BAD(om_put16(bad + data, 0), "no labels: RYU's index past them");
    BAD(om_put16(bad + pool - 8u * om_be16(st + 16) + 4u, 0x0100), "the code table not the first variant's");
    BAD(bad[p + 2] = 0x03, "a mask with both address bits");
#undef BAD
    /* T-0300G: 300 labels, the pool's u16 indices; 150 variants, the ticks' last byte */
    CHECK_INT(om_cp_find(memrd, 0, n, "T-0300G", st, &h, 1), 1);
    CHECK_INT(om_cp_decode(st, h.len, &f), OM_OK);
    CHECK_INT(f.nlabels, 300);
    CHECK_INT(om_ch_nticked(&f, 0), 2);
    CHECK_INT(om_ch_ticked(&f, 0, 149), 1);
    CHECK_INT(om_ch_code_of(&f, 0, 149, 0).value, 149);
    CHECK_INT(om_ch_label(&f, 0, 149, lb), 1);
    CHECK_STR(lb, "A149");
    CHECK_INT(om_ch_label(&f, 1, 0, lb), 1);
    CHECK_STR(lb, "B000");
    CHECK_INT(om_ch_tick(&f, 1, 77, 1), OM_OK);
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_OK);
    CHECK_INT(om_cp_decode(enc, m, &f), OM_OK);
    CHECK_INT(om_ch_ticked(&f, 1, 77), 1);
    CHECK_INT(om_ch_code_of(&f, 1, 77, 0).value, 77);
    free(d);
    /* the same records as a 0.2 version 2 file: still read */
    d = th_load(FIX("tiny.cheats.v2.pak"), &n);
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "GS-9001", st, &h, 1), 1);
    CHECK_INT(h.version, 2);
    CHECK_INT(om_cp_decode(st, h.len, &f), OM_OK);
    CHECK_INT(f.ncheats, 4);
    free(d);
}

/* amounts (the checklist's "x 50"): T-0050G's HAVE ITEMS (8-bit, 0x32 each; the 2nd ticked at the source's, the 5th
 * x 99) and MONEY (16-bit 0x63; the 1st x 10) -- read, written as code_of, stepped in value order, kept, refused bad */
static void check_amounts(void)
{
    static uint32_t st32[OM_CP_STAGE / 4], bad32[OM_CP_STAGE / 4];
    uint8_t *st = (uint8_t *)st32, *bad = (uint8_t *)bad32, out8[30][8];
    uint32_t n, m, len, on, cnt, a, p, i, kd;
    uint8_t *d = th_load(FIX("tiny.cheats.var.pak"), &n);
    om_cp_hit h;
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "T-0050G", st, &h, 1), 1);
    len = h.len;
    CHECK_INT(om_cp_decode(st, len, &f), OM_OK);
    CHECK_INT(om_ch_has_amounts(&f, 0), 1);
    CHECK_INT(om_ch_has_amounts(&f, 1), 1);
    CHECK_INT(om_ch_amount(&f, 0, 4), 4);
    CHECK_INT(om_ch_amount_value(&f, 0, 4), 99);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 0x32);              /* the source's own value */
    CHECK_INT(om_ch_amount_value(&f, 1, 0), 10);
    CHECK_INT(om_ch_code_of(&f, 0, 4, 0).addr, 0x0604A674u);     /* the address never changes */
    CHECK_INT(om_ch_code_of(&f, 0, 4, 0).value, 99);
    CHECK_INT(om_ch_enabled_codes(&f, out8, 30), 3);
    CHECK_INT(om_be16(out8[0] + 4), 0x32);
    CHECK_INT(om_be16(out8[1] + 4), 99);
    CHECK_INT(om_be16(out8[2] + 4), 10);
    for (a = 0; a < 6; a++) CHECK(om_ch_amount_value(&f, 0, a) <= 0xFFu);   /* an 8-bit code: within its width */
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_OK);       /* as read: byte-exact */
    CHECK_INT(m, len);
    CHECK(!memcmp(enc, st, len));
    /* the choices in order of the value they write, the source's (50) once: 1, 10, 50, 99 */
    CHECK_INT(om_ch_amount_step(&f, 0, 1, 1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 99);
    CHECK_INT(om_ch_amount_step(&f, 0, 1, 1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 1);                  /* wraps */
    CHECK_INT(om_ch_amount_step(&f, 0, 1, 1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 10);
    CHECK_INT(om_ch_amount_step(&f, 0, 1, 1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 0x32);
    CHECK_INT(om_ch_amount(&f, 0, 1), 0);                         /* 50 is the source's: shown as it, kept as 0 */
    CHECK_INT(om_ch_amount_step(&f, 0, 1, -1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 10);
    CHECK_INT(om_ch_amount_step(&f, 0, 4, -1), OM_OK);           /* the 5th: 99 -> 50 */
    CHECK_INT(om_cp_encode(&f, enc, sizeof enc, &m), OM_OK);
    CHECK_INT(om_cp_decode(enc, m, &f), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 10);
    CHECK_INT(om_ch_amount_value(&f, 0, 4), 0x32);
    CHECK_INT(om_ch_amount_step(&f, 0, 9, 1), OM_E_FIELD);
    /* a stored amount that writes the source's own value (50, a hidden choice): steps go on from the source's place */
    f.pool[f.cheat[0].voff + 4u] = (uint8_t)((f.pool[f.cheat[0].voff + 4u] & 0x0Fu) | (3u << 4));   /* variant 1: 50 */
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 50);
    CHECK_INT(om_ch_amount_step(&f, 0, 1, 1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 99);
    f.pool[f.cheat[0].voff + 4u] = (uint8_t)((f.pool[f.cheat[0].voff + 4u] & 0x0Fu) | (3u << 4));
    CHECK_INT(om_ch_amount_step(&f, 0, 1, -1), OM_OK);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 10);
    CHECK_INT(om_ch_code_of(&f, 0, 0, 1).addr, 0);                 /* no such code: nothing */
    CHECK_INT(om_ch_code_of(&f, 9, 0, 0).addr, 0);
    /* refused, by the decoder and the count: an amount past the choices; amounts on a cheat of another command */
    for (p = OM_CP_REC_HDR, i = 0; i < st[11]; i++) p += 3u + st[p + 2];
    p += 8u * om_be16(st + 16) + 2u;                               /* the pool */
    m = om_be16(st + p);
    p += 2u;
    for (i = 0; i < m; i++) p += 1u + st[p];                       /* past the labels: HAVE ITEMS' block */
    CHECK_INT(st[p], 6);
    CHECK_INT(st[p + 1], OM_CK_AMOUNTS);
    kd = p + 1u;
    a = p + 2u + 1u + 1u;                                          /* past nvar, kind, a mask, the ticks byte */
    memcpy(bad, st, len); bad[a] = 0x05; refix(bad, len);
    CHECK_INT(om_cp_decode(bad, len, &f), OM_E_FIELD);
    CHECK_INT(om_cp_count(bad, len, &on, &cnt), OM_E_FIELD);
    memcpy(bad, st, len); bad[kd] = 0x02; refix(bad, len);          /* an unknown kind bit */
    CHECK_INT(om_cp_decode(bad, len, &f), OM_E_FIELD);
    memcpy(bad, st, len);
    for (p = OM_CP_REC_HDR, i = 0; i < st[11]; i++) p += 3u + st[p + 2];
    bad[p + 6] = 0x00; refix(bad, len);                            /* HAVE ITEMS' code a one-shot: no amounts */
    CHECK_INT(om_cp_decode(bad, len, &f), OM_E_FIELD);
    CHECK_INT(om_cp_count(bad, len, &on, &cnt), OM_E_FIELD);
    free(d);
}

/* the tail walk stops at an entry whose CRC is good but whose record does not check, as cheatpak.py / CheatPak.cs
 * read_tail do: an entry after it is never read, and the next append goes there */
static void check_tail_bad_record(void)
{
    static uint32_t st32[OM_CP_STAGE / 4];
    uint8_t *st = (uint8_t *)st32, *d, *b, e[OM_CP_TAIL_HDR + 24];
    uint32_t nb, n, at;
    om_cp_hit h;
    b = th_load(FIX("tiny.cheats.pak"), &nb);
    d = (uint8_t *)malloc(nb + 2u * sizeof e);
    memcpy(d, b, nb);
    memset(e + OM_CP_TAIL_HDR, 0, 24);                              /* a 24-byte record: 0 cheats, but 1 code says */
    om_put16(e + OM_CP_TAIL_HDR + 16, 1);
    om_put32(e + OM_CP_TAIL_HDR, om_crc32(0, e + OM_CP_TAIL_HDR + 4, 20));
    om_cp_tail_hdr(e, "GS-9001", 24, om_crc32(0, e + OM_CP_TAIL_HDR, 24));
    memcpy(d + nb, e, sizeof e);
    at = nb + (uint32_t)sizeof e;
    memcpy(d + at, e, sizeof e);                                    /* (any entry after it: never reached) */
    n = at + (uint32_t)sizeof e;
    s_mem = d; s_memn = n;
    CHECK_INT(om_cp_find(memrd, 0, n, "GS-9001", st, &h, 1), 1);    /* the base's record still */
    CHECK_INT(h.end, nb);
    CHECK_INT(om_cp_find(memrd, 0, n, "GS-9001", st, &h, 0), 1);
    CHECK_INT(om_cp_decode(st, h.len, &f), OM_OK);
    CHECK_INT(f.ncheats, 4);
    free(d); free(b);
}

/* 0.2: which records run under JHL (the launch panel's "Needs CWX loader"): every one -- the JHL arm takes the BIOS
 * dispatcher's 0x06000914 and trapa #7 whatever the record's own master (chkai.h OM_CHK_JHL_*) */
static void check_jhl_ok(void)
{
    uint8_t rec[OM_CP_REC_HDR];
    memset(rec, 0, sizeof rec);
    om_put32(rec + 4, 0x06000914u);
    rec[10] = OM_CP_G_MASTER | OM_CP_G_CWX;
    CHECK_INT(om_cp_jhl_ok(rec), 1);
    om_put32(rec + 4, OM_CP_DISP_LO);
    CHECK_INT(om_cp_jhl_ok(rec), 1);
    om_put32(rec + 4, OM_CP_DISP_HI);
    CHECK_INT(om_cp_jhl_ok(rec), 1);
    om_put32(rec + 4, 0x06003DEEu);                                 /* Virtua Cop: in the game's code */
    CHECK_INT(om_cp_jhl_ok(rec), 1);
    rec[10] = 0;                                                    /* no master: the default one, in the dispatcher */
    CHECK_INT(om_cp_jhl_ok(rec), 1);
}

/* 0.2 (2026-11-30, user wording): Launch Options' notice before the launch, from the record's flags (stamped from
 * tools/data/cheats/jhl_fit.json and the sweep's vector-gone games) and the loader the launch resolves to */
static void check_notice(void)
{
    /* no flag: nothing, whatever the loader */
    CHECK_INT(om_cp_notice(0, 1, 1), OM_CPN_NONE);
    CHECK_INT(om_cp_notice(OM_CP_G_MASTER | OM_CP_G_CWX | OM_CP_G_LOCJHL, 1, 1), OM_CPN_NONE);
    /* World Series Baseball (81109, no room) / Saturn Bomberman (81070, vector-gone): under JHL only */
    CHECK_INT(om_cp_notice(OM_CP_G_JNOCH, 1, 1), OM_CPN_NEEDCWX);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOCH, 1, 0), OM_CPN_NEEDCWX);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOCH, 0, 1), OM_CPN_NONE);
    /* measured on no loader: "CHEATS NOT SUPPORTED FOR THIS GAME", whatever the loader (no game today) */
    CHECK_INT(om_cp_notice(OM_CP_G_JNOCH | OM_CP_G_NOCWX, 1, 1), OM_CPN_NOTSUP);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOCH | OM_CP_G_NOCWX, 0, 0), OM_CPN_NOTSUP);
    CHECK_INT(om_cp_notice(OM_CP_G_NOCWX, 0, 1), OM_CPN_NONE);    /* CWX alone fails: JHL arms them */
    /* a game with room for one under JHL: the in-game reset or the cheats -- a standing notice; cheats on turn it off */
    CHECK_INT(om_cp_notice(OM_CP_G_JONE, 1, 0), OM_CPN_ONE);
    CHECK_INT(om_cp_notice(OM_CP_G_JONE, 1, 1), OM_CPN_IGROFF);
    CHECK_INT(om_cp_notice(OM_CP_G_JONE, 0, 1), OM_CPN_NONE);
    /* Gungriffon (81046, IP 0x7C00): the in-game reset never fits under JHL, the cheats do -- "Off: JHL not supported"
     * with cheats on or off (never the cheats' notice); under CWX nothing */
    CHECK_INT(OM_CP_G_JNOIGR, OM_CP_G_JNOCH | OM_CP_G_JONE);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR, 1, 0), OM_CPN_NOIGR);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR, 1, 1), OM_CPN_NOIGR);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR | OM_CP_G_MASTER | OM_CP_G_CWX, 1, 1), OM_CPN_NOIGR);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR, 0, 1), OM_CPN_NONE);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR, 0, 0), OM_CPN_NONE);
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR | OM_CP_G_NOCWX, 1, 1), OM_CPN_NOIGR);   /* JHL arms its cheats */
    CHECK_INT(om_cp_notice(OM_CP_G_JNOIGR | OM_CP_G_NOCWX, 0, 1), OM_CPN_NONE);
    {
        uint8_t rec[OM_CP_REC_HDR] = { 0 };
        rec[10] = 0x43;
        CHECK_INT(om_cp_rec_flags(rec), 0x43);
    }
}

int main(void)
{
    char p[600];
    uint32_t n, rn, off = 0, len = 0;
    uint8_t *d = th_load(FIX("tiny.cheats.pak"), &n);
    uint8_t *real = th_load("../../tools/data/cheats/CHEATS.PAK", &rn), *b;
    int r;

    check_fixture_pure(d, n);
    check_pure_rejects(d, n);
    check_repo_pak();
    check_jhl_ok();
    check_notice();
    check_tail_fixture();
    check_var_fixture();
    check_legacy_refused();
    check_tail_bad_record();
    check_amounts();

    CHECK_INT(om_ch_want(1, OM_PG_DEFAULT), 1);
    CHECK_INT(om_ch_want(0, OM_PG_DEFAULT), 0);
    CHECK_INT(om_ch_want(0, OM_PG_ON), 1);
    CHECK_INT(om_ch_want(1, OM_PG_OFF), 0);

    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root);
    mkdir(p, 0755);

    CHECK_INT(load("GS-9001"), OM_SD_NOFILE);                         /* no file at all */
    put_file("aether/CHEATS.PAK", d, n);
    CHECK_INT(load("GS-9001"), 1);
    CHECK_STR(f.cheat[2].name, "MAX MONEY"); CHECK_INT(f.ncodes, 4);
    CHECK_INT(load("T-8113H"), 1);
    CHECK_STR(f.cheat[0].name, "INVINCIBLE");
    CHECK_INT(load("T-99999G"), 0);                                   /* a game with no cheats */
    CHECK_INT(om_cheats_load("GS-9001", (uint8_t *)stage32 + 2, sizeof stage32 - 4, &f), OM_E_FIELD);
    CHECK_INT(om_cheats_load("GS-9001", (uint8_t *)stage32, OM_CP_STAGE - 4, &f), OM_E_FIELD);

    /* damage: one byte of GS-9001's shared record -- that record is refused, the other game still loads */
    om_cp_row(&(om_cp_hdr){0, 64 + 3 * OM_CP_ROW, n, 0}, om_cp_scan(d + 64, 3, "GS-9001"), &off, &len);
    b = th_dup(d, n);
    b[off + len - 9] ^= 0x40;
    put_file("aether/CHEATS.PAK", b, n);
    CHECK_INT(load("GS-9001"), OM_E_CRC);
    CHECK_INT(load("T-8113H-50"), OM_E_CRC);
    CHECK_INT(load("T-8113H"), 1);
    /* damage in the index: every lookup is refused, even one whose row is intact */
    memcpy(b, d, n);
    b[64 + 2 * OM_CP_ROW + 3] ^= 1;
    put_file("aether/CHEATS.PAK", b, n);
    CHECK_INT(load("GS-9001"), OM_E_CRC);
    CHECK_INT(load("T-99999G"), OM_E_CRC);
    /* a bad header */
    memcpy(b, d, n);
    b[3] = 'X';
    put_file("aether/CHEATS.PAK", b, n);
    CHECK_INT(load("GS-9001"), OM_E_MAGIC);
    /* truncated: inside the index, inside a record, before the header ends */
    put_file("aether/CHEATS.PAK", d, 100);
    CHECK_INT(load("GS-9001"), OM_E_RANGE);                          /* 0.2: the size is known: refused up front */
    put_file("aether/CHEATS.PAK", d, off + len / 2);
    CHECK_INT(load("GS-9001"), OM_E_RANGE);
    CHECK_INT(load("T-99999G"), OM_E_RANGE);                         /* the base is cut: no lookup is trusted */
    put_file("aether/CHEATS.PAK", d, 40);
    CHECK(load("GS-9001") < 0);
    put_file("aether/CHEATS.PAK", d, 0);
    CHECK(load("GS-9001") < 0);
    free(b);
    b = 0;

    /* an interrupted replace (sdwrite.h): CHEATS.PAK gone, CHEATS.PAK.NEW is the latest file */
    rm_file("aether/CHEATS.PAK");
    put_file("aether/CHEATS.PAK.NEW", d, n);
    CHECK_INT(load("T-8113H"), 1);
    b = th_dup(d, n);
    b[3] = 'X';
    put_file("aether/CHEATS.PAK", b, n);                            /* both: CHEATS.PAK wins, even a bad one */
    CHECK_INT(load("T-8113H"), OM_E_MAGIC);
    free(b);
    put_file("aether/CHEATS.PAK", real, rn);
    rm_file("aether/CHEATS.PAK.NEW");

    /* the repo's file on the card: one lookup's cost, on fake_satiator's virtual clock (reads at the diag page's
     * 296 KB/s, other commands 1 ms each: a model, not a hardware measurement) */
    {
        char last[17] = {0};
        memcpy(last, real + 64 + (om_be32(real + 0x0C) - 1) * OM_CP_ROW, 16);   /* the last row: a full scan */
        fake_reads = fake_paths = 0;
        fake_us = 0;
        r = load(last);
    }
    printf("repo CHEATS.PAK lookup: rc %d, %d reads, %d path walks, %llu us (fake clock)\n", r, fake_reads, fake_paths,
           (unsigned long long)fake_us);
    CHECK_INT(r, 1);
    CHECK(fake_paths <= 2);                                          /* 0.2: its size (s_stat), then the open */
    CHECK(fake_reads <= 3 + (int)((rn - 64) / OM_CP_PIECE) + 2);
    free(real);
    free(d);
    return th_done("test_cheatpak");
}
