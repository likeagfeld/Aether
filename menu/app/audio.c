/* menu/app/audio.c -- the menu's sound (audio.h): its start, its settings and the events of a launch. BSD-3-Clause. */
#include "audioparts.h"
#include "status.h"
#include "vdp2theme.h"

static uint32_t s_events[OM_AEV_COUNT];
uint32_t g_audio_vblank_rate = 60;
static uint8_t s_started;
uint8_t om_audio_hold;                                         /* audio.h */

void om_audio_settings(int music, uint32_t music_vol, int sfx_on)
{
    g_audio_music_level = om_snd_vol_tl(music_vol);
    g_audio_sfx_on = (uint8_t)(sfx_on != 0);
    if (s_started) audio_music_switch(music);
}

void om_audio_menu_start(int music, uint32_t music_vol, int sfx_on)
{
    if (s_started) return;
    s_started = 1;
    g_audio_resume_block = 0xFFFFFFFFu;
    g_audio_fade_from_silence = 1;
    g_audio_music_state = MUSIC_WAIT_CHANT;
    g_audio_music_on = (uint8_t)(music != 0);
    om_audio_settings(music, music_vol, sfx_on);
    if (!g_audio_music_on) g_audio_music_state = MUSIC_OFF;
    if (om_audio_boot_msg()[0]) om_status_show(om_audio_boot_msg());          /* a boot failure, named once the menu can show it */
}

void om_audio_handoff(void)
{   /* the game must not inherit a keyed slot or our common word; the 68000 stays held */
    uint32_t i;
    audio_music_close();
    g_audio_hook_state = 0;
    g_audio_playing = 0;
    g_audio_error_tone_due = 0;
    g_audio_music_state = MUSIC_OUT;
    if (!g_audio_68k_held) return;
    for (i = 0; i < 32u; i++) SCSP_SLOT(i)[W_CTL] = (uint16_t)(SCSP_SLOT(i)[W_CTL] & ~CTL_KB);
    audio_key_exec(0);
    audio_set_common();                                              /* write-only: see audio_set_common */
}

void om_audio_event(unsigned ev)
{
    if (ev >= OM_AEV_COUNT) return;
    s_events[ev]++;
    switch (ev) {
    case OM_AEV_SELECT:
        om_sfx(OM_SFX_SELECT);
        break;
    case OM_AEV_MUSIC_FADE_OUT: /* 500 ms, and no more SD reads: the launch owns the card */
        if (g_audio_music_state == MUSIC_PLAY || g_audio_music_state == MUSIC_STOPPING) g_audio_resume_block = audio_playing_block();
        audio_music_close();
        if (g_audio_playing) { g_audio_hook_state = MUSIC_OUT; om_fade_to(&g_audio_fade, 0, g_audio_vblank_rate / 2u); }
        g_audio_music_state = MUSIC_OUT;
        break;
    case OM_AEV_MUSIC_RESUME:
        g_audio_hook_state = MUSIC_OFF;
        audio_music_silence();
        if (g_audio_music_state == MUSIC_FAILED) break; /* a failure stays latched until Music off/on (a quiet
                                                                * one: om_audio_tick's MUSIC_FAILED case) */
        g_audio_music_state = MUSIC_OFF;
        if (g_audio_music_on) { g_audio_fade_from_silence = 1; g_audio_music_state = MUSIC_OPEN; }
        break;
    case OM_AEV_SCREAM:
        if (g_audio_scsp_ready && g_audio_sfx_on && g_audio_has_clip[OM_SND_SCREAM]) {
            audio_play_clip(SLOT_SFX + (g_audio_sfx_count++ & 3), OM_SND_SCREAM, 0, 0);
            g_audio_scream_end = now() + om_snd_vblanks(g_audio_clip[OM_SND_SCREAM].samples, g_audio_clip[OM_SND_SCREAM].oct,
                                                  g_audio_clip[OM_SND_SCREAM].fns, g_audio_vblank_rate);
        }
        break;
    default:
        break;
    }
}

uint32_t om_audio_events(unsigned ev) { return ev < OM_AEV_COUNT ? s_events[ev] : 0; }

int om_audio_music_faded(void)
{
    if (g_audio_playing && (g_audio_fade.amp || !om_fade_done(&g_audio_fade))) return 0;
    if (g_audio_playing) audio_music_silence();
    return 1;
}
