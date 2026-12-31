/* smpcpad.c over made-up SMPC answers. Without a multitap: the same accesses to the SMPC in the same order, and the same buttons, as
 * pad_was() below, the reading before multitaps. With one: every pad on it, also beside other ports and in an answer that is cut off. */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t g_smpc[0x80];
static uint8_t g_seen[256];
static int g_n;
static uint8_t* reg(uint32_t a)
{
    if (g_n < (int)sizeof(g_seen)) g_seen[g_n++] = a & 0x7F;
    return &g_smpc[a & 0x7Fu];
}
#define REG8(a) (*reg(a))
#define SB_P2LINK
#include PAD_SRC

uint32_t g_frames;
uint16_t sbc_remote_pad(uint32_t now) { (void)now; return 0; }

static uint16_t pad_was(void)
{
    uint16_t held = 0;
    g_pad_busy = false;
    int o = 0;
    for (int port = 0; port < (s_asked_one ? 1 : 2) && o < 30; port++) {
        uint8_t st = REG8(SMPC_OREG(o++));
        if ((st & 0xF0) != 0xF0 || (st & 0x0F) == 0) continue;
        uint8_t id = REG8(SMPC_OREG(o));
        uint16_t raw = (uint16_t)((REG8(SMPC_OREG(o + 2)) << 8) | REG8(SMPC_OREG(o + 1)));
        if ((st & 0x0F) == 1 && (id == 0x02 || id == 0x16)) held |= (uint16_t)~raw;
        o += 1 + (id & 0x0F);
    }
    if (REG8(SMPC_SR) & 0x20) REG8(SMPC_IREG(0)) = 0x40;
    return held | sbc_remote_pad(g_frames);
}

static long checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; if (fails < 20) { printf("FAIL line %d: ", __LINE__); \
                           printf(__VA_ARGS__); printf("\n"); } } } while (0)

/* ---- the answer: 32 bytes, SR's bit 5 when there is more ---- */

static uint8_t g_o[256];
static int g_len;
static void put(uint8_t v) { g_o[g_len++] = v; }

static void device(uint8_t id, uint16_t held)
{
    put(id);
    if (id == 0xFF) return;
    for (int k = 0; k < (id & 15); k++) put(k == 0 ? (uint8_t)~held : k == 1 ? (uint8_t)(~held >> 8) : (uint8_t)(rand() | 1));
}
static void direct(uint8_t id, uint16_t held)
{
    if (id == 0xFF) { put(0xF0); return; }
    put(0xF1);
    device(id, held);
}
static void answer(int fill)
{
    for (int i = 0; i < 32; i++) g_smpc[SMPC_OREG(i) & 0x7F] = i < g_len ? g_o[i] : (uint8_t)(fill < 0 ? rand() : fill);
    g_smpc[SMPC_SR & 0x7F] = g_len > 32 ? 0xA0 : 0x80;
}

/* The answer read as before and as now: the buttons, every access and what the SMPC was told. */
static void same(const char* what)
{
    uint8_t was[0x80], seen[256], from[0x80];
    memcpy(from, g_smpc, sizeof(from));
    g_n = 0;
    uint16_t a = pad_was();
    int n = g_n;
    memcpy(seen, g_seen, sizeof(seen));
    memcpy(was, g_smpc, sizeof(was));
    memcpy(g_smpc, from, sizeof(from));
    g_n = 0;
    uint16_t b = pad_collect();
    CHECK(a == b && n == g_n && !memcmp(seen, g_seen, (size_t)n) && !memcmp(was, g_smpc, sizeof(was)), "%s: %04X was %04X, %d accesses were %d", what, b, a, g_n, n);
}

static void no_tap(void)
{
    static const uint8_t id[] = { 0xFF, 0x02, 0x16, 0x13, 0x15, 0x19, 0x34, 0xE3, 0xF1, 0x00 };
    for (int link = 0; link < 2; link++) {
        pad_port2_link = link;
        for (int i = 0; i < 10; i++)
            for (int j = 0; j < 10; j++)
                for (int n = 0; n < 300; n++) {
                    g_len = 0;
                    pad_begin();
                    CHECK(g_smpc[SMPC_IREG(0) & 0x7F] == 0 && g_smpc[SMPC_IREG(1) & 0x7F] == (link ? 0xC8 : 0x08) && g_smpc[SMPC_IREG(2) & 0x7F] == 0xF0 &&
                          g_smpc[SMPC_COMREG & 0x7F] == 0x10, "what is asked for");
                    direct(id[i], (uint16_t)rand());
                    if (!link) direct(id[j], (uint16_t)rand());
                    answer(n % 3 ? -1 : n % 2 ? 0x16 : 0x00);    /* behind it what an older answer left */
                    same("no tap");
                }
    }
    /* any status byte that is not a 6P tap's, over any bytes */
    for (int link = 0; link < 2; link++) {
        pad_port2_link = link;
        pad_begin();
        for (int st = 0; st < 256; st++)
            for (int n = 0; n < 400; n++) {
                if (st == 0x16) continue;
                g_len = 0;
                put((uint8_t)st);
                answer(-1);
                int at = 1 + ((st & 0xF0) == 0xF0 && (st & 15) ? 1 + (g_smpc[SMPC_OREG(1) & 0x7F] & 15) : 0);    /* port 2's */
                if (!link && g_smpc[SMPC_OREG(at) & 0x7F] == 0x16) continue;
                same("a status byte");
            }
    }
}

/* A tap; bit k of who: a pad in socket k, of an: it is a 3D pad in analog mode. each: what is held there; answers what can be read. */
static uint16_t tap(unsigned who, unsigned an, uint16_t* each)
{
    uint16_t all = 0;
    put(0x16);
    for (int k = 0; k < 6; k++) {
        each[k] = (uint16_t)(rand() & 0xF8FF);
        int from = g_len;
        device(who >> k & 1 ? (an >> k & 1 ? 0x16 : 0x02) : 0xFF, each[k]);
        if ((who >> k & 1) && from + 2 < 32) all |= each[k];
    }
    return all;
}

static void taps(void)
{
    uint16_t each[6];
    for (unsigned who = 0; who < 64; who++)
        for (unsigned an = 0; an < 64; an++) {
            if (an & ~who) continue;
            for (int other = 0; other < 4; other++) {            /* the other port: nothing, a pad, a tap, the WiFi adapter */
                for (int in = 0; in < (other == 3 ? 1 : 2); in++) {
                    uint16_t want = 0, held = (uint16_t)(rand() & 0xF8FF);
                    pad_port2_link = other == 3;
                    pad_begin();
                    g_len = 0;
                    if (!in) want |= tap(who, an, each);
                    if (other < 2) {
                        int from = g_len;
                        direct(other ? 0x02 : 0xFF, held);
                        if (other && from + 3 < 32) want |= held;
                    } else if (other == 2) {
                        int from = g_len;
                        uint16_t two = tap(63u ^ who, 0, each);
                        if (from < 29) want |= two;
                    }
                    if (in) want |= tap(who, an, each);
                    int more = g_len > 32;
                    answer(-1);
                    uint16_t got = pad_collect();
                    CHECK(got == want, "pads %02X, 3D %02X, other %d, port %d: %04X, not %04X", who, an, other, in + 1, got, want);
                    CHECK((g_smpc[SMPC_IREG(0) & 0x7F] == 0x40) == more, "the rest is broken off when there is more, and only then");
                }
            }
        }
    /* each of six pads alone, on either port, a pad in the other */
    for (int in = 0; in < 2; in++)
        for (int k = 0; k < 6; k++)
            for (int b = 0; b < 16; b++) {
                pad_port2_link = false;
                pad_begin();
                g_len = 0;
                if (in) direct(0x02, 0);
                put(0x16);
                for (int s = 0; s < 6; s++) device(0x02, s == k ? (uint16_t)(1u << b) : 0);
                if (!in) direct(0x02, 0);
                answer(-1);
                CHECK(pad_collect() == (uint16_t)(1u << b), "port %d, socket %d, bit %d", in + 1, k + 1, b);
            }
}

/* Sockets with other devices, and unknown ones, which send their ID alone (SMPC manual, Figure 3.20). */
static void others(void)
{
    static const uint8_t id[] = { 0xFF, 0x02, 0x16, 0x13, 0x15, 0x34, 0xE1, 0xE2, 0xE3, 0xF0, 0xF1, 0xFA, 0xFE };
    for (int n = 0; n < 200000; n++) {
        uint16_t want = 0;
        pad_port2_link = false;
        pad_begin();
        g_len = 0;
        put(0x16);
        for (int s = 0; s < 6; s++) {
            uint8_t d = id[rand() % 13];
            uint16_t held = (uint16_t)(rand() & 0xF8FF);
            int from = g_len;
            if (d >= 0xF0) put(d);
            else device(d, held);
            if ((d == 0x02 || d == 0x16) && from + 2 < 32) want |= held;
        }
        put(0xF0);
        answer(-1);
        uint16_t got = pad_collect();
        CHECK(got == want, "%04X, not %04X", got, want);
    }
}

/* Any 32 bytes at all: what lies behind them is not read as a pad. */
static void any(void)
{
    for (int n = 0; n < 300000; n++) {
        pad_port2_link = n & 1;
        pad_begin();
        g_len = 0;
        if (n & 2) put(0x16);
        answer(-1);
        g_n = 0;
        (void)pad_collect();
        int in = 0;
        for (int i = 0; i < g_n; i++) in += g_seen[i] == 0x61;                  /* SR lies behind OREG31: read once, at the end */
        CHECK(in == 1, "SR read %d times", in);
    }
}

int main(void)
{
    srand(1);
    no_tap();
    taps();
    others();
    any();
    printf("test_taps: %ld checks, %ld failed\n", checks, fails);
    return fails != 0;
}
