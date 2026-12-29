/* menu/app/audiosfx.c -- the sounds of SOUND.BIN: the keys', the chant and the scream. BSD-3-Clause. */
#include "audioparts.h"

#define CLIPS (OM_SND_CHANT + 1)

static om_snd_clip s_clip[CLIPS];
static uint32_t s_clip_at[CLIPS];
static uint8_t s_has_clip[CLIPS];
static uint8_t s_enabled = 1, s_played, s_held_repeats;
static uint32_t s_chant_end, s_scream_end;
/* the V-blank hook reads these */
static volatile uint32_t s_sounds_until, s_error_tone_at;
static volatile uint8_t s_error_tone_due;

void audio_add_clip(const om_snd_clip *clip, uint32_t at)
{
    s_clip[clip->id] = *clip;
    s_clip_at[clip->id] = at;
    s_has_clip[clip->id] = 1;
}

void audio_sfx_enable(int on) { s_enabled = (uint8_t)(on != 0); }

static uint32_t clip_vblanks(int id)
{
    return om_snd_vblanks(s_clip[id].samples, s_clip[id].oct, s_clip[id].fns, g_audio_vblank_rate);
}

static void play_clip(int slot, int id, int semitones, uint8_t level)
{
    const om_snd_clip *clip = &s_clip[id];
    audio_voice voice = { .start = s_clip_at[id], .last_sample = clip->samples - 1u, .level = level, .pan = PAN_CENTER,
                          .is_16bit = (clip->flags & OM_SND_F16) != 0 };
    uint32_t until;
    om_snd_shift(clip->oct, clip->fns, semitones, &voice.oct, &voice.fns);
    audio_slot_set(slot, &voice);
    audio_key_on(slot);
    until = now() + om_snd_vblanks(clip->samples, voice.oct, voice.fns, g_audio_vblank_rate);
    if ((int32_t)(until - s_sounds_until) > 0) s_sounds_until = until;
}

static int can_play(int id) { return g_audio_ready && s_enabled && s_has_clip[id]; }

static void play_sfx(int id, int semitones, uint8_t level)
{
    if (can_play(id)) play_clip(SLOT_SFX + (s_played++ & 3), id, semitones, level);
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
        if (!can_play(OM_SND_SELECT)) break;
        play_sfx(OM_SND_SELECT, -7, 0);
        s_error_tone_at = now() + 7u;
        s_error_tone_due = 1;
        break;
    default: break;
    }
}

void audio_error_tone(uint32_t at)
{
    if (!s_error_tone_due || (int32_t)(at - s_error_tone_at) < 0) return;
    s_error_tone_due = 0;
    play_clip(SLOT_ERROR_TONE, OM_SND_SELECT, -12, 0);
}

void audio_error_tone_cancel(void) { s_error_tone_due = 0; }

int audio_sfx_sounding(uint32_t at) { return (int32_t)(s_sounds_until - at) > 0; }

void om_audio_chant(void)
{
    if (!g_audio_ready || !s_has_clip[OM_SND_CHANT]) return;
    play_clip(SLOT_CHANT, OM_SND_CHANT, 0, 0);
    s_chant_end = now() + clip_vblanks(OM_SND_CHANT) + 2u;
    s_sounds_until = now();                             /* nothing to duck at boot */
}

int audio_chant_over(void) { return (int32_t)(now() - s_chant_end) >= 0; }

void audio_scream(void)
{
    if (!can_play(OM_SND_SCREAM)) return;
    play_sfx(OM_SND_SCREAM, 0, 0);
    s_scream_end = now() + clip_vblanks(OM_SND_SCREAM);
}

uint32_t om_audio_scream_len(void)
{   /* the loading screen times the scream to end its minimum time */
    return can_play(OM_SND_SCREAM) ? clip_vblanks(OM_SND_SCREAM) : 0;
}

uint32_t om_audio_scream_remaining(void)
{
    int32_t left = (int32_t)(s_scream_end - now());
    return left > 0 ? (uint32_t)left : 0u;
}
