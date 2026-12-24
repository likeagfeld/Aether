/* menu/host-tests/test_onstamp.c -- a disc's own ids (the 64-byte stamp at user-data byte 1024 of Track 01's sector
 * 16), read by the menu: onstamp.c's reader and ROOM_DO trailer, and satfs.c's read of the 64 bytes from an image on
 * the card (fake_satiator.c). The reader's table is online/tools/test_roomdisc.py's
 * test_an_unreadable_stamp_is_unknown; the good stamp below was packed with Python's struct and zlib in
 * online/tools/roomdisc.py's layout, not with this tree's CRC. BSD-3-Clause. */
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "om_fmt.h"
#include "discset.h"   /* onnet.c has both (onabi.h, browse.h, libsort.h): no name may be in the two */
#include "onstamp.h"
#include "satfs.h"
#include "sd.h"

extern char fake_log[8192];
extern int fake_reads, fake_c_open, fake_c_stat, fake_c_close, fake_open_now;

/* struct.pack(">4sHHIIII16s20x", b"AOID", 1, 60, 0xA0070002, 0x1A2B3C4D, 0x5E6F7081, 0x0BADF00D, md5(b"body"))
 * + struct.pack(">I", zlib.crc32(of those 60)) */
static const uint8_t k_good[64] = {
    0x41, 0x4F, 0x49, 0x44, 0x00, 0x01, 0x00, 0x3C, 0xA0, 0x07, 0x00, 0x02, 0x1A, 0x2B, 0x3C, 0x4D,
    0x5E, 0x6F, 0x70, 0x81, 0x0B, 0xAD, 0xF0, 0x0D, 0x84, 0x1A, 0x2D, 0x68, 0x9A, 0xD8, 0x6B, 0xD1,
    0x61, 0x14, 0x47, 0x45, 0x3C, 0x22, 0xC6, 0xFC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x71, 0x49, 0x0C, 0x2C };

/* the good stamp with n bytes at `at` replaced and its last field summed anew (test_roomdisc.py's summed) */
static const uint8_t *summed(uint32_t at, const void *with, uint32_t n)
{
    static uint8_t s[64];
    memcpy(s, k_good, 64);
    memcpy(s + at, with, n);
    om_put32(s + 60, om_crc32(0, s, 60));
    return s;
}

static void reader(void)
{
    uint8_t s[64];
    int at, bit, bad = 0;
    CHECK(om_crc32(0, "123456789", 9) == 0xCBF43926u);            /* zlib's, as the stamp's last field is */
    CHECK_INT(om_stamp_ok(k_good), 1);
    memset(s, 0, sizeof s);
    CHECK_INT(om_stamp_ok(s), 0);                                 /* no stamp: every image made before it */
    CHECK_INT(om_stamp_ok(summed(0, "AOIE", 4)), 0);              /* another marker */
    CHECK_INT(om_stamp_ok(summed(4, "\0\0", 2)), 0);              /* version 0 */
    CHECK_INT(om_stamp_ok(summed(4, "\0\2", 2)), 0);              /* version 2 */
    CHECK_INT(om_stamp_ok(summed(6, "\0\x38", 2)), 0);            /* a shorter length */
    CHECK_INT(om_stamp_ok(summed(6, "\0\x40", 2)), 0);            /* a longer length */
    memcpy(s, k_good, 64); memset(s + 60, 0, 4);
    CHECK_INT(om_stamp_ok(s), 0);                                 /* a bad CRC */
    CHECK_INT(om_stamp_ok(summed(8, "\0\0\0\0", 4)), 0);          /* a match id of 0 */
    CHECK_INT(om_stamp_ok(summed(12, "\0\0\0\0", 4)), 0);         /* a first CRC of 0 */
    CHECK_INT(om_stamp_ok(summed(16, "\0\0\0\0", 4)), 0);         /* a second CRC of 0 */
    CHECK_INT(om_stamp_ok(summed(20, "\0\0\0\0", 4)), 1);         /* the room program's id has no such rule */
    CHECK_INT(om_stamp_ok(summed(40, "later", 5)), 1);            /* bytes 40-59 are not looked at */
    CHECK_INT(om_stamp_ok(summed(0, "AOID", 4)), 1);              /* (summed() itself gives the good stamp back) */
    for (at = 0; at < 64; at++)
        for (bit = 0; bit < 8; bit++) {                           /* any one bit */
            memcpy(s, k_good, 64);
            s[at] ^= (uint8_t)(1u << bit);
            bad += !om_stamp_ok(s);
        }
    CHECK_INT(bad, 512);
    memset(s, 0xFF, sizeof s);
    CHECK_INT(om_stamp_ok(s), 0);
}

/* ROOM_DO's 69 bytes after its first 6: status, the match id the menu looked up, the stamp as read */
static void trailer(void)
{
    uint8_t t[OM_STAMP_TRAILER + 2], z[64];
    int st;
    memset(z, 0, sizeof z);
    CHECK_INT(OM_STAMP_TRAILER, 69); CHECK_INT(OM_STAMP_SIZE, 64);
    CHECK_INT(OM_DS_READ, 0); CHECK_INT(OM_DS_NOSTAMP, 1); CHECK_INT(OM_DS_SILENT, 2); CHECK_INT(OM_DS_ABSENT, 3);
    memset(t, 0xEE, sizeof t);
    om_stamp_trailer(t, OM_DS_READ, 0x12345678u, k_good);
    CHECK_INT(t[0], 0);
    CHECK(!memcmp(t + 1, "\x12\x34\x56\x78", 4));                 /* the game asked about, not the stamp's own */
    CHECK(!memcmp(t + 5, k_good, 64));                            /* as read: nothing of it re-made */
    CHECK_INT(t[69], 0xEE);
    for (st = OM_DS_NOSTAMP; st <= OM_DS_ABSENT; st++) {          /* zeros unless the status is 0 */
        memset(t, 0xEE, sizeof t);
        om_stamp_trailer(t, (uint8_t)st, 0xA0070002u, k_good);
        CHECK_INT(t[0], st);
        CHECK(!memcmp(t + 1, "\xA0\x07\x00\x02", 4));
        CHECK(!memcmp(t + 5, z, 64));
        CHECK_INT(t[69], 0xEE);
    }
}

/* what a read of the card came to (satfs.c's rc and the 64 bytes) as the status byte */
static void status(void)
{
    uint8_t z[64], bad[64];
    memset(z, 0, sizeof z);
    memcpy(bad, k_good, 64); bad[9] ^= 1u;
    CHECK_INT(om_stamp_status(0, k_good), OM_DS_READ);
    CHECK_INT(om_stamp_status(0, z), OM_DS_NOSTAMP);              /* 53 of 53 older images: zeros there */
    CHECK_INT(om_stamp_status(0, bad), OM_DS_NOSTAMP);
    CHECK_INT(om_stamp_status(OM_SD_TIMEOUT, k_good), OM_DS_SILENT);   /* never "read" on what an earlier read left */
    CHECK_INT(om_stamp_status(OM_SD_NOFILE, z), OM_DS_ABSENT);    /* the listed image is not there */
    CHECK_INT(om_stamp_status(-105, z), OM_DS_ABSENT);            /* nor its folder (FR_NO_PATH) */
    CHECK_INT(om_stamp_status(OM_E_SHORT, z), OM_DS_NOSTAMP);     /* an image that ends before sector 16 */
    CHECK_INT(om_stamp_status(OM_E_FIELD, z), OM_DS_NOSTAMP);     /* a cue with no FILE */
    CHECK_INT(om_stamp_status(-101, z), OM_DS_SILENT);            /* a disk error: the card gave no answer to use */
}

/* --- the card ------------------------------------------------------------------------------------------------ */
static char g_root[] = "/tmp/omsat_stamp_XXXXXX";
static void put(const char *rel, const uint8_t *data, uint32_t n)
{
    char p[512];
    FILE *f;
    snprintf(p, sizeof p, "%s/%s", g_root, rel);
    f = fopen(p, "wb");
    fwrite(data, 1, n, f);
    fclose(f);
}
static uint8_t g_img[17u * 2352u + 64u];
/* 17 sectors of `sector` bytes, every byte 0x5A but the 64 at the stamp's place; raw ones with sync and a mode */
static uint32_t image(uint32_t sector, uint8_t mode, const uint8_t *stamp)
{
    static const uint8_t sync[12] = { 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0 };
    uint32_t i, user = sector == 2352u ? (mode == 2 ? 24u : 16u) : 0u;
    memset(g_img, 0x5A, sizeof g_img);
    for (i = 0; sector == 2352u && i < 17u; i++) { memcpy(g_img + i * 2352u, sync, 12); g_img[i * 2352u + 15u] = mode; }
    memcpy(g_img + 16u * sector + user + 1024u, stamp, 64);
    return 17u * sector;
}
static void clear(void)
{
    fake_log[0] = 0; fake_reads = fake_c_open = fake_c_stat = fake_c_close = 0;
}

static void card(void)
{
    static const char cue[] = "FILE \"Game (Aether) (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n"
                              "    INDEX 01 00:00:00\r\nFILE \"Game (Aether) (Track 02).bin\" BINARY\r\n"
                              "  TRACK 02 AUDIO\r\n    INDEX 01 00:00:00\r\n";
    static const char cue_sub[] = "FILE \"C:\\rips\\img.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n";
    static const char cue_none[] = "REM nothing\r\n";
    uint8_t out[64], z[64];
    char p[300], big[4200];
    uint32_t n;
    int i;
    memset(z, 0, sizeof z);
    CHECK(mkdtemp(g_root) != NULL);
    setenv("FAKE_SD_ROOT", g_root, 1);
    snprintf(p, sizeof p, "%s/Online", g_root); mkdir(p, 0755);
    snprintf(p, sizeof p, "%s/Online/Game (Aether)", g_root); mkdir(p, 0755);

    /* the Card Manager's form: a cue, split raw Mode 1 tracks. One read of each file, no size asked */
    put("Online/Game (Aether)/Game (Aether).cue", (const uint8_t *)cue, sizeof cue - 1u);
    n = image(2352, 1, k_good);
    put("Online/Game (Aether)/Game (Aether) (Track 01).bin", g_img, n);
    clear(); memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/Game (Aether)/Game (Aether).cue", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));
    CHECK_INT(fake_c_open, 2); CHECK_INT(fake_reads, 2); CHECK_INT(fake_c_close, 2); CHECK_INT(fake_c_stat, 0);
    CHECK_STR(fake_log, "o C o K37632 C ");                      /* the cue from its start; sector 16 of a raw track */
    CHECK_INT(fake_open_now, 0);
    CHECK_INT(om_stamp_status(OM_OK, out), OM_DS_READ);

    /* an image made before the stamp: zeros there, read as they are (status 1) */
    n = image(2352, 1, z);
    put("Online/Game (Aether)/Game (Aether) (Track 01).bin", g_img, n);
    memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/Game (Aether)/Game (Aether).cue", out), OM_OK);
    CHECK(!memcmp(out, z, 64));
    CHECK_INT(om_stamp_status(OM_OK, out), OM_DS_NOSTAMP);

    /* raw Mode 2: the data starts 24 bytes in (sysid.c's rule) */
    n = image(2352, 2, k_good);
    put("Online/Game (Aether)/Game (Aether) (Track 01).bin", g_img, n);
    memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/Game (Aether)/Game (Aether).cue", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));

    /* 2,048-byte sectors (no sync at byte 37,632): one more seek, to 33,792 */
    n = image(2048, 0, k_good);
    put("Online/Game (Aether)/Game (Aether) (Track 01).bin", g_img, n);
    clear(); memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/Game (Aether)/Game (Aether).cue", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));
    CHECK_STR(fake_log, "o C o K37632 K33792 C ");
    CHECK_INT(fake_reads, 3);
    put("Online/plain.iso", g_img, n);                            /* an .iso is opened itself */
    clear(); memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/plain.iso", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));
    CHECK_STR(fake_log, "o K37632 K33792 C ");
    memcpy(g_img + 17u * 2048u, g_img, sizeof g_img - 17u * 2048u);   /* longer than a raw image's sector 16 */
    put("Online/long.iso", g_img, sizeof g_img);
    clear(); memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/long.iso", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));
    CHECK_STR(fake_log, "o K37632 K33792 C ");
    CHECK_INT(fake_reads, 2);
    put("Online/short.iso", g_img, 16u * 2048u + 1024u + 63u);   /* ends inside the stamp */
    CHECK_INT(om_satfs_stamp("Online/short.iso", out), OM_E_SHORT);
    CHECK_INT(fake_open_now, 0);

    /* the cue's FILE with a path: the name alone, in the cue's folder (om_satfs_sysid's rule) */
    put("Online/sub.cue", (const uint8_t *)cue_sub, sizeof cue_sub - 1u);
    n = image(2352, 1, k_good);
    put("Online/img.bin", g_img, n);
    memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/sub.cue", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));
    put("root.cue", (const uint8_t *)"FILE \"rimg.bin\" BINARY\r\n", 24);   /* a cue in the card's root */
    put("rimg.bin", g_img, n);
    memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("root.cue", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));

    /* a cue longer than one read: its first FILE is in the first 2,048 bytes, so one read still */
    memset(big, ' ', sizeof big);
    memcpy(big, cue_sub, sizeof cue_sub - 1u);
    for (i = 300; i < (int)sizeof big; i += 80) big[i] = '\n';
    put("Online/big.cue", (const uint8_t *)big, sizeof big);
    clear(); memset(out, 0xEE, sizeof out);
    CHECK_INT(om_satfs_stamp("Online/big.cue", out), OM_OK);
    CHECK(!memcmp(out, k_good, 64));
    CHECK_INT(fake_reads, 2);

    /* what is not there */
    put("Online/none.cue", (const uint8_t *)cue_none, sizeof cue_none - 1u);
    CHECK_INT(om_satfs_stamp("Online/none.cue", out), OM_E_FIELD);
    CHECK_INT(om_satfs_stamp("Online/missing.cue", out), OM_SD_NOFILE);
    put("Online/lost.cue", (const uint8_t *)"FILE \"lost.bin\" BINARY\r\n", 24);
    CHECK_INT(om_satfs_stamp("Online/lost.cue", out), OM_SD_NOFILE);
    CHECK_INT(om_stamp_status(OM_SD_NOFILE, out), OM_DS_ABSENT);
    put("Online/stub.cue", (const uint8_t *)"FILE \"stub.bin\" BINARY\r\n", 24);
    put("Online/stub.bin", g_img, 2352u * 4u);                    /* a track that ends before sector 16 */
    CHECK_INT(om_satfs_stamp("Online/stub.cue", out), OM_E_SHORT);
    CHECK_INT(fake_open_now, 0);                                  /* every file let go, on each way out */
}

int main(void)
{
    reader();
    trailer();
    status();
    card();
    return th_done("test_onstamp");
}
