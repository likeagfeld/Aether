/* menu/app/audioscsp.c -- the sound chip's registers and its RAM. BSD-3-Clause. */
#include "audioparts.h"
#include "uitext.h"

#define SCSP_MPRO     ((volatile uint16_t *)0x25B00800u)          /* 128 steps x 64 bits = 512 words */
#define RBP_PARK      0x3Cu          /* DSP ring at 0x78000 (PCM_Work, unused), RBL 0 = 16 KB */
#define SCSP_COMMON   ((volatile uint16_t *)0x25B00400u)          /* MEM4MB 9, DAC18B 8, VER 7:4, MVOL 3:0 */
#define SCSP_RING     ((volatile uint16_t *)0x25B00402u)          /* RBL 8:7, RBP 6:0 */
#define MVOL          0xFu

uint8_t g_audio_68k_held, g_audio_scsp_ready, g_audio_music_lost;

void audio_key_exec(int n) { SCSP_SLOT(n)[W_CTL] = (uint16_t)(SCSP_SLOT(n)[W_CTL] | CTL_KX); }

void audio_key_off(int n)
{
    volatile uint16_t *slot = SCSP_SLOT(n);
    slot[W_CTL] = (uint16_t)((slot[W_CTL] & ~CTL_KB) | CTL_KX);       /* KB = 0, execute */
}

static void sample_gap(void)
{
    uint16_t t0 = om_ut_frc();
    uint32_t i;
    for (i = 0; i < 20000u && om_ut_frc_us((uint16_t)(om_ut_frc() - t0)) < 60u; i++) ;
}

void audio_slot_set(int slot_no, uint32_t start, uint32_t last_sample, uint16_t ctl, int8_t oct, uint16_t fns,
                     uint8_t tl,
                       uint16_t mix)
{   /* KB stays 0 until the caller keys on: a KYONEX from the V-blank hook meanwhile only "OFF executes" it */
    volatile uint16_t *slot = SCSP_SLOT(slot_no);
    audio_key_off(slot_no);
    sample_gap();
    slot[W_CTL] = (uint16_t)(ctl | ((start >> 16) & 0xFu));         /* SA[19:16] */
    slot[W_SA] = (uint16_t)(start & 0xFFFFu);
    slot[W_LSA] = 0;
    slot[W_LEA] = (uint16_t)last_sample;
    slot[W_EG1] = 0x001F;                                         /* AR 31 (instant), D1R = D2R = 0: no decay */
    slot[W_EG2] = 0x001F;                                         /* DL 0, RR 31 */
    slot[W_TL] = tl;                                              /* SDIR 0: through EG and TL */
    slot[W_MOD] = 0;
    slot[W_PITCH] = (uint16_t)((((uint16_t)oct & 0xFu) << 11) | (fns & 0x3FFu));
    slot[W_LFO] = 0;
    slot[W_DSP] = 0;                                              /* ISEL/IMXL 0: nothing to the DSP mix stack */
    slot[W_MIX] = mix;
}

void audio_set_common(void) { *SCSP_COMMON = (uint16_t)(0x0200u | MVOL); }

void audio_scsp_init(void)
{
    uint32_t i, word;
    audio_set_common();
    for (i = 0; i < 32u; i++) {
        volatile uint16_t *slot = SCSP_SLOT(i);
        slot[W_CTL] = 0;                                          /* KB 0 everywhere ... */
        for (word = 1; word < 12u; word++) slot[word] = 0;                    /* EFSDL/EFPAN, ISEL/IMXL: no DSP input */
    }
    audio_key_exec(0);                                               /* ... one KYONEX keys all 32 off */
    for (i = 0; i < 512u; i++) SCSP_MPRO[i] = 0;               /* an all-zero microprogram */
    *SCSP_RING = RBP_PARK;                                     /* RBL 0, ring parked at 0x78000 */
    *SCSP_MON = (uint16_t)(SLOT_MUSIC_L << 11);                    /* MSLC: CA follows the left music slot */
    g_audio_scsp_ready = 1;
}

void audio_copy16(uint32_t dst, const uint8_t *src, uint32_t len)
{
    volatile uint16_t *d = SNDRAM16(dst);
    uint32_t i;
    for (i = 0; i + 1u < len; i += 2u)
        *d++ = (uint16_t)((src[i] << 8) | src[i + 1]);
    if (len & 1u)
        *d = (uint16_t)(src[len - 1u] << 8);
}

static int borrowed(uint32_t a, uint32_t len)
{   /* [a, a + len) meets 0x10000-0x2FFFF or 0x40000-0x77FFF */
    return (a < 0x30000u && a + len > 0x10000u) || (a < 0x78000u && a + len > 0x40000u);
}

int om_audio_sndram_borrow(void)
{
    uint32_t n, ring, ring_at, ring_len;
    int mpro = 0;
    if (!g_audio_68k_held) return OM_AUDIO_E_68K;                      /* never write 68000 RAM with the 68000 running */
    if (!g_audio_scsp_ready) return OM_AUDIO_E_68K;
    ring = RBP_PARK;                                              /* RBL/RBP are write-only (SCSP manual :4549, :4564):
                                                                * the value audio_scsp_init wrote, not a read-back */
    ring_at = (ring & 0x7Fu) << 13;                                 /* RBP x 8 KB */
    ring_len = 0x4000u << ((ring >> 7) & 3u);                         /* RBL: 16 KB << code */
    for (n = 0; n < 512u && !mpro; n++)                        /* any non-zero step: a microprogram */
        mpro = SCSP_MPRO[n] != 0;
    if (mpro && borrowed(ring_at, ring_len))                         /* cannot happen while RBP_PARK */
        return OM_AUDIO_E_DSP;                                 /* is never borrowed: a guard for future edits */
    g_audio_playing = 0;
    for (n = 0; n < 32u; n++) {                                /* key off what reads a borrowed byte: [SA, SA + LEA) */
        volatile uint16_t *slot = SCSP_SLOT(n);
        uint16_t ctl = slot[W_CTL];
        uint32_t start = ((uint32_t)(ctl & 0xFu) << 16) | slot[W_SA];
        uint32_t len = ((uint32_t)slot[W_LEA] + 1u) << ((ctl & CTL_PCM8) ? 0 : 1);
        if (borrowed(start, len))
            slot[W_CTL] = (uint16_t)((ctl & ~CTL_KB) | CTL_KX);
    }
    audio_set_common();                                              /* MEM4MB = 1 (the whole 512 KB), written whole */
    g_audio_music_lost = 1;
    return 0;
}

int om_audio_music_lost(void) { return g_audio_music_lost; }

int om_audio_sndram_free_ok(void) { return g_audio_68k_held && g_audio_scsp_ready; }

void om_audio_music_reloaded(void) { g_audio_music_lost = 0; }
