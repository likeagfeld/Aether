/* sbc.c's ROOM rows on the host: the status byte is read from a helper whose WELCOME says SB_CAP_ROOM_STATUS, and an
 * older helper's rows, which have none, read as they always did. */
#include <stdio.h>
#include <string.h>

#include <saturn_io/net.h>

#include "nlc.h"
#include "sbc.h"
#include "sbframe.h"

uint32_t g_frames, g_fps = 60;
static uint8_t s_rx[512];
static int s_at, s_n, checks, fails;
static uint32_t s_caps;
static int s_all = -1;                                  /* >= 0: every row sends this status byte */
static sb_decoder_t s_d;

#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("%s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

void tick_quiet(void) { g_frames++; }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
void nlc_drain(void) {}
int saturn_io_modem_dcd(void) { return 1; }

int saturn_io_read_raw(uint8_t* buf, int max)
{
    int n = s_n - s_at < max ? s_n - s_at : max;
    memcpy(buf, s_rx + s_at, (size_t)n);
    s_at += n;
    if (s_at == s_n) s_at = s_n = 0;
    return n;
}

static int member(uint8_t* o, uint8_t idx, uint8_t seat, uint8_t where, const char* name)
{
    int k = 0, n = (int)strlen(name);
    o[k++] = idx; o[k++] = seat; o[k++] = 0; o[k++] = SB_SEAT_NONE;
    if (s_caps & SB_CAP_ROOM_STATUS) o[k++] = where;
    o[k++] = (uint8_t)n;
    memcpy(o + k, name, (size_t)n);
    return k + n;
}

static void reply(uint8_t type, uint8_t seq, const uint8_t* b, int n) { s_n += sb_encode(type, seq, b, n, s_rx + s_n); }

int saturn_io_write_raw(const uint8_t* buf, int len)
{
    for (int i = 0; i < len; i++) {
        uint8_t r[SB_MAX_BODY] = { 0 };
        int k = 14;
        if (!sb_dec_feed(&s_d, buf[i])) continue;
        if (sb_type(&s_d) == SB_T_HELLO) {
            CHECK(sb_body(&s_d)[0] == 6, "HELLO says version %d", sb_body(&s_d)[0]);
            r[0] = 8;
            for (int b = 0; b < 4; b++) r[1 + b] = (uint8_t)(s_caps >> (24 - 8 * b));
            reply(SB_T_WELCOME, sb_seq(&s_d), r, 10);
        } else if (sb_type(&s_d) == SB_T_ROOM_Q) {
            r[0] = 9; r[1] = 5; r[7] = 12; r[8] = 0; r[11] = r[13] = 3;    /* gen, handle, seats, ours; total, rows */
            k += member(r + k, 0, 0, s_all >= 0 ? (uint8_t)s_all : SB_W_IN_ROOM, "BEN");
            k += member(r + k, 7, 1, s_all >= 0 ? (uint8_t)s_all : SB_W_OFFLINE, "ANNA");
            k += member(r + k, 8, SB_SEAT_NONE, s_all >= 0 ? (uint8_t)s_all : SB_W_LOADING, "TWELVELETTER");
            r[k++] = SB_PH_LOADING; r[k++] = 4;                            /* phase, the seats its game uses */
            reply(SB_T_ROOM, sb_seq(&s_d), r, k);
        }
    }
    return len;
}

static void rows(uint32_t caps, int w0, int w1, int w2)
{
    sb_room_t r;
    char name[13];
    s_caps = caps;
    s_at = s_n = 0;
    sb_dec_reset(&s_d);
    CHECK(sbc_hello(0, "SATURN BOMBERMAN", name), "WELCOME");
    CHECK(sbc_room(&r), "ROOM read (caps %08X)", (unsigned)caps);
    CHECK(r.n == 3 && !strcmp(r.row[0].name, "BEN") && !strcmp(r.row[1].name, "ANNA") &&
          !strcmp(r.row[2].name, "TWELVELETTER"), "%d rows: %s %s %s", r.n, r.row[0].name, r.row[1].name, r.row[2].name);
    CHECK(r.row[1].idx == 7 && r.row[1].seat == 1 && r.row[2].seat == SB_SEAT_NONE, "idx %d seat %d", r.row[1].idx, r.row[1].seat);
    CHECK(r.row[0].where == w0 && r.row[1].where == w1 && r.row[2].where == w2, "where %d %d %d",
          r.row[0].where, r.row[1].where, r.row[2].where);
    CHECK(r.phase == SB_PH_LOADING && r.used == 4, "the tail: phase %d used %d", r.phase, r.used);
}

int main(void)
{
    for (int w = 0; w <= SB_W_OFFLINE; w++) {
        static const int bits[] = { 0, SB_W_UPDATE, SB_W_CANT_START, SB_W_UPDATE | SB_W_CANT_START };
        for (int b = 0; b < 4; b++) {
            s_all = w | bits[b];
            rows(0x1FF | SB_CAP_ROOM_STATUS, w, w, w);
        }
    }
    s_all = -1;
    rows(0x1FF | SB_CAP_ROOM_STATUS, SB_W_IN_ROOM, SB_W_OFFLINE, SB_W_LOADING);
    rows(0x1FF, SB_W_IN_ROOM, SB_W_IN_ROOM, SB_W_IN_ROOM);
    printf("test_sbc_room: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
