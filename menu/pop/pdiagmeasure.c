/* menu/pop/pdiagmeasure.c -- what the diagnostics screen measures: the card's speed, a write to it, sound RAM, the
 * BIOS. BSD-3-Clause. */
#include "pdiag.h"
#include <string.h>
#include "biosid.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "satiator.h"
#include "sd.h"
#include "sdwrite.h"
#include "uitext.h"

/* --- SD read throughput: /aether/ART.PAK, or the first of a short, fixed fallback list that actually opens
 * (never a full card scan from inside a diagnostic screen) --------------------------------------------------- */

#define READ_MS   1500u

#define CHUNKS_MAX 4000u                  /* hard backstop: 4000 * 2 KB = 8 MB, far past any 1.5 s read;
                                                   * guarantees termination independent of the elapsed-time math */

/* each FRC difference spans one chunk read: at most one 16-bit wrap (om_ut_frc_us's contract); r->us is their sum */
void sd_read_measure(sd_rate *rate, uint8_t *buf)
{
    static const char *const k_path[] = { OM_PATH_ARTPAK, OM_PATH_LOADBG, OM_PATH_LIBIDX, OM_PATH_GAMESDB };
    uint32_t i, size, chunks;
    int fd = OM_SD_NOFILE;         /* default: nothing on the short candidate list even has nonzero size */
    rate->bytes = rate->us = 0;
    rate->path = "(none)";
    rate->fake = 0;
#ifdef OMSAT_FAKECARD
    rate->fake = 1;
#endif
    for (i = 0; i < sizeof k_path / sizeof k_path[0]; i++) {
        if (om_sd_size(k_path[i], &size) == 0 && size > 0) {
            fd = om_sd_open(k_path[i]);
            if (fd >= 0) { rate->path = k_path[i]; break; }
            /* fd keeps this candidate's own rc; the next candidate (if any) may still overwrite it with success */
        }
    }
    if (fd < 0) { rate->rc = fd; return; }
    rate->rc = 0;
    for (chunks = 0; chunks < CHUNKS_MAX; chunks++) {
        uint16_t from = om_ut_frc();
        int n = s_read(fd, buf, (int)DIAG_CHUNK);
        rate->us += om_ut_frc_us((uint16_t)(om_ut_frc() - from));
        if (n < 0) { rate->rc = om_sd_err(n); break; }
        if (n == 0) {                              /* the file's end: read again from its start; what counts is the
                                                    * rate */
            if (s_seek(fd, 0, C_SEEK_SET) < 0) break;
            continue;
        }
        rate->bytes += (uint32_t)n;
        if (rate->us >= READ_MS * 1000u) break;
    }
    s_close(fd);
}

/* --- SD write check: /aether/DIAG.TMP, 4 KB through the one write path (sdwrite.h), read back, then deleted. buf:
 * the 2 KB scratch, then the 4 KB of data */

#define TMP_PATH "/aether/DIAG.TMP"

int sd_write_check(uint8_t *scratch)
{
    uint8_t *data = scratch + DIAG_CHUNK;
    uint32_t i;
    int rc, k;
    for (i = 0; i < 2u * DIAG_CHUNK; i++)
        data[i] = (uint8_t)((i >> 11) * 97u + i);
    rc = om_sdw_write_file(TMP_PATH, data, 2u * DIAG_CHUNK, 1, scratch, om_sd_gap, 0);
    k = s_unlink(om_sd_path(TMP_PATH));               /* never left behind */
    return rc ? rc : k < 0 && k != -FR_NO_FILE ? om_sd_err(k) : 0;
}

/* --- SCSP sound RAM: one word in 0x40000-0x77FFF, written, read back and restored. Only the loading screen borrows
 * that range, never while this screen is up. Never 0x30000-0x3FFFF (SFX) or 0x78000+ (SGL's PCM_Work) */

#define SCSP_TEST_AT 0x40000u

int scsp_check(void)
{
    volatile uint16_t *word = (volatile uint16_t *)(OM_SNDRAM + SCSP_TEST_AT);
    uint16_t before = *word;
    int ok;
    *word = 0x5A5Au;
    ok = (*word == 0x5A5Au);
    *word = 0xA5A5u;
    ok = ok && (*word == 0xA5A5u);
    *word = before;
    return ok && *word == before;
}

uint32_t g_bios_crc, g_bios_us;
void bios_measure(void)
{
    uint32_t at, crc = 0;
    g_bios_us = 0;
    for (at = 0; at < OM_BIOS_ROM_LEN; at += 0x1000u) {
        uint16_t from = om_ut_frc();
        crc = om_crc32(crc, (const void *)(OM_BIOS_ROM_CT + at), 0x1000u);
        g_bios_us += om_ut_frc_us((uint16_t)(om_ut_frc() - from));
    }
    g_bios_crc = crc;
}
