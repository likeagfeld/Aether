/* menu/host-tests/test_ponbake.c -- the Aether Online popup's folder art (menu/pop/pon.c, DIAG.BIN) over a model ART.PAK
 * and VDP1 VRAM: a bucket whose ART.PAK row is one of the shipped logos (hero alone, 160 x 160, blob CRC the bake's:
 * pontiles.h) is drawn from the baked tile at open, with no card read; anything else (another CRC, other flags, a tall
 * hero, a user's own logo) is read a sector a frame as before. The baked tile equals what the read path makes of the
 * same hero, dimmed (a folder with no games) and not. The heroes and tiles come from tools/omsat/pontiles.py
 * (ponheroes.inc, generated from the shipped PNGs; test_pontiles.py checks them against Pillow). BSD-3-Clause. */
#include "th.h"
#include "artpak.h"
#include "pdraw.h"
#include "pontiles.h"
#include "ponheroes.inc"

int om_pon_open(const om_pop_req *r, char *why, uint32_t why_cap);
uint32_t om_pon_key(uint16_t press, uint16_t rep);
void om_pon_draw(uint16_t vis, uint32_t frame);
void om_pon_close(void);

#define BG 0x2945u                                   /* the panel's colour (om_pd_online_open's o->bg) */
#define SEC 2048u
static uint16_t s_vram[OM_PO_NT * OM_PO_ART * OM_PO_ART];
static uint32_t s_writes;
static om_pon *s_o;                                   /* pon.c's state, seen through the draw call */
static uint8_t s_file[SEC + 3u * 33u * SEC];          /* ART.PAK's data: data_off, then the blobs */
static uint32_t s_file_len;
static int s_opens, s_reads;

/* the stubs pon.c calls */
int om_pd_online_open(const om_pop_req *r, om_pon *o)
{
    uint32_t t;
    (void)r;
    for (t = 0; t < OM_PO_NT; t++) o->tex[t] = t * OM_PO_ART_BYTES;
    o->bg = (uint16_t)(BG | 0x8000u);
    return 0;
}
void om_pd_online_draw(const om_pon *o, uint16_t vis, uint32_t frame) { (void)vis; (void)frame; s_o = (om_pon *)o; }
void om_v1_write(uint32_t off, const uint16_t *src, uint32_t words)
{
    if (off % 2u || off / 2u + words > sizeof s_vram / 2u) { printf("FAIL VRAM write past the tiles\n"); exit(1); }
    memcpy(s_vram + off / 2u, src, words * 2u);
    s_writes++;
}
int om_sd_open(const char *path) { (void)path; s_opens++; return 7; }
int om_sd_read_seq(int fd, uint32_t *at, uint32_t off, void *dst, uint32_t len)
{
    (void)fd;
    s_reads++;
    if (off + len > s_file_len) return -1;
    memcpy(dst, s_file + off, len);
    *at = off + len;
    return 0;
}
int s_close(int fd) { (void)fd; return 0; }
void om_audio_tick(void) {}

/* the card: folders 1-3 the buckets (browse.h OM_BK_* order), LIBRARY.IDX rows putting games in buckets 0 and 1
 * (bucket 2 empty: its tile dimmed) */
static om_tree s_tree;
static uint8_t s_lib_rows[32 * 2];
static om_libidx s_lib;
static uint8_t s_table[48 * OM_PO_NT];
static om_artpak s_pak;
static uint32_t s_canvas[160 * 160 * 2 / 4];

enum { HERO_ONLY, WITH_THUMB, BAD_CRC, TALL, CUSTOM };

static void put_row(uint8_t *r, const char *key, uint8_t flags, uint8_t hw, uint8_t hh, uint32_t ts, uint32_t hs,
                    uint32_t crc)
{
    memset(r, 0, 48);
    memcpy(r, key, strlen(key));
    r[0x11] = flags; r[0x14] = hw; r[0x15] = hh;
    if (flags & OM_ART_THUMB) { r[0x12] = 80; r[0x13] = 80; }
    r[0x1C] = (uint8_t)(ts >> 24); r[0x1D] = (uint8_t)(ts >> 16); r[0x1E] = (uint8_t)(ts >> 8); r[0x1F] = (uint8_t)ts;
    r[0x20] = (uint8_t)(hs >> 24); r[0x21] = (uint8_t)(hs >> 16); r[0x22] = (uint8_t)(hs >> 8); r[0x23] = (uint8_t)hs;
    r[0x2C] = (uint8_t)(crc >> 24); r[0x2D] = (uint8_t)(crc >> 16); r[0x2E] = (uint8_t)(crc >> 8); r[0x2F] = (uint8_t)crc;
}
static int by_key(const void *a, const void *b) { return memcmp(a, b, 17); }

/* ART.PAK with each bucket's FOLDER row in shape `how`: hero t of the shipped logos (CUSTOM: hero t with a pixel
 * changed, its own CRC) */
static void make_pak(int how)
{
    uint32_t t, sec = 0;
    memset(s_file, 0, sizeof s_file);
    for (t = 0; t < OM_PO_NT; t++) {
        char key[10];
        uint8_t *hero = s_file + SEC + (sec + (how == WITH_THUMB ? 7u : 0u)) * SEC;
        uint32_t ts = sec, hs = sec + (how == WITH_THUMB ? 7u : 0u), crc;
        om_folder_key(s_tree.fpath[t + 1], key);
        memcpy(hero, heroes[t], 51200);
        if (how == CUSTOM) hero[2 * (80 * 160 + 80)] ^= 0x7C;          /* a user's own logo: one pixel differs */
        if (how == WITH_THUMB) {                                        /* a thumb too: the CRC spans both blobs */
            memset(s_file + SEC + ts * SEC, 0x80, 80 * 80 * 2);
            crc = om_crc32(0, s_file + SEC + ts * SEC, 80 * 80 * 2);
            crc = om_crc32(crc, hero, 51200);
        } else
            crc = om_crc32(0, hero, 51200);
        if (how == BAD_CRC) crc ^= 1u;
        put_row(s_table + 48 * t, key, (uint8_t)(OM_ART_HERO | OM_ART_SQUARE | (how == WITH_THUMB ? OM_ART_THUMB : 0)),
                how == TALL ? 128 : 160, how == TALL ? 200 : 160, ts, hs, crc);
        sec = hs + 25u;
    }
    qsort(s_table, OM_PO_NT, 48, by_key);
    s_pak.table = s_table;
    s_pak.count = OM_PO_NT;
    s_pak.data_off = SEC;
    s_pak.data_size = sec * SEC;
    s_file_len = SEC + sec * SEC;
}

/* open the popup over the card; then frames (key calls) until no tile is loading: returns those frames */
static uint32_t run(const om_pop_req *r, int *rc)
{
    char why[64];
    uint32_t f = 0, t;
    om_pon_draw(0, 0);
    memset(s_o, 0, sizeof *s_o);                          /* the menu zeroes the overlay's .bss at open */
    memset(s_vram, 0, sizeof s_vram);
    s_opens = s_reads = 0;
    s_writes = 0;
    *rc = om_pon_open(r, why, sizeof why);
    for (;;) {
        int busy = 0;
        for (t = 0; t < OM_PO_NT; t++) busy |= s_o->art[t] == OM_PON_LOADING;
        if (!busy || f > 1000) break;
        om_pon_key(0, 0);
        f++;
    }
    return f;
}

static void req(om_pop_req *r, int with_art)
{
    memset(r, 0, sizeof *r);
    r->tables = (uint8_t *)s_canvas;
    r->tables_cap = sizeof s_canvas;
    r->tree = &s_tree;
    r->lib = &s_lib;
    r->art = with_art ? &s_pak : NULL;
    r->bucket[0] = 1; r->bucket[1] = 2; r->bucket[2] = 3;
}

/* tile t as the popup shows it: the shipped logo's 64 x 64 tile (tiles[t]), dimmed toward the panel when the folder has
 * no games (pon.c out_row's 3/8 mix) */
static uint16_t shown(uint32_t t, uint32_t i)
{
    uint32_t c = tiles[t][i], r, g, b, bg = BG;
    if (!c || t != 2) return (uint16_t)c;
    r = ((c & 31u) * 3u + (bg & 31u) * 5u) >> 3;
    g = ((c >> 5 & 31u) * 3u + (bg >> 5 & 31u) * 5u) >> 3;
    b = ((c >> 10 & 31u) * 3u + (bg >> 10 & 31u) * 5u) >> 3;
    return (uint16_t)(0x8000u | b << 10 | g << 5 | r);
}
static int tile_is(uint32_t t)
{
    uint32_t i;
    for (i = 0; i < OM_PO_ART * OM_PO_ART; i++)
        if (s_vram[t * OM_PO_ART * OM_PO_ART + i] != shown(t, i)) return 0;
    return 1;
}

int main(void)
{
    om_pop_req r;
    uint32_t t, f;
    int rc;
    s_tree.nfolders = 4;
    s_tree.fpath[1] = "AetherOnlineGames"; s_tree.fpath[2] = "Classic Online"; s_tree.fpath[3] = "Online Homebrew";
    s_lib_rows[0x10] = 0; s_lib_rows[0x19] = 1;          /* a game in Aether Online Games */
    s_lib_rows[32 + 0x19] = 2;                            /* one in Classic Online; Online Homebrew empty */
    s_lib.table = s_lib_rows;
    s_lib.count = 2;

    /* the bakes are the three logos, in pontiles.py's order */
    for (t = 0; t < OM_PO_NT; t++) CHECK_INT(om_pon_bakes[t].crc, om_crc32(0, heroes[t], 51200));

    /* (b) the shipped logos: every tile whole at open (dimmed for the empty folder), ART.PAK never opened */
    make_pak(HERO_ONLY);
    req(&r, 1);
    f = run(&r, &rc);
    CHECK_INT(rc, 0);
    CHECK_INT(f, 0);                                      /* frames to art: none */
    CHECK_INT(s_opens, 0);
    CHECK_INT(s_reads, 0);
    for (t = 0; t < OM_PO_NT; t++) {
        CHECK_INT(s_o->art[t], OM_PON_READY);
        CHECK_INT(s_o->rows[t], OM_PO_ART);
        CHECK(tile_is(t));
    }
    for (f = 0; f < 120; f++) om_pon_key(0, 0);          /* and no read later either */
    CHECK_INT(s_opens + s_reads, 0);
    om_pon_close();

    /* (a) the read path over the same heroes (a row with a thumb too: not a bake's shape) makes the same tiles */
    make_pak(WITH_THUMB);
    req(&r, 1);
    f = run(&r, &rc);
    CHECK_INT(f, 75);                                     /* 25 sectors a hero, one a frame: the time to art before */
    CHECK_INT(s_reads, 75);
    for (t = 0; t < OM_PO_NT; t++) {
        CHECK_INT(s_o->art[t], OM_PON_READY);
        CHECK(tile_is(t));
    }
    om_pon_close();

    /* (c) a CRC that is not the bake's: read as before (and, the blob not matching it, the drawn tile) */
    make_pak(BAD_CRC);
    req(&r, 1);
    f = run(&r, &rc);
    CHECK_INT(f, 75);
    CHECK_INT(s_opens, 1);
    CHECK_INT(s_reads, 75);
    for (t = 0; t < OM_PO_NT; t++) CHECK_INT(s_o->art[t], OM_PON_NONE);
    om_pon_close();

    /* (c) a user's own logo (its own CRC): read, shown as read, not the bake */
    make_pak(CUSTOM);
    req(&r, 1);
    f = run(&r, &rc);
    CHECK_INT(f, 75);
    CHECK_INT(s_reads, 75);
    for (t = 0; t < OM_PO_NT; t++) {
        CHECK_INT(s_o->art[t], OM_PON_READY);
        CHECK(!tile_is(t));
    }
    om_pon_close();

    /* (c) another size with the bake's CRC: never the bake (a tall hero: the popup shows only square folder art) */
    make_pak(TALL);
    req(&r, 1);
    f = run(&r, &rc);
    CHECK_INT(s_reads, 0);
    for (t = 0; t < OM_PO_NT; t++) CHECK_INT(s_o->art[t], OM_PON_NONE);
    CHECK_INT(s_writes, 0);
    om_pon_close();

    /* no ART.PAK: the drawn tiles, nothing read */
    req(&r, 0);
    f = run(&r, &rc);
    CHECK_INT(rc, 0);
    CHECK_INT(s_opens + s_reads, 0);
    for (t = 0; t < OM_PO_NT; t++) CHECK_INT(s_o->art[t], OM_PON_NONE);
    om_pon_close();

    printf("test_ponbake: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
