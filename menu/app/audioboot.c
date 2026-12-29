/* menu/app/audioboot.c -- the sound's start-up: the 68000 held, SOUND.BIN read from the menu disc. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "audioparts.h"
#include "cdblk.h"
#include "isodir.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "text.h"

#define CHANT_BASE    RING_L            /* until the music starts */
#define CHANT_MAX     (RING_END - RING_L)
#define SFX_BASE      RING_END
#define SFX_END       0x40000u
#define BOOT_VBLANKS  180u              /* 3 s for the whole boot load */
#define FAD0          150u              /* the FAD of LBA 0 */
#define ROOT_SECTORS  8u
#define BANK_SECTORS  64u

static char s_boot_msg[48];
static uint32_t s_boot_vblanks, s_deadline;

static int boot_fail(const char *what, int rc)
{
    om_msg_rc(s_boot_msg, sizeof s_boot_msg, "SOUND: ", what, rc);
    return rc;
}

static uint32_t sectors_of(uint32_t size) { return (size + OM_SECTOR - 1u) / OM_SECTOR; }

static int cd_read(uint8_t *dst, uint32_t lba, uint32_t n)
{   /* bounded like bootplay.c's read_now: stream n sectors, a V-blank at a time */
    int rc = om_cd_stream_start((int32_t)(FAD0 + lba), (int32_t)n);
    if (rc) return rc;
    for (;;) {
        int32_t have = om_cd_stream_count();
        if (have < 0) return have;
        if ((uint32_t)have >= n) return om_cd_take(dst, (int32_t)n);
        if ((int32_t)(now() - s_deadline) >= 0) return OM_CD_E_WAIT;
        slSynch();
    }
}

static void copy_to_sndram(uint32_t dst, const uint8_t *src, uint32_t len)
{   /* 16-bit stores */
    volatile uint16_t *d = (volatile uint16_t *)(OM_SNDRAM + dst);
    uint32_t i;
    for (i = 0; i + 1u < len; i += 2u) *d++ = (uint16_t)((src[i] << 8) | src[i + 1]);
    if (len & 1u) *d = (uint16_t)(src[len - 1u] << 8);
}

static int load_clips(const uint8_t *bank, uint32_t size)
{
    om_sndfile file;
    om_snd_clip clip;
    uint32_t i, sfx_at = SFX_BASE;
    int rc = om_sndfile_open(&file, bank, size, size);
    if (rc) return rc;
    for (i = 0; i < file.count; i++) {
        uint32_t at;
        if ((rc = om_sndfile_clip(&file, i, &clip)) != 0) return rc;
        if (clip.id > OM_SND_CHANT || (clip.flags & OM_SND_LOOP)) return OM_E_FIELD;
        at = clip.id == OM_SND_CHANT ? CHANT_BASE : sfx_at;
        if (at + clip.len > (clip.id == OM_SND_CHANT ? CHANT_BASE + CHANT_MAX : SFX_END)) return OM_E_FULL;
        if (clip.id != OM_SND_CHANT) sfx_at += (clip.len + 1u) & ~1u;
        copy_to_sndram(at, bank + file.data_off + clip.off, clip.len);
        audio_add_clip(&clip, at);
    }
    return OM_OK;
}

static int hold_68k(void)
{   /* SMPC SNDOFF through SGL's queue */
    uint32_t i;
    for (i = 0; i < 30u && slSoundOff() != OK; i++) slSynch();
    if (i == 30u) return boot_fail("SNDOFF NOT ACCEPTED", OM_E_FULL);
    slSynch(); slSynch(); slSynch();                    /* issued with SGL's next SMPC transfer */
    g_audio_68k_held = 1;
    return 0;
}

static int read_root(uint8_t *root, uint32_t *sectors)
{
    uint32_t lba, size;
    int rc, cd_answer[4];
    while (!om_cd_ready()) {
        if ((int32_t)(now() - s_deadline) >= 0) return boot_fail("CD BLOCK BUSY", OM_CD_E_CMOK);
        slSynch();
    }
    om_cd_reset(cd_answer);
    if ((rc = cd_read(root, OM_ISO_PVD_LBA, 1)) != 0) return boot_fail("PVD READ", rc);
    if ((rc = om_iso_root(root, &lba, &size)) != 0) return boot_fail("PVD", rc);
    *sectors = sectors_of(size) > ROOT_SECTORS ? ROOT_SECTORS : sectors_of(size);
    if ((rc = cd_read(root, lba, *sectors)) != 0) return boot_fail("ROOT DIR READ", rc);
    return 0;
}

static void read_also(const uint8_t *root, uint32_t root_sectors, om_disc_file *also)
{   /* before SOUND.BIN, as it lies on the disc */
    uint32_t lba, size;
    int rc = om_iso_find(root, root_sectors * OM_SECTOR, also->name, &lba, &size);
    if (!rc && !size) rc = OM_E_SHORT;
    if (!rc && sectors_of(size) * OM_SECTOR > also->cap) rc = OM_E_FULL;
    if (!rc) rc = cd_read(also->dst, lba, sectors_of(size));
    also->len = rc ? 0 : size;
    also->rc = rc;
}

static int read_bank(uint8_t *work, uint32_t cap, uint32_t root_sectors)
{   /* work holds the root, then the bank */
    uint32_t lba, size;
    int rc = om_iso_find(work, root_sectors * OM_SECTOR, OM_SOUND_BIN, &lba, &size);
    if (rc) return boot_fail("SOUND.BIN NOT ON THE DISC", rc);
    if (size > cap || size > BANK_SECTORS * OM_SECTOR) return boot_fail("SOUND.BIN TOO BIG", OM_E_FULL);
    if ((rc = cd_read(work, lba, sectors_of(size))) != 0) return boot_fail("SOUND.BIN READ", rc);
    return (rc = load_clips(work, size)) != 0 ? boot_fail("SOUND.BIN", rc) : 0;
}

int om_audio_boot(uint8_t *work, uint32_t cap, om_disc_file *also)
{
    uint32_t started, root_sectors = 0;
    int rc;
    if (also) { also->len = 0; also->rc = OM_AUDIO_E_NOTTRIED; }
    g_audio_vblank_rate = om_tv_is_pal() ? 50u : 60u;
    slIntFunction(om_v2_vblank);                        /* the V-blank count every budget reads */
    started = now();
    s_deadline = started + BOOT_VBLANKS;
    if ((rc = hold_68k()) != 0) return rc;
    audio_scsp_init();
    om_cd_spin_cap(100000u);                            /* bootplay.c's cap: ms per wedged command, not s */
    if (!(rc = read_root(work, &root_sectors))) {
        if (also) read_also(work, root_sectors, also);
        rc = read_bank(work, cap, root_sectors);
    }
    om_cd_stream_stop();
    om_cd_spin_cap(0);
    memset(work, 0, cap < BANK_SECTORS * OM_SECTOR ? cap : BANK_SECTORS * OM_SECTOR);   /* the animation's, clean */
    s_boot_vblanks = now() - started;
    return rc;
}

const char *om_audio_boot_msg(void) { return s_boot_msg; }

uint32_t om_audio_boot_vblanks(void) { return s_boot_vblanks; }
