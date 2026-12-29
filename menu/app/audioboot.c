/* menu/app/audioboot.c -- the sound's start-up: the 68000 held, SOUND.BIN read from the menu disc. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "audioparts.h"
#include "cdblk.h"
#include "isodir.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "text.h"
#include "vdp2theme.h"

#define SFX_BASE      0x30000u
#define SFX_END       0x40000u
#define CHANT_BASE    0x10000u
#define BOOT_VBLANKS       180u           /* SOUND.BIN: 3 s for the whole boot load */

static char s_boot_msg[48];
static uint32_t s_boot_vblanks;

static void boot_fail(const char *what, int rc)
{
    om_msg_rc(s_boot_msg, sizeof s_boot_msg, "SOUND: ", what, rc);
}

__attribute__((cold, noinline, optimize("Os")))
static int cd_read(uint8_t *dst, uint32_t fad, uint32_t n, uint32_t deadline)
{   /* bounded like bootplay.c's read_now: stream n sectors, a V-blank at a time */
    int rc;
    if ((rc = om_cd_stream_start((int32_t)fad, (int32_t)n)) != 0) return rc;
    for (;;) {
        int32_t c = om_cd_stream_count();
        if (c < 0) return c;
        if ((uint32_t)c >= n) return om_cd_take(dst, (int32_t)n);
        if ((int32_t)(now() - deadline) >= 0) return OM_CD_E_WAIT;
        slSynch();
    }
}

__attribute__((cold, noinline, optimize("Os")))
static int load_clips(const uint8_t *buf, uint32_t size)
{
    om_sndfile file;
    om_snd_clip clip;
    uint32_t i, sfx_at = SFX_BASE;
    int rc;
    if ((rc = om_sndfile_open(&file, buf, size, size)) != 0) return rc;
    for (i = 0; i < file.count; i++) {
        if ((rc = om_sndfile_clip(&file, i, &clip)) != 0) return rc;
        if (clip.id > OM_SND_CHANT || (clip.flags & OM_SND_LOOP)) return OM_E_FIELD;
        if (clip.id == OM_SND_CHANT) {
            if (clip.len > RING_R + 0x10000u - CHANT_BASE) return OM_E_FULL;
            g_audio_clip_at[clip.id] = CHANT_BASE;
        } else {
            if (sfx_at + clip.len > SFX_END) return OM_E_FULL;
            g_audio_clip_at[clip.id] = sfx_at;
            sfx_at += (clip.len + 1u) & ~1u;
        }
        audio_copy16(g_audio_clip_at[clip.id], buf + file.data_off + clip.off, clip.len);
        g_audio_clip[clip.id] = clip;
        g_audio_has_clip[clip.id] = 1;
    }
    return OM_OK;
}

/* The CD read timing it measures (s_boot_vblanks) is I/O-bound, not sensitive to -Os vs -O2 codegen. */
__attribute__((cold, noinline, optimize("Os")))
int om_audio_boot(uint8_t *work, uint32_t cap, om_disc_file *also)
{
    uint32_t started, deadline, lba, size, root_sectors, i;
    int rc, cd_answer[4];
    if (also) { also->len = 0; also->rc = OM_AUDIO_E_NOTTRIED; }
    g_audio_vblank_rate = om_tv_is_pal() ? 50u : 60u;
    slIntFunction(om_v2_vblank);                               /* the V-blank count every budget reads */
    started = now();
    deadline = started + BOOT_VBLANKS;
    for (i = 0; i < 30u && slSoundOff() != OK; i++)            /* SMPC SNDOFF through SGL's queue */
        slSynch();
    if (i == 30u) { boot_fail("SNDOFF NOT ACCEPTED", OM_E_FULL); return OM_E_FULL; }
    slSynch(); slSynch(); slSynch();                           /* issued with SGL's next SMPC transfer */
    g_audio_68k_held = 1;
    audio_scsp_init();
    om_cd_spin_cap(100000u);                                   /* bootplay.c's cap: ms per wedged command, not s */
    while (!om_cd_ready()) {
        if ((int32_t)(now() - deadline) >= 0) { rc = OM_CD_E_CMOK; boot_fail("CD BLOCK BUSY", rc); goto out; }
        slSynch();
    }
    om_cd_reset(cd_answer);
    if ((rc = cd_read(work, 150u + OM_ISO_PVD_LBA, 1, deadline)) != 0) { boot_fail("PVD READ", rc); goto out; }
    if ((rc = om_iso_root(work, &lba, &size)) != 0) { boot_fail("PVD", rc); goto out; }
    root_sectors = (size + OM_SECTOR - 1u) / OM_SECTOR;
    if (root_sectors > 8u) root_sectors = 8u;
    if ((rc = cd_read(work, 150u + lba, root_sectors, deadline)) != 0) { boot_fail("ROOT DIR READ", rc); goto out; }
    if (also) {   /* found in the root still in work, read first (it sits before SOUND.BIN on the disc) */
        uint32_t also_fad, also_size;
        int also_rc = om_iso_find(work, root_sectors * OM_SECTOR, also->name, &also_fad, &also_size);
        if (!also_rc && !also_size) also_rc = OM_E_SHORT;
        if (!also_rc && (also_size + OM_SECTOR - 1u) / OM_SECTOR * OM_SECTOR > also->cap) also_rc = OM_E_FULL;
        if (!also_rc) also_rc = cd_read(also->dst, 150u + also_fad, (also_size + OM_SECTOR - 1u) / OM_SECTOR, deadline);
        also->len = also_rc ? 0 : also_size;
        also->rc = also_rc;
    }
    if ((rc = om_iso_find(work, root_sectors * OM_SECTOR, OM_SOUND_BIN, &lba, &size)) != 0) {
        boot_fail("SOUND.BIN NOT ON THE DISC", rc);
        goto out;
    }
    if (size > cap || size > 64u * OM_SECTOR) { rc = OM_E_FULL; boot_fail("SOUND.BIN TOO BIG", rc); goto out; }
    if ((rc = cd_read(work, 150u + lba, (size + OM_SECTOR - 1u) / OM_SECTOR, deadline)) != 0) {
        boot_fail("SOUND.BIN READ", rc);
        goto out;
    }
    if ((rc = load_clips(work, size)) != 0) boot_fail("SOUND.BIN", rc);
out:
    om_cd_stream_stop();
    om_cd_spin_cap(0);
    memset(work, 0, cap < 64u * OM_SECTOR ? cap : 64u * OM_SECTOR);   /* the animation gets its arena back clean */
    s_boot_vblanks = now() - started; /* the boot load's cost in V-blanks (om_audio_boot_vblanks) */
    return rc;
}

const char *om_audio_boot_msg(void) { return s_boot_msg; }

uint32_t om_audio_boot_vblanks(void) { return s_boot_vblanks; }
