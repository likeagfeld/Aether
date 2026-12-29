/* menu/app/audioplay.c -- the music as it plays: its two slots, fades and ducking, stepped at every V-blank. BSD-3-Clause. */
#include "audioparts.h"
#include "vdp2theme.h"

/* V-blank-shared state (written by one side only, as noted) */
volatile uint32_t g_audio_last_vblank, g_audio_underruns;

volatile uint8_t g_audio_playing, g_audio_starving, g_audio_duck, g_audio_hook_state;
volatile uint8_t g_audio_music_level;
volatile om_fade g_audio_fade;                           /* stepped by the V-blank hook; retargeted by the main loop */
volatile om_ring g_audio_ring;                           /* played/last: V-blank hook; filled: main loop */

#ifdef OMSAT_FAKECARD
static uint8_t s_low_ahead[5] = { 255, 255, 255, 255, 255 }, s_low_ahead_now = 255, s_low_ahead_i, s_low_ahead_vblanks;
#endif

void om_audio_vblank(void)
{
    uint32_t at, passed, amp;
    om_v2_vblank();
    if (!g_audio_scsp_ready) return;
    at = now();
    passed = at - g_audio_last_vblank;
    g_audio_last_vblank = at;
    if (passed > 8u) passed = 8u;
    if (g_audio_error_tone_due && (int32_t)(at - g_audio_error_tone_at) >= 0) {
        g_audio_error_tone_due = 0;
        audio_play_clip(SLOT_ERROR_TONE, OM_SND_SELECT, -12, 0);
    }
    if (!g_audio_playing) return;
    om_ring_ca(&g_audio_ring, (uint32_t)(*SCSP_MON >> 7) & 0xFu);
    if (g_audio_hook_state == MUSIC_PLAY && !g_audio_starving && !om_ring_ahead(&g_audio_ring)) {
        g_audio_starving = 1;                                        /* the last valid block: fade out before it ends */
        g_audio_underruns++;
        om_fade_to(&g_audio_fade, 0, 6);
    }
    if (om_ring_starved(&g_audio_ring)) om_fade_set(&g_audio_fade, 0);     /* never play a block that was not written */
#ifdef OMSAT_FAKECARD
    {
        uint8_t a = (uint8_t)(om_ring_ahead(&g_audio_ring) > 255u ? 255u : om_ring_ahead(&g_audio_ring));
        if (a < s_low_ahead_now) s_low_ahead_now = a;
        if (++s_low_ahead_vblanks >= 60u) {
            s_low_ahead_vblanks = 0;
            s_low_ahead[s_low_ahead_i] = s_low_ahead_now;
            s_low_ahead_i = (uint8_t)((s_low_ahead_i + 1u) % 5u);
            s_low_ahead_now = 255;
        }
    }
#endif
    amp = om_fade_tick(&g_audio_fade, passed);
    g_audio_duck = om_duck_tick(g_audio_duck, (int32_t)(g_audio_sfx_until - at) > 0, passed);
    {
        uint16_t tl = om_snd_tl_sum(g_audio_music_level, om_snd_amp_tl(amp), g_audio_duck);
        SCSP_SLOT(SLOT_MUSIC_L)[W_TL] = tl;
        SCSP_SLOT(SLOT_MUSIC_R)[W_TL] = tl;
    }
}

void audio_music_silence(void)
{   /* key the two music slots off (the fade has reached 0 or the stream stopped) */
    g_audio_playing = 0;
    audio_key_off(SLOT_MUSIC_L);
    audio_key_off(SLOT_MUSIC_R);
}

void audio_music_key_on(uint32_t fade_vb)
{
    audio_set_common(); /* MEM4MB again after a hand-off rehearsal (fake build) */
    *SCSP_MON = (uint16_t)(SLOT_MUSIC_L << 11);
    om_fade_set(&g_audio_fade, 0);
    g_audio_duck = 0;
    audio_slot_set(SLOT_MUSIC_L, RING_L, OM_RING_SLOTS * OM_MUS_BLOCK, CTL_LOOP, g_audio_music.oct, g_audio_music.fns, OM_TL_MUTE,
             MIX(PAN_L));
    audio_slot_set(SLOT_MUSIC_R, RING_R, OM_RING_SLOTS * OM_MUS_BLOCK, CTL_LOOP, g_audio_music.oct, g_audio_music.fns, OM_TL_MUTE,
             MIX(PAN_R));
    SCSP_SLOT(SLOT_MUSIC_L)[W_CTL] = (uint16_t)(SCSP_SLOT(SLOT_MUSIC_L)[W_CTL] | CTL_KB);
    /* both in one KYONEX */
    SCSP_SLOT(SLOT_MUSIC_R)[W_CTL] = (uint16_t)(SCSP_SLOT(SLOT_MUSIC_R)[W_CTL] | CTL_KB | CTL_KX);
    g_audio_ring.last = 0;
    g_audio_last_vblank = now();
    om_fade_to(&g_audio_fade, 65536u, fade_vb);
    g_audio_hook_state = MUSIC_PLAY;
    g_audio_playing = 1;
    if (g_audio_music_lost) g_audio_music_lost = 0;                        /* om_audio_music_reloaded: the ring is ours again */
}

uint32_t om_audio_underruns(void) { return g_audio_underruns; }

#ifdef OMSAT_FAKECARD
uint32_t om_audio_min_ahead5(void)
{
    uint32_t i, m = s_low_ahead_now;
    for (i = 0; i < 5u; i++) if (s_low_ahead[i] < m) m = s_low_ahead[i];
    return m;
}
#endif
