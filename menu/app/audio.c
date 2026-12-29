/* menu/app/audio.c -- the menu's sound (audio.h): its start, its settings and the events of a launch. BSD-3-Clause. */
#include "audioparts.h"
#include "status.h"

uint32_t g_audio_vblank_rate = 60;
uint8_t om_audio_hold;                                  /* audio.h */
static uint32_t s_events[OM_AEV_COUNT];
static uint8_t s_started;

void om_audio_settings(int music, uint32_t music_vol, int sfx_on)
{
    audio_play_volume(music_vol);
    audio_sfx_enable(sfx_on);
    if (s_started) audio_music_switch(music);
}

void om_audio_menu_start(int music, uint32_t music_vol, int sfx_on)
{
    if (s_started) return;
    om_audio_settings(music, music_vol, sfx_on);
    audio_music_begin(music);
    s_started = 1;
    if (om_audio_boot_msg()[0]) om_status_show(om_audio_boot_msg());
}

void om_audio_handoff(void)
{   /* the game must not inherit a keyed slot or our common word; the 68000 stays held */
    audio_music_end();
    audio_play_let_go();
    audio_error_tone_cancel();
    if (!g_audio_68k_held) return;
    audio_key_off_all();
    audio_write_common();
}

void om_audio_event(unsigned ev)
{
    if (ev >= OM_AEV_COUNT) return;
    s_events[ev]++;
    switch (ev) {
    case OM_AEV_SELECT: om_sfx(OM_SFX_SELECT); break;
    case OM_AEV_MUSIC_FADE_OUT: audio_music_leave(); break;
    case OM_AEV_MUSIC_RESUME: audio_music_return(); break;
    case OM_AEV_SCREAM: audio_scream(); break;
    default: break;
    }
}

uint32_t om_audio_events(unsigned ev) { return ev < OM_AEV_COUNT ? s_events[ev] : 0; }
