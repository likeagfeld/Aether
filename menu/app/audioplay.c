/* menu/app/audioplay.c -- the music as it plays: its two slots, fades and ducking, stepped at every V-blank.
 * BSD-3-Clause. */
#include "audioparts.h"

/* shared with the V-blank hook */
volatile om_ring g_audio_ring;
volatile uint8_t g_audio_playing;
static volatile om_fade s_fade;
static volatile uint32_t s_last_vblank, s_underruns;
static volatile uint8_t s_filled_on;                    /* the ring is still filled: an empty one is an underrun */
static volatile uint8_t s_starving, s_duck, s_volume;

#ifdef OMSAT_FAKECARD
static uint8_t s_low_ahead[5] = { 255, 255, 255, 255, 255 };   /* the lowest lead in each of the last 5 s */
static uint8_t s_low_ahead_now = 255, s_low_ahead_i, s_low_ahead_vblanks;

static void note_ahead(void)
{
    uint32_t ahead = om_ring_ahead(&g_audio_ring);
    if (ahead < s_low_ahead_now) s_low_ahead_now = (uint8_t)ahead;
    if (++s_low_ahead_vblanks < 60u) return;
    s_low_ahead_vblanks = 0;
    s_low_ahead[s_low_ahead_i] = s_low_ahead_now;
    s_low_ahead_i = (uint8_t)((s_low_ahead_i + 1u) % 5u);
    s_low_ahead_now = 255;
}

uint32_t om_audio_min_ahead5(void)
{
    uint32_t i, low = s_low_ahead_now;
    for (i = 0; i < 5u; i++) if (s_low_ahead[i] < low) low = s_low_ahead[i];
    return low;
}
#endif

static void follow_ring(void)
{
    om_ring_ca(&g_audio_ring, audio_music_position());
    if (s_filled_on && !s_starving && !om_ring_ahead(&g_audio_ring)) {
        s_starving = 1;                                 /* the last valid block: fade out before it ends */
        s_underruns++;
        om_fade_to(&s_fade, 0, 6);
    }
    if (om_ring_starved(&g_audio_ring)) om_fade_set(&s_fade, 0);   /* never play a block that was not written */
}

static void step_level(uint32_t at, uint32_t passed)
{
    uint32_t amp = om_fade_tick(&s_fade, passed);
    uint8_t level;
    s_duck = om_duck_tick(s_duck, audio_sfx_sounding(at), passed);
    level = om_snd_tl_sum(s_volume, om_snd_amp_tl(amp), s_duck);
    audio_slot_level(SLOT_MUSIC_L, level);
    audio_slot_level(SLOT_MUSIC_R, level);
}

void om_audio_vblank(void)
{
    uint32_t at, passed;
    om_v2_vblank();
    if (!g_audio_ready) return;
    at = now();
    passed = at - s_last_vblank;
    s_last_vblank = at;
    audio_error_tone(at);
    if (!g_audio_playing) return;
    follow_ring();
#ifdef OMSAT_FAKECARD
    note_ahead();
#endif
    step_level(at, passed > 8u ? 8u : passed);
}

void audio_play_empty_ring(void)
{
    om_ring_reset(&g_audio_ring);
    s_starving = 0;
}

static void set_side(int slot, uint32_t ring, uint8_t pan, const om_mus *music)
{
    const audio_voice voice = { .start = ring, .last_sample = OM_RING_SLOTS * OM_MUS_BLOCK, .loops = 1, .is_16bit = 1,
                                .oct = music->oct, .fns = music->fns, .level = OM_TL_MUTE, .pan = pan };
    audio_slot_set(slot, &voice);
}

void audio_play_start(const om_mus *music, uint32_t fade_vblanks)
{
    audio_write_common();                               /* again after a hand-off rehearsal (fake build) */
    audio_watch_music();
    om_fade_set(&s_fade, 0);
    s_duck = 0;
    set_side(SLOT_MUSIC_L, RING_L, PAN_LEFT, music);
    set_side(SLOT_MUSIC_R, RING_R, PAN_RIGHT, music);
    audio_key_on_both(SLOT_MUSIC_L, SLOT_MUSIC_R);
    g_audio_ring.last = 0;
    s_last_vblank = now();
    om_fade_to(&s_fade, 65536u, fade_vblanks);
    s_filled_on = 1;
    g_audio_playing = 1;
    om_audio_music_reloaded();
}

void audio_play_fade_out(uint32_t vblanks)
{
    s_filled_on = 0;
    om_fade_to(&s_fade, 0, vblanks);
}

int audio_play_fade_done(void) { return om_fade_done(&s_fade); }

int audio_play_ran_dry(void) { return s_starving && om_fade_done(&s_fade) && !s_fade.amp; }

void audio_play_let_go(void) { g_audio_playing = 0; }

void audio_play_silence(void)
{
    audio_play_let_go();
    audio_key_off(SLOT_MUSIC_L);
    audio_key_off(SLOT_MUSIC_R);
}

void audio_play_volume(uint32_t volume) { s_volume = om_snd_vol_tl(volume); }

int om_audio_music_faded(void)
{
    if (!g_audio_playing) return 1;
    if (s_fade.amp || !om_fade_done(&s_fade)) return 0;
    audio_play_silence();
    return 1;
}

uint32_t om_audio_underruns(void) { return s_underruns; }
