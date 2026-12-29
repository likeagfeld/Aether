/* menu/app/audiomusic.c -- the music file read from the card into the ring, a few 2 KB reads each menu frame.
 * BSD-3-Clause. */
#include <string.h>
#include "audioparts.h"
#include "boottime.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "satiator.h"
#include "sd.h"
#include "status.h"
#include "text.h"

#define CHUNK         2048u                 /* one card read: S_MAXBUF */
#define BLOCK_CHUNKS  8u                    /* the left side's 4, then the right side's */
#define SIDE_BYTES    (OM_MUS_BLOCK * 2u)
#define RING_BYTES    (OM_RING_SLOTS * SIDE_BYTES)   /* 57,344 */
#define PRIME_BLOCKS  3u
#define NO_BLOCK      0xFFFFFFFFu
#define SNDRAM16(o)   ((volatile uint16_t *)(OM_SNDRAM + (o)))

static enum { MUSIC_OFF, MUSIC_WAIT_CHANT, MUSIC_OPEN, MUSIC_PRIME, MUSIC_PLAY, MUSIC_STOPPING, MUSIC_OUT,
              MUSIC_FAILED } s_state;
static uint8_t s_on, s_fade_from_silence;
static uint32_t s_read_buf[CHUNK / 4];                      /* s_read's target, 4-aligned (libsatiator) */

/* the file, and what is read next */
static int s_fd = -1;
static om_mus s_music;
static uint32_t s_file_size, s_next_block;
static uint8_t s_next_chunk, s_seek_due;
static uint32_t s_slot_block[OM_RING_SLOTS];                /* the file's block in each of the ring's slots */
static uint32_t s_resume_block, s_saved_block = NO_BLOCK;   /* saved: MUSICPOS.TXT's */

/* failures */
static uint8_t s_tries;                                     /* om_mus_retry: timed-out tries since the last block */
static uint32_t s_retry_at;                                 /* no SD call before this V-blank */
static uint8_t s_failed_quietly;                            /* it comes back by itself: om_mus_recover */
static uint32_t s_answers_at_fail, s_failed_at;             /* s_diag.ok and the V-blank at that failure */

static uint32_t s_bytes_read, s_stream_since;               /* diagnostics */

static void close_file(void)
{
    if (s_fd >= 0) s_close(s_fd);
    s_fd = -1;
}

static int fail(const char *what, int rc)
{   /* a timeout is tried again after a second; -1 */
    int kind = om_mus_retry(&s_tries, rc);
    char message[48];
    close_file();
    s_seek_due = 1;
    if (kind == OM_MUS_RETRY) { s_retry_at = now() + g_audio_vblank_rate; return -1; }
    audio_play_silence();
    s_state = MUSIC_FAILED;
    s_failed_quietly = (uint8_t)(kind == OM_MUS_QUIET);
    s_answers_at_fail = s_diag.ok;                          /* after close_file's own command */
    s_failed_at = now();
    if (kind != OM_MUS_SHOW) return -1;
    om_mus_msg(message, sizeof message, what, rc);
    om_status_soft(message);                                /* never over an error or a launch outcome */
    return -1;
}

static int open_file(const char *what)
{
    int fd = s_open(om_sd_path(OM_PATH_MUSIC), FA_READ | FA_OPEN_EXISTING);
    if (fd < 0) return fail(what, om_sd_err(fd));
    s_fd = fd;
    return 0;
}

static int read_buf(void)
{
    int rc = s_read(s_fd, s_read_buf, CHUNK);
    return rc == (int)CHUNK ? 0 : fail("BGM.MUS READ", rc < 0 ? om_sd_err(rc) : OM_E_SHORT);
}

static int read_saved_position(void)
{   /* the first start: MUSICPOS.TXT, else the file's own offset */
    uint32_t len;
    int32_t block = -1;
    int rc = om_sd_read_all(OM_PATH_MUSICPOS, s_read_buf, CHUNK - 4u, &len);
    if (rc == OM_SD_TIMEOUT) return fail("MUSICPOS", rc);   /* a retry, not the saved position overwritten */
    if (!rc) block = om_mus_state_parse((const char *)s_read_buf, len, s_file_size, s_music.blocks);
    s_saved_block = block >= 0 ? (uint32_t)block : NO_BLOCK;
    s_resume_block = block >= 0 ? (uint32_t)block : s_music.start_frame / OM_MUS_BLOCK;
    return 0;
}

static int open_music(void)
{
    int rc = om_sd_size(OM_PATH_MUSIC, &s_file_size);
    if (rc < 0) return fail(0, rc);
    if (open_file("BGM.MUS OPEN") || read_buf()) return -1;
    if ((rc = om_mus_open(&s_music, (const uint8_t *)s_read_buf, CHUNK, s_file_size)) != 0) return fail("BGM.MUS", rc);
    if (s_resume_block == NO_BLOCK) {
        close_file();                                       /* one file at a time */
        if (read_saved_position() || open_file("BGM.MUS OPEN")) return -1;
    }
    if (s_resume_block >= s_music.blocks) s_resume_block = 0;
    s_next_block = s_resume_block;
    s_seek_due = 1;
    return 0;
}

static int reopen_if_paused(void)
{   /* after om_audio_sd_pause, when there is something to read */
    if (s_fd >= 0 || !om_ring_can_write(&g_audio_ring)) return 0;
    s_seek_due = 1;
    return open_file("BGM.MUS REOPEN");
}

static void restart_ring(void)
{
    audio_play_empty_ring();
    s_next_chunk = 0;
    s_seek_due = 1;
}

static void copy_read_buf(uint32_t dst)
{   /* big-endian samples, as they are in sound RAM; 16-bit stores */
    volatile uint16_t *d = SNDRAM16(dst);
    uint32_t i;
    for (i = 0; i < CHUNK / 4u; i += 2u) {
        uint32_t a = s_read_buf[i], b = s_read_buf[i + 1u];
        d[0] = (uint16_t)(a >> 16); d[1] = (uint16_t)a; d[2] = (uint16_t)(b >> 16); d[3] = (uint16_t)b;
        d += 4;
    }
}

static void end_block(uint32_t slot)
{
    s_next_chunk = 0;
    s_tries = 0;
    s_slot_block[slot] = s_next_block;
    g_audio_ring.filled++;
    if (++s_next_block == s_music.blocks) { s_next_block = 0; s_seek_due = 1; }
}

static int read_chunk(void)
{
    uint32_t slot = om_ring_slot(g_audio_ring.filled), side_chunk = s_next_chunk % (BLOCK_CHUNKS / 2u);
    uint32_t side = s_next_chunk < BLOCK_CHUNKS / 2u ? RING_L : RING_R;
    if (s_seek_due) {
        uint32_t at = s_music.data_off + s_next_block * OM_MUS_BLOCK_BYTES + s_next_chunk * CHUNK;
        int rc = s_seek(s_fd, (int)at, C_SEEK_SET);
        if (rc < 0) return fail("BGM.MUS SEEK", om_sd_err(rc));
        s_seek_due = 0;
    }
    if (read_buf()) return -1;
    copy_read_buf(side + slot * SIDE_BYTES + side_chunk * CHUNK);
    if (!slot && !side_chunk)                               /* data at SA+LEA = data at SA+LSA (SCSP manual) */
        *SNDRAM16(side + RING_BYTES) = (uint16_t)(s_read_buf[0] >> 16);
    s_bytes_read += CHUNK;
    if (++s_next_chunk == BLOCK_CHUNKS) end_block(slot);
    return 0;
}

static int fill_ring(uint32_t reads, uint32_t blocks)
{   /* at most this many reads, until the ring has had this many blocks */
    for (; reads && om_ring_can_write(&g_audio_ring) && g_audio_ring.filled < blocks; reads--)
        if (read_chunk()) return -1;
    return 0;
}

static uint32_t playing_block(void)
{
    return g_audio_playing ? s_slot_block[om_ring_slot(g_audio_ring.played)] : s_resume_block;
}

static void start_over(void)
{   /* the file opened again, the music from s_resume_block */
    s_fade_from_silence = 1;
    s_state = MUSIC_OPEN;
}

static void open_step(void)
{
    if (!s_on) { s_state = MUSIC_OFF; return; }
    if (s_fd < 0 && open_music()) return;
    audio_play_silence();
    audio_key_off(SLOT_CHANT);                              /* off before the ring overwrites it */
    restart_ring();
    s_state = MUSIC_PRIME;
    if (!s_stream_since) s_stream_since = now();
}

static void prime_step(void)
{   /* 3 s from silence, 250 ms after an underrun */
    if (reopen_if_paused() || fill_ring(4, PRIME_BLOCKS) || g_audio_ring.filled < PRIME_BLOCKS) return;
    audio_play_start(&s_music, s_fade_from_silence ? g_audio_vblank_rate * 3u : g_audio_vblank_rate / 4u);
    s_state = MUSIC_PLAY;
}

static void play_step(void)
{
    uint32_t ahead;
    if (audio_play_ran_dry()) {
        audio_play_silence();
        restart_ring();
        s_fade_from_silence = 0;
        s_state = MUSIC_PRIME;
        return;
    }
    if (reopen_if_paused()) return;
    ahead = om_ring_ahead(&g_audio_ring);
    if (!fill_ring(ahead < 2u ? 3u : ahead < 4u ? 2u : 1u, NO_BLOCK)) s_resume_block = playing_block();
}

static void failed_step(void)
{   /* a quiet failure: back once the Satiator answers */
    if (!s_failed_quietly || !s_on) return;
    if (!om_mus_recover(s_answers_at_fail, s_diag.ok, now() - s_failed_at, g_audio_vblank_rate * 2u)) return;
    s_failed_quietly = 0;
    s_tries = 0;
    start_over();
}

static void stop(void)
{
    s_resume_block = playing_block();
    audio_play_silence();
    close_file();
    s_state = MUSIC_OFF;
}

#ifdef OMSAT_FAKECARD
static void show_diagnostics(void)
{   /* the stream's state, blocks played / filled, underruns, KB/s read, the block */
    static uint32_t ticks;
    uint32_t played_for = now() - s_stream_since;
    char line[41], digits[12];
    if (++ticks % 30u || !om_boot_diag()) return;           /* only with `fakecard --diag` */
    strcpy(line, "MUS S"); strcat(line, om_itoa(digits, s_state));
    strcat(line, " P"); strcat(line, om_itoa(digits, (int)g_audio_ring.played));
    strcat(line, " F"); strcat(line, om_itoa(digits, (int)g_audio_ring.filled));
    strcat(line, " U"); strcat(line, om_itoa(digits, (int)om_audio_underruns()));
    strcat(line, " K");
    strcat(line, om_itoa(digits, played_for ? (int)(s_bytes_read * g_audio_vblank_rate / 1024u / played_for) : 0));
    strcat(line, " B"); strcat(line, om_itoa(digits, (int)s_resume_block));
    om_text_put(0, 23, line, 40);
}

uint32_t om_audio_stream_bytes(void) { return s_bytes_read; }
#endif

void om_audio_tick(void)
{
    if (!g_audio_ready || om_audio_hold || (int32_t)(now() - s_retry_at) < 0) return;
    if (s_state == MUSIC_WAIT_CHANT && audio_chant_over()) s_state = MUSIC_OPEN;
    switch (s_state) {
    case MUSIC_OPEN: open_step(); break;
    case MUSIC_PRIME: prime_step(); break;
    case MUSIC_PLAY: play_step(); break;
    case MUSIC_FAILED: failed_step(); break;
    case MUSIC_STOPPING: if (audio_play_fade_done()) stop(); break;
    default: break;
    }
#ifdef OMSAT_FAKECARD
    show_diagnostics();
#endif
}

void om_audio_tick_low(void)
{
    if (g_audio_ready && s_state == MUSIC_PLAY && om_ring_ahead(&g_audio_ring) >= 3u) return;
    om_audio_tick();
}

void audio_music_begin(int on)
{
    s_resume_block = NO_BLOCK;
    s_fade_from_silence = 1;
    s_on = (uint8_t)(on != 0);
    s_state = on ? MUSIC_WAIT_CHANT : MUSIC_OFF;
}

static void switch_on(void)
{
    if (s_state != MUSIC_OFF && s_state != MUSIC_STOPPING && s_state != MUSIC_FAILED) return;
    if (s_state == MUSIC_STOPPING) stop();
    s_tries = 0;
    start_over();
}

static void switch_off(void)
{
    if (s_state == MUSIC_PRIME || s_state == MUSIC_OPEN || s_state == MUSIC_WAIT_CHANT) {
        close_file();
        s_state = MUSIC_OFF;
    } else if (s_state == MUSIC_PLAY) {
        s_state = MUSIC_STOPPING;
        audio_play_fade_out(g_audio_vblank_rate / 4u);
    }
}

void audio_music_switch(int on)
{
    if (!on == !s_on) return;
    s_on = (uint8_t)(on != 0);
    if (on) switch_on(); else switch_off();
}

void audio_music_leave(void)
{   /* 500 ms, and no more SD reads: the launch owns the card */
    if (s_state == MUSIC_PLAY || s_state == MUSIC_STOPPING) s_resume_block = playing_block();
    audio_music_end();
    if (g_audio_playing) audio_play_fade_out(g_audio_vblank_rate / 2u);
}

void audio_music_return(void)
{
    audio_play_silence();
    if (s_state == MUSIC_FAILED) return;                    /* until Music off and on, or failed_step */
    s_state = MUSIC_OFF;
    if (s_on) start_over();
}

void audio_music_end(void)
{
    close_file();
    s_state = MUSIC_OUT;
}

void om_audio_sd_pause(void)
{   /* reopen_if_paused opens it again */
    if (s_fd < 0) return;
    close_file();
    s_seek_due = 1;
}

void om_audio_save_state(void)
{
    char text[48];
    uint32_t len, block;
    if (!s_file_size || s_resume_block == NO_BLOCK) return;
    block = s_state == MUSIC_PLAY ? playing_block() : s_resume_block;
    if (block == s_saved_block) return;
    len = om_mus_state_fmt(text, sizeof text, s_file_size, block);
    if (om_sd_write_buf(OM_PATH_MUSICPOS, text, len) == 0) s_saved_block = block;
}
