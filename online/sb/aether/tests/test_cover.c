/* COVER.BIN on a Lite disc (mkdisc.py's slot, the Card Manager's fill): found by name in the root directory and taken
 * only with its AECV header and one of the menu's two hero sizes. Build and run: aether/tests/run.sh. */

#include <stdio.h>
#include <string.h>

#include "cover.h"

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

static int rec(uint8_t* d, const char* name, uint32_t lba, uint32_t size, int dir)
{
    int n = (int)strlen(name), len = 33 + n + ((n + 1) % 2);
    memset(d, 0, (size_t)len);
    d[0] = (uint8_t)len;
    for (int k = 0; k < 4; k++) {
        d[2 + k] = (uint8_t)(lba >> (8 * k)); d[9 - k] = (uint8_t)(lba >> (8 * k));
        d[10 + k] = (uint8_t)(size >> (8 * k)); d[17 - k] = (uint8_t)(size >> (8 * k));
    }
    d[25] = dir ? 2 : 0;
    d[32] = (uint8_t)n;
    memcpy(d + 33, name, (size_t)n);
    return len;
}

static void finds_the_slot_by_name(void)
{
    uint8_t dir[4096];
    uint32_t lba = 0, size = 0;
    int at = 0;
    memset(dir, 0, sizeof dir);
    at += rec(dir + at, "\0", 18, 2048, 1);
    at += rec(dir + at, "\1", 18, 2048, 1);
    at += rec(dir + at, "0;1", 30, 4000, 0);
    at += rec(dir + at, "COVERX.BIN;1", 40, 53248, 0);
    at += rec(dir + at, "AETHER", 19, 2048, 1);
    CHECK(!cover_find(dir, 2048, &lba, &size));
    rec(dir + 2048, "COVER.BIN;1", 900, 53248, 0);                     /* records never cross a sector: the next one */
    CHECK(cover_find(dir, 4096, &lba, &size));
    CHECK(lba == 900 && size == 53248);
    rec(dir + 2048, "COVER.BIN", 901, 53248, 1);                         /* a directory of that name is not it */
    CHECK(!cover_find(dir, 4096, &lba, &size));
    rec(dir + 2048, "COVER.BIN", 902, 4096, 0);                          /* nor a file of another size */
    CHECK(!cover_find(dir, 4096, &lba, &size));
}

static void takes_only_aecv_and_the_hero_sizes(void)
{
    uint8_t h[16];
    uint16_t w = 0, ht = 0;
    static const uint8_t sq[16] = { 'A', 'E', 'C', 'V', 0, 160, 0, 160, 0, 0 };
    static const uint8_t tall[16] = { 'A', 'E', 'C', 'V', 0, 128, 0, 200, 0, 1 };
    CHECK(cover_ok(sq, &w, &ht) && w == 160 && ht == 160);
    CHECK(cover_ok(tall, &w, &ht) && w == 128 && ht == 200);
    memset(h, 0, sizeof h);
    CHECK(!cover_ok(h, &w, &ht));                                        /* the feed's zero-filled slot: NO ART */
    memcpy(h, sq, 16);
    h[0] = 'a';
    CHECK(!cover_ok(h, &w, &ht));
    memcpy(h, sq, 16);
    h[5] = 200;
    CHECK(!cover_ok(h, &w, &ht));
    CHECK(COVER_BYTES == 16u + 160u * 160u * 2u && COVER_BYTES <= 53248u);
}

int main(void)
{
    finds_the_slot_by_name();
    takes_only_aecv_and_the_hero_sizes();
    printf("test_cover: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
