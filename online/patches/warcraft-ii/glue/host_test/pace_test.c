/*
 * pace_test.c -- host test of the bring-up barrier pace gate (RCA
 * docs/wc2/bringup-overrun-rca.md sec. 5). Compiles glue/barrier.c ITSELF
 * (#include below) against fakes, with an asynchronous SIGALRM "V-Blank"
 * that advances xb_g.vbl / service_count / live_vbl the way the glue's VBL
 * hook does. The fake library exchange records the VBL at entry and at
 * return; the gap of exchange n+1 = entry(n+1) - return(n).
 *
 * Build variants (tests/test_glue_barrier_pace.py):
 *   no define                       release: the gate is not compiled
 *   -DXB_BARRIER_PACE -DTEST_PACE=n port field barrier_pace = n
 *   ... -DXB_BARRIER_PACE_FORCE=n   verification override (field left 0)
 *   -DEXPECT_PACE=n                 what the trace must show (0 = back to back)
 *
 * Review b01896b items F1/F4: the fake exchange mirrors lockstep.c can_block
 * (masked / ISR / service off / SCU VBLK-IN mask -> D6000004 at once), the
 * fake check_word records when it was sampled (a packet sent stale = RED),
 * the ticker can freeze live_vbl (library recovery: vbl ticks, live does
 * not) and can post one library recovery inside a pace wait.
 *
 * usage: pace_test <scenario>; prints PASS/FAIL lines, exit 1 on any FAIL.
 * u32 is 'unsigned long' in xb_types.h (32-bit on SH-2); on an LP64 host the
 * shim below maps it to 32 bits so the glue's _Static_asserts hold.
 */
#include <setjmp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>

#define long int
#include "../xb_types.h"
#undef long

#include "../barrier.c"

#ifndef TEST_PACE
#define TEST_PACE 0
#endif
#ifndef EXPECT_PACE
#define EXPECT_PACE 0
#endif

#define TICK_US 200          /* one fake VBL; 7200 VBLs = 1.44 s */
#define MAX_TR  20000

struct xb_glue xb_g;
const u8 XB_LIB_BASE[16];
static struct xb_info fake_info;

/* check_word sampling time: the exchange measures how stale it is */
static volatile u32 check_vbl, check_called, max_stale;
static u32 fake_check(void)
{
    check_vbl = xb_g.vbl;
    check_called = 1;
    return 0x12345678UL;
}

static volatile u32 fake_sr, fake_isr, fake_scu_shadow;

const struct xb_port XB_PORT = {
    .magic = XB_PORT_MAGIC,
    .check_word = fake_check,
    .scu_mask_shadow = &fake_scu_shadow,
#ifdef XB_BARRIER_PACE
    .barrier_pace = TEST_PACE,
#endif
};

/* ---- the asynchronous V-Blank ---------------------------------------- */
static volatile sig_atomic_t ticker_on;
static volatile u32 live_freeze_from, live_freeze_to; /* vbl window: live_vbl frozen */
static volatile u32 recover_armed, in_exchange, n_tr_v;

static void on_tick(int sig)
{
    (void)sig;
    if (ticker_on) {
        xb_g.vbl++;
        xb_g.service_count++;
        if (xb_g.vbl - live_freeze_from >= live_freeze_to - live_freeze_from)
            xb_g.live_vbl++;            /* outside the window (default: empty) */
        /* one library recovery, posted where a stale sample would miss it:
         * paced builds inside the pace wait (1 VBL after the stamp), builds
         * that never wait (pace 0) inside an exchange */
        if (recover_armed &&
#if defined(XB_BARRIER_PACE) && EXPECT_PACE > 0
            !in_exchange && xb_g.vbl - xb_pace_last == 1
#else
            in_exchange
#endif
            ) {
            fake_info.errorRecoveriesCount++;
            recover_armed = 0;
        }
    }
}

static void ticker_start(void)
{
    struct sigaction sa;
    struct itimerval it;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_tick;
    sa.sa_flags = SA_RESTART;
    sigaction(SIGALRM, &sa, 0);
    it.it_interval.tv_sec = 0;
    it.it_interval.tv_usec = TICK_US;
    it.it_value = it.it_interval;
    setitimer(ITIMER_REAL, &it, 0);
}

/* ---- fake library ----------------------------------------------------- */
static u32 tr_in[MAX_TR], tr_out[MAX_TR], tr_kind[MAX_TR], n_tr;
static u32 tr_rec[MAX_TR], tr_clean[MAX_TR];   /* recoveries at entry, pad_a sent */
static u32 queued;            /* calls that return at once (lib queue holds packets) */
static u32 arrive_after;      /* barrier: return the matching pair on call # >= this */
static u32 never_clean;       /* clean handshake: peer never clean */
static u32 run_kind, run_info, run_len;

static void wait_one_tick(void)
{
    u32 v = xb_g.vbl;
    unsigned long guard = 0;
    while (xb_g.vbl == v)
        if (++guard > 4000000000UL) {
            printf("FAIL fake exchange: ticker dead in line mode\n");
            exit(1);
        }
}

/* lockstep.c can_block, same order and details: the real one runs at the
 * top of xb_exchange_checked, which this fake replaces */
static void fake_can_block(void)
{
    if (fake_isr) {
        xb_g.detail = 4;
        xb_fatal(XB_E_MASKED);
    }
    if ((fake_sr & 0xF0u) == 0xF0u) {
        xb_g.detail = 1;
        xb_fatal(XB_E_MASKED);
    }
    if (!xb_g.service) {
        xb_g.detail = 2;
        xb_fatal(XB_E_MASKED);
    }
    if (fake_scu_shadow & 1u) {
        xb_g.detail = 3;
        xb_fatal(XB_E_MASKED);
    }
}

void xb_exchange_checked(struct xb_pkt *local)
{
    u32 i = n_tr;
    fake_can_block();
    in_exchange = 1;
    if (check_called) {
        u32 st = xb_g.vbl - check_vbl;  /* VBLs since make_pkt sampled check_word */
        if (st > max_stale)
            max_stale = st;
        check_called = 0;
    }
    if (i < MAX_TR) {
        tr_in[i] = xb_g.vbl;
        tr_rec[i] = fake_info.errorRecoveriesCount;
        tr_clean[i] = local->pad_a;
    }
    if (local->kind != run_kind || local->info != run_info) {
        run_kind = local->kind;
        run_info = local->info;
        run_len = 0;
    }
    run_len++;
    if (queued)
        queued--;
    else
        wait_one_tick();               /* a real exchange spans >= 1 VBL */
    xb_g.m = *local;
    xb_g.s = *local;
    if (local->kind == XB_K_CLEAN) {
        if (never_clean)
            xb_g.m.pad_a = xb_g.s.pad_a = 0;
    } else if (local->kind != XB_K_KEEPALIVE && run_len < arrive_after) {
        xb_g.m.kind = xb_g.s.kind = XB_K_FRAME;   /* peer not there yet */
    }
    xb_g.step++;
    xb_g.detail = 0;
    if (i < MAX_TR) {
        tr_out[i] = xb_g.vbl;
        tr_kind[i] = local->kind;
    }
    n_tr++;
    n_tr_v = n_tr;
    in_exchange = 0;
}

static jmp_buf jb;
static u32 fatal_code, fatal_detail, fatal_live;

void xb_fatal(u32 code)
{
    fatal_code = code;
    fatal_detail = xb_g.detail;
    fatal_live = xb_g.live_vbl;
    longjmp(jb, 1);
}

u32 xb_get_sr(void) { return fake_sr; }
void xb_set_sr(u32 sr) { fake_sr = sr; }
u32 xb_in_interrupt(void) { return fake_isr; }
const struct xb_info *xb_get_info(void) { return &fake_info; }
s32 xb_ptr_in_lib(const void *p, u32 len) { (void)p; (void)len; return 1; }
void xb_vbl_reinstall(void) {}
u32 xb_is_barrier_kind(u32 k)
{
    return k == XB_K_HELLO || k == XB_K_SEED || k == XB_K_OPTS || k == XB_K_CLEAN ||
           k == XB_K_BAR_PRE || k == XB_K_BAR_POST || k == XB_K_END ||
           k == XB_K_LONG_BEGIN || k == XB_K_LONG_END || k == XB_K_KEEPALIVE;
}

/* ---- checks ------------------------------------------------------------ */
static int fails;

static void check(int ok, const char *name)
{
    printf("%s %s\n", ok ? "PASS" : "FAIL", name);
    if (!ok)
        fails++;
}

static void reset(void)
{
    ticker_on = 0;
    memset((void *)&xb_g, 0, sizeof xb_g);
    xb_g.active = 1;
    xb_g.service = 1;
    xb_g.vbl = 1000;
    xb_g.live_vbl = 1000;
    xb_g.service_count = 1000;
    xb_g.expect_tag = 0xFFFFFFFFUL;
    xb_g.info = &fake_info;
#ifdef XB_BARRIER_PACE
    xb_pace_last = 0;                   /* scenarios independent of order */
#endif
    n_tr = 0;
    queued = 0;
    arrive_after = 3;
    never_clean = 0;
    run_kind = run_info = run_len = 0;
    fatal_code = 0;
    fatal_detail = 0;
    fake_sr = fake_isr = fake_scu_shadow = 0;
    check_vbl = check_called = max_stale = 0;
    live_freeze_from = live_freeze_to = 0;
    recover_armed = in_exchange = n_tr_v = 0;
    memset(&fake_info, 0, sizeof fake_info);
}

/* min gap and number of zero gaps over exchanges [from, n_tr) */
static void gaps(u32 from, u32 *min_gap, u32 *zero)
{
    u32 i, g;
    *min_gap = 0xFFFFFFFFUL;
    *zero = 0;
    for (i = from + 1; i < n_tr && i < MAX_TR; i++) {
        g = tr_in[i] - tr_out[i - 1];
        if (g < *min_gap)
            *min_gap = g;
        if (g == 0)
            (*zero)++;
    }
}

static void expect_pace(const char *what, u32 from)
{
    char name[96];
    u32 mg, z;
    gaps(from, &mg, &z);
    printf("INFO %s: %lu exchanges, min gap %lu VBL, %lu back-to-back\n", what,
           (unsigned long)(n_tr - from), (unsigned long)mg, (unsigned long)z);
#if EXPECT_PACE == 0
    snprintf(name, sizeof name, "%s: back-to-back exchanges (pace 0 = today)", what);
    check(z > 0, name);
#else
    snprintf(name, sizeof name, "%s: no gap below %d VBL", what, EXPECT_PACE);
    check(mg >= EXPECT_PACE && mg != 0xFFFFFFFFUL, name);
#endif
}

/* HELLO, a 16-B option sync (2 OPTS chunks + clean), SEED, clean: the
 * bring-up sequence of RCA sec. 1, with a prefilled lib queue (q = 2 at open
 * plus catch-up) so the lib returns at once for the first exchanges. */
static void scen_bringup(void)
{
    u8 opts[16];
    u32 seed = 0x5EED5EEDUL;
    reset();
    memset(opts, 0x5A, sizeof opts);
    queued = 6;
    ticker_on = 1;
    if (setjmp(jb)) {
        printf("FAIL bringup: halted %08lx detail %lu\n", (unsigned long)fatal_code,
               (unsigned long)fatal_detail);
        fails++;
        return;
    }
    xb_barrier_ex(XB_K_HELLO, 0x57433203UL, XB_NULL, XB_BF_CMP_HASH, XB_NULL);
    xb_sync_block(opts, sizeof opts);
    xb_barrier_ex(XB_K_SEED, seed, &seed, XB_BF_CMP_HASH, XB_NULL);
    clean_handshake();
    ticker_on = 0;
    expect_pace("bringup", 0);
    {
        u32 i, kinds = 0;
        for (i = 0; i < n_tr; i++)
            kinds |= (tr_kind[i] == XB_K_HELLO) | (tr_kind[i] == XB_K_OPTS) << 1 |
                     (tr_kind[i] == XB_K_SEED) << 2 | (tr_kind[i] == XB_K_CLEAN) << 3;
        check(kinds == 0xF, "bringup: HELLO, OPTS, SEED and CLEAN all exchanged");
    }
    /* F4: make_pkt samples check_word AFTER the wait (WC2's pacing point and
     * seed): at most the 1 VBL an exchange may straddle, never pace VBLs */
    printf("INFO bringup: check_word at most %lu VBL stale at send\n",
           (unsigned long)max_stale);
    check(max_stale <= 1, "bringup: check_word sampled after the pace wait (<= 1 VBL stale)");
}

/* F4: one library recovery posted during a pace wait must be reported in
 * the very next CLEAN packet (the counters are sampled after the wait), not
 * one exchange late. Packet i is unclean iff the recovery count at its entry
 * differs from the one at entry i-1 (sampling sits right before entry). */
static void scen_clean_recover(void)
{
    u32 i, bad, unclean;
    reset();
    queued = 0;                         /* every exchange spans a VBL */
    recover_armed = 1;
    ticker_on = 1;
    if (setjmp(jb)) {
        printf("FAIL clean_recover: halted %08lx detail %lu\n",
               (unsigned long)fatal_code, (unsigned long)fatal_detail);
        fails++;
        return;
    }
    clean_handshake();
    ticker_on = 0;
    bad = unclean = 0;
    for (i = 0; i < n_tr && i < MAX_TR; i++) {
        u32 want = (i == 0 ? tr_rec[0] == 0 : tr_rec[i] == tr_rec[i - 1]);
        unclean += !tr_clean[i];
        if (tr_clean[i] != want) {
            if (!bad)
                printf("INFO clean_recover: exchange %lu sent clean=%lu, recoveries %lu -> %lu\n",
                       (unsigned long)i, (unsigned long)tr_clean[i],
                       (unsigned long)(i ? tr_rec[i - 1] : 0), (unsigned long)tr_rec[i]);
            bad++;
        }
    }
    printf("INFO clean_recover: %lu exchanges, %lu unclean, %lu recoveries, %lu late\n",
           (unsigned long)n_tr, (unsigned long)unclean,
           (unsigned long)fake_info.errorRecoveriesCount, (unsigned long)bad);
    check(fake_info.errorRecoveriesCount == 1 && unclean == 1,
          "clean_recover: the recovery happened and one packet reported it");
    check(bad == 0, "clean_recover: reported in the next packet (counters sampled after the wait)");
}

/* F4: during a library recovery vbl ticks and live_vbl does not; the pace
 * counts vbl, so the gaps stay pace VBLs (a live_vbl clock would stall the
 * barrier for the whole recovery). */
static void scen_live_freeze(void)
{
    u32 i, g, mx;
    reset();
    arrive_after = 40;
    live_freeze_from = xb_g.vbl + 5;
    live_freeze_to = xb_g.vbl + 85;
    ticker_on = 1;
    if (setjmp(jb)) {
        printf("FAIL live_freeze: halted %08lx detail %lu\n",
               (unsigned long)fatal_code, (unsigned long)fatal_detail);
        fails++;
        return;
    }
    xb_barrier_ex(XB_K_HELLO, 1, XB_NULL, XB_BF_CMP_HASH, XB_NULL);
    ticker_on = 0;
    mx = 0;
    for (i = 1; i < n_tr && i < MAX_TR; i++) {
        g = tr_in[i] - tr_out[i - 1];
        if (g > mx)
            mx = g;
    }
    printf("INFO live_freeze: %lu exchanges, max gap %lu VBL, live_vbl moved %lu of %lu VBLs\n",
           (unsigned long)n_tr, (unsigned long)mx,
           (unsigned long)(xb_g.live_vbl - 1000), (unsigned long)(xb_g.vbl - 1000));
    expect_pace("live_freeze", 0);
    check(mx <= (EXPECT_PACE > 1 ? EXPECT_PACE : 1) + 3,
          "live_freeze: pace counts vbl, not live_vbl (no gap above pace + 3)");
}

/* F1 (D23): a barrier that cannot tick (masked, in an ISR, service off, SCU
 * VBLK-IN masked) right after a paced exchange must halt D6000004 at once
 * from can_block, with can_block's DETAIL -- never spin the pace wait into
 * FD1B. Ticker off: masked means no VBL. */
static void scen_masked(const char *name, int clean, u32 sr, u32 isr, u32 service,
                        u32 shadow, u32 detail)
{
    char msg[128];
    reset();
    queued = 1000;
#ifdef XB_BARRIER_PACE
    xb_pace_last = xb_g.vbl;            /* the previous paced exchange just returned */
#endif
    fake_sr = sr;
    fake_isr = isr;
    xb_g.service = service;
    fake_scu_shadow = shadow;
    if (setjmp(jb) == 0) {
        if (clean)
            clean_handshake();
        else
            xb_barrier(1, XB_K_HELLO);
        check(0, "masked: returned without a tick");
        return;
    }
    printf("INFO masked_%s: halt %08lx detail %lu, %lu exchanges\n", name,
           (unsigned long)fatal_code, (unsigned long)fatal_detail, (unsigned long)n_tr);
    snprintf(msg, sizeof msg, "masked_%s: D6000004 DETAIL %lu at the first exchange, no pace spin",
             name, (unsigned long)detail);
    check(fatal_code == XB_E_MASKED && fatal_detail == detail && n_tr == 0, msg);
}

/* clean handshake alone, all exchanges returned at once by the lib */
static void scen_clean(void)
{
    reset();
    queued = 1000;
    ticker_on = 1;
    if (setjmp(jb)) {
        printf("FAIL clean: halted %08lx\n", (unsigned long)fatal_code);
        fails++;
        return;
    }
    clean_handshake();
    clean_handshake();
    ticker_on = 0;
    expect_pace("clean", 0);
}

/* keepalive_exchange is never paced (D23: it runs in masked long ops) */
static void scen_keepalive(void)
{
    u32 mg, z;
    reset();
    queued = 1000;
    ticker_on = 1;
    if (setjmp(jb)) {
        printf("FAIL keepalive: halted %08lx\n", (unsigned long)fatal_code);
        fails++;
        return;
    }
    xb_barrier_ex(XB_K_LONG_BEGIN, 600, XB_NULL, XB_BF_CMP_HASH, XB_NULL);
    {
        u32 from = n_tr, i;
        for (i = 0; i < 6; i++)
            keepalive_exchange();
        ticker_on = 0;
        gaps(from, &mg, &z);
        printf("INFO keepalive: min gap %lu, %lu back-to-back of 5\n",
               (unsigned long)mg, (unsigned long)z);
        check(z > 0, "keepalive: not paced (back-to-back keepalives allowed)");
    }
}

/* peer never arrives: the barrier's own live-VBL timeout, same code and
 * detail as without the gate, within pace VBLs of the same bound */
static void scen_timeout_barrier(void)
{
    u32 start;
    reset();
    arrive_after = 0xFFFFFFFFUL;
    ticker_on = 1;
    start = xb_g.live_vbl;
    if (setjmp(jb) == 0) {
        xb_barrier_ex(XB_K_HELLO, 1, XB_NULL, XB_BF_CMP_HASH, XB_NULL);
        ticker_on = 0;
        check(0, "timeout_barrier: barrier returned with no peer");
        return;
    }
    ticker_on = 0;
    printf("INFO timeout_barrier: halt %08lx detail %lu after %lu live VBLs, %lu exchanges\n",
           (unsigned long)fatal_code, (unsigned long)fatal_detail,
           (unsigned long)(fatal_live - start), (unsigned long)n_tr);
    check(fatal_code == XB_E_BAR_TIMEOUT && fatal_detail == 0,
          "timeout_barrier: XB_E_BAR_TIMEOUT, detail unchanged (0)");
    check(fatal_live - start > XB_BARRIER_TIMEOUT_VBLS &&
          fatal_live - start <= XB_BARRIER_TIMEOUT_VBLS + 4 + EXPECT_PACE,
          "timeout_barrier: halts at the 7200 live-VBL bound (+ <= pace + 4)");
}

static void scen_timeout_clean(void)
{
    u32 start;
    reset();
    never_clean = 1;
    ticker_on = 1;
    start = xb_g.live_vbl;
    if (setjmp(jb) == 0) {
        clean_handshake();
        ticker_on = 0;
        check(0, "timeout_clean: handshake returned with an unclean peer");
        return;
    }
    ticker_on = 0;
    printf("INFO timeout_clean: halt %08lx detail %lu after %lu live VBLs\n",
           (unsigned long)fatal_code, (unsigned long)fatal_detail,
           (unsigned long)(fatal_live - start));
    check(fatal_code == XB_E_BAR_TIMEOUT && fatal_detail == 3,
          "timeout_clean: FD1B DETAIL 3 unchanged");
    check(fatal_live - start > XB_BARRIER_TIMEOUT_VBLS &&
          fatal_live - start <= XB_BARRIER_TIMEOUT_VBLS + 4 + EXPECT_PACE,
          "timeout_clean: halts at the 7200 live-VBL bound (+ <= pace + 4)");
}

/* VBL dead (no tick ever): must halt, never hang, with the loop's detail */
static void scen_notick(int clean)
{
    reset();
    queued = 0xFFFFFFFFUL;
    arrive_after = 0xFFFFFFFFUL;
    never_clean = 1;
    if (setjmp(jb) == 0) {
        if (clean)
            clean_handshake();
        else
            xb_barrier_ex(XB_K_HELLO, 1, XB_NULL, XB_BF_CMP_HASH, XB_NULL);
        check(0, "notick: returned with no VBL");
        return;
    }
    printf("INFO notick_%s: halt %08lx detail %lu after %lu exchanges\n",
           clean ? "clean" : "barrier", (unsigned long)fatal_code,
           (unsigned long)fatal_detail, (unsigned long)n_tr);
    check(fatal_code == XB_E_BAR_TIMEOUT && fatal_detail == (clean ? 3u : 2u),
          clean ? "notick_clean: FD1B DETAIL 3 (no hang)" : "notick_barrier: FD1B DETAIL 2 (no hang)");
}

int main(int argc, char **argv)
{
    const char *s = argc > 1 ? argv[1] : "all";
    int all = !strcmp(s, "all");
    if (!strcmp(s, "layout")) {          /* struct xb_port layout, this build */
        printf("LAYOUT size %lu rsvd2 %lu", (unsigned long)sizeof(struct xb_port),
               (unsigned long)__builtin_offsetof(struct xb_port, rsvd2));
#ifdef XB_BARRIER_PACE
        printf(" barrier_pace %lu", (unsigned long)__builtin_offsetof(struct xb_port, barrier_pace));
#endif
        printf(" n_players %lu pad_out %lu\n",
               (unsigned long)__builtin_offsetof(struct xb_port, n_players),
               (unsigned long)__builtin_offsetof(struct xb_port, pad_out));
        return 0;
    }
    printf("INFO build: XB_BARRIER_PACE %s, TEST_PACE %d, EXPECT_PACE %d\n",
#ifdef XB_BARRIER_PACE
           "on",
#else
           "off",
#endif
           TEST_PACE, EXPECT_PACE);
    ticker_start();
    if (all || !strcmp(s, "bringup"))         scen_bringup();
    if (all || !strcmp(s, "clean"))           scen_clean();
    if (all || !strcmp(s, "keepalive"))       scen_keepalive();
    if (all || !strcmp(s, "timeout_barrier")) scen_timeout_barrier();
    if (all || !strcmp(s, "timeout_clean"))   scen_timeout_clean();
    if (all || !strcmp(s, "notick_barrier"))  scen_notick(0);
    if (all || !strcmp(s, "notick_clean"))    scen_notick(1);
    if (all || !strcmp(s, "clean_recover"))   scen_clean_recover();
    if (all || !strcmp(s, "live_freeze"))     scen_live_freeze();
    if (all || !strcmp(s, "masked")) {
        scen_masked("sr15", 0, 0xF0u, 0, 1, 0, 1);
        scen_masked("isr", 0, 0, 1, 1, 0, 4);
        scen_masked("service0", 0, 0, 0, 0, 0, 2);
        scen_masked("scu_vblk", 0, 0, 0, 1, 1, 3);
        scen_masked("clean_sr15", 1, 0xF0u, 0, 1, 0, 1);
    }
    printf("%s %d failure(s)\n", fails ? "RESULT FAIL" : "RESULT PASS", fails);
    return fails ? 1 : 0;
}
