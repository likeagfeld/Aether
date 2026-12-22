/* ccdread_main.c - cdread.c on the host for test_cdread: a fake CD block on a simulated clock (each register access
 * ACCESS_NS) and VDP2's field clock from it. argv: spin-up ms (the drive in standby), Play commands answered WAIT,
 * Play commands taken and then dropped, sectors (0: none ever come), field clock (0: stopped). Reads 3 sectors at
 * lba 100 and prints "ret R ok|bad S" (S: simulated seconds). */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "cdread.h"

#define ACCESS_NS 500ull
#define CMD_NS    40000ull
#define DONE_NS   100000ull
#define FIELD_NS  16683000ull
#define VBL_NS    1400000ull
#define SECTOR_NS 3333333ull

static uint64_t now_ns, cmok_at, done_at, ready_at, play_at;
static uint16_t hirq = 0x0001, done_bits, cr[4], resp[4];
static uint32_t spinup_ms, wait_plays, drop_plays, sectors_on = 1, clock_on = 1, motor;
static uint32_t play_fad, play_n, taken, data_word, data_fad;

static uint32_t available(void)
{
    if (!sectors_on || !play_n || now_ns < play_at) return 0;
    uint64_t came = (now_ns - play_at) / SECTOR_NS + 1;
    if (came > play_n) came = play_n;
    return (uint32_t)came - taken;
}

static void tick(void)
{
    now_ns += ACCESS_NS;
    if (cmok_at && now_ns >= cmok_at) {
        for (int i = 0; i < 4; i++) cr[i] = resp[i];
        hirq |= 0x0001;
        cmok_at = 0;
    }
    if (done_at && now_ns >= done_at) {
        hirq |= done_bits;
        done_at = 0;
    }
}

static void answer(uint8_t status, uint16_t done)
{
    resp[0] = (uint16_t)(status << 8);
    resp[1] = resp[2] = 0;
    resp[3] = 0;
    cmok_at = now_ns + CMD_NS;
    if (done) { done_bits = done; done_at = now_ns + DONE_NS; }
}

static void command(void)
{
    uint8_t op = (uint8_t)(cr[0] >> 8), drive = play_n ? 0x03 : (motor ? 0x01 : 0x02);
    switch (op) {
    case 0x10:
        if (wait_plays) { wait_plays--; answer(0x80 | drive, 0); return; }
        answer(0x00, 0);
        if (drop_plays) { drop_plays--; return; }
        if (!motor) { motor = 1; ready_at = now_ns + spinup_ms * 1000000ull; }
        play_fad = ((uint32_t)(cr[0] & 0x7F) << 16 | cr[1]);
        play_n = ((uint32_t)(cr[2] & 0x7F) << 16 | cr[3]);
        play_at = (ready_at > now_ns ? ready_at : now_ns) + SECTOR_NS;
        taken = 0;
        return;
    case 0x51:
        answer(drive, 0);
        resp[3] = (uint16_t)available();
        return;
    case 0x63:
        if (!available()) { answer(0x80 | drive, 0); return; }
        answer(drive, 0x0002);
        data_fad = play_fad + taken++;
        data_word = 0;
        return;
    case 0x06: answer(drive, 0x0080); return;
    case 0x48: if (cr[0] & 0xFF) { answer(drive, 0x0040); return; }
        play_n = 0; answer(drive, 0x0040); return;
    case 0x60: case 0x30: case 0x46: answer(drive, 0x0040); return;
    case 0x75: answer(drive, 0x0200); return;
    default: answer(0xFF, 0); return;
    }
}

uint16_t host_hirq(void) { tick(); return hirq; }
void host_hirq_w(uint16_t v) { tick(); hirq &= v; }
uint16_t host_cr(int n) { tick(); return cr[n]; }
void host_cr_w(int n, uint16_t v) { tick(); cr[n] = v; if (n == 3) command(); }
uint32_t host_data(void) { tick(); return data_fad << 12 | data_word++; }
uint16_t host_tvstat(void) { tick(); return clock_on && now_ns % FIELD_NS < VBL_NS ? 8 : 0; }

int main(int argc, char** argv)
{
    static uint32_t out[3 * 512];
    if (argc > 1) spinup_ms = (uint32_t)atoi(argv[1]);
    if (argc > 2) wait_plays = (uint32_t)atoi(argv[2]);
    if (argc > 3) drop_plays = (uint32_t)atoi(argv[3]);
    if (argc > 4) sectors_on = (uint32_t)atoi(argv[4]);
    if (argc > 5) clock_on = (uint32_t)atoi(argv[5]);
    int r = cd_start();
    if (!r) r = cd_read(100, 3, out, sizeof out);
    int good = 1;
    for (uint32_t k = 0; k < 3 * 512; k++) good &= out[k] == ((250u + k / 512) << 12 | k % 512);
    printf("ret %d %s %.1f\n", r, good ? "ok" : "bad", (double)now_ns / 1e9);
    return 0;
}
