/* menu/host-tests/test_popup.c -- the real menu/app/popup.c reading its overlays out of the menu's disc image on the
 * fake card (sd.c over fake_satiator): POPUP.BIN, and DIAG.BIN, the diagnostics' own overlay (0.2: moved out of
 * POPUP.BIN for room). A disc without DIAG.BIN, or with another build's, names it and returns at once -- the screen
 * is never entered; a good one runs with its .bss zeroed; POPUP.BIN is read back after it (the two share OM_LW_LBG).
 * The LWRAM window and its cache-through alias are one host memory mapped at both addresses. BSD-3-Clause. */
#define _GNU_SOURCE
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "th.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "popup.h"
#include "cdblk.h"
#include "drive.h"
#include "isodir.h"
#include "menuimg.h"

void om_audio_tick(void) {}
static int s_released;
void om_artjob_release(void) { s_released++; }
static const om_drive k_card = { "card", OM_DRV_READS, 0, 0, 0, 0 }, k_none = { "none", 0, 0, 0, 0, 0 };
const om_drive *om_drive_now = &k_card;
static uint8_t s_iso[40 * 2048];
static int s_cd_reads;
void om_cd_spin_cap(uint32_t n) { (void)n; }
int om_cd_reset(int r4[4]) { (void)r4; return 0; }
int om_cd_read(uint8_t *dst, int32_t fad, int32_t n)
{
    s_cd_reads++;
    CHECK(fad >= 150 && fad - 150 + n <= 40);
    memcpy(dst, s_iso + (fad - 150) * 2048, (size_t)n * 2048u);
    return 0;
}
extern int fake_paths, fake_c_stat, fake_c_open;
extern uint64_t fake_us;

static char root[] = "/tmp/omsat_popup_XXXXXX";
static int s_diag_runs;
static uint8_t s_diag_area;
static void diag_entry(const om_pop_diag_req *q) { s_diag_runs++; s_diag_area = q->area; }
static int s_setup_runs;
static int setup_entry(const om_pop_setup_req *q) { (void)q; s_setup_runs++; return 1; }
static int p_open(const om_pop_req *r, char *why, uint32_t cap) { (void)r; (void)why; (void)cap; return 0; }
static uint32_t p_key(uint16_t a, uint16_t b) { (void)a; (void)b; return OM_POP_CLOSED; }
static void p_draw(uint16_t a, uint32_t b) { (void)a; (void)b; }
static void p_close(void) {}

#define BSS_LEN 64u
/* an overlay image as sbuild links one: the header first, then bytes; .bss right after the file */
static uint32_t image(uint8_t *b, const char *magic, uint32_t len, int diag)
{
    om_pop_hdr h;
    uint32_t i;
    memset(&h, 0, sizeof h);
    memcpy(h.magic, magic, 8);
    h.version = OM_POP_VERSION;
    h.img_len = len;
    h.bss_start = OM_LW_LBG + len;
    h.bss_end = h.bss_start + BSS_LEN;
    if (diag) { h.diag = diag_entry; h.setup = setup_entry; }   /* 0.2: the setup run is DIAG.BIN's too */
    else { h.open = p_open; h.key = p_key; h.draw = p_draw; h.close = p_close; }
    for (i = 0; i < len; i++) b[i] = (uint8_t)(i * 7u + (uint8_t)magic[5]);
    memcpy(b, &h, sizeof h);
    return om_crc32(0, b, len);
}

static void put_rec(uint8_t *r, const char *name, uint32_t lba, uint32_t size, int dir)
{
    uint32_t nl = (uint32_t)strlen(name), rl = 33u + nl + ((33u + nl) & 1u);
    memset(r, 0, rl);
    r[0] = (uint8_t)rl;
    om_put32(r + 6, lba);
    om_put32(r + 14, size);
    r[25] = dir ? 2u : 0u;
    r[32] = (uint8_t)nl;
    memcpy(r + 33, name, nl);
}

static uint8_t s_pop[6000], s_diag[3000];
static uint32_t s_pop_crc, s_diag_crc;

/* an image at name (relative to the card's root): PVD, the root directory, POPUP.BIN when pop, DIAG.BIN when diag.
 * s_volid: the PVD's volume identifier (ECMA-119 8.4.6: 32 bytes at 40, space-padded) -- Aether's own (sbuild.py),
 * or another menu's */
static const char *s_volid = OM_IMG_VOLID;
static void put_iso_at(const char *name, int pop, int diag)
{
    uint8_t *iso = s_iso;
    uint8_t *d = iso + 18 * 2048;
    uint32_t p = 0;
    char path[600];
    FILE *f;
    memset(iso, 0, sizeof s_iso);
    iso[16 * 2048] = 1;
    memcpy(iso + 16 * 2048 + 1, "CD001", 5);
    memset(iso + 16 * 2048 + 40, ' ', 32);
    memcpy(iso + 16 * 2048 + 40, s_volid, strlen(s_volid));
    put_rec(iso + 16 * 2048 + 156, "\0", 18, 2048, 1);
    put_rec(d + p, "\0", 18, 2048, 1); p += d[p];
    put_rec(d + p, "\1", 18, 2048, 1); p += d[p];
    if (pop) { put_rec(d + p, "POPUP.BIN;1", 20, sizeof s_pop, 0); p += d[p]; }
    if (diag) put_rec(d + p, "DIAG.BIN;1", 24, sizeof s_diag, 0);
    memcpy(iso + 20 * 2048, s_pop, sizeof s_pop);
    memcpy(iso + 24 * 2048, s_diag, sizeof s_diag);
    snprintf(path, sizeof path, "%s/%s", root, name);
    f = fopen(path, "wb");
    CHECK(f != NULL);
    if (!f) exit(2);
    fwrite(iso, 1, sizeof s_iso, f);
    fclose(f);
}
/* Aether as the main menu: /autoboot.iso */
static void put_iso(int diag) { put_iso_at("autoboot.iso", 1, diag); }

static uint8_t *lw(void) { return (uint8_t *)(uintptr_t)OM_LW_LBG; }

int main(void)
{
    static uint8_t scratch[16384];
    char why[64], path[600];
    uint32_t pg = OM_LW_LBG & ~0xFFFu, len = ((OM_LW_LBG + OM_LW_LBG_MAX - pg) + 0xFFFu) & ~0xFFFu, i;
    int fd = memfd_create("lw", 0), bad;
    CHECK(fd >= 0 && ftruncate(fd, len) == 0);
    CHECK(mmap((void *)(uintptr_t)pg, len, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_FIXED_NOREPLACE, fd, 0)
          == (void *)(uintptr_t)pg);
    CHECK(mmap((void *)(uintptr_t)OM_CT(pg), len, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_FIXED_NOREPLACE, fd, 0)
          == (void *)(uintptr_t)OM_CT(pg));
    if (th_fail) return 1;
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    s_pop_crc = image(s_pop, OM_POP_MAGIC, sizeof s_pop, 0);
    s_diag_crc = image(s_diag, OM_DIAG_MAGIC, sizeof s_diag, 1);
    om_pop_crc = s_pop_crc;
    om_diag_crc = s_diag_crc;

    /* no menu disc image on the card at all: named, never entered */
    s_diag_runs = 0;
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), OM_POP_E_NONE);
    CHECK_STR(why, "No DIAG.BIN on the menu's disc");
    CHECK_INT(om_pop_diag(1, scratch, sizeof scratch), OM_POP_E_BUILD);
    CHECK_INT(s_diag_runs, 0);

    /* a disc without DIAG.BIN (POPUP.BIN alone): the same line, at once; POPUP.BIN still loads */
    put_iso(0);
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), OM_POP_E_NONE);
    CHECK_STR(why, "No DIAG.BIN on the menu's disc");
    CHECK_INT(om_pop_diag(1, scratch, sizeof scratch), OM_POP_E_BUILD);
    CHECK_INT(s_diag_runs, 0);
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(!memcmp(lw(), OM_POP_MAGIC, 8));

    /* DIAG.BIN of another build (the menu's CRC word is not its): named, never entered */
    put_iso(1);
    om_diag_crc = s_diag_crc ^ 1u;
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), OM_POP_E_BUILD);
    CHECK_STR(why, "DIAG.BIN is another build's");
    CHECK_INT(om_pop_diag(1, scratch, sizeof scratch), OM_POP_E_BUILD);
    CHECK_INT(s_diag_runs, 0);

    /* this build's DIAG.BIN: loaded over POPUP.BIN, its .bss zeroed, run once with the area */
    om_diag_crc = s_diag_crc;
    memset(lw() + sizeof s_diag, 0xA5, BSS_LEN);
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), 0);
    CHECK_STR(why, "");
    for (bad = 0, i = 0; i < BSS_LEN; i++) bad += lw()[sizeof s_diag + i] != 0;
    CHECK_INT(bad, 0);
    CHECK_INT(om_pop_diag(2, scratch, sizeof scratch), 0);
    CHECK_INT(s_diag_runs, 1);
    CHECK_INT(s_diag_area, 2);
    CHECK(!memcmp(lw(), OM_DIAG_MAGIC, 8));
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), 0);     /* still intact: used as it is */

    /* POPUP.BIN after it: read back (the region holds DIAG.BIN) and a popup opens; DIAG.BIN's run refused then */
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(!memcmp(lw(), OM_POP_MAGIC, 8));
    CHECK_INT(om_pop_diag(1, scratch, sizeof scratch), OM_POP_E_BUILD);
    CHECK_INT(s_diag_runs, 1);
    {
        om_pop_req r;
        memset(&r, 0, sizeof r);
        CHECK_INT(om_pop_open(&r, scratch, why, sizeof why), 0);
        CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), OM_POP_E_BUILD);   /* not while a popup is open */
        CHECK(om_pop_key(0, 0) & OM_POP_CLOSED);
    }

    /* the console setup run: DIAG.BIN's (read over POPUP.BIN), never POPUP.BIN's */
    {
        om_pop_setup_req q;
        memset(&q, 0, sizeof q);
        q.arena = scratch; q.arena_cap = sizeof scratch; q.games = 10;
        CHECK_INT(om_pop_setup(&q, 0), 1);
    }
    CHECK_INT(s_setup_runs, 1);
    CHECK(!memcmp(lw(), OM_DIAG_MAGIC, 8));
    put_iso(0);
    om_pop_ready(scratch);
    {
        om_pop_setup_req q;
        memset(&q, 0, sizeof q);
        q.arena = scratch; q.arena_cap = sizeof scratch; q.games = 10;
        CHECK(om_pop_setup(&q, 0) < 0);                            /* no DIAG.BIN: refused, at once */
    }
    CHECK_INT(s_setup_runs, 1);

    /* no card: the same files from the menu's disc in the drive, and nothing read there while there is a card */
    CHECK_INT(s_cd_reads, 0);
    CHECK_INT(s_released, 0);
    put_iso(1);
    snprintf(path, sizeof path, "%s/autoboot.iso", root);
    CHECK_INT(unlink(path), 0);
    om_drive_now = &k_none;
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), 0);
    CHECK(!memcmp(lw(), s_diag, sizeof s_diag));
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(!memcmp(lw(), s_pop, sizeof s_pop));
    CHECK(s_cd_reads > 0);
    {
        uint32_t n = 0;
        CHECK_INT(om_disc_read(scratch, "POPUP.BIN", OM_LW_LBG, OM_LW_LBG_MAX, &n), 0);
        CHECK_INT(n, sizeof s_pop);                                /* the file's bytes, not its sectors' */
        CHECK_INT(om_disc_read(scratch, "GAMES.DB", OM_LW_LBG, OM_LW_LBG_MAX, &n), OM_POP_E_NONE);
        CHECK(om_disc_read(scratch, "POPUP.BIN", OM_LW_LBG, 2048, &n) < 0);
        {
            uint32_t lba = 0;
            CHECK_INT(om_disc_find(scratch, "DIAG.BIN", &lba, &n), 0);
            CHECK_INT(lba, 24); CHECK_INT(n, sizeof s_diag);
            CHECK_INT(om_disc_at(lba, OM_LW_LBG, 1), 0);
            CHECK(!memcmp(lw(), s_diag, 2048));
            CHECK_INT(om_disc_find(scratch, "ART.PAK", &lba, &n), OM_POP_E_NONE);
        }
        CHECK(s_released > 0);
        om_lw_lbg_seal = 0;
    }
    om_drive_now = &k_card;
    put_iso(0);

    /* 2026-12-02 (speed): a copy that passed its full CRC is used again with no second CRC until a writer of OM_LW_LBG
     * clears om_lw_lbg_seal (the art job's reads, om_artjob_release, LOADBG.BIN's LW reads, a load: om_fmt.h) */
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK_INT(om_lw_lbg_seal, 1);
    lw()[100] ^= 0x5A;                                             /* a write that did not clear the mark: */
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(lw()[100] != s_pop[100]);                                /* used as it is (the residual risk, by design) */
    om_lw_lbg_seal = 0;                                            /* what every writer does */
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(!memcmp(lw(), s_pop, sizeof s_pop));                     /* the full check failed: read again, whole */
    CHECK_INT(om_lw_lbg_seal, 1);
    om_lw_lbg_seal = 2;                                            /* DIAG.BIN's mark never passes POPUP.BIN */
    lw()[100] ^= 0x5A;
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(!memcmp(lw(), s_pop, sizeof s_pop));
    om_pop_crc = s_pop_crc ^ 1u;                                   /* a failed check leaves no mark */
    om_lw_lbg_seal = 0;
    CHECK(om_pop_ready(scratch) != 0);
    CHECK_INT(om_lw_lbg_seal, 0);
    om_pop_crc = s_pop_crc;

    /* hardware 2026-12-17: Aether launched from Kai, Kai at /autoboot.iso (no POPUP.BIN there), Aether at
     * /aether/Aether.iso -- Settings > About said "no POPUP.BIN rc -170". The popups come from Aether's own image */
    CHECK_INT(om_pop_image_alt(), 0);                              /* every load so far: /autoboot.iso */
    s_volid = "SatiatorMenuKai";                                   /* Kai's own (read from its image, 2026-12-24) */
    put_iso_at("autoboot.iso", 0, 0);                              /* the other menu's image */
    s_volid = OM_IMG_VOLID;
    om_pop_image_forget();                                         /* another card: a new run */
    om_lw_lbg_seal = 0;
    memset(lw(), 0, 16);
    CHECK_INT(om_pop_ready(scratch), OM_POP_E_NONE);               /* no Aether image beside it: named, as before */
    CHECK_INT(om_pop_image_alt(), -1);                             /* a load that found nothing settles nothing */
    snprintf(path, sizeof path, "%s/aether", root);
    CHECK_INT(mkdir(path, 0755), 0);
    put_iso_at("aether/Aether.iso", 1, 1);
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK(!memcmp(lw(), s_pop, sizeof s_pop));
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), 0);
    CHECK_STR(why, "");
    CHECK(!memcmp(lw(), OM_DIAG_MAGIC, 8));
    CHECK_INT(om_pop_image_alt(), 1);

    /* 2026-12-24 (speed): where the image is costs a main-menu card nothing. A path command (an open, a named stat) is
     * the long one on a big card (yield.h), and a main-menu card had one more of them at every load: now a load there
     * is one open and no stat, as before there were two places; launched from another menu, the run's first load
     * opens /autoboot.iso, does not find its file there, and goes to /aether/Aether.iso -- once: every load after it
     * is one open. The printed lines are the model's (fake_satiator.c: reads at 296 KB/s, another command 1 ms). */
    {
        int p0, s0, k;
        uint64_t u0;
        for (k = 0; k < 2; k++) {                                  /* the run's first load, then a later one */
            om_lw_lbg_seal = 0;
            memset(lw(), 0, 16);                                   /* the copy in memory is gone: a load */
            p0 = fake_paths; s0 = fake_c_stat; u0 = fake_us;
            if (!k) om_pop_image_forget();
            CHECK_INT(om_pop_ready(scratch), 0);
            CHECK_INT(fake_paths - p0, k ? 1 : 2);
            CHECK_INT(fake_c_stat - s0, 0);
            printf("IMGCOST other-menu card, %s load: %d path commands, %d stats, model %lu us\n", k ? "a later" : "the first",
                   fake_paths - p0, fake_c_stat - s0, (unsigned long)(fake_us - u0));
        }
        CHECK_INT(om_pop_image_alt(), 1);
        snprintf(path, sizeof path, "%s/aether/Aether.iso", root);
        unlink(path);
        put_iso_at("autoboot.iso", 1, 1);                          /* Aether as the main menu, /aether without an image */
        for (k = 0; k < 2; k++) {
            om_lw_lbg_seal = 0;
            memset(lw(), 0, 16);                                   /* the copy in memory is gone: a load */
            p0 = fake_paths; s0 = fake_c_stat; u0 = fake_us;
            if (!k) om_pop_image_forget();
            CHECK_INT(om_pop_ready(scratch), 0);
            CHECK_INT(fake_paths - p0, 1);
            CHECK_INT(fake_c_stat - s0, 0);
            printf("IMGCOST main-menu card, %s load: %d path commands, %d stats, model %lu us\n", k ? "a later" : "the first",
                   fake_paths - p0, fake_c_stat - s0, (unsigned long)(fake_us - u0));
        }
        CHECK_INT(om_pop_image_alt(), 0);
    }

    /* Aether at both places (never left so by the Card Manager): the files are read from /autoboot.iso, the image the
     * Satiator starts at power-on; a file that is only in /aether/Aether.iso is still found */
    put_iso_at("aether/Aether.iso", 0, 0);
    om_pop_image_forget();
    om_lw_lbg_seal = 0;
    memset(lw(), 0, 16);
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK_INT(om_pop_image_alt(), 0);
    put_iso_at("autoboot.iso", 1, 0);
    put_iso_at("aether/Aether.iso", 1, 1);
    om_pop_image_forget();
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), 0);     /* DIAG.BIN: not in /autoboot.iso */
    CHECK_INT(om_pop_image_alt(), 1);
    /* review 2026-12-24: another menu's image that carries a file of the same name is not Aether's image. The run
     * must not settle on it: the next file (here DIAG.BIN, only in Aether's image) was then looked for in the other
     * menu's image alone and reported missing. The image is known by its volume identifier, in the sector the load
     * reads anyway: no card command more */
    s_volid = "AETHERX";                                           /* a longer name is another name */
    put_iso_at("autoboot.iso", 1, 0);
    s_volid = OM_IMG_VOLID;
    om_pop_image_forget();
    om_lw_lbg_seal = 0;
    memset(lw(), 0, 16);
    i = (uint32_t)fake_paths;
    CHECK_INT(om_pop_ready(scratch), 0);
    CHECK_INT(fake_paths - (int)i, 2);                             /* the two opens, as for a name that is not there */
    CHECK_INT(om_pop_image_alt(), 1);
    CHECK_INT(om_pop_diag_ready(scratch, why, sizeof why), 0);
    CHECK_STR(why, "");
    CHECK(!memcmp(lw(), OM_DIAG_MAGIC, 8));
    {   /* and with no Aether image beside it: no file, as for a name that is not there */
        char keep[600];
        snprintf(path, sizeof path, "%s/aether/Aether.iso", root);
        snprintf(keep, sizeof keep, "%s/aether/keep", root);
        CHECK_INT(rename(path, keep), 0);
        om_pop_image_forget();
        CHECK_INT(om_disc_load(scratch, "POPUP.BIN", OM_LW_LBG, OM_LW_LBG_MAX), OM_POP_E_NONE);
        CHECK_INT(om_pop_image_alt(), -1);
        CHECK_INT(rename(keep, path), 0);
    }
    put_iso_at("autoboot.iso", 1, 0);
    /* a file too large for its place is an answer, not a miss: the other image is not tried, nothing is settled */
    om_pop_image_forget();
    i = (uint32_t)fake_paths;
    CHECK_INT(om_disc_load(scratch, "POPUP.BIN", OM_LW_LBG, 2048u), OM_E_RANGE);
    CHECK_INT(fake_paths - (int)i, 1);                             /* /autoboot.iso alone was opened */
    CHECK_INT(om_pop_image_alt(), -1);
    snprintf(path, sizeof path, "%s/aether/Aether.iso", root);
    unlink(path);
    snprintf(path, sizeof path, "%s/aether", root);
    rmdir(path);
    om_lw_lbg_seal = 0;
    CHECK_INT(om_pop_ready(scratch), 0);                           /* gone: /autoboot.iso */
    {   /* an /autoboot.iso that does not read as a disc, and no image beside it: what its read said */
        static const uint8_t junk[20 * 2048];
        FILE *f;
        snprintf(path, sizeof path, "%s/autoboot.iso", root);
        f = fopen(path, "wb");
        CHECK(f != NULL);
        if (f) { fwrite(junk, 1, sizeof junk, f); fclose(f); }
        om_pop_image_forget();
        CHECK_INT(om_disc_load(scratch, "POPUP.BIN", OM_LW_LBG, OM_LW_LBG_MAX), OM_ISO_E_PVD);
        CHECK_INT(om_pop_image_alt(), -1);
    }

    snprintf(path, sizeof path, "%s/autoboot.iso", root);
    unlink(path);
    rmdir(root);
    printf("test_popup: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
