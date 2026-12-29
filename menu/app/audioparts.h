/* menu/app/audioparts.h -- what the parts of the menu's sound (audio.h) share. BSD-3-Clause. */
#ifndef OM_AUDIOPARTS_H
#define OM_AUDIOPARTS_H
#include "audio.h"
#include "sndfmt.h"
#include "sndmix.h"
#include "vdp2theme.h"

/* the SCSP's slots */
#define SLOT_MUSIC_L    0
#define SLOT_MUSIC_R    1
#define SLOT_CHANT      2
#define SLOT_SFX        8                   /* round-robin 8-11 */
#define SLOT_ERROR_TONE 12                  /* the error's second tone, keyed from the V-blank hook */
/* the sound RAM: the music's ring for each side, 7 x 8 KB + a 2 B guard; at boot the chant lies there */
#define RING_L          0x10000u
#define RING_R          0x20000u
#define RING_END        0x30000u

static inline uint32_t now(void) { return om_v2_vblanks(); }
extern uint32_t g_audio_vblank_rate;                    /* a second: 60 or 50 */

/* audioscsp.c: the sound chip */
enum { PAN_CENTER = 0x00, PAN_LEFT = 0x1F, PAN_RIGHT = 0x0F };   /* 0 dB on its side (Table 4.28), -inf on the other */
typedef struct {
    uint32_t start, last_sample;                        /* start: in sound RAM */
    uint16_t fns;
    int8_t oct;
    uint8_t is_16bit, loops, level, pan;                /* level: TL, 0 the loudest */
} audio_voice;
extern uint8_t g_audio_68k_held;                        /* the 68000 is off: the sound RAM is ours */
extern uint8_t g_audio_ready;                           /* audio_scsp_init ran */
void audio_scsp_init(void);
void audio_write_common(void);
void audio_slot_set(int slot, const audio_voice *voice);   /* set up, silent until it is keyed on */
void audio_key_on(int slot);
void audio_key_on_both(int first, int second);          /* at the same sample */
void audio_key_off(int slot);
void audio_key_off_all(void);
void audio_slot_level(int slot, uint8_t level);
void audio_watch_music(void);                           /* for audio_music_position */
uint32_t audio_music_position(void);                    /* the ring block the left music slot plays now */

/* audiosfx.c */
void audio_add_clip(const om_snd_clip *clip, uint32_t at);   /* at: its samples in sound RAM */
void audio_sfx_enable(int on);
void audio_scream(void);
int audio_chant_over(void);                             /* the music's ring may be written */
int audio_sfx_sounding(uint32_t at);
void audio_error_tone(uint32_t at);                     /* the V-blank hook's: the second tone when it is due */
void audio_error_tone_cancel(void);

/* audioplay.c: the ring is written by audiomusic.c (filled) and the V-blank hook (played, last) */
extern volatile om_ring g_audio_ring;
extern volatile uint8_t g_audio_playing;                /* the music's slots are keyed on */
void audio_play_empty_ring(void);
void audio_play_start(const om_mus *music, uint32_t fade_vblanks);
void audio_play_fade_out(uint32_t vblanks);             /* the ring is filled no more */
int audio_play_fade_done(void);
int audio_play_ran_dry(void);                           /* the ring ran empty, and the music has faded out */
void audio_play_silence(void);
void audio_play_let_go(void);                           /* the V-blank hook leaves the slots alone */
void audio_play_volume(uint32_t volume);

/* audiomusic.c */
void audio_music_begin(int on);                         /* once, after the chant */
void audio_music_switch(int on);
void audio_music_leave(void);                           /* faded out for a launch, the card not read any more */
void audio_music_return(void);                          /* that launch did not happen */
void audio_music_end(void);
#endif
