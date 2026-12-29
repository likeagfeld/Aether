/* menu/host-tests/test_sattimeout.c -- exec_cmd's bounded HIRQ wait over the real menu/lib/satiator/satiator.c
 * (-DSAT_HOST_TEST); the fake registers count the accesses, so the tests check poll counts. BSD-3-Clause. */
#include "th.h"
#include "satiator.h"
#include "stall.h"

/* DATA_HANG: every HIRQ bit but DRDY is set, so the command phase always succeeds at once and only buffer_xfer's own
 * DRDY wait can time out. NEVER: the command phase hangs. */
typedef enum { NEVER, ALWAYS, DATA_HANG, DELAY } resp_t;
static resp_t g_mode = NEVER;
static uint32_t g_polls;
static uint16_t g_hirq;
static uint16_t g_cr[4];
static uint32_t g_datatrns;

/* DELAY: every command is answered at once except the op g_slow_op, held for g_delay HIRQ reads. Every VB_POLLS reads
 * (1/60 s) the test runs the V-blank's watchdog step, with a frame beat that never moves inside the call. */
#define VB_POLLS 11905u
static uint16_t g_slow_op;
static uint32_t g_delay, g_left;
static om_stall g_st;
static uint32_t g_beat, g_vbl, g_hint, g_show, g_unhint;
static void vbl(void)
{
    int ev = om_stall_step(&g_st, g_beat, s_diag.busy != 0);
    g_vbl++;
    g_hint += ev == OM_STALL_HINT;
    g_show += ev == OM_STALL_SHOW;
    g_unhint += ev == OM_STALL_UNHINT;
}

static uint32_t g_wcalls, g_wbad;
static uint16_t g_wbits;
static void wait_hook(volatile uint16_t *hirq, uint16_t bit)
{   /* the launcher's eye would work here: only counted, and the register it is handed must be the HIRQ one */
    g_wcalls++;
    g_wbits |= bit;
    if (hirq != &g_hirq) g_wbad++;
}

volatile uint16_t *sat_test_hirq(void)
{
    g_polls++;
    if (g_mode == DELAY) {
        if (!(g_polls % VB_POLLS)) vbl();
        if (g_cr[0]) {                                /* a command was just written */
            g_left = (g_cr[0] >> 8) == g_slow_op ? g_delay : 0;
            g_cr[0] = 0;
        }
        if (g_left) { g_left--; g_hirq = 0; }
        else g_hirq = 0xFFFF;
    }
    if (g_mode == ALWAYS)
        g_hirq = 0xFFFF;   /* force "every awaited bit already set" before the caller's read/write lands */
    else if (g_mode == DATA_HANG)
        g_hirq = 0xFFFD;   /* everything set except bit1 (HIRQ_DRDY=0x0002, internal to satiator.c, not
                             * in satiator.h -- the public header), forever */
    return &g_hirq;
}

volatile uint16_t *sat_test_cr(int n)
{
    n &= 3;
    /* Forced on every access, as exec_cmd writes CR1-CR4 before it reads them. CR3 = 2: is_satiator_present()'s MPEG
     * version byte. CR1 = 0: success; else the DATA_HANG timeout would read as a protocol error. */
    if (g_mode == ALWAYS && n == 2)
        g_cr[2] = 2;
    if ((g_mode == ALWAYS || g_mode == DATA_HANG) && n == 0)
        g_cr[0] = 0;
    return &g_cr[n];
}
volatile uint32_t *sat_test_datatrns(void) { return &g_datatrns; }
void sat_test_reset_mode(void);   /* satiator.c, SAT_HOST_TEST-only: cur_mode is file-static there */

static void reset(resp_t m)
{
    g_mode = m; g_polls = 0; g_hirq = 0; g_cr[0] = g_cr[1] = g_cr[2] = g_cr[3] = 0;
    if (m == ALWAYS)
        g_cr[2] = 2;   /* a real Satiator's MPEG version byte; anything else reads as "not present" */
    sat_test_reset_mode();
}

int main(void)
{
    int rc;

    /* Scenario 1: the Satiator never answers. exec_cmd's CMOK wait in s_mode(s_api)'s 0xE000 call must give up after
     * SAT_HIRQ_WAIT_CAP reads */
    reset(NEVER);
    rc = s_mode(s_api);
    printf("test_sattimeout: NEVER -> s_mode(s_api) rc=%d polls=%u (cap=%u)\n", rc, g_polls, SAT_HIRQ_WAIT_CAP);
    CHECK_INT(rc, SAT_ETIMEDOUT);
    /* the reads, plus the one write that clears the register before the wait */
    CHECK_INT(g_polls, (long long)SAT_HIRQ_WAIT_CAP + 1);

    /* Scenario 2: the same through s_open(), which calls buffer_write() first: that timeout must be returned at once.
     * 2 x (CAP + 1) polls would mean it was ignored and the next command sent. */
    reset(NEVER);
    rc = s_open("/aether/GAMES.DB", FA_READ | FA_OPEN_EXISTING);
    printf("test_sattimeout: NEVER -> s_open rc=%d polls=%u\n", rc, g_polls);
    CHECK_INT(rc, SAT_ETIMEDOUT);
    CHECK_INT(g_polls, (long long)SAT_HIRQ_WAIT_CAP + 1);
    /* the hang watchdog's SAT row (satiator.h s_diag): two timeouts so far, the last one the write_buffer (0x9100)
     * that starts s_open; nothing completed yet. s_diag is never reset: the counts are running totals */
    CHECK_INT(s_diag.tmo, 2);
    CHECK_INT(s_diag.tmo_cmd, 0x9100);
    CHECK_INT(s_diag.ok, 0);
    CHECK_INT(s_diag.busy, 0x9100);                 /* a timeout leaves the card busy: the time after it is stuck too */
    reset(ALWAYS);
    rc = s_close(3);                                 /* c_close (MPED) + get_status: two completed at once */
    CHECK_INT(rc, 0);
    CHECK_INT(s_diag.ok, 2);
    CHECK_INT(s_diag.tmo, 2);
    CHECK_INT(s_diag.max_polls, 0);                  /* polls past the first read: none */
    CHECK_INT(s_diag.busy, 0);                       /* an answer clears it */

    /* Scenario 2a: the data phase hangs, not the command phase: s_read()'s commands succeed at once, then
     * buffer_xfer's DRDY wait never ends. The timeout must be returned, not a zero-byte read */
    reset(DATA_HANG);
    {
        uint8_t buf[4];
        rc = s_read(0, buf, 0);
    }
    printf("test_sattimeout: DATA_HANG -> s_read rc=%d polls=%u\n", rc, g_polls);
    CHECK_INT(rc, SAT_ETIMEDOUT);
    CHECK(g_polls > SAT_HIRQ_WAIT_CAP && g_polls <= SAT_HIRQ_WAIT_CAP + 64u);   /* one capped wait */

    /* Scenario 2b: the same through s_stat(NULL,...), the folder listing's path: a timeout, not a plausible-looking
     * length */
    reset(DATA_HANG);
    {
        uint32_t sb[20];
        rc = s_stat(NULL, (s_stat_t *)sb, (int)sizeof sb - 4);
    }
    printf("test_sattimeout: DATA_HANG -> s_stat(NULL) rc=%d polls=%u\n", rc, g_polls);
    CHECK_INT(rc, SAT_ETIMEDOUT);
    CHECK(g_polls > SAT_HIRQ_WAIT_CAP && g_polls <= SAT_HIRQ_WAIT_CAP + 64u);

    /* s_opendir's buffer_write data phase (satiator.c) under the same DATA_HANG */
    reset(DATA_HANG);
    {
        static uint32_t name32[4];
        memcpy(name32, "/x", 3);
        rc = s_opendir((const char *)name32);
    }
    printf("test_sattimeout: DATA_HANG -> s_opendir rc=%d polls=%u\n", rc, g_polls);
    CHECK_INT(rc, SAT_ETIMEDOUT);
    CHECK(g_polls > SAT_HIRQ_WAIT_CAP && g_polls <= SAT_HIRQ_WAIT_CAP + 64u);

    /* a data phase's DRDY timeout (above) never marks the card busy */
    CHECK_INT(s_diag.busy, 0);

    /* three s_opendir calls in one frame, each held ~2.5 s by the card (1,785,714 reads at ~1.4 us): the watchdog
     * sees a busy card and shows the hint each time, never the HANG */
    reset(DELAY);
    memset(&g_st, 0, sizeof g_st);
    g_slow_op = 0xAA;                                /* c_opendir */
    g_delay = 1785714u;
    {
        static uint32_t name32[4];
        int k;
        memcpy(name32, "/x", 3);
        for (k = 0; k < 3; k++) {
            CHECK_INT(s_opendir((const char *)name32), 0);
            CHECK_INT(s_diag.busy, 0);
            vbl(); vbl();                             /* the CPU between the commands */
        }
    }
    printf("test_sattimeout: DELAY 3 x 2.5 s -> V-blanks %u, hints %u, unhints %u, HANG %u, max_polls %u cmd %04X\n",
           g_vbl, g_hint, g_unhint, g_show, s_diag.max_polls, s_diag.max_cmd);
    CHECK(g_vbl >= 450u);
    CHECK_INT(g_show, 0);
    CHECK_INT(g_hint, 3);
    CHECK_INT(g_unhint, 3);
    CHECK_INT(s_diag.max_cmd, 0xAA00);
    CHECK(s_diag.max_polls >= 1785714u);
    /* one command held 21 s (still under the ~28 s cap): that is shown, at 20 s */
    g_delay = 15000000u;
    g_show = 0;
    {
        static uint32_t name32[4];
        memcpy(name32, "/y", 3);
        CHECK_INT(s_opendir((const char *)name32), 0);
    }
    CHECK_INT(g_show, 1);
    CHECK_INT(s_diag.busy, 0);

    /* satiator.h s_wait_fn (the launcher's eye in the card's waits): the hook runs every SAT_WAIT_POLLS polls of a
     * held wait, is told the bit the wait is for, and the command still completes; unset, never */
    g_delay = 102400u;
    {
        static uint32_t name32[4];
        memcpy(name32, "/z", 3);
        g_wcalls = 0;
        CHECK_INT(s_opendir((const char *)name32), 0);
        CHECK_INT(g_wcalls, 0);
        s_wait_fn = wait_hook;
        CHECK_INT(s_opendir((const char *)name32), 0);
        s_wait_fn = 0;
    }
    printf("test_sattimeout: DELAY 102,400 polls with s_wait_fn -> %u calls, bits seen %04X\n", g_wcalls, g_wbits);
    CHECK(g_wcalls >= 102400u / SAT_WAIT_POLLS - 2u && g_wcalls <= 102400u / SAT_WAIT_POLLS + 2u);
    CHECK(g_wbits == 0x0001u || g_wbits == 0x0801u);         /* CMOK, and MPED once the command was taken */
    CHECK_INT(g_wbad, 0);

    /* A Satiator that answers at once is not reported as "no response", and needs only a handful of register reads */
    reset(ALWAYS);
    rc = s_mode(s_api);
    printf("test_sattimeout: ALWAYS -> s_mode(s_api) rc=%d polls=%u\n", rc, g_polls);
    CHECK_INT(rc, 0);
    CHECK(g_polls > 0 && g_polls < 1000u);

    return th_done("test_sattimeout");
}
