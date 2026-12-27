/* menu/host-tests/test_artdisc.c -- the cover loader (app/artjob.c) reading ART.PAK from the menu's own disc: a few
 * sectors a step, a read that is dropped or interrupted, a drive that never answers. BSD-3-Clause. */
#include "th.h"
#include "artjob.h"
#include "cdblk.h"
#include "sd.h"

extern const uint8_t *fake_cd_disc;
extern int fake_cd_rate, fake_cd_dead, fake_cd_starts, fake_cd_takes, fake_reads;
#define LBA 90u
static uint32_t stage32[(130 * 1024) / 4], disc32[(1024 * 1024) / 4];
static om_art_out out;
static om_artjob j;
static uint8_t *pak;
static om_artpak a;

static int run(void)
{
    int n = 0, before;
    for (;;) {
        before = fake_cd_takes;
        n++;
        if (om_artjob_step(&j, &out, OM_AJ_READS_PER_STEP)) break;
        CHECK(fake_cd_takes - before <= OM_AJ_SECTORS);
        if (n > 5000) { CHECK(0); break; }
    }
    return n;
}
static void start(const char *key, uint8_t d)
{
    static om_lib_entry e;
    memset(&e, 0, sizeof e);
    strcpy(e.key, key);
    e.disc = d;
    e.path = "x/y.cue"; e.title = "";
    memset(&out, 0, sizeof out);
    om_artjob_start(&j, &a, &e, NULL, (uint8_t *)stage32, sizeof stage32);
}
static void daytona(void)                         /* what the job must have shown */
{
    om_art_entry ae;
    CHECK_INT(j.err, 0);
    CHECK_INT(j.hero_src, OM_HERO_PAK);
    CHECK(om_artpak_find(&a, "GS-9001", 0, &ae));
    CHECK_INT(out.hero[0], om_be16(pak + om_art_blob_pos(&a, ae.hero_sec)));
    CHECK_INT(out.hero[25599], om_be16(pak + om_art_blob_pos(&a, ae.hero_sec) + 51198));
}

int main(void)
{
    uint32_t n;
    int k, steps;
    om_art_entry ae;
    pak = th_load(FIX("tiny.art.pak"), &n);
    CHECK(LBA * 2048u + n <= sizeof disc32);
    memset(disc32, 0xEE, sizeof disc32);
    memcpy((uint8_t *)disc32 + LBA * 2048u, pak, n);
    fake_cd_disc = (const uint8_t *)disc32;
    CHECK_INT(om_artpak_open(&a, pak, n, n), OM_OK);
    CHECK_INT(a.lba, 0);
    a.lba = LBA;

    start("GS-9001", 1);
    steps = run();
    daytona();
    CHECK_INT(fake_cd_starts, 1);
    printf("test_artdisc: a cover in %d steps\n", steps);

    /* a JP title of another disc's entry is a second read */
    start("T-4507G", 1);
    run();
    CHECK_INT(j.err, 0);
    CHECK_INT(j.has_jp, 1);
    CHECK_INT(out.hero[0], 0);                    /* its small picture stays off the canvas */
    CHECK(om_artpak_find(&a, "T-4507G", 1, &ae));
    CHECK(!memcmp(out.jp, pak + om_art_blob_pos(&a, ae.jp_sec), 8));

    /* the cursor moves on in the middle: what the drive still brings never lands in the next cover */
    for (k = 1; k < 30; k++) {
        int i;
        start("T-4507G", 1);
        for (i = 0; i < k && !om_artjob_step(&j, &out, 1); i++) ;
        om_artjob_cancel(&j);
        start("GS-9001", 1);
        run();
        daytona();
    }

    /* an overlay or a file is read in between: the cover starts again */
    for (k = 1; k < 20; k++) {
        int i, r4[4];
        start("GS-9001", 1);
        for (i = 0; i < k && !om_artjob_step(&j, &out, 1); i++) ;
        om_artjob_release();
        om_cd_reset(r4);
        om_cd_stream_start(150, 3);               /* the other read, and what it left */
        om_cd_stream_count();
        run();
        daytona();
    }

    /* the drive never answers: given up and named, and the next cover works */
    fake_cd_dead = 1;
    start("GS-9001", 1);
    CHECK(run() <= OM_AJ_CD_WAIT + 5);
    CHECK_INT(j.hero_src, OM_HERO_PLACEHOLDER);
    CHECK_INT(j.err, OM_CD_E_SECTORS);
    CHECK_STR(j.errmsg, "ART: ART.PAK read");
    fake_cd_dead = 0;
    start("GS-9001", 1);
    run();
    daytona();

    /* a damaged sector: the CRC says so */
    CHECK(om_artpak_find(&a, "GS-9001", 0, &ae));
    ((uint8_t *)disc32)[LBA * 2048u + om_art_blob_pos(&a, ae.hero_sec) + 100] ^= 1;
    start("GS-9001", 1);
    run();
    CHECK_INT(j.err, OM_E_CRC);
    CHECK_INT(fake_reads, 0);                     /* no card command in all of it */
    return th_done("test_artdisc");
}
