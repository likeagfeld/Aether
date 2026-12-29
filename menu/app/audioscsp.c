/* menu/app/audioscsp.c -- the sound chip (SCSP): its slots, its common registers and its RAM. BSD-3-Clause. */
#include "audioparts.h"
#include "uitext.h"

#define SCSP_SLOT(n)  ((volatile uint16_t *)(0x25B00000u + 0x20u * (uint32_t)(n)))
#define SCSP_COMMON   ((volatile uint16_t *)0x25B00400u)          /* MEM4MB 9, MVOL 3:0; write-only */
#define SCSP_RING     ((volatile uint16_t *)0x25B00402u)          /* RBL 8:7, RBP 6:0; write-only */
#define SCSP_MON      ((volatile uint16_t *)0x25B00408u)          /* MSLC 15:11, CA 10:7 */
#define SCSP_MPRO     ((volatile uint16_t *)0x25B00800u)
#define SLOTS         32
#define MPRO_WORDS    512u                                        /* the DSP's 128 steps x 64 bits */
/* the words of a slot's registers */
enum { W_CTL, W_SA, W_LSA, W_LEA, W_EG1, W_EG2, W_TL, W_MOD, W_PITCH, W_LFO, W_DSP, W_MIX, SLOT_WORDS };
#define CTL_KX        0x1000u                                     /* executes every slot's KB */
#define CTL_KB        0x0800u
#define CTL_LOOP      0x0020u                                     /* LPCTL 01 normal loop */
#define CTL_PCM8      0x0010u
#define COMMON        0x020Fu                                     /* MEM4MB 1 (the whole 512 KB), MVOL 15 */
#define RBP_PARK      0x3Cu                                       /* DSP ring at 0x78000 (PCM_Work, unused), RBL 0 */

uint8_t g_audio_68k_held, g_audio_ready;
static uint8_t s_music_lost;

void audio_key_on(int n) { SCSP_SLOT(n)[W_CTL] = (uint16_t)(SCSP_SLOT(n)[W_CTL] | CTL_KB | CTL_KX); }

void audio_key_on_both(int first, int second)
{
    SCSP_SLOT(first)[W_CTL] = (uint16_t)(SCSP_SLOT(first)[W_CTL] | CTL_KB);
    audio_key_on(second);
}

void audio_key_off(int n) { SCSP_SLOT(n)[W_CTL] = (uint16_t)((SCSP_SLOT(n)[W_CTL] & ~CTL_KB) | CTL_KX); }

static void execute_keys(void) { SCSP_SLOT(0)[W_CTL] = (uint16_t)(SCSP_SLOT(0)[W_CTL] | CTL_KX); }

void audio_key_off_all(void)
{
    int n;
    for (n = 0; n < SLOTS; n++) SCSP_SLOT(n)[W_CTL] = (uint16_t)(SCSP_SLOT(n)[W_CTL] & ~CTL_KB);
    execute_keys();
}

static void sample_gap(void)
{
    uint16_t t0 = om_ut_frc();
    uint32_t i;
    for (i = 0; i < 20000u && om_ut_frc_us((uint16_t)(om_ut_frc() - t0)) < 60u; i++) ;
}

void audio_slot_set(int n, const audio_voice *voice)
{   /* KB stays 0: a KYONEX from the V-blank hook meanwhile only "OFF executes" it */
    volatile uint16_t *slot = SCSP_SLOT(n);
    uint32_t format = (voice->loops ? CTL_LOOP : 0u) | (voice->is_16bit ? 0u : CTL_PCM8);
    audio_key_off(n);
    sample_gap();
    slot[W_CTL] = (uint16_t)(format | ((voice->start >> 16) & 0xFu));   /* SA[19:16] */
    slot[W_SA] = (uint16_t)(voice->start & 0xFFFFu);
    slot[W_LSA] = 0;
    slot[W_LEA] = (uint16_t)voice->last_sample;
    slot[W_EG1] = 0x001F;                               /* AR 31 (instant), D1R = D2R = 0: no decay */
    slot[W_EG2] = 0x001F;                               /* DL 0, RR 31 */
    slot[W_TL] = voice->level;                          /* SDIR 0: through EG and TL */
    slot[W_MOD] = 0;
    slot[W_PITCH] = (uint16_t)((((uint16_t)voice->oct & 0xFu) << 11) | (voice->fns & 0x3FFu));
    slot[W_LFO] = 0;
    slot[W_DSP] = 0;                                    /* ISEL/IMXL 0: nothing to the DSP mix stack */
    slot[W_MIX] = (uint16_t)((7u << 13) | ((uint32_t)voice->pan << 8));   /* DISDL 7 = 0 dB, EFSDL/EFPAN 0 */
}

void audio_slot_level(int n, uint8_t level) { SCSP_SLOT(n)[W_TL] = level; }

void audio_write_common(void) { *SCSP_COMMON = COMMON; }

void audio_watch_music(void) { *SCSP_MON = (uint16_t)(SLOT_MUSIC_L << 11); }

uint32_t audio_music_position(void) { return (uint32_t)(*SCSP_MON >> 7) & 0xFu; }

void audio_scsp_init(void)
{
    uint32_t i, word;
    audio_write_common();
    for (i = 0; i < SLOTS; i++) for (word = 0; word < SLOT_WORDS; word++) SCSP_SLOT(i)[word] = 0;
    execute_keys();
    for (i = 0; i < MPRO_WORDS; i++) SCSP_MPRO[i] = 0;
    *SCSP_RING = RBP_PARK;
    audio_watch_music();
    g_audio_ready = 1;
}

/* --- the loading screen's sound-RAM borrow --- */

static int is_borrowed(uint32_t at, uint32_t len)
{   /* it meets 0x10000-0x2FFFF or 0x40000-0x77FFF */
    return (at < 0x30000u && at + len > 0x10000u) || (at < 0x78000u && at + len > 0x40000u);
}

static int dsp_runs(void)
{
    uint32_t i;
    for (i = 0; i < MPRO_WORDS; i++) if (SCSP_MPRO[i] != 0) return 1;
    return 0;
}

int om_audio_sndram_borrow(void)
{
    uint32_t dsp_ring = (RBP_PARK & 0x7Fu) << 13, dsp_ring_len = 0x4000u << ((RBP_PARK >> 7) & 3u);
    int n;
    if (!g_audio_68k_held || !g_audio_ready) return OM_AUDIO_E_68K;
    if (dsp_runs() && is_borrowed(dsp_ring, dsp_ring_len)) return OM_AUDIO_E_DSP;   /* never, while it is parked */
    audio_play_let_go();
    for (n = 0; n < SLOTS; n++) {                       /* off with what reads a borrowed byte: [SA, SA + LEA) */
        volatile uint16_t *slot = SCSP_SLOT(n);
        uint16_t ctl = slot[W_CTL];
        uint32_t start = ((uint32_t)(ctl & 0xFu) << 16) | slot[W_SA];
        uint32_t len = ((uint32_t)slot[W_LEA] + 1u) << ((ctl & CTL_PCM8) ? 0 : 1);
        if (is_borrowed(start, len)) audio_key_off(n);
    }
    audio_write_common();
    s_music_lost = 1;
    return 0;
}

int om_audio_music_lost(void) { return s_music_lost; }

int om_audio_sndram_free_ok(void) { return g_audio_68k_held && g_audio_ready; }

void om_audio_music_reloaded(void) { s_music_lost = 0; }
