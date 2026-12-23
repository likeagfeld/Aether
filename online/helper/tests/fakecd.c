/* fakecd.c - see fakecd.h. Each register access costs ACCESS_NS; VDP2's field clock runs from the same clock. */
#include <stdlib.h>

#include "fakecd.h"

#define ACCESS_NS 500ull
#define TURN_NS   100ull
#define CMD_NS    40000ull
#define DONE_NS   100000ull
#define AUTH_NS   2000000000ull
#define FIELD_NS  16683000ull
#define VBL_NS    1400000ull
#define SECTOR_NS 3333333ull

uint32_t trace = 2166136261u;
uint32_t spinup_ms, wait_plays, drop_plays, sectors_on = 1, clock_on = 1, late_ns, zero_op;
uint64_t now_ns;
uint32_t put_words, put_sum;
static uint64_t cmok_at, answer_at, done_at[16], ready_at, play_at, auth_until;
static uint16_t hirq = 0x0001, cr[4], resp[4];
static uint32_t motor, play_fad, play_n, taken, data_word, data_fad;

uint32_t fake_word(uint32_t fad, uint32_t k) { return fad << 12 | k; }

void fake_args(int argc, char** argv)
{
    if (argc > 1) spinup_ms = (uint32_t)atoi(argv[1]);
    if (argc > 2) wait_plays = (uint32_t)atoi(argv[2]);
    if (argc > 3) drop_plays = (uint32_t)atoi(argv[3]);
    if (argc > 4) sectors_on = (uint32_t)atoi(argv[4]);
    if (argc > 5) clock_on = (uint32_t)atoi(argv[5]);
    if (argc > 6) late_ns = (uint32_t)atoi(argv[6]);
    if (argc > 7) zero_op = (uint32_t)atoi(argv[7]);
    cr[0] = 0x2100; cr[1] = 0x4101; cr[2] = 0x0100; cr[3] = 0x00A6;    /* a periodic report: paused at FAD 166 */
}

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
        for (int i = 0; i < 4; i++) cr[i] = 0;
        answer_at = cmok_at + late_ns;
        hirq |= 0x0001;
        cmok_at = 0;
    }
    if (answer_at && now_ns >= answer_at) {
        for (int i = 0; i < 4; i++) cr[i] = resp[i];
        answer_at = 0;
    }
    for (int i = 0; i < 16; i++) if (done_at[i] && now_ns >= done_at[i]) {
        hirq |= (uint16_t)(1u << i);
        done_at[i] = 0;
    }
}

static void answer(uint8_t status, uint16_t done, uint64_t after)
{
    resp[0] = (uint16_t)(status << 8);                      /* the CD report: status, CTRL/ADR and track, index, FAD */
    resp[1] = 0x4101;
    resp[2] = 0x0100;
    resp[3] = 150;
    cmok_at = now_ns + CMD_NS;
    for (int i = 0; i < 16; i++) if (done >> i & 1) done_at[i] = now_ns + after;
}

static void spin_up(void)
{
    if (!motor) { motor = 1; ready_at = now_ns + spinup_ms * 1000000ull; }
}

static void run_command(void)
{
    uint8_t op = (uint8_t)(cr[0] >> 8);
    uint8_t drive = motor && now_ns < ready_at ? 0x00 : play_n ? 0x03 : (motor ? 0x01 : 0x02);
    uint32_t n;
    switch (op) {
    case 0x00: answer(drive, 0, 0); return;
    case 0x10:
        if (wait_plays || now_ns < auth_until) {                       /* busy, or still authenticating */
            if (wait_plays) wait_plays--;
            answer(0x80 | drive, 0, 0);
            return;
        }
        answer(drive, 0, 0);
        if (drop_plays) { drop_plays--; return; }
        spin_up();
        play_fad = ((uint32_t)(cr[0] & 0x7F) << 16 | cr[1]);
        play_n = ((uint32_t)(cr[2] & 0x7F) << 16 | cr[3]);
        play_at = (ready_at > now_ns ? ready_at : now_ns) + SECTOR_NS;
        taken = 0;
        return;
    case 0x11: play_n = 0; answer(0x00, 0, 0); return;              /* FAD 0xFFFFFF: pause */
    case 0x51:
        answer(drive, 0, 0);
        resp[1] = resp[2] = 0;
        resp[3] = (uint16_t)available();
        return;
    case 0x63:
        n = cr[3] ? cr[3] : 1;
        if (available() < n) { answer(0x80 | drive, 0, 0); return; }
        answer(drive, 0x0002, DONE_NS);
        data_fad = play_fad + taken;
        taken += n;
        data_word = 0;
        return;
    case 0x64: answer(drive, 0x0002, DONE_NS); put_words = put_sum = 0; return;
    case 0x06: answer(drive, 0x0080, DONE_NS); return;
    case 0x48: if (cr[0] & 0xFF) { answer(drive, 0x0040, DONE_NS); return; }
        play_n = 0; answer(drive, 0x0040, DONE_NS); return;
    case 0x60: case 0x30: case 0x46: answer(drive, 0x0040, DONE_NS); return;
    case 0x75: answer(drive, 0x0200, DONE_NS); return;
    case 0xE0:
        spin_up();
        auth_until = (ready_at > now_ns ? ready_at : now_ns) + AUTH_NS;
        answer(drive, 0x0200, auth_until - now_ns);
        return;
    default: answer(0xFF, 0, 0); return;
    }
}

void host_turn(void) { now_ns += TURN_NS; }
static void seen(uint32_t v) { trace = (trace ^ v) * 16777619u; }

static void command(void)
{
    for (int i = 0; i < 4; i++) seen(cr[i]);
    uint32_t op = cr[0] >> 8;
    run_command();
    if (zero_op && op == zero_op) resp[0] = resp[1] = resp[2] = resp[3] = 0;
}

uint16_t host_hirq(void) { tick(); return hirq; }
void host_hirq_w(uint16_t v) { tick(); seen(0x10000u | v); hirq &= v; }
uint16_t host_cr(int n) { tick(); return cr[n]; }
void host_cr_w(int n, uint16_t v) { tick(); answer_at = 0; cr[n] = v; if (n == 3) command(); }
uint32_t host_data(void)
{
    tick();
    uint32_t v = fake_word(data_fad + data_word / 512u, data_word % 512u);
    data_word++;
    return v;
}
void host_data_w(uint32_t v) { tick(); put_words++; put_sum = put_sum * 31u + v; }
uint16_t host_tvstat(void) { tick(); return clock_on && now_ns % FIELD_NS < VBL_NS ? 8 : 0; }
