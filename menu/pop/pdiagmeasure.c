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

#define READ_MS      1500u
#define CHUNKS_MAX   4000u                              /* 8 MB: it ends whatever the clock says */
#define TMP_PATH     "/aether/DIAG.TMP"
#define SCSP_TEST_AT 0x40000u                           /* the loading screen's, never the menu's own sounds */
#define BIOS_SLICE   0x1000u
uint32_t g_bios_crc, g_bios_us;

static int open_a_big_file(const char **path)
{   /* a short list, never a card scan; the last one's error when none opens */
    static const char *const k_path[] = { OM_PATH_ARTPAK, OM_PATH_LOADBG, OM_PATH_LIBIDX, OM_PATH_GAMESDB };
    uint32_t i, size;
    int fd = OM_SD_NOFILE;
    *path = "(none)";
    for (i = 0; i < sizeof k_path / sizeof k_path[0]; i++) {
        if (om_sd_size(k_path[i], &size) != 0 || size == 0) continue;
        fd = om_sd_open(k_path[i]);
        if (fd < 0) continue;
        *path = k_path[i];
        break;
    }
    return fd;
}

void sd_read_measure(sd_rate *rate, uint8_t *buf)
{   /* timed a chunk at a time: the clock wraps at most once in one (uitext.h om_ut_frc_us) */
    uint32_t chunks;
    int fd = open_a_big_file(&rate->path);
    rate->bytes = rate->us = 0;
    rate->fake = 0;
#ifdef OMSAT_FAKECARD
    rate->fake = 1;
#endif
    rate->rc = fd < 0 ? fd : 0;
    if (fd < 0) return;
    for (chunks = 0; chunks < CHUNKS_MAX; chunks++) {
        uint16_t from = om_ut_frc();
        int n = s_read(fd, buf, (int)DIAG_CHUNK);
        rate->us += om_ut_frc_us((uint16_t)(om_ut_frc() - from));
        if (n < 0) { rate->rc = om_sd_err(n); break; }
        if (n == 0) {                                   /* the file's end: again from its start */
            if (s_seek(fd, 0, C_SEEK_SET) < 0) break;
            continue;
        }
        rate->bytes += (uint32_t)n;
        if (rate->us >= READ_MS * 1000u) break;
    }
    s_close(fd);
}

int sd_write_check(uint8_t *scratch)
{   /* 4 KB through sdwrite.h, read back, and deleted */
    uint8_t *data = scratch + DIAG_CHUNK;
    uint32_t i;
    int rc, gone;
    for (i = 0; i < 2u * DIAG_CHUNK; i++) data[i] = (uint8_t)((i >> 11) * 97u + i);
    rc = om_sdw_write_file(TMP_PATH, data, 2u * DIAG_CHUNK, 1, scratch, om_sd_gap, 0);
    gone = s_unlink(om_sd_path(TMP_PATH));
    if (rc) return rc;
    return gone < 0 && gone != -FR_NO_FILE ? om_sd_err(gone) : 0;
}

int scsp_check(void)
{   /* a word of sound RAM written, read back and put back */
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

void bios_measure(void)
{
    uint32_t at;
    g_bios_crc = g_bios_us = 0;
    for (at = 0; at < OM_BIOS_ROM_LEN; at += BIOS_SLICE) {
        uint16_t from = om_ut_frc();
        g_bios_crc = om_crc32(g_bios_crc, (const void *)(OM_BIOS_ROM_CT + at), BIOS_SLICE);
        g_bios_us += om_ut_frc_us((uint16_t)(om_ut_frc() - from));
    }
}
