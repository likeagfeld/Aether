/* menu/app/audiomusic.c -- the music file read from the card, a few 2 KB reads each menu frame. BSD-3-Clause. */
#include <string.h>
#include "audioparts.h"
#include "boottime.h"
#include "om_fmt.h"
#include "satiator.h"
#include "sd.h"
#include "status.h"
#include "text.h"

#define RING_CH_BYTES (OM_RING_SLOTS * OM_MUS_BLOCK * 2u)   /* 57,344 */
#define PRIME_BLOCKS  3u

static uint32_t s_read_buf[CHUNK / 4];                      /* s_read target, 4-aligned (libsatiator) */
uint8_t g_audio_music_state, g_audio_music_on, g_audio_fade_from_silence;
static uint8_t s_next_chunk, s_seek_due, s_paused;
int g_audio_music_fd = -1;
om_mus g_audio_music;
uint32_t g_audio_resume_block;
static uint32_t s_file_size, s_next_block, s_slot_block[OM_RING_SLOTS], s_saved_block = 0xFFFFFFFFu;
static uint32_t s_bytes_read, s_stream_since; /* diagnostics: bytes streamed since the music started */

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

static void music_status(const char *what, int rc)
{
    char msg[48];
    om_mus_msg(msg, sizeof msg, what, rc);
    om_status_soft(msg);                               /* never over an error or a launch outcome */
}

void audio_music_close(void)
{
    if (g_audio_music_fd >= 0) s_close(g_audio_music_fd);
    g_audio_music_fd = -1;
}

static uint8_t s_tries;                                       /* om_mus_retry: timed-out tries since the last block */
static uint32_t s_retry_at;                                    /* no SD call before this V-blank (a retry's pause) */
static uint8_t s_failed_quietly; /* MUSIC_FAILED by OM_MUS_QUIET: om_mus_recover reopens */
static uint32_t s_answers_at_fail, s_failed_at;                          /* s_diag.ok and the V-blank at that failure */

static void music_fail(const char *what, int rc)
{
    int kind = om_mus_retry(&s_tries, rc);
    audio_music_close();
    s_seek_due = 1;
    if (kind == OM_MUS_RETRY) { s_retry_at = now() + g_audio_vblank_rate; return; }
    audio_music_silence();
    g_audio_hook_state = g_audio_music_state = MUSIC_FAILED;
    s_failed_quietly = (uint8_t)(kind == OM_MUS_QUIET);
    s_answers_at_fail = s_diag.ok;                                     /* after audio_music_close's own command */
    s_failed_at = now();
    if (kind == OM_MUS_SHOW) music_status(what, rc);
}

uint32_t audio_playing_block(void)
{
    return g_audio_playing ? s_slot_block[om_ring_slot(g_audio_ring.played)] : g_audio_resume_block;
}

static int music_open(void)
{
    int rc;
    uint32_t len;
    g_audio_music_fd = -1;
    if ((rc = om_sd_size(OM_PATH_MUSIC, &s_file_size)) < 0) { music_fail(0, rc); return rc; }
    if ((rc = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING)) < 0) {
        music_fail("BGM.MUS OPEN", rc = om_sd_err(rc));
        return rc;
    }
    g_audio_music_fd = rc;
    if ((rc = s_read(g_audio_music_fd, s_read_buf, CHUNK)) != (int)CHUNK) { music_fail("BGM.MUS READ", rc < 0 ? om_sd_err(rc)
                                                                      : OM_E_SHORT); return -1; }
    if ((rc = om_mus_open(&g_audio_music, (const uint8_t *)s_read_buf, CHUNK, s_file_size)) != 0) { music_fail("BGM.MUS", rc);
                                                                      return rc; }
    if (g_audio_resume_block == 0xFFFFFFFFu) { /* the first start: MUSICPOS.TXT, else the file's offset */
        int32_t saved_block = -1;
        audio_music_close();                                           /* one file at a time for the small read */
        if ((rc = om_sd_read_all(OM_PATH_MUSICPOS, s_read_buf, CHUNK - 4u, &len)) == OM_SD_TIMEOUT) {
            music_fail("MUSICPOS", rc);                          /* a retry, not the saved position overwritten */
            return rc;
        }
        if (!rc)
            saved_block = om_mus_state_parse((const char *)s_read_buf, len, s_file_size, g_audio_music.blocks);
        /* OM_MUS_BLOCK = 4096 frames */
        g_audio_resume_block = saved_block >= 0 ? (uint32_t)saved_block : g_audio_music.start_frame >> 12;
        s_saved_block = saved_block >= 0 ? (uint32_t)saved_block : 0xFFFFFFFFu;
        if ((rc = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING)) < 0) {
            music_fail("BGM.MUS OPEN", rc = om_sd_err(rc));
            return rc;
        }
        g_audio_music_fd = rc;
    }
    if (g_audio_resume_block >= g_audio_music.blocks) g_audio_resume_block = 0;
    s_next_block = g_audio_resume_block;
    s_seek_due = 1;
    return 0;
}

static int music_reopen(void)
{   /* after om_audio_sd_pause: the same file again; read_chunk seeks to s_next_block / s_next_chunk (s_seek_due) */
    int fd = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING);
    if (fd < 0) { music_fail("BGM.MUS REOPEN", om_sd_err(fd)); return fd; }
    g_audio_music_fd = fd;
    s_paused = 0;
    s_seek_due = 1;
    return 0;
}

static void ring_start(void)
{
    om_ring_reset(&g_audio_ring);
    s_next_chunk = 0;
    s_seek_due = 1; /* an underrun's re-prime restarts its block at chunk 0 */
    g_audio_starving = 0;
}

static int read_chunk(void)
{
    uint32_t slot = om_ring_slot(g_audio_ring.filled), side_chunk = s_next_chunk & 3u, base = (s_next_chunk & 4u) ? RING_R
        : RING_L;
    int rc;
    if (s_seek_due) {                                          /* a resume, or the wrap at the end of the file */
        rc = s_seek(g_audio_music_fd, (int)(g_audio_music.data_off + s_next_block * OM_MUS_BLOCK_BYTES + s_next_chunk * CHUNK),
                    C_SEEK_SET);
        if (rc < 0) { music_fail("BGM.MUS SEEK", om_sd_err(rc)); return -1; }
        s_seek_due = 0;
    }
    rc = s_read(g_audio_music_fd, s_read_buf, CHUNK);
    if (rc != (int)CHUNK) { music_fail("BGM.MUS READ", rc < 0 ? om_sd_err(rc) : OM_E_SHORT); return -1; }
    copy_read_buf(base + slot * (OM_MUS_BLOCK * 2u) + side_chunk * CHUNK);
    if (!slot && !side_chunk)                                        /* data at SA+LEA = data at SA+LSA (SCSP manual) */
        *SNDRAM16(base + RING_CH_BYTES) = (uint16_t)(s_read_buf[0] >> 16);
    s_bytes_read += CHUNK;
    if (++s_next_chunk == 8u) {
        s_next_chunk = 0;
        s_tries = 0;
        s_slot_block[slot] = s_next_block;
        g_audio_ring.filled++;
        if (++s_next_block == g_audio_music.blocks) { s_next_block = 0; s_seek_due = 1; }
    }
    return 0;
}

void om_audio_tick(void)
{
    uint32_t reads = 0, budget;
    if (!g_audio_scsp_ready || om_audio_hold || (int32_t)(now() - s_retry_at) < 0) return;
    switch (g_audio_music_state) {
    case MUSIC_WAIT_CHANT:                                         /* the music region holds the chant until it ends */
        if ((int32_t)(now() - g_audio_chant_end) < 0) break;
        g_audio_music_state = MUSIC_OPEN;
        /* fall through */
    case MUSIC_OPEN:
        if (!g_audio_music_on) { g_audio_music_state = MUSIC_OFF; break; }
        if (g_audio_music_fd < 0 && music_open() != 0) break;
        if (g_audio_music_fd >= 0 && g_audio_music_state != MUSIC_FAILED) {
            audio_music_silence();
            audio_key_off(SLOT_CHANT);                                 /* off before the ring overwrites it */
            ring_start();
            g_audio_music_state = MUSIC_PRIME;
            if (!s_stream_since) s_stream_since = now();
        }
        break;
    case MUSIC_PRIME:
        if (g_audio_music_fd < 0 && music_reopen() != 0) return;
        while (reads < 4u && om_ring_can_write(&g_audio_ring) && g_audio_ring.filled < PRIME_BLOCKS) {
            if (read_chunk() != 0) return;
            reads++;
        }
        if (g_audio_ring.filled >= PRIME_BLOCKS) {
            /* 3 s from silence, 250 ms after an underrun */
            audio_music_key_on(g_audio_fade_from_silence ? g_audio_vblank_rate * 3u : g_audio_vblank_rate / 4u);
            g_audio_music_state = MUSIC_PLAY;
        }
        break;
    case MUSIC_PLAY:
        if (g_audio_starving && om_fade_done(&g_audio_fade) && !g_audio_fade.amp) {   /* ran dry: silent now, re-prime where we are */
            audio_music_silence();
            ring_start();
            g_audio_fade_from_silence = 0;
            g_audio_music_state = MUSIC_PRIME;
            break;
        }
        if (g_audio_music_fd < 0 && om_ring_can_write(&g_audio_ring) && music_reopen() != 0) return;
        budget = om_ring_ahead(&g_audio_ring) < 2u ? 3u : om_ring_ahead(&g_audio_ring) < 4u ? 2u : 1u;
        while (reads < budget && om_ring_can_write(&g_audio_ring)) {
            if (read_chunk() != 0) return;
            reads++;
        }
        g_audio_resume_block = audio_playing_block();
        break;
    case MUSIC_FAILED:                                             /* a quiet failure: back once the Satiator answers */
        if (s_failed_quietly && g_audio_music_on && om_mus_recover(s_answers_at_fail, s_diag.ok, now() - s_failed_at,
                                                             g_audio_vblank_rate * 2u)) {
            s_failed_quietly = 0;
            s_tries = 0;
            g_audio_fade_from_silence = 1;
            g_audio_music_state = MUSIC_OPEN; /* music_open, ring_start, MUSIC_PRIME (g_audio_resume_block kept) */
        }
        break;
    case MUSIC_STOPPING:                                           /* music switched off: fade, then close */
        if (!om_fade_done(&g_audio_fade)) break;
        g_audio_resume_block = audio_playing_block();
        audio_music_silence();
        audio_music_close();
        g_audio_hook_state = g_audio_music_state = MUSIC_OFF;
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
            strcpy(line, "MUS S"); strcat(line, om_itoa(v, g_audio_music_state));
            strcat(line, " P"); strcat(line, om_itoa(v, (int)g_audio_ring.played));
            strcat(line, " F"); strcat(line, om_itoa(v, (int)g_audio_ring.filled));
            strcat(line, " U"); strcat(line, om_itoa(v, (int)g_audio_underruns));
            strcat(line, " K"); strcat(line, om_itoa(v, dt ? (int)(s_bytes_read * g_audio_vblank_rate / 1024u / dt) : 0));
            strcat(line, " B"); strcat(line, om_itoa(v, (int)g_audio_resume_block));
            om_text_put(0, 23, line, 40);
        }
    }
#endif
}

void audio_music_switch(int music)
{
    if (music && !g_audio_music_on) {
        g_audio_music_on = 1;
        /* MUSIC_FAILED: Music on retries */
        if (g_audio_music_state == MUSIC_OFF || g_audio_music_state == MUSIC_STOPPING || g_audio_music_state == MUSIC_FAILED) {
            if (g_audio_music_state == MUSIC_STOPPING) { g_audio_resume_block = audio_playing_block(); audio_music_silence(); audio_music_close(); }
            g_audio_fade_from_silence = 1;
            s_tries = 0;
            g_audio_music_state = MUSIC_OPEN;
        }
    } else if (!music && g_audio_music_on) {
        g_audio_music_on = 0;
        if (g_audio_music_state == MUSIC_PRIME || g_audio_music_state == MUSIC_OPEN ||
            g_audio_music_state == MUSIC_WAIT_CHANT) { audio_music_close(); g_audio_hook_state = g_audio_music_state = MUSIC_OFF; }
        else if (g_audio_music_state == MUSIC_PLAY) { g_audio_hook_state = g_audio_music_state = MUSIC_STOPPING;
                                                om_fade_to(&g_audio_fade, 0, g_audio_vblank_rate / 4u); }
    }
}

void om_audio_save_state(void)
{
    char text[48];
    uint32_t n, block;
    if (!s_file_size || g_audio_resume_block == 0xFFFFFFFFu) return;
    block = g_audio_music_state == MUSIC_PLAY ? audio_playing_block() : g_audio_resume_block;
    if (block == s_saved_block) return;
    n = om_mus_state_fmt(text, sizeof text, s_file_size, block);
    if (om_sd_write_buf(OM_PATH_MUSICPOS, text, n) == 0) s_saved_block = block;
}

void om_audio_tick_low(void)
{
    if (g_audio_scsp_ready && g_audio_music_state == MUSIC_PLAY && om_ring_ahead(&g_audio_ring) >= 3u) return;
    om_audio_tick();
}

#ifdef OMSAT_FAKECARD
uint32_t om_audio_stream_bytes(void) { return s_bytes_read; }   /* the panel's refill-rate check */
#endif

void om_audio_sd_pause(void)
{
    if (g_audio_music_fd < 0) return;
    audio_music_close();
    s_paused = 1;                                              /* om_audio_tick reopens and seeks (read_chunk) */
    s_seek_due = 1;
}
