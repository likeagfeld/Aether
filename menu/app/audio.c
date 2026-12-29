/* menu/app/audio.c -- see audio.h. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "satiator.h"
#include "audio.h"
#include "boottime.h"
#include "cdblk.h"
#include "status.h"
#include "isodir.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "sd.h"
#include "sndfmt.h"
#include "sndmix.h"
#include "text.h"
#include "uitext.h"
#include "vdp2theme.h"

#define SCSP_SLOT(n)  ((volatile uint16_t *)(0x25B00000u + 0x20u * (uint32_t)(n)))
#define SCSP_COMMON   ((volatile uint16_t *)0x25B00400u)          /* MEM4MB 9, DAC18B 8, VER 7:4, MVOL 3:0 */
#define SCSP_RING     ((volatile uint16_t *)0x25B00402u)          /* RBL 8:7, RBP 6:0 */
#define SCSP_MON      ((volatile uint16_t *)0x25B00408u)          /* MSLC 15:11, CA 10:7 */
#define SCSP_MPRO     ((volatile uint16_t *)0x25B00800u)          /* 128 steps x 64 bits = 512 words */
#define SNDRAM16(o)   ((volatile uint16_t *)(OM_SNDRAM + (o)))
/* the words of a slot's registers*/
enum { W_CTL, W_SA, W_LSA, W_LEA, W_EG1, W_EG2, W_TL, W_MOD, W_PITCH, W_LFO, W_DSP, W_MIX };
#define CTL_KX        0x1000u
#define CTL_KB        0x0800u
#define CTL_LOOP      0x0020u        /* LPCTL 01 normal loop */
#define CTL_PCM8      0x0010u
#define MIX(dipan)    ((uint16_t)((7u << 13) | ((uint32_t)(dipan) << 8)))   /* DISDL 7 = 0 dB, EFSDL/EFPAN 0 */
#define PAN_C         0x00u          /* center: 0 dB both sides (Table 4.28) */
#define PAN_L         0x1Fu          /* left 0 dB, right -inf */
#define PAN_R         0x0Fu          /* left -inf, right 0 dB */
#define MVOL          0xFu
#define RBP_PARK      0x3Cu          /* DSP ring at 0x78000 (PCM_Work, unused), RBL 0 = 16 KB */

#define SLOT_MUSIC_L      0
#define SLOT_MUSIC_R      1
#define SLOT_CHANT      2
#define SLOT_SFX       8              /* round-robin 8-11 */
#define SLOT_ERROR_TONE       12             /* the error's second tone, keyed from the V-blank hook */
#define RING_L        0x10000u       /* the music region; 7 x 8 KB per channel + a 2 B guard */
#define RING_R        0x20000u
#define RING_CH_BYTES (OM_RING_SLOTS * OM_MUS_BLOCK * 2u)   /* 57,344 */
#define SFX_BASE      0x30000u
#define SFX_END       0x40000u
#define CHANT_BASE    0x10000u
#define CHUNK         2048u          /* S_MAXBUF */
#define PRIME_BLOCKS  3u
#define BOOT_VBLANKS       180u           /* SOUND.BIN: 3 s for the whole boot load */

static uint32_t s_events[OM_AEV_COUNT];
static uint32_t s_read_buf[CHUNK / 4];                      /* s_read target, 4-aligned (libsatiator) */
static om_snd_clip s_clip[5];
static uint32_t s_clip_at[5];
static uint8_t s_has_clip[5], s_68k_held, s_scsp_ready, s_sfx_on = 1, s_sfx_count, s_held_repeats, s_music_lost;
static uint32_t s_vblank_rate = 60;
static char s_boot_msg[48];

/* V-blank-shared state (written by one side only, as noted) */
static volatile uint32_t s_last_vblank, s_sfx_until, s_scream_end, s_error_tone_at, s_underruns;
static volatile uint8_t s_error_tone_due, s_playing, s_starving, s_duck, s_hook_state;
static volatile uint8_t s_music_level;
static volatile om_fade s_fade;                           /* stepped by the V-blank hook; retargeted by the main loop */
static volatile om_ring s_ring;                           /* played/last: V-blank hook; filled: main loop */

/* the music stream (main loop) */
enum { MUSIC_OFF, MUSIC_WAIT_CHANT, MUSIC_OPEN, MUSIC_PRIME, MUSIC_PLAY, MUSIC_STOPPING, MUSIC_OUT, MUSIC_FAILED };
static uint8_t s_music_state, s_music_on, s_started, s_next_chunk, s_seek_due, s_fade_from_silence, s_paused;
static int s_music_fd = -1;
static om_mus s_music;
static uint32_t s_file_size, s_next_block, s_slot_block[OM_RING_SLOTS], s_resume_block, s_saved_block = 0xFFFFFFFFu,
    s_chant_end;
static uint32_t s_bytes_read, s_stream_since, s_boot_vblanks; /* diagnostics: bytes streamed since the music started */

static uint32_t now(void) { return om_v2_vblanks(); }

/* --- SCSP --------------------------------------------------------------------------------------------------------- */

static void key_exec(int n) { SCSP_SLOT(n)[W_CTL] = (uint16_t)(SCSP_SLOT(n)[W_CTL] | CTL_KX); }

static void key_off(int n)
{
    volatile uint16_t *slot = SCSP_SLOT(n);
    slot[W_CTL] = (uint16_t)((slot[W_CTL] & ~CTL_KB) | CTL_KX);       /* KB = 0, execute */
}

static void sample_gap(void)
{
    uint16_t t0 = om_ut_frc();
    uint32_t i;
    for (i = 0; i < 20000u && om_ut_frc_us((uint16_t)(om_ut_frc() - t0)) < 60u; i++) ;
}

static void slot_set(int slot_no, uint32_t start, uint32_t last_sample, uint16_t ctl, int8_t oct, uint16_t fns,
                     uint8_t tl,
                       uint16_t mix)
{   /* KB stays 0 until the caller keys on: a KYONEX from the V-blank hook meanwhile only "OFF executes" it */
    volatile uint16_t *slot = SCSP_SLOT(slot_no);
    key_off(slot_no);
    sample_gap();
    slot[W_CTL] = (uint16_t)(ctl | ((start >> 16) & 0xFu));         /* SA[19:16] */
    slot[W_SA] = (uint16_t)(start & 0xFFFFu);
    slot[W_LSA] = 0;
    slot[W_LEA] = (uint16_t)last_sample;
    slot[W_EG1] = 0x001F;                                         /* AR 31 (instant), D1R = D2R = 0: no decay */
    slot[W_EG2] = 0x001F;                                         /* DL 0, RR 31 */
    slot[W_TL] = tl;                                              /* SDIR 0: through EG and TL */
    slot[W_MOD] = 0;
    slot[W_PITCH] = (uint16_t)((((uint16_t)oct & 0xFu) << 11) | (fns & 0x3FFu));
    slot[W_LFO] = 0;
    slot[W_DSP] = 0;                                              /* ISEL/IMXL 0: nothing to the DSP mix stack */
    slot[W_MIX] = mix;
}

static void play_clip(int slot_no, int id, int semis, uint8_t tl)
{
    const om_snd_clip *clip = &s_clip[id];
    int8_t oct;
    uint16_t fns;
    uint32_t until;
    om_snd_shift(clip->oct, clip->fns, semis, &oct, &fns);
    slot_set(slot_no, s_clip_at[id], clip->samples - 1u, (uint16_t)((clip->flags & OM_SND_F16) ? 0u : CTL_PCM8), oct,
             fns, tl,
               MIX(PAN_C));
    SCSP_SLOT(slot_no)[W_CTL] = (uint16_t)(SCSP_SLOT(slot_no)[W_CTL] | CTL_KB | CTL_KX);   /* key on */
    until = now() + om_snd_vblanks(clip->samples, oct, fns, s_vblank_rate);
    if ((int32_t)(until - s_sfx_until) > 0) s_sfx_until = until;   /* the music ducks while it sounds */
}

static void set_common(void) { *SCSP_COMMON = (uint16_t)(0x0200u | MVOL); }

static void scsp_init(void)
{
    uint32_t i, word;
    set_common();
    for (i = 0; i < 32u; i++) {
        volatile uint16_t *slot = SCSP_SLOT(i);
        slot[W_CTL] = 0;                                          /* KB 0 everywhere ... */
        for (word = 1; word < 12u; word++) slot[word] = 0;                    /* EFSDL/EFPAN, ISEL/IMXL: no DSP input */
    }
    key_exec(0);                                               /* ... one KYONEX keys all 32 off */
    for (i = 0; i < 512u; i++) SCSP_MPRO[i] = 0;               /* an all-zero microprogram */
    *SCSP_RING = RBP_PARK;                                     /* RBL 0, ring parked at 0x78000 */
    *SCSP_MON = (uint16_t)(SLOT_MUSIC_L << 11);                    /* MSLC: CA follows the left music slot */
    s_scsp_ready = 1;
}

static void copy16(uint32_t dst, const uint8_t *src, uint32_t len)
{
    volatile uint16_t *d = SNDRAM16(dst);
    uint32_t i;
    for (i = 0; i + 1u < len; i += 2u)
        *d++ = (uint16_t)((src[i] << 8) | src[i + 1]);
    if (len & 1u)
        *d = (uint16_t)(src[len - 1u] << 8);
}

static void copy_read_buf(uint32_t dst)
{   /* one 2 KB read: big-endian samples, as they are in sound RAM; 16-bit stores */
    volatile uint16_t *d = SNDRAM16(dst);
    uint32_t i;
    for (i = 0; i < CHUNK / 4u; i += 2u) {
        uint32_t a = s_read_buf[i], b = s_read_buf[i + 1u];
        d[0] = (uint16_t)(a >> 16); d[1] = (uint16_t)a; d[2] = (uint16_t)(b >> 16); d[3] = (uint16_t)b;
        d += 4;
    }
}

/* --- boot: SNDOFF, SCSP, SOUND.BIN from the menu disc --------------------------------------------------------------- */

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
            s_clip_at[clip.id] = CHANT_BASE;
        } else {
            if (sfx_at + clip.len > SFX_END) return OM_E_FULL;
            s_clip_at[clip.id] = sfx_at;
            sfx_at += (clip.len + 1u) & ~1u;
        }
        copy16(s_clip_at[clip.id], buf + file.data_off + clip.off, clip.len);
        s_clip[clip.id] = clip;
        s_has_clip[clip.id] = 1;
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
    s_vblank_rate = om_tv_is_pal() ? 50u : 60u;
    slIntFunction(om_v2_vblank);                               /* the V-blank count every budget reads */
    started = now();
    deadline = started + BOOT_VBLANKS;
    for (i = 0; i < 30u && slSoundOff() != OK; i++)            /* SMPC SNDOFF through SGL's queue */
        slSynch();
    if (i == 30u) { boot_fail("SNDOFF NOT ACCEPTED", OM_E_FULL); return OM_E_FULL; }
    slSynch(); slSynch(); slSynch();                           /* issued with SGL's next SMPC transfer */
    s_68k_held = 1;
    scsp_init();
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

void om_audio_chant(void)
{
    if (!s_scsp_ready || !s_has_clip[OM_SND_CHANT]) return;
    play_clip(SLOT_CHANT, OM_SND_CHANT, 0, 0);
    s_chant_end = now() + om_snd_vblanks(s_clip[OM_SND_CHANT].samples, s_clip[OM_SND_CHANT].oct,
                                         s_clip[OM_SND_CHANT].fns, s_vblank_rate) + 2u;
    s_sfx_until = now();                                       /* nothing to duck at boot */
}

/* --- SFX ----------------------------------------------------------------------------------------------------------- */

static void play_sfx(int id, int semis, uint8_t tl)
{
    if (!s_scsp_ready || !s_sfx_on || !s_has_clip[id]) return;
    play_clip(SLOT_SFX + (s_sfx_count++ & 3), id, semis, tl);
}

void om_sfx(unsigned id)
{
    switch (id) {
    case OM_SFX_SCROLL: play_sfx(OM_SND_SCROLL, 0, 0); break;
    case OM_SFX_SCROLL_HELD: if ((s_held_repeats ^= 1u) != 0) play_sfx(OM_SND_SCROLL, 0, OM_TL_HELD); break;
    case OM_SFX_SELECT: play_sfx(OM_SND_SELECT, 0, 0); break;
    case OM_SFX_BACK: play_sfx(OM_SND_SELECT, -5, 0); break;
    case OM_SFX_FAV_ADD: play_sfx(OM_SND_RING, 0, 0); break;
    case OM_SFX_FAV_REMOVE: play_sfx(OM_SND_RING, -5, 0); break;
    case OM_SFX_SORT: play_sfx(OM_SND_SCROLL, 4, 0); break;
    case OM_SFX_ERROR:
        if (!s_scsp_ready || !s_sfx_on || !s_has_clip[OM_SND_SELECT]) break;
        play_sfx(OM_SND_SELECT, -7, 0);
        s_error_tone_at = now() + 7u;
        s_error_tone_due = 1;
        break;
    default: break;
    }
}

/* --- the V-blank hook -------------------------------------------------------------------------------------------- */

#ifdef OMSAT_FAKECARD
static uint8_t s_low_ahead[5] = { 255, 255, 255, 255, 255 }, s_low_ahead_now = 255, s_low_ahead_i, s_low_ahead_vblanks;
#endif
void om_audio_vblank(void)
{
    uint32_t at, passed, amp;
    om_v2_vblank();
    if (!s_scsp_ready) return;
    at = now();
    passed = at - s_last_vblank;
    s_last_vblank = at;
    if (passed > 8u) passed = 8u;
    if (s_error_tone_due && (int32_t)(at - s_error_tone_at) >= 0) {
        s_error_tone_due = 0;
        play_clip(SLOT_ERROR_TONE, OM_SND_SELECT, -12, 0);
    }
    if (!s_playing) return;
    om_ring_ca(&s_ring, (uint32_t)(*SCSP_MON >> 7) & 0xFu);
    if (s_hook_state == MUSIC_PLAY && !s_starving && !om_ring_ahead(&s_ring)) {
        s_starving = 1;                                        /* the last valid block: fade out before it ends */
        s_underruns++;
        om_fade_to(&s_fade, 0, 6);
    }
    if (om_ring_starved(&s_ring)) om_fade_set(&s_fade, 0);     /* never play a block that was not written */
#ifdef OMSAT_FAKECARD
    {
        uint8_t a = (uint8_t)(om_ring_ahead(&s_ring) > 255u ? 255u : om_ring_ahead(&s_ring));
        if (a < s_low_ahead_now) s_low_ahead_now = a;
        if (++s_low_ahead_vblanks >= 60u) {
            s_low_ahead_vblanks = 0;
            s_low_ahead[s_low_ahead_i] = s_low_ahead_now;
            s_low_ahead_i = (uint8_t)((s_low_ahead_i + 1u) % 5u);
            s_low_ahead_now = 255;
        }
    }
#endif
    amp = om_fade_tick(&s_fade, passed);
    s_duck = om_duck_tick(s_duck, (int32_t)(s_sfx_until - at) > 0, passed);
    {
        uint16_t tl = om_snd_tl_sum(s_music_level, om_snd_amp_tl(amp), s_duck);
        SCSP_SLOT(SLOT_MUSIC_L)[W_TL] = tl;
        SCSP_SLOT(SLOT_MUSIC_R)[W_TL] = tl;
    }
}

/* --- the music stream (main loop) ------------------------------------------------------------------------------------ */

static void music_status(const char *what, int rc)
{
    char msg[48];
    om_mus_msg(msg, sizeof msg, what, rc);
    om_status_soft(msg);                               /* never over an error or a launch outcome */
}

static void music_close(void)
{
    if (s_music_fd >= 0) s_close(s_music_fd);
    s_music_fd = -1;
}

static void music_silence(void)
{   /* key the two music slots off (the fade has reached 0 or the stream stopped) */
    s_playing = 0;
    key_off(SLOT_MUSIC_L);
    key_off(SLOT_MUSIC_R);
}

static uint8_t s_tries;                                       /* om_mus_retry: timed-out tries since the last block */
static uint32_t s_retry_at;                                    /* no SD call before this V-blank (a retry's pause) */
static uint8_t s_failed_quietly; /* MUSIC_FAILED by OM_MUS_QUIET: om_mus_recover reopens */
static uint32_t s_answers_at_fail, s_failed_at;                          /* s_diag.ok and the V-blank at that failure */

static void music_fail(const char *what, int rc)
{
    int kind = om_mus_retry(&s_tries, rc);
    music_close();
    s_seek_due = 1;
    if (kind == OM_MUS_RETRY) { s_retry_at = now() + s_vblank_rate; return; }
    music_silence();
    s_hook_state = s_music_state = MUSIC_FAILED;
    s_failed_quietly = (uint8_t)(kind == OM_MUS_QUIET);
    s_answers_at_fail = s_diag.ok;                                     /* after music_close's own command */
    s_failed_at = now();
    if (kind == OM_MUS_SHOW) music_status(what, rc);
}

static uint32_t playing_block(void)
{
    return s_playing ? s_slot_block[om_ring_slot(s_ring.played)] : s_resume_block;
}

static int music_open(void)
{
    int rc;
    uint32_t len;
    s_music_fd = -1;
    if ((rc = om_sd_size(OM_PATH_MUSIC, &s_file_size)) < 0) { music_fail(0, rc); return rc; }
    if ((rc = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING)) < 0) {
        music_fail("BGM.MUS OPEN", rc = om_sd_err(rc));
        return rc;
    }
    s_music_fd = rc;
    if ((rc = s_read(s_music_fd, s_read_buf, CHUNK)) != (int)CHUNK) { music_fail("BGM.MUS READ", rc < 0 ? om_sd_err(rc)
                                                                      : OM_E_SHORT); return -1; }
    if ((rc = om_mus_open(&s_music, (const uint8_t *)s_read_buf, CHUNK, s_file_size)) != 0) { music_fail("BGM.MUS", rc);
                                                                      return rc; }
    if (s_resume_block == 0xFFFFFFFFu) { /* the first start: MUSICPOS.TXT, else the file's offset */
        int32_t saved_block = -1;
        music_close();                                           /* one file at a time for the small read */
        if ((rc = om_sd_read_all(OM_PATH_MUSICPOS, s_read_buf, CHUNK - 4u, &len)) == OM_SD_TIMEOUT) {
            music_fail("MUSICPOS", rc);                          /* a retry, not the saved position overwritten */
            return rc;
        }
        if (!rc)
            saved_block = om_mus_state_parse((const char *)s_read_buf, len, s_file_size, s_music.blocks);
        /* OM_MUS_BLOCK = 4096 frames */
        s_resume_block = saved_block >= 0 ? (uint32_t)saved_block : s_music.start_frame >> 12;
        s_saved_block = saved_block >= 0 ? (uint32_t)saved_block : 0xFFFFFFFFu;
        if ((rc = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING)) < 0) {
            music_fail("BGM.MUS OPEN", rc = om_sd_err(rc));
            return rc;
        }
        s_music_fd = rc;
    }
    if (s_resume_block >= s_music.blocks) s_resume_block = 0;
    s_next_block = s_resume_block;
    s_seek_due = 1;
    return 0;
}

static int music_reopen(void)
{   /* after om_audio_sd_pause: the same file again; read_chunk seeks to s_next_block / s_next_chunk (s_seek_due) */
    int fd = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING);
    if (fd < 0) { music_fail("BGM.MUS REOPEN", om_sd_err(fd)); return fd; }
    s_music_fd = fd;
    s_paused = 0;
    s_seek_due = 1;
    return 0;
}

static void ring_start(void)
{
    om_ring_reset(&s_ring);
    s_next_chunk = 0;
    s_seek_due = 1; /* an underrun's re-prime restarts its block at chunk 0 */
    s_starving = 0;
}

static int read_chunk(void)
{
    uint32_t slot = om_ring_slot(s_ring.filled), side_chunk = s_next_chunk & 3u, base = (s_next_chunk & 4u) ? RING_R
        : RING_L;
    int rc;
    if (s_seek_due) {                                          /* a resume, or the wrap at the end of the file */
        rc = s_seek(s_music_fd, (int)(s_music.data_off + s_next_block * OM_MUS_BLOCK_BYTES + s_next_chunk * CHUNK),
                    C_SEEK_SET);
        if (rc < 0) { music_fail("BGM.MUS SEEK", om_sd_err(rc)); return -1; }
        s_seek_due = 0;
    }
    rc = s_read(s_music_fd, s_read_buf, CHUNK);
    if (rc != (int)CHUNK) { music_fail("BGM.MUS READ", rc < 0 ? om_sd_err(rc) : OM_E_SHORT); return -1; }
    copy_read_buf(base + slot * (OM_MUS_BLOCK * 2u) + side_chunk * CHUNK);
    if (!slot && !side_chunk)                                        /* data at SA+LEA = data at SA+LSA (SCSP manual) */
        *SNDRAM16(base + RING_CH_BYTES) = (uint16_t)(s_read_buf[0] >> 16);
    s_bytes_read += CHUNK;
    if (++s_next_chunk == 8u) {
        s_next_chunk = 0;
        s_tries = 0;
        s_slot_block[slot] = s_next_block;
        s_ring.filled++;
        if (++s_next_block == s_music.blocks) { s_next_block = 0; s_seek_due = 1; }
    }
    return 0;
}

static void music_key_on(uint32_t fade_vb)
{
    set_common(); /* MEM4MB again after a hand-off rehearsal (fake build) */
    *SCSP_MON = (uint16_t)(SLOT_MUSIC_L << 11);
    om_fade_set(&s_fade, 0);
    s_duck = 0;
    slot_set(SLOT_MUSIC_L, RING_L, OM_RING_SLOTS * OM_MUS_BLOCK, CTL_LOOP, s_music.oct, s_music.fns, OM_TL_MUTE,
             MIX(PAN_L));
    slot_set(SLOT_MUSIC_R, RING_R, OM_RING_SLOTS * OM_MUS_BLOCK, CTL_LOOP, s_music.oct, s_music.fns, OM_TL_MUTE,
             MIX(PAN_R));
    SCSP_SLOT(SLOT_MUSIC_L)[W_CTL] = (uint16_t)(SCSP_SLOT(SLOT_MUSIC_L)[W_CTL] | CTL_KB);
    /* both in one KYONEX */
    SCSP_SLOT(SLOT_MUSIC_R)[W_CTL] = (uint16_t)(SCSP_SLOT(SLOT_MUSIC_R)[W_CTL] | CTL_KB | CTL_KX);
    s_ring.last = 0;
    s_last_vblank = now();
    om_fade_to(&s_fade, 65536u, fade_vb);
    s_hook_state = MUSIC_PLAY;
    s_playing = 1;
    if (s_music_lost) s_music_lost = 0;                        /* om_audio_music_reloaded: the ring is ours again */
}

uint8_t om_audio_hold;                                         /* audio.h */

void om_audio_tick(void)
{
    uint32_t reads = 0, budget;
    if (!s_scsp_ready || om_audio_hold || (int32_t)(now() - s_retry_at) < 0) return;
    switch (s_music_state) {
    case MUSIC_WAIT_CHANT:                                         /* the music region holds the chant until it ends */
        if ((int32_t)(now() - s_chant_end) < 0) break;
        s_music_state = MUSIC_OPEN;
        /* fall through */
    case MUSIC_OPEN:
        if (!s_music_on) { s_music_state = MUSIC_OFF; break; }
        if (s_music_fd < 0 && music_open() != 0) break;
        if (s_music_fd >= 0 && s_music_state != MUSIC_FAILED) {
            music_silence();
            key_off(SLOT_CHANT);                                 /* off before the ring overwrites it */
            ring_start();
            s_music_state = MUSIC_PRIME;
            if (!s_stream_since) s_stream_since = now();
        }
        break;
    case MUSIC_PRIME:
        if (s_music_fd < 0 && music_reopen() != 0) return;
        while (reads < 4u && om_ring_can_write(&s_ring) && s_ring.filled < PRIME_BLOCKS) {
            if (read_chunk() != 0) return;
            reads++;
        }
        if (s_ring.filled >= PRIME_BLOCKS) {
            /* 3 s from silence, 250 ms after an underrun */
            music_key_on(s_fade_from_silence ? s_vblank_rate * 3u : s_vblank_rate / 4u);
            s_music_state = MUSIC_PLAY;
        }
        break;
    case MUSIC_PLAY:
        if (s_starving && om_fade_done(&s_fade) && !s_fade.amp) {   /* ran dry: silent now, re-prime where we are */
            music_silence();
            ring_start();
            s_fade_from_silence = 0;
            s_music_state = MUSIC_PRIME;
            break;
        }
        if (s_music_fd < 0 && om_ring_can_write(&s_ring) && music_reopen() != 0) return;
        budget = om_ring_ahead(&s_ring) < 2u ? 3u : om_ring_ahead(&s_ring) < 4u ? 2u : 1u;
        while (reads < budget && om_ring_can_write(&s_ring)) {
            if (read_chunk() != 0) return;
            reads++;
        }
        s_resume_block = playing_block();
        break;
    case MUSIC_FAILED:                                             /* a quiet failure: back once the Satiator answers */
        if (s_failed_quietly && s_music_on && om_mus_recover(s_answers_at_fail, s_diag.ok, now() - s_failed_at,
                                                             s_vblank_rate * 2u)) {
            s_failed_quietly = 0;
            s_tries = 0;
            s_fade_from_silence = 1;
            s_music_state = MUSIC_OPEN; /* music_open, ring_start, MUSIC_PRIME (s_resume_block kept) */
        }
        break;
    case MUSIC_STOPPING:                                           /* music switched off: fade, then close */
        if (!om_fade_done(&s_fade)) break;
        s_resume_block = playing_block();
        music_silence();
        music_close();
        s_hook_state = s_music_state = MUSIC_OFF;
        break;
    default:
        break;
    }
#ifdef OMSAT_FAKECARD
    {   /* NBG0 row 23: the stream's state, blocks played / filled, underruns, KB/s read, blocks/s x 100 played */
        static uint32_t tk;
        if (++tk % 30u == 0 && om_boot_diag()) {   /* only with `fakecard --diag` */
            char line[41], v[12];
            uint32_t dt = now() - s_stream_since;
            strcpy(line, "MUS S"); strcat(line, om_itoa(v, s_music_state));
            strcat(line, " P"); strcat(line, om_itoa(v, (int)s_ring.played));
            strcat(line, " F"); strcat(line, om_itoa(v, (int)s_ring.filled));
            strcat(line, " U"); strcat(line, om_itoa(v, (int)s_underruns));
            strcat(line, " K"); strcat(line, om_itoa(v, dt ? (int)(s_bytes_read * s_vblank_rate / 1024u / dt) : 0));
            strcat(line, " B"); strcat(line, om_itoa(v, (int)s_resume_block));
            om_text_put(0, 23, line, 40);
        }
    }
#endif
}

static void music_switch(int music)
{
    if (music && !s_music_on) {
        s_music_on = 1;
        /* MUSIC_FAILED: Music on retries */
        if (s_music_state == MUSIC_OFF || s_music_state == MUSIC_STOPPING || s_music_state == MUSIC_FAILED) {
            if (s_music_state == MUSIC_STOPPING) { s_resume_block = playing_block(); music_silence(); music_close(); }
            s_fade_from_silence = 1;
            s_tries = 0;
            s_music_state = MUSIC_OPEN;
        }
    } else if (!music && s_music_on) {
        s_music_on = 0;
        if (s_music_state == MUSIC_PRIME || s_music_state == MUSIC_OPEN ||
            s_music_state == MUSIC_WAIT_CHANT) { music_close(); s_hook_state = s_music_state = MUSIC_OFF; }
        else if (s_music_state == MUSIC_PLAY) { s_hook_state = s_music_state = MUSIC_STOPPING;
                                                om_fade_to(&s_fade, 0, s_vblank_rate / 4u); }
    }
}

void om_audio_settings(int music, uint32_t music_vol, int sfx_on)
{
    s_music_level = om_snd_vol_tl(music_vol);
    s_sfx_on = (uint8_t)(sfx_on != 0);
    if (s_started) music_switch(music);
}

void om_audio_menu_start(int music, uint32_t music_vol, int sfx_on)
{
    if (s_started) return;
    s_started = 1;
    s_resume_block = 0xFFFFFFFFu;
    s_fade_from_silence = 1;
    s_music_state = MUSIC_WAIT_CHANT;
    s_music_on = (uint8_t)(music != 0);
    om_audio_settings(music, music_vol, sfx_on);
    if (!s_music_on) s_music_state = MUSIC_OFF;
    if (s_boot_msg[0]) om_status_show(s_boot_msg);          /* a boot failure, named once the menu can show it */
}

void om_audio_save_state(void)
{
    char text[48];
    uint32_t n, block;
    if (!s_file_size || s_resume_block == 0xFFFFFFFFu) return;
    block = s_music_state == MUSIC_PLAY ? playing_block() : s_resume_block;
    if (block == s_saved_block) return;
    n = om_mus_state_fmt(text, sizeof text, s_file_size, block);
    if (om_sd_write_buf(OM_PATH_MUSICPOS, text, n) == 0) s_saved_block = block;
}

void om_audio_handoff(void)
{   /* the game must not inherit a keyed slot or our common word; the 68000 stays held */
    uint32_t i;
    music_close();
    s_hook_state = 0;
    s_playing = 0;
    s_error_tone_due = 0;
    s_music_state = MUSIC_OUT;
    if (!s_68k_held) return;
    for (i = 0; i < 32u; i++) SCSP_SLOT(i)[W_CTL] = (uint16_t)(SCSP_SLOT(i)[W_CTL] & ~CTL_KB);
    key_exec(0);
    set_common();                                              /* write-only: see set_common */
}

/* --- the loading screen's events ----------------------------------------------------------------- */

void om_audio_event(unsigned ev)
{
    if (ev >= OM_AEV_COUNT) return;
    s_events[ev]++;
    switch (ev) {
    case OM_AEV_SELECT:
        om_sfx(OM_SFX_SELECT);
        break;
    case OM_AEV_MUSIC_FADE_OUT: /* 500 ms, and no more SD reads: the launch owns the card */
        if (s_music_state == MUSIC_PLAY || s_music_state == MUSIC_STOPPING) s_resume_block = playing_block();
        music_close();
        if (s_playing) { s_hook_state = MUSIC_OUT; om_fade_to(&s_fade, 0, s_vblank_rate / 2u); }
        s_music_state = MUSIC_OUT;
        break;
    case OM_AEV_MUSIC_RESUME:
        s_hook_state = MUSIC_OFF;
        music_silence();
        if (s_music_state == MUSIC_FAILED) break; /* a failure stays latched until Music off/on (a quiet
                                                                * one: om_audio_tick's MUSIC_FAILED case) */
        s_music_state = MUSIC_OFF;
        if (s_music_on) { s_fade_from_silence = 1; s_music_state = MUSIC_OPEN; }
        break;
    case OM_AEV_SCREAM:
        if (s_scsp_ready && s_sfx_on && s_has_clip[OM_SND_SCREAM]) {
            play_clip(SLOT_SFX + (s_sfx_count++ & 3), OM_SND_SCREAM, 0, 0);
            s_scream_end = now() + om_snd_vblanks(s_clip[OM_SND_SCREAM].samples, s_clip[OM_SND_SCREAM].oct,
                                                  s_clip[OM_SND_SCREAM].fns, s_vblank_rate);
        }
        break;
    default:
        break;
    }
}

uint32_t om_audio_events(unsigned ev) { return ev < OM_AEV_COUNT ? s_events[ev] : 0; }

uint32_t om_audio_scream_len(void)
{   /* the loading screen times the scream to end its minimum time */
    const om_snd_clip *c = &s_clip[OM_SND_SCREAM];
    if (!s_scsp_ready || !s_sfx_on || !s_has_clip[OM_SND_SCREAM]) return 0;
    return om_snd_vblanks(c->samples, c->oct, c->fns, s_vblank_rate);
}

uint32_t om_audio_scream_remaining(void)
{
    int32_t left = (int32_t)(s_scream_end - now());
    return left > 0 ? (uint32_t)left : 0u;
}

uint32_t om_audio_underruns(void) { return s_underruns; }

void om_audio_tick_low(void)
{
    if (s_scsp_ready && s_music_state == MUSIC_PLAY && om_ring_ahead(&s_ring) >= 3u) return;
    om_audio_tick();
}
#ifdef OMSAT_FAKECARD
uint32_t om_audio_stream_bytes(void) { return s_bytes_read; }   /* the panel's refill-rate check */
uint32_t om_audio_min_ahead5(void)
{
    uint32_t i, m = s_low_ahead_now;
    for (i = 0; i < 5u; i++) if (s_low_ahead[i] < m) m = s_low_ahead[i];
    return m;
}
#endif
uint32_t om_audio_boot_vblanks(void) { return s_boot_vblanks; }

void om_audio_sd_pause(void)
{
    if (s_music_fd < 0) return;
    music_close();
    s_paused = 1;                                              /* om_audio_tick reopens and seeks (read_chunk) */
    s_seek_due = 1;
}

int om_audio_music_faded(void)
{
    if (s_playing && (s_fade.amp || !om_fade_done(&s_fade))) return 0;
    if (s_playing) music_silence();
    return 1;
}

/* --- the loading screen's sound-RAM borrow ----------------------------------------------- */

static int borrowed(uint32_t a, uint32_t len)
{   /* [a, a + len) meets 0x10000-0x2FFFF or 0x40000-0x77FFF */
    return (a < 0x30000u && a + len > 0x10000u) || (a < 0x78000u && a + len > 0x40000u);
}

int om_audio_sndram_borrow(void)
{
    uint32_t n, ring, ring_at, ring_len;
    int mpro = 0;
    if (!s_68k_held) return OM_AUDIO_E_68K;                      /* never write 68000 RAM with the 68000 running */
    if (!s_scsp_ready) return OM_AUDIO_E_68K;
    ring = RBP_PARK;                                              /* RBL/RBP are write-only (SCSP manual :4549, :4564):
                                                                * the value scsp_init wrote, not a read-back */
    ring_at = (ring & 0x7Fu) << 13;                                 /* RBP x 8 KB */
    ring_len = 0x4000u << ((ring >> 7) & 3u);                         /* RBL: 16 KB << code */
    for (n = 0; n < 512u && !mpro; n++)                        /* any non-zero step: a microprogram */
        mpro = SCSP_MPRO[n] != 0;
    if (mpro && borrowed(ring_at, ring_len))                         /* cannot happen while RBP_PARK */
        return OM_AUDIO_E_DSP;                                 /* is never borrowed: a guard for future edits */
    s_playing = 0;
    for (n = 0; n < 32u; n++) {                                /* key off what reads a borrowed byte: [SA, SA + LEA) */
        volatile uint16_t *slot = SCSP_SLOT(n);
        uint16_t ctl = slot[W_CTL];
        uint32_t start = ((uint32_t)(ctl & 0xFu) << 16) | slot[W_SA];
        uint32_t len = ((uint32_t)slot[W_LEA] + 1u) << ((ctl & CTL_PCM8) ? 0 : 1);
        if (borrowed(start, len))
            slot[W_CTL] = (uint16_t)((ctl & ~CTL_KB) | CTL_KX);
    }
    set_common();                                              /* MEM4MB = 1 (the whole 512 KB), written whole */
    s_music_lost = 1;
    return 0;
}

int om_audio_music_lost(void) { return s_music_lost; }
int om_audio_sndram_free_ok(void) { return s_68k_held && s_scsp_ready; }
void om_audio_music_reloaded(void) { s_music_lost = 0; }
