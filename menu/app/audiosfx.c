/* menu/app/audiosfx.c -- the sounds of SOUND.BIN: the keys', the chant and the scream. BSD-3-Clause. */
#include "audioparts.h"

om_snd_clip g_audio_clip[5];
uint32_t g_audio_clip_at[5];
uint8_t g_audio_has_clip[5];
uint8_t g_audio_sfx_on = 1, g_audio_sfx_count;
static uint8_t s_held_repeats;
volatile uint32_t g_audio_sfx_until, g_audio_scream_end, g_audio_error_tone_at;
volatile uint8_t g_audio_error_tone_due;
uint32_t g_audio_chant_end;

void audio_play_clip(int slot_no, int id, int semis, uint8_t tl)
{
    const om_snd_clip *clip = &g_audio_clip[id];
    int8_t oct;
    uint16_t fns;
    uint32_t until;
    om_snd_shift(clip->oct, clip->fns, semis, &oct, &fns);
    audio_slot_set(slot_no, g_audio_clip_at[id], clip->samples - 1u, (uint16_t)((clip->flags & OM_SND_F16) ? 0u : CTL_PCM8), oct,
             fns, tl,
               MIX(PAN_C));
    SCSP_SLOT(slot_no)[W_CTL] = (uint16_t)(SCSP_SLOT(slot_no)[W_CTL] | CTL_KB | CTL_KX);   /* key on */
    until = now() + om_snd_vblanks(clip->samples, oct, fns, g_audio_vblank_rate);
    if ((int32_t)(until - g_audio_sfx_until) > 0) g_audio_sfx_until = until;   /* the music ducks while it sounds */
}

void om_audio_chant(void)
{
    if (!g_audio_scsp_ready || !g_audio_has_clip[OM_SND_CHANT]) return;
    audio_play_clip(SLOT_CHANT, OM_SND_CHANT, 0, 0);
    g_audio_chant_end = now() + om_snd_vblanks(g_audio_clip[OM_SND_CHANT].samples, g_audio_clip[OM_SND_CHANT].oct,
                                         g_audio_clip[OM_SND_CHANT].fns, g_audio_vblank_rate) + 2u;
    g_audio_sfx_until = now();                                       /* nothing to duck at boot */
}

static void play_sfx(int id, int semis, uint8_t tl)
{
    if (!g_audio_scsp_ready || !g_audio_sfx_on || !g_audio_has_clip[id]) return;
    audio_play_clip(SLOT_SFX + (g_audio_sfx_count++ & 3), id, semis, tl);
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
        if (!g_audio_scsp_ready || !g_audio_sfx_on || !g_audio_has_clip[OM_SND_SELECT]) break;
        play_sfx(OM_SND_SELECT, -7, 0);
        g_audio_error_tone_at = now() + 7u;
        g_audio_error_tone_due = 1;
        break;
    default: break;
    }
}

uint32_t om_audio_scream_len(void)
{   /* the loading screen times the scream to end its minimum time */
    const om_snd_clip *c = &g_audio_clip[OM_SND_SCREAM];
    if (!g_audio_scsp_ready || !g_audio_sfx_on || !g_audio_has_clip[OM_SND_SCREAM]) return 0;
    return om_snd_vblanks(c->samples, c->oct, c->fns, g_audio_vblank_rate);
}

uint32_t om_audio_scream_remaining(void)
{
    int32_t left = (int32_t)(g_audio_scream_end - now());
    return left > 0 ? (uint32_t)left : 0u;
}
