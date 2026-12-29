/* menu/app/audioparts.h -- what the parts of the menu's sound (audio.h) share. BSD-3-Clause. */
#ifndef OM_AUDIOPARTS_H
#define OM_AUDIOPARTS_H
#include "audio.h"
#include "omlayout.h"
#include "sndfmt.h"
#include "sndmix.h"
#include "vdp2theme.h"

#define SCSP_SLOT(n)  ((volatile uint16_t *)(0x25B00000u + 0x20u * (uint32_t)(n)))
#define SCSP_MON      ((volatile uint16_t *)0x25B00408u)          /* MSLC 15:11, CA 10:7 */
#define SNDRAM16(o)   ((volatile uint16_t *)(OM_SNDRAM + (o)))
/* the words of a slot's registers */
enum { W_CTL, W_SA, W_LSA, W_LEA, W_EG1, W_EG2, W_TL, W_MOD, W_PITCH, W_LFO, W_DSP, W_MIX };
#define CTL_KX        0x1000u
#define CTL_KB        0x0800u
#define CTL_LOOP      0x0020u        /* LPCTL 01 normal loop */
#define CTL_PCM8      0x0010u
#define MIX(dipan)    ((uint16_t)((7u << 13) | ((uint32_t)(dipan) << 8)))   /* DISDL 7 = 0 dB, EFSDL/EFPAN 0 */
#define PAN_C         0x00u          /* center: 0 dB both sides (Table 4.28) */
#define PAN_L         0x1Fu          /* left 0 dB, right -inf */
#define PAN_R         0x0Fu          /* left -inf, right 0 dB */

#define SLOT_MUSIC_L    0
#define SLOT_MUSIC_R    1
#define SLOT_CHANT      2
#define SLOT_SFX        8            /* round-robin 8-11 */
#define SLOT_ERROR_TONE 12           /* the error's second tone, keyed from the V-blank hook */
#define RING_L        0x10000u       /* the music region; 7 x 8 KB per channel + a 2 B guard */
#define RING_R        0x20000u
#define CHUNK         2048u          /* one card read: S_MAXBUF */

static inline uint32_t now(void) { return om_v2_vblanks(); }
extern uint32_t g_audio_vblank_rate;                    /* a second: 60 or 50 */

/* audioscsp.c */
extern uint8_t g_audio_68k_held, g_audio_scsp_ready, g_audio_music_lost;
void audio_scsp_init(void);
void audio_set_common(void);
void audio_key_exec(int n);
void audio_key_off(int n);
void audio_slot_set(int slot_no, uint32_t start, uint32_t last_sample, uint16_t ctl, int8_t oct, uint16_t fns, uint8_t tl,
                    uint16_t mix);
void audio_copy16(uint32_t dst, const uint8_t *src, uint32_t len);

/* audiosfx.c */
extern om_snd_clip g_audio_clip[5];
extern uint32_t g_audio_clip_at[5];
extern uint8_t g_audio_has_clip[5];
extern uint8_t g_audio_sfx_on, g_audio_sfx_count;
extern volatile uint32_t g_audio_sfx_until, g_audio_scream_end, g_audio_error_tone_at;
extern volatile uint8_t g_audio_error_tone_due;
extern uint32_t g_audio_chant_end;
void audio_play_clip(int slot_no, int id, int semis, uint8_t tl);

/* audioplay.c: shared with the V-blank hook, each written by one side only but for the fade */
extern volatile uint32_t g_audio_last_vblank, g_audio_underruns;
extern volatile uint8_t g_audio_playing, g_audio_starving, g_audio_duck, g_audio_hook_state, g_audio_music_level;
extern volatile om_fade g_audio_fade;                   /* stepped by the V-blank hook; retargeted by the main loop */
extern volatile om_ring g_audio_ring;                   /* played, last: the V-blank hook; filled: the main loop */
void audio_music_key_on(uint32_t fade_vb);
void audio_music_silence(void);

/* audiomusic.c */
enum { MUSIC_OFF, MUSIC_WAIT_CHANT, MUSIC_OPEN, MUSIC_PRIME, MUSIC_PLAY, MUSIC_STOPPING, MUSIC_OUT, MUSIC_FAILED };
extern uint8_t g_audio_music_state, g_audio_music_on, g_audio_fade_from_silence;
extern om_mus g_audio_music;
extern uint32_t g_audio_resume_block;
void audio_music_close(void);
void audio_music_switch(int music);
uint32_t audio_playing_block(void);
#endif
