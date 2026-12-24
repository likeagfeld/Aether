/* menu/app/popup.c -- see popup.h. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "artjob.h"
#include "audio.h"
#include "isodir.h"
#include "omlayout.h"
#include "om_fmt.h"
#include "popup.h"
#include "cdblk.h"
#include "drive.h"
#include "menuimg.h"
#include "satiator.h"
#include "sd.h"
#include "yield.h"

/* .data (a non-zero initializer: a zero one would go to .bss, outside 0.BIN): sbuild finds the word by its
 * symbol and writes this build's POPUP.BIN CRC there; the placeholder itself never matches (img_ok) */
volatile uint32_t om_pop_crc __attribute__((used)) = OM_POP_CRC_UNSET;
volatile uint32_t om_diag_crc __attribute__((used)) = OM_DIAG_CRC_UNSET;   /* DIAG.BIN's, the same way */

#define IMG     ((uint8_t *)OM_LW_LBG)
#define HDR     ((const om_pop_hdr *)OM_LW_LBG)
#define DIR_MAX 8192u
static uint8_t s_is_open;
static int (*s_abort)(void);               /* om_pop_setup only */

/* Its full CRC (~80 KB of LWRAM) runs only when something may have written there since the last check
 * passed (om_fmt.h om_lw_lbg_seal) */
static int img_ok_as(int diag)
{
    const om_pop_hdr *h = HDR;
    uint32_t want = diag ? om_diag_crc : om_pop_crc;
    if (om_lw_lbg_seal == (uint8_t)(diag + 1)) return 1;
    om_lw_lbg_seal = 0;
    if (want == (diag ? OM_DIAG_CRC_UNSET : OM_POP_CRC_UNSET) || memcmp(h->magic, diag ? OM_DIAG_MAGIC : OM_POP_MAGIC, 8)
        || h->version != OM_POP_VERSION)
        return 0;
    if (h->img_len < sizeof *h || h->img_len > OM_LW_LBG_MAX || h->bss_start < OM_LW_LBG + h->img_len ||
        h->bss_end < h->bss_start || h->bss_end > OM_LW_LBG + OM_LW_LBG_MAX)
        return 0;
    if (om_crc32(0, (const void *)OM_CT(OM_LW_LBG), h->img_len) != want) return 0;
    om_lw_lbg_seal = (uint8_t)(diag + 1);
    return 1;
}
static int img_ok(void) { return img_ok_as(0); }

/* n sectors of the menu's disc from lba into dst (4-aligned) */
#ifdef OMSAT_FAKECARD
#define FROM_CD 1
#else
#define FROM_CD (!(om_drive_now->can & OM_DRV_READS))     /* no card: the disc itself is in the drive */
#endif
static int cd_read(uint32_t lba, uint8_t *dst, uint32_t n)
{
    while (n) {
        uint32_t k = n > 32u ? 32u : n;
        int rc = om_cd_read(dst, (int32_t)(lba + 150u), (int32_t)k);
        if (rc) return rc;
        om_audio_tick();
        om_yield();
        if (s_abort && s_abort()) return OM_POP_E_ABORT;   /* the console setup run: a key was pressed */
        lba += k; dst += k * OM_SECTOR; n -= k;
    }
    return 0;
}
typedef struct { int fd; uint32_t at; } disc;   /* at: sd.h om_sd_read_seq -- a seek only where the reads jump */
/* Which image this run reads (menuimg.h): 0 /autoboot.iso, 1 /aether/Aether.iso (launched from another menu, whose
 * image is at /autoboot.iso), -1 not settled yet. Settled by the first load that finds its file, for the run: no
 * load after it, and not the saves note (folders.c), asks the card where the image is. */
static int8_t s_alt = -1;
/* Aether's image, by the volume identifier in the sector just read (menuimg.h): another menu's /autoboot.iso may
 * hold a file of one of our names, and the run must not settle on it */
#define IMG_OURS(pvd) (!memcmp((pvd) + 40, OM_IMG_VOLID "                          ", 32))
typedef char img_volid_len[sizeof OM_IMG_VOLID == 7 ? 1 : -1];
int om_pop_image_alt(void) { return FROM_CD ? 0 : s_alt; }
void om_pop_image_forget(void) { s_alt = -1; }
static int disc_open(disc *d, int alt)
{
    if (FROM_CD) {
        int r4[4];
        d->fd = -1;
        om_artjob_release();                  /* a cover's read ends here and starts again after it */
        om_cd_spin_cap(100000u);
        om_cd_reset(r4);
        return 0;
    }
    d->fd = om_sd_open(alt ? OM_IMG_ALT : OM_IMG_MAIN);
    d->at = 0;
    return d->fd < 0 ? d->fd : 0;
}
static int disc_read(disc *d, uint32_t lba, uint8_t *dst, uint32_t n)
{
    if (FROM_CD) return cd_read(lba, dst, n);
    while (n) {                               /* a sector a call: the music's 2 KB refills keep up */
        int rc = om_sd_read_seq(d->fd, &d->at, lba * OM_SECTOR, dst, OM_SECTOR);
        if (rc) return rc;
        om_audio_tick();
        if (s_abort && s_abort()) return OM_POP_E_ABORT;   /* the console setup run: a key was pressed */
        lba++; dst += OM_SECTOR; n--;
    }
    return 0;
}
static void disc_close(disc *d) { if (d->fd >= 0) s_close(d->fd); d->fd = -1; }

static int find(disc *d, uint8_t *scratch, const char *name, uint32_t *lba, uint32_t *size)
{
    uint32_t n;
    int rc;
    if ((rc = disc_read(d, OM_ISO_PVD_LBA, scratch, 1)) != 0 || (rc = om_iso_root(scratch, lba, size)) != 0) return rc;
    if (!FROM_CD && !IMG_OURS(scratch)) return OM_ISO_E_NONE;   /* another menu's image: none of our files, whatever its names */
    if (*size > DIR_MAX) *size = DIR_MAX;
    n = (*size + OM_SECTOR - 1u) / OM_SECTOR;
    if ((rc = disc_read(d, *lba, scratch, n)) != 0) return rc;
    return om_iso_find(scratch, n * OM_SECTOR, name, lba, size);
}

/* *opened: the image itself was there (whatever the read of it gave) */
static int load_from(int alt, int *opened, uint8_t *scratch, const char *name, uint32_t dst, uint32_t max, uint32_t *len)
{
    disc d;
    uint32_t lba, n;
    int rc;
    *opened = 0;
    if ((rc = disc_open(&d, alt)) != 0) return OM_POP_E_NONE;
    *opened = 1;
    if ((rc = find(&d, scratch, name, &lba, len)) == 0) {
        n = (*len + OM_SECTOR - 1u) / OM_SECTOR;
        if (n * OM_SECTOR > max) rc = OM_E_RANGE;
        else rc = disc_read(&d, lba, (uint8_t *)OM_CT(dst), n);   /* HWF-12: cache-through */
    }
    disc_close(&d);
    slCashPurge();                            /* no stale line of the code just written (ST-238-R1) */
    return rc == OM_ISO_E_NONE ? OM_POP_E_NONE : rc;
}

int om_disc_load(uint8_t *scratch, const char *name, uint32_t dst, uint32_t max)
{
    uint32_t len;
    return om_disc_read(scratch, name, dst, max, &len);
}

/* /autoboot.iso first: with Aether as the main menu the file is there and the card is asked nothing more than before
 * there were two places (a path command is the long one on a big card: yield.h). A name that is not in it, an image
 * that is not Aether's or one that does not read as a disc sends the load to /aether/Aether.iso. A file too large for its
 * place and a pressed key are answers, not a miss. With no card there is the drive's disc alone. */
int om_disc_read(uint8_t *scratch, const char *name, uint32_t dst, uint32_t max, uint32_t *len)
{
    int opened, rc, rc2;
    if (FROM_CD || s_alt >= 0) return load_from(FROM_CD ? 0 : s_alt, &opened, scratch, name, dst, max, len);
    rc = load_from(0, &opened, scratch, name, dst, max, len);
    if (!rc) { s_alt = 0; return 0; }
    if (rc == OM_E_RANGE || rc == OM_POP_E_ABORT) return rc;
    rc2 = load_from(1, &opened, scratch, name, dst, max, len);
    if (!rc2) s_alt = 1;
    return opened ? rc2 : rc;                 /* no image there either: what /autoboot.iso said */
}

int om_disc_find(uint8_t *scratch, const char *name, uint32_t *lba, uint32_t *size)
{
    disc d;
    int rc;
    if ((rc = disc_open(&d, s_alt == 1)) != 0) return OM_POP_E_NONE;
    rc = find(&d, scratch, name, lba, size);
    disc_close(&d);
    return rc == OM_ISO_E_NONE ? OM_POP_E_NONE : rc;
}

int om_disc_at(uint32_t lba, uint32_t dst, uint32_t n)
{
    disc d;
    int rc;
    if ((rc = disc_open(&d, s_alt == 1)) != 0) return OM_POP_E_NONE;
    rc = disc_read(&d, lba, (uint8_t *)OM_CT(dst), n);
    disc_close(&d);
    return rc;
}

static int load(uint8_t *scratch, int diag)
{
    int rc;
    om_lw_lbg_seal = 0;
    rc = om_disc_load(scratch, diag ? OM_DIAG_ISO_NAME : OM_POP_ISO_NAME, OM_LW_LBG, OM_LW_LBG_MAX);
    if (rc) return rc;
    return img_ok_as(diag) ? 0 : OM_POP_E_BUILD;
}

int om_pop_open(const om_pop_req *r, uint8_t *scratch, char *why, uint32_t why_cap)
{
    int rc, d = r->kind == OM_POP_ONLINE;
    if (why_cap) why[0] = 0;
    if (!img_ok_as(d) && (rc = load(scratch, d)) != 0) {
        if (why_cap > 1) {
            strncpy(why, rc == OM_POP_E_BUILD ? (d ? "DIAG.BIN is another build's" : "POPUP.BIN is another build's")
                    : d ? "No DIAG.BIN on the menu's disc" : "No POPUP.BIN on the menu's disc", why_cap - 1);
            why[why_cap - 1] = 0;
        }
        return rc;
    }
    memset((void *)OM_CT(HDR->bss_start), 0, HDR->bss_end - HDR->bss_start);
    slCashPurge();
    rc = HDR->open(r, why, why_cap);
    if (why_cap) why[why_cap - 1] = 0;
    if (rc < 0) {
        HDR->close();
        return rc;
    }
    s_is_open = 1;
    return 0;
}

int om_pop_active(void) { return s_is_open; }

uint32_t om_pop_key(uint16_t press, uint16_t rep)
{
    uint32_t f;
    if (!s_is_open) return OM_POP_CLOSED;
    f = HDR->key(press, rep);
    if (f & OM_POP_CLOSED) {
        HDR->close();
        s_is_open = 0;
    }
    return f;
}

void om_pop_draw(uint16_t vis, uint32_t frame)
{
    if (s_is_open) HDR->draw(vis, frame);
}

void om_pop_abort(void)
{
    if (!s_is_open) return;
    HDR->close();
    s_is_open = 0;
}

int om_pop_ready(uint8_t *scratch)
{
    int rc;
    if (s_is_open) return OM_POP_E_BUILD;
    if ((rc = img_ok() ? 0 : load(scratch, 0)) != 0) return rc;
    memset((void *)OM_CT(HDR->bss_start), 0, HDR->bss_end - HDR->bss_start);
    slCashPurge();
    return 0;
}

int om_pop_setup(om_pop_setup_req *q, int (*abort)(void))
{
    int rc;
    s_abort = abort;
    rc = om_pop_diag_ready(q->arena, 0, 0);               /* 0.2: the setup run is DIAG.BIN's (the cold screens) */
    s_abort = 0;
    if (rc) return rc;
    if (!HDR->setup) return OM_POP_E_BUILD;
    return HDR->setup(q);
}

extern char end[];                          /* app.ld's _end (a local symbol: the overlay is handed it) */

int om_pop_diag_ready(uint8_t *scratch, char *why, uint32_t why_cap)
{
    int rc;
    if (why_cap) why[0] = 0;
    if (s_is_open) rc = OM_POP_E_BUILD;
    else if ((rc = img_ok_as(1) ? 0 : load(scratch, 1)) == 0) {
        memset((void *)OM_CT(HDR->bss_start), 0, HDR->bss_end - HDR->bss_start);
        slCashPurge();
        return 0;
    }
    if (why_cap > 1) {
        strncpy(why, rc == OM_POP_E_BUILD ? "DIAG.BIN is another build's" : rc == OM_POP_E_NONE ?
                "No DIAG.BIN on the menu's disc" : "DIAG.BIN could not be read", why_cap - 1);
        why[why_cap - 1] = 0;
    }
    return rc;
}

int om_pop_diag(uint8_t area, void *work, uint32_t work_cap)
{
    om_pop_diag_req q;
    if (s_is_open || !img_ok_as(1) || !HDR->diag) return OM_POP_E_BUILD;   /* om_pop_diag_ready first */
    q.area = area; q.work = work; q.work_cap = work_cap; q.hw_end = (uint32_t)end;
    HDR->diag(&q);
    return 0;
}
