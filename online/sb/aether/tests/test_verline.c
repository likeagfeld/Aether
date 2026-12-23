/* The disc's version line (verline.h): the body id out of the payload, and the whole forms it makes. aether/tests/run.sh. */
#include <stdio.h>
#include <string.h>

#include "aether_mark.h"
#include "verline.h"

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

/* fd_payload_t as main.c lays it out: n_direct at 15, direct[3] at 168 */
static void payload(uint8_t pl[256], const char* magic, int n_direct, int tag)
{
    static const uint8_t md5[16] = { 0x1A, 0x2B, 0x3C, 0xD4, 0xE5, 0xF6, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 };
    memset(pl, 0x55, 256);
    memcpy(pl, magic, 4);
    pl[15] = (uint8_t)n_direct;
    memcpy(pl + 168, tag ? "BODY" : "NOPE", 4);
    memcpy(pl + 172, md5, 16);
    memset(pl + 188, 0, 4);
}

static int w5(const char* s) { return 5 * (int)strlen(s); }

/* the screen's own width: aether/screen.c text_w on the small face */
static int wsmall(const char* s)
{
    uint32_t w = 0;
    for (; *s; s++) w += ae_face_small.g[(unsigned char)*s - 0x20].adv8;
    return (int)((w + 4u) >> 3);
}

int main(void)
{
    uint8_t pl[256];
    char id[7], full[SB_VER_FULL], mid[SB_VER_MID];

    payload(pl, "FDP5", 3, 1);
    CHECK(sb_body_id(pl, id) && !strcmp(id, "1A2B3C"), "with an id: '%s'", id);
    for (const char* m = "2345"; *m; m++) {
        char magic[5] = { 'F', 'D', 'P', *m, 0 };
        payload(pl, magic, 2, 1);
        CHECK(sb_body_id(pl, id) && !strcmp(id, "1A2B3C"), "%s: '%s'", magic, id);
    }
    payload(pl, "FDP5", 3, 0);
    CHECK(!sb_body_id(pl, id) && !id[0], "no BODY tag: '%s'", id);
    payload(pl, "FDP5", 4, 1);
    CHECK(!sb_body_id(pl, id) && !id[0], "four directs, direct[3] is a game's: '%s'", id);
    payload(pl, "FDP5", 0, 1);
    CHECK(sb_body_id(pl, id) && !strcmp(id, "1A2B3C"), "no directs: '%s'", id);
    payload(pl, "FDP1", 3, 1);
    CHECK(!sb_body_id(pl, id), "an unknown magic");
    payload(pl, "XXXX", 3, 1);
    CHECK(!sb_body_id(pl, id), "no payload at all");

    sb_version_lines("1A2B3C", "261222", full, mid);
    CHECK(!strcmp(full, "Game 1A2B3C  Lobby 261222") && !strcmp(mid, "G1A2B3C L261222"), "'%s' '%s'", full, mid);
    sb_version_lines("1A2B3C", "dev", full, mid);
    CHECK(!strcmp(full, "Game 1A2B3C  Lobby dev") && !strcmp(mid, "G1A2B3C Ldev"), "'%s' '%s'", full, mid);
    sb_version_lines("", "261222", full, mid);
    CHECK(!strcmp(full, "Lobby 261222") && !strcmp(mid, "v261222"), "no id: '%s' '%s'", full, mid);
    sb_version_lines("1A2B3C", "261222", full, mid);
    CHECK(strlen(full) < SB_VER_FULL && strlen(mid) < SB_VER_MID, "both fit their buffers");
    /* a row: the lobby's status text always wins; else the longest whole form that fits (25 chars = 125 px, 15 = 75) */
    CHECK(!sb_ver_pick(full, mid, -1, w5), "no room: no line");
    CHECK(sb_ver_pick(full, mid, 200, w5) == full, "room: the full line");
    CHECK(sb_ver_pick(full, mid, 125, w5) == full && sb_ver_pick(full, mid, 124, w5) == mid, "the full line only when whole");
    CHECK(sb_ver_pick(full, mid, 75, w5) == mid && !sb_ver_pick(full, mid, 74, w5), "the compact form, then nothing");
    CHECK(!sb_ver_pick(0, 0, 200, w5), "no forms set");
    /* the Lite lobby: the crumb "Online > Lobby" ends at 80; the line sits at 90 whatever the status is */
    int ce = 12 + wsmall("Online") + 11 + wsmall("Lobby");
    CHECK(ce == 80, "the crumb ends at %d", ce);
    sb_version_lines("1A2B3C", "261222", full, mid);
    const char* v = sb_ver_pick(full, mid, sb_ver_lobby_avail(ce, wsmall("In the lobby")), wsmall);
    CHECK(v == full, "idle status: the full line (%s)", v ? v : "none");
    v = sb_ver_pick(full, mid, sb_ver_lobby_avail(ce, wsmall("Looking for players...")), wsmall);
    CHECK(v == mid, "a longer status: the compact form (%s)", v ? v : "none");
    v = sb_ver_pick(full, mid, sb_ver_lobby_avail(ce, wsmall("WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW")), wsmall);
    CHECK(!v, "the longest news: no line (%s)", v ? v : "");
    v = sb_ver_pick(full, mid, sb_ver_lobby_avail(ce, 0), wsmall);
    CHECK(v == full, "no status at all: the full line");
    printf("test_verline: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
