/* menu/pop/pdiag.c -- see menu/views/diag.h. In DIAG.BIN: nothing in .data (a write there changes the image's CRC,
 * and the next popup reloads). NBG0 text only, no VDP1 or VDP2 state to restore. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "satiator.h"
#include "om_fmt.h"         /* OM_E_FIELD/OM_E_SHORT/OM_E_CRC and om_strerror, for named rc's on a FAIL line */
#include "sd.h"
#include "audio.h"         /* om_audio_boot_vblanks */
#include "bootplay.h"
#include "boottime.h"      /* om_boot_timing_get */
#include "version.h"
#include "frametime.h"
#include "loadbg.h"         /* OM_LBG_E_DMA: the loading background's DMA-timeout rc (om_load_out.bg_rc) */
#include "msgfmt.h"         /* om_msg_rc: cuts the reason, never the rc (only 40 columns are visible) */
#include "pad.h"
#include "text.h"
#include "art.h"
#include "omlayout.h"       /* OM_SNDRAM, OM_VRAM_UI/_END (uitext.c's pool) */
#include "uitext.h"         /* om_ut_pool_used */
#include "v1.h"             /* om_v1_count/om_v1_dropped (VDP1 command list, not drawn into from here) */
#include "vdp2theme.h"      /* om_v2_hwstat (the flicker counters) */
#include "diag.h"
#include "popabi.h"
#include "biosid.h"         /* the BIOS line on page 1 */
#include "safearea.h"       /* g_om_safe, the inset of the pages */
#include "interstitial.h"   /* om_istl_logo (BIGLOGO.BIN in LWRAM) */
#include "fwcheck.h"        /* the firmware verdict */
#include "fwver.h"
#ifdef OMSAT_SDTEST             /* page 4, the SD stress test, on the H2 test disc only (sbuild --sdtest) */
#define LAST_PAGE 3
#else
#define LAST_PAGE 2
#endif

/* --- The boot-step timings (menu/app/boottime.h, om_boot_timing_get) and SOUND.BIN's boot load
 * (om_audio_boot_vblanks): this page is their one display. */
static void boot_steps_line(char *line, const om_boot_timing *timing, int ms)
{   /* "VBL a b c d e f" or "MS a b c d e f" (the total has a line of its own, so each fits 34
     * columns) */
    char number[12];
    uint32_t step;
    strcpy(line, ms ? "MS " : "VBL");
    for (step = 0; step < OM_BT_N; step++) {
        strcat(line, " ");
        if (!(timing->done & (1u << step))) { strcat(line, "-"); continue; }
        strcat(line, om_itoa(number, (int)(ms ? (timing->us[step] + 500u) / 1000u : timing->vbl[step])));
    }
}

/* --- SD read throughput: /aether/ART.PAK, or the first of a short, fixed fallback list that actually opens
 * (never a full card scan from inside a diagnostic screen) --------------------------------------------------- */

#define READ_MS   1500u
#define CHUNK     2048u                  /* S_MAXBUF: <= 2048 B per s_read (satiator.h) */
#define CHUNKS_MAX 4000u                  /* hard backstop: 4000 * 2 KB = 8 MB, far past any 1.5 s read;
                                                   * guarantees termination independent of the elapsed-time math */

typedef struct { int rc; uint32_t bytes, us; const char *path; int fake; } sd_rate;

/* each FRC difference spans one chunk read: at most one 16-bit wrap (om_ut_frc_us's contract); r->us is their sum */
static void sd_read_measure(sd_rate *rate, uint8_t *buf)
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
        int n = s_read(fd, buf, (int)CHUNK);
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

static int sd_write_check(uint8_t *scratch)
{
    uint8_t *data = scratch + CHUNK;
    uint32_t i;
    int rc, k;
    for (i = 0; i < 2u * CHUNK; i++)
        data[i] = (uint8_t)((i >> 11) * 97u + i);
    rc = om_sdw_write_file(TMP_PATH, data, 2u * CHUNK, 1, scratch, om_sd_gap, 0);
    k = s_unlink(om_sd_path(TMP_PATH));               /* never left behind */
    return rc ? rc : k < 0 && k != -FR_NO_FILE ? om_sd_err(k) : 0;
}

/* --- SCSP sound RAM: one word in 0x40000-0x77FFF, written, read back and restored. Only the loading screen borrows
 * that range, never while this screen is up. Never 0x30000-0x3FFFF (SFX) or 0x78000+ (SGL's PCM_Work) */

#define SCSP_TEST_AT 0x40000u

static int scsp_check(void)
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

/* --- firmware/version strings -------------------------------------------------------------------------------- */

static char *hex8(char *buf, uint32_t v)
{
    static const char d[] = "0123456789ABCDEF";
    int i;
    for (i = 0; i < 8; i++) buf[i] = d[(v >> (28 - 4 * i)) & 15u];
    buf[8] = 0;
    return buf;
}

static const char *area_name(uint8_t a)
{
    switch (a) {
    case SMPC_AREA_JP: return "JAPAN";
    case SMPC_AREA_AJ_NTSC: return "ASIA NTSC";
    case SMPC_AREA_NA: return "NORTH AMERICA";
    case SMPC_AREA_SA_NTSC: return "S AMERICA NTSC";
    case SMPC_AREA_KO: return "KOREA";
    case SMPC_AREA_AJ_PAL: return "ASIA PAL";
    case SMPC_AREA_EU_PAL: return "EUROPE";
    case SMPC_AREA_SA_PAL: return "S AMERICA PAL";
    default: return "RESERVED/UNKNOWN";
    }
}

/* --- free HWRAM: the menu's _end comes in the request, as the overlay's link cannot see it. 0x060F0000 is app.ld's
 * ASSERT ceiling and tools/sbuild.py's HW_END_MAX (the SGL work area's start) */
static uint32_t s_hw_end;
#define HWRAM_END 0x060F0000u

/* --- pages of NBG0 text, redrawn only on a page flip. A line fits 34 columns (22 rows: the Safe area's inset at 24
 * px); putw wraps a longer one at a space. Page 2's last row counts what was cut anyway */

static int s_cols;                   /* 40 - 2 * the inset (set at entry) */
static uint32_t s_cut_before;              /* om_text_cut_count at entry */
static int s_pad_row;                /* where page 1 put the live PAD ID line (draw_console_page) */

static int put_wrapped(int y, const char *words)
{   /* s from row y, wrapped at spaces over as many rows as it needs (continuations indented 2); returns the next row */
    char row[41];
    const char *rest = words;
    int first = 1;
    while (*rest || first) {
        int room = first ? s_cols : s_cols - 2, len = (int)strlen(rest), cut = len, k = 0;
        if (len > room) {
            for (cut = room; cut > 0 && rest[cut] != ' '; cut--)
                ;
            if (cut <= 0) cut = room;                     /* one word wider than a row: split it, lose nothing */
        }
        if (!first) { row[k++] = ' '; row[k++] = ' '; }
        memcpy(row + k, rest, (uint32_t)cut);
        row[k + cut] = 0;
        om_text_put(0, y++, row, 40);
        for (rest += cut; *rest == ' '; rest++)
            ;
        first = 0;
    }
    return y;
}

static void banner(int page)
{
    char line[40];
    strcpy(line, "AETHER DIAGNOSTICS  PAGE ");
    line[27] = (char)('1' + page); line[28] = '/'; line[29] = (char)('1' + LAST_PAGE); line[30] = 0;
    om_text_put(0, 0, line, 40);
    om_text_put(0, 1, "L/R: PAGE    OTHER BUTTON: EXIT", 40);
}

/* CRC-32 of the 512 KB boot ROM, read cache-through, once at entry; timed a 4 KB slice at a time, as sd_read_bench */
static uint32_t s_bios_crc, s_bios_us;
static void bios_measure(void)
{
    uint32_t at, crc = 0;
    s_bios_us = 0;
    for (at = 0; at < OM_BIOS_ROM_LEN; at += 0x1000u) {
        uint16_t from = om_ut_frc();
        crc = om_crc32(crc, (const void *)(OM_BIOS_ROM_CT + at), 0x1000u);
        s_bios_us += om_ut_frc_us((uint16_t)(om_ut_frc() - from));
    }
    s_bios_crc = crc;
}

/* Each port's first device, live: its raw peripheral ID (SMPC_Manual.txt Table 3.10: high nibble the type, low the
 * data size), its extension size and SGL's count. SGL keeps 15 entries a port, so port 2's first is entry 15 */
static void draw_pad_ids(void)
{
    char line[48], digits[12];
    int port;
    strcpy(line, "PAD ID");
    for (port = 0; port < 2; port++) {
        uint8_t count = port ? Per_Connect2 : Per_Connect1;
        strcat(line, port ? " P2 " : " P1 ");
        /* "N0" at the row's right edge reads as the word "NO" on a
         * real TV -- spell it out instead of packing a digit against the N */
        if (!count) { strcat(line, "-- NONE"); continue; }
        {
            const PerDigital *pad = &Smpc_Peripheral[port ? 15 : 0];
            hex8(digits, pad->id);
            strcat(line, digits + 6);
            strcat(line, " X");
            hex8(digits, pad->ext);
            strcat(line, digits + 6);
            strcat(line, " N");
            strcat(line, om_itoa(digits, (int)count));
        }
    }
    om_text_put(0, s_pad_row, line, 40);
}

static void draw_console_page(uint8_t area, const sd_rate *rate, int write_rc)
{
    /* 96, not 41: several of the strcat chains below can run past 40 characters (a long firmware string) before putw
     * wraps them -- the C buffer itself must hold the whole string. */
    char line[96], number[12];
    uint32_t kbps;
    int y;

    om_text_clear();
    banner(0);
    /* "Aether <version> <git short SHA> <commit date>" (version.h; SHA and date from tools/sbuild.sh: the
     * commit's own date rather than __DATE__, so one commit always builds the same bytes) */
    y = put_wrapped(3, OM_BUILD_STRING);
    {   /* "FW" and "BL" (were SATIATOR FW / BOOTLDR), each on its own row */
        char firmware[32];
        int rc = s_get_fw_version(firmware, sizeof firmware);
        uint32_t boot;
        int boot_rc = s_get_bootloader_version(&boot);
        strcpy(line, "FW ");
        strcat(line, rc < 0 ? "n/a" : firmware);
        {   /* the boot's verdict against the tested minimum (fwcheck.c), e.g. "FW 163 ... OK (MIN 161)" */
            char minimum[12];
            strcat(line, " ");
            strcat(line, om_fw_word(om_fw_status()));
            strcat(line, " (MIN ");
            strcat(line, om_itoa(minimum, OM_FW_MIN_TESTED));
            strcat(line, ")");
        }
        y = put_wrapped(y, line);
        strcpy(line, "BL ");
        strcat(line, boot_rc < 0 ? "n/a" : hex8(number, boot));
        y = put_wrapped(y, line);
    }
    {   /* AREA=<code> and TV first (the code is the ground truth), the decoded name last */
        strcpy(line, "AREA=");
        om_itoa(number, area);
        strcat(line, number);
        strcat(line, " TV ");
        strcat(line, om_tv_is_pal() ? "PAL" : "NTSC");
        strcat(line, " (");
        strcat(line, area_name(area));
        strcat(line, ")");
        y = put_wrapped(y, line);
    }
    {   /* "BIOS <crc8> <ms>MS <name or ?>": the CRC is the ground truth, the name a convenience */
        const om_bios_id *bios = om_bios_lookup(s_bios_crc);
        strcpy(line, "BIOS ");
        strcat(line, hex8(number, s_bios_crc));
        strcat(line, " ");
        om_itoa(number, (int)(s_bios_us / 1000u));
        strcat(line, number);
        strcat(line, "MS ");
        strcat(line, bios ? bios->name : "?");
        y = put_wrapped(y, line);
    }
    {   /* the file read (a path that does not fit wraps; its tail, the file name, is never lost) */
#ifdef OMSAT_FAKECARD                              /* no fake-build wording in --app's bytes */
        strcpy(line, rate->fake ? "SD READ 1.5 S [FAKE] " : "SD READ 1.5 S ");
#else
        strcpy(line, "SD READ 1.5 S ");
#endif
        strcat(line, rate->path);
        y = put_wrapped(y + 1, line);
    }
    if (rate->rc < 0) {
        om_msg_rc(line, 35, "  FAIL: ", om_strerror(rate->rc), rate->rc);   /* the rc survives truncation; the name
                                                                         * (never the number) is cut if it must be */
    } else {
        uint32_t ms = rate->us / 1000u;                  /* not bytes * 1000: that overflows 32 bits near the CHUNK_CAP
                                                        * ceiling */
        kbps = ms ? rate->bytes / ms : 0u;               /* B/ms == KB/s */
        strcpy(line, "  ");
        om_itoa(number, (int)rate->bytes);
        strcat(line, number);
        strcat(line, " B ");
        om_itoa(number, (int)ms);
        strcat(line, number);
        strcat(line, " MS = ");
        om_itoa(number, (int)kbps);
        strcat(line, number);
        strcat(line, " KB/S");
    }
    y = put_wrapped(y, line);

    /* the path (TMP_PATH) is deliberately not echoed: with it the OK/FAIL verdict falls off the screen */
    if (write_rc == 0) {
        strcpy(line, "SD WRITE+READ 4KB: OK");
#ifdef OMSAT_FAKECARD
        strcat(line, " [FAKE]");
#endif
    } else {
        om_msg_rc(line, 35, "SD WRITE+READ 4KB: FAIL: ", om_strerror(write_rc), write_rc);
    }
    y = put_wrapped(y + 1, line);
    /* a blank row before PAD ID, matching the gap every other
     * section here keeps -- without it the line sat directly under SD WRITE+READ with no separation */
    s_pad_row = y + 1;
    draw_pad_ids();                                                    /* om_pdiag redraws it every frame */
}

static void draw_boot_page(void)
{   /* the boot animation's lines moved here from page 1, so page 1 fits 22 rows at 34 columns */
    char line[41];
    int y;
    om_text_clear();
    banner(2);
    om_text_put(0, 3, "BOOT ANIMATION (13b, g_bootplay):", 40);
    om_bootplay_line(line, 1); y = put_wrapped(4, line);
    om_bootplay_line(line, 2); y = put_wrapped(y, line);
    om_bootplay_line(line, 3); y = put_wrapped(y, line);
    if (g_bootplay.rc) { om_bootplay_line(line, 0); y = put_wrapped(y, line); }
    om_bootplay_line(line, 4); if (line[0]) y = put_wrapped(y, line); /* restart / re-sync detail, when there was any */
    {   /* the big logo's source (BIGLOGO.BIN from the disc, its CRC checked again) and a CRC-32 of the 152 x 101
         * words VDP1 VRAM holds now (OM_VRAM_BOOTANIM, 16-bit reads): the interstitial's upload, or the saver's */
        volatile const uint16_t *vram = (volatile const uint16_t *)(OM_CT(OM_VDP1_VRAM) + OM_VRAM_BOOTANIM);
        const uint8_t *logo;
        uint32_t logo_len, i, crc = 0;
        uint8_t bytes[2];
        char number[12];
        int rc = om_istl_logo(&logo, &logo_len);
        for (i = 0; i < 152u * 101u; i++) {
            uint16_t w = vram[i];
            bytes[0] = (uint8_t)(w >> 8);
            bytes[1] = (uint8_t)w;
            crc = om_crc32(crc, bytes, 2);
        }
        strcpy(line, "BIGLOGO rc ");
        strcat(line, om_itoa(number, rc));
        strcat(line, " VRAM ");
        strcat(line, hex8(number, crc));
        put_wrapped(y + 1, line);
    }
}

static void draw_timing_page(void)
{
    char line[96], number[12];   /* see draw_console_page's comment on this size */
    uint32_t total, headroom, pool, used;
    char tag;
    uint32_t worst;
    int y;
    const om_boot_timing *timing = om_boot_timing_get();

    om_text_clear();
    banner(1);

    om_text_put(0, 2, "LOADING BG, LAST RUN:", 40);    /* the loading background, the last run since the start */
    if (!g_om_diag_load.have)
        y = put_wrapped(3, "  NO LAUNCH YET THIS SESSION");
    else {
        /* the background's own fps (loadfilm.h g_film.file.fps) is not in om_load_out, so it is not shown */
        strcpy(line, "  LATE ");
        om_itoa(number, (int)g_om_diag_load.bg_late);
        strcat(line, number);
        strcat(line, " VBL DMA TO ");
        strcat(line, g_om_diag_load.bg_rc == OM_LBG_E_DMA ? "YES" : "no");
        y = put_wrapped(3, line);
        strcpy(line, "  FRAMES ");
        om_itoa(number, (int)g_om_diag_load.bg_frames);
        strcat(line, number);
        strcat(line, " WRAPS ");
        om_itoa(number, (int)g_om_diag_load.bg_wraps);
        strcat(line, number);
        strcat(line, " RC ");
        om_itoa(number, g_om_diag_load.bg_rc);
        strcat(line, number);
        y = put_wrapped(y, line);
    }

    y = put_wrapped(y, "BOOT: MODE LIB BG CFG SORT RAS");   /* boottime.h's six, in order */
    boot_steps_line(line, timing, 0);
    y = put_wrapped(y, line);
    boot_steps_line(line, timing, 1);
    y = put_wrapped(y, line);
    strcpy(line, "TOTAL ");
    strcat(line, (timing->done & (1u << OM_BT_RASTER)) ? om_itoa(number, (int)timing->total_vbl) : "-");
    strcat(line, timing->ui_shown ? " VBL UI" : " VBL FAST");
    strcat(line, " SOUND ");                             /* SOUND.BIN's load at boot */
    strcat(line, om_itoa(number, (int)om_audio_boot_vblanks()));
    strcat(line, " VBL");
    y = put_wrapped(y, line);

    om_frames_missed(&total, &tag, &worst);
    strcpy(line, "MISSES ");
    om_itoa(number, (int)total);
    strcat(line, number);
    strcat(line, " VBL (WORST ");
    {
        char tag_text[2]; tag_text[0] = tag; tag_text[1] = 0;
        strcat(line, tag_text);
    }
    strcat(line, "=");
    om_itoa(number, (int)worst);
    strcat(line, number);
    strcat(line, ")");
    y = put_wrapped(y, line);

    headroom = HWRAM_END - s_hw_end;      /* _end to the SGL work area */
    strcpy(line, "FREE HWRAM ");
    om_itoa(number, (int)headroom);
    strcat(line, number);
    strcat(line, " B");
    y = put_wrapped(y, line);

    used = om_ut_pool_used();
    pool = OM_VRAM_UI_END - OM_VRAM_UI;
    strcpy(line, "UI POOL ");                           /* VDP1 text/icon pool */
    om_itoa(number, (int)used);
    strcat(line, number);
    strcat(line, "/");
    om_itoa(number, (int)pool);
    strcat(line, number);
    strcat(line, " B ART ");                       /* cover cache slots (5, or 4 if C2 was refused) */
    om_itoa(number, om_art_cache_slots());
    strcat(line, number);
    y = put_wrapped(y, line);

    strcpy(line, "VDP1 CMDS ");                         /* this frame; dropped since boot */
    om_itoa(number, (int)om_v1_count());
    strcat(line, number);
    strcat(line, "/F DROPPED ");
    om_itoa(number, (int)om_v1_dropped());
    strcat(line, number);
    y = put_wrapped(y, line);

    strcpy(line, "SCSP RAM @0x40000: ");   /* write/read/restore, per this file's scsp_check() comment */
    strcat(line, scsp_check() ? "OK" : "FAIL");
    y = put_wrapped(y, line);

    {   /* flicker: the V-blank hook's NBG2 map writes, rects_end's budget and VDP1 transfer-over, since the menu
         * started (vdp2theme.h om_v2_stat) */
        const om_v2_stat *stat = om_v2_hwstat();
        y = put_wrapped(y, "NBG2/VDP1 SINCE MENU START:");
        strcpy(line, "VBL ");
        strcat(line, om_itoa(number, (int)stat->vbl));
        strcat(line, " LATE IN ");
        strcat(line, om_itoa(number, (int)stat->late_in));
        strcat(line, " OUT ");
        strcat(line, om_itoa(number, (int)stat->late_out));
        y = put_wrapped(y, line);
        strcpy(line, "MAXW ");
        strcat(line, om_itoa(number, (int)stat->max_w));
        strcat(line, " CPUFL ");
        strcat(line, om_itoa(number, (int)stat->cpu_flush));
        strcat(line, " DIRECT ");
        strcat(line, om_itoa(number, (int)stat->direct));
        y = put_wrapped(y, line);
        strcpy(line, "CARRY ");
        strcat(line, om_itoa(number, (int)stat->carry));
        strcat(line, " RUN ");
        strcat(line, om_itoa(number, (int)stat->carry_run));
        y = put_wrapped(y, line);
        strcpy(line, "VDP1 OVER ");
        strcat(line, om_itoa(number, (int)stat->v1_over));
        y = put_wrapped(y, line);
    }
    /* characters any page cut since this screen opened (0 = every line fits the Safe area) */
    strcpy(line, "TXT CUT ");
    strcat(line, om_itoa(number, (int)(om_text_cut_count() - s_cut_before)));
    put_wrapped(y + 1, line);
}

#ifdef OMSAT_SDTEST
/* --- page 4: the SD stress test (the --sdtest disc only: it does not fit the shipping image's HWRAM). Runs on
 * request (A, then A again), writes only /aether/SDTEST/ and deletes it afterwards */

#define STRESS_DIR "/aether/SDTEST"
#define STRESS_WRITES   500u

static struct {
    uint8_t ran, armed;
    uint32_t t2[3][4];               /* per gap condition: done, failed, timed out, V-blanks */
    int x2048, xrep, xren, clean;    /* exact 2048: 0 OK, > 0 the first differing offset + 1, < 0 an rc */
    uint32_t odd[3];                 /* odd-length reads: data errors, round-up pad bytes, guard damage */
    uint32_t max_us, mean_us, frc_ms, wall_ms;
} s_stress;

static void gap_one(void) { om_sd_gap(); }                 /* main.c's: one V-blank by the hook's count */
static void gap_two(void) { om_sd_gap(); om_sd_gap(); }

static char *stress_path(char *b, const char *leaf)
{
    strcpy(b, STRESS_DIR "/");
    return strcat(b, leaf);
}

static void fill(uint8_t *b, uint32_t n, uint32_t seed)
{
    uint32_t i;
    for (i = 0; i < n; i++) b[i] = (uint8_t)(i * 13u + seed * 7u + 1u);
}

typedef struct { uint32_t left, i; } pattern;
static int32_t pattern_src(void *ctx, uint8_t *dst, uint32_t cap)
{   /* the timing file's bytes, generated (no 32 KB buffer) */
    pattern *todo = (pattern *)ctx;
    uint32_t n = todo->left < cap ? todo->left : cap, k;
    for (k = 0; k < n; k++) dst[k] = (uint8_t)(todo->i++ * 13u + 1u);
    todo->left -= n;
    return (int32_t)n;
}

static void cat_number(char *line, const char *label, uint32_t n)
{
    char number[12];
    strcat(line, label);
    strcat(line, om_itoa(number, (int)n));
}

static void draw_writes_line(int gap, int y)
{
    char line[64];                   /* room for every field at 10 digits (61 B) */
    strcpy(line, "T2 GAP");
    line[6] = (char)('0' + gap); line[7] = 0;
    cat_number(line, " ", s_stress.t2[gap][0]);
    cat_number(line, "/500 F", s_stress.t2[gap][1]);
    cat_number(line, " T", s_stress.t2[gap][2]);
    cat_number(line, " VBL ", s_stress.t2[gap][3]);
    om_text_put(0, y, line, 40);
}

static int first_difference(const uint8_t *a, const uint8_t *b, uint32_t n)
{   /* -1 when equal, else the first differing offset */
    uint32_t i;
    for (i = 0; i < n; i++) if (a[i] != b[i]) return (int)i;
    return -1;
}

static const char *const k_leaf[] = { "T3.BIN", "T6.BIN", "TM.BIN", "R.INI", "R.INI.NEW", "R2.BIN" };

static void stress_clean(char *name, char *leaf, uint32_t n)
{   /* the first n of: T2_0..9, the six leaves, then the folder (FatFs refuses a non-empty one); absent is fine */
    uint32_t i;
    int rc;
    for (i = 0; i < n; i++) {
        if (i < 10) { strcpy(leaf, "T2_0.BIN"); leaf[3] = (char)('0' + i); stress_path(name, leaf); }
        else if (i < 16) stress_path(name, k_leaf[i - 10]);
        else strcpy(name, STRESS_DIR);
        rc = s_unlink(om_sd_path(name));
        if (rc < 0 && rc != -FR_NO_FILE && !s_stress.clean) s_stress.clean = om_sd_err(rc);
    }
}

static void stress_run(uint8_t *work)
{   /* w: >= 8 KB of the card work area -- scratch2k at 0, data at 2 KB, read-back at 4 KB */
    static const char *const *const leaves = k_leaf;
    static const uint8_t k_len[6] = { 1, 2, 3, 5, 6, 7 };
    static const om_sdw_gap_fn k_gap[3] = { 0, gap_one, gap_two };
    uint8_t *scratch = work, *data = work + 2048, *back = work + 4096;
    char name[40], leaf[12];          /* "T2_0.BIN" + NUL = 9 B */
    uint32_t gap, i, len, from;
    int rc, fd;
    om_sdw_stats stats;
    memset(&s_stress, 0, sizeof s_stress);
    s_stress.ran = 1;
    om_text_put(0, 5, "RUNNING (MUSIC STOPPING FIRST)", 40);
    for (i = 0; i < 600 && !om_audio_music_faded(); i++) slSynch();   /* the ring starves once sd_quiet closed it */
    s_mkdir(om_sd_path(STRESS_DIR));                                   /* FR_EXIST is fine */
    for (gap = 0; gap < 3; gap++) { /* test 2: 500 x 1,000 B per gap condition */
        from = om_v2_hwstat()->vbl;
        draw_writes_line((int)gap, 7 + (int)gap); /* on entry: a hang in writes 0-8 reads 0/500 */
        for (i = 0; i < STRESS_WRITES; i++) {
            strcpy(leaf, "T2_0.BIN");
            leaf[3] = (char)('0' + i % 10u);
            fill(data, 1000, i + gap * STRESS_WRITES);
            /* no slSynch in this loop: with GAP0 there is no wait between the writes */
            if (k_gap[gap]) k_gap[gap]();
            rc = om_sdw_write_file(stress_path(name, leaf), data, 1000, 1, scratch, k_gap[gap], 0);
            s_stress.t2[gap][rc == 0 ? 0 : rc == OM_SD_TIMEOUT ? 2 : 1]++;
            if (i % 10u == 9u || i + 1 == STRESS_WRITES) {
                s_stress.t2[gap][3] = om_v2_hwstat()->vbl - from;
                draw_writes_line((int)gap, 7 + (int)gap);
            }
        }
    }
    stress_clean(name, leaf, 10);                                         /* test 2's files go before the rest */
    /* test 3: one raw s_write of exactly 2,048 B (not the helper), read back, diffed */
    fill(data, 2048, 0x5A);
    rc = s_open(om_sd_path(stress_path(name, leaves[0])), FA_WRITE | FA_CREATE_ALWAYS);
    if ((fd = rc) >= 0) {
        rc = s_write(fd, data, 2048);
        if (rc == 2048) rc = s_sync(fd);
        s_close(fd);
    }
    rc = rc < 0 ? om_sd_err(rc) : 0;                                  /* a short write shows as a diff below */
    if (!rc && (rc = om_sdw_read_file(name, back, 4096, &len)) == 0)
        rc = len != 2048 ? OM_E_SHORT : first_difference(back, data, 2048) + 1;
    s_stress.x2048 = rc;
    /* the write-then-replace twice (LFN ".INI.NEW" included), then a rename onto an existing name */
    fill(data, 2048, 3);
    rc = om_sdw_replace(stress_path(name, leaves[3]), data, 2048, scratch, gap_one, 0);
    fill(data, 2048, 4);
    if (!rc) rc = om_sdw_replace(name, data, 2048, scratch, gap_one, 0);
    if (!rc && (rc = om_sdw_read_file(name, back, 4096, &len)) == 0)
        rc = len != 2048 || first_difference(back, data, 2048) >= 0 ? OM_E_CRC : 0;
    s_stress.xrep = rc;
    om_sdw_write_file(stress_path(name, leaves[5]), data, 16, 0, scratch, gap_one, 0);
    {
        char other[40];
        rc = s_rename(name, stress_path(other, leaves[3]));               /* expected: refused (-FR_EXIST) */
        s_stress.xren = rc < 0 ? om_sd_err(rc) : 0;
    }
    /* timing: 32 KB through the helper, no gap, each 2 KB chunk bracketed (FRT); the V-blank count over the same run
     * is the bracket's positive control (a chunk longer than one FRC period would read short) */
    {
        pattern pattern_left = { 16u * OM_SDW_CHUNK, 0 };
        memset(&stats, 0, sizeof stats);
        om_sdw_set_timer(om_ut_frc, om_ut_frc_us);
        from = om_v2_hwstat()->vbl;
        om_sdw_write_src(stress_path(name, leaves[2]), pattern_src, &pattern_left, 0, scratch, 0, &stats);
        s_stress.wall_ms = (om_v2_hwstat()->vbl - from) * 16683u / 1000u;
        om_sdw_set_timer(0, 0);
        s_stress.max_us = stats.max_us;
        s_stress.mean_us = stats.chunks ? stats.sum_us / stats.chunks : 0;
        s_stress.frc_ms = stats.sum_us / 1000u;
    }
    /* test 6, last, as an odd-length read could upset the transfer state: odd lengths at offsets 0..3, 16 guard bytes
     * each side. libsatiator moves whole words: up to 3 bytes past the length change (PAD); GUARD counts more */
    stress_clean(name, leaf, 16);                                         /* everything so far, before test 6 */
    fill(data, 64, 6);
    if (om_sdw_write_file(stress_path(name, leaves[1]), data, 64, 1, scratch, gap_one, 0) == 0
        && (fd = s_open(om_sd_path(name), FA_READ | FA_OPEN_EXISTING)) >= 0) {
        for (i = 0; i < 24; i++) {
            uint32_t n = k_len[i % 6], at = i / 6, k, rounded = (n + 3u) & ~3u;
            memset(back, 0xEE, 48);
            if (s_seek(fd, (int)at, C_SEEK_SET) < 0 || s_read(fd, back + 16, (int)n) != (int)n) {
                s_stress.odd[0]++;
                continue;
            }
            for (k = 0; k < 48; k++) {
                if (k >= 16 && k < 16 + n) s_stress.odd[0] += back[k] != data[at + k - 16];
                else if (k >= 16 + n && k < 16 + rounded) s_stress.odd[1] += back[k] != 0xEE;
                else s_stress.odd[2] += back[k] != 0xEE;
            }
        }
        s_close(fd);
    } else
        s_stress.odd[0] = 24;
    stress_clean(name, leaf, 17);
}

static void draw_stress_page(void)
{
    char line[64];                   /* the ODD READ line reaches 56 B at 10 digits */
    int c;
    om_text_clear();
    banner(3);
    put_wrapped(3, "SD STRESS: WRITES /aether/SDTEST/");
    om_text_put(0, 5, !s_stress.armed ? "A: ARM THE TEST" : "A AGAIN TO START (ABOUT 1 MIN)", 40);
    if (!s_stress.ran) return;
    for (c = 0; c < 3; c++) draw_writes_line(c, 7 + c);
    strcpy(line, "EXACT 2048: ");
    if (!s_stress.x2048) strcat(line, "OK");
    else if (s_stress.x2048 > 0) cat_number(line, "DIFF AT ", (uint32_t)(s_stress.x2048 - 1));
    else cat_number(line, "RC -", (uint32_t)-s_stress.x2048);
    om_text_put(0, 11, line, 40);
    strcpy(line, "REPLACE ");
    if (s_stress.xrep) cat_number(line, "RC -", (uint32_t)-s_stress.xrep); else strcat(line, "OK");
    if (s_stress.xren)
        cat_number(line, " RENAME-OVER -", (uint32_t)-s_stress.xren); else strcat(line, " RENAME-OVER 0!");
    om_text_put(0, 12, line, 40);
    strcpy(line, "ODD READ DATA");
    cat_number(line, " ", s_stress.odd[0]);
    cat_number(line, " PAD ", s_stress.odd[1]);
    cat_number(line, " GUARD ", s_stress.odd[2]);
    om_text_put(0, 13, line, 40);
    strcpy(line, "2KB CHUNK US");
    cat_number(line, " MAX ", s_stress.max_us);
    cat_number(line, " MEAN ", s_stress.mean_us);
    om_text_put(0, 14, line, 40);
    strcpy(line, "FRC SUM");
    cat_number(line, " ", s_stress.frc_ms);
    cat_number(line, " MS WALL ", s_stress.wall_ms);
    strcat(line, " MS");
    om_text_put(0, 15, line, 40);
    strcpy(line, "CLEANUP ");
    if (s_stress.clean) cat_number(line, "RC -", (uint32_t)-s_stress.clean); else strcat(line, "OK");
    cat_number(line, " GAP LATE ", om_sd_gap_late);                         /* 0 expected */
    om_text_put(0, 16, line, 40);
}
#endif

void om_pdiag(const om_pop_diag_req *req)
{
    uint8_t area = req->area;
    uint32_t work_cap = req->work_cap;
    uint8_t *scratch = (uint8_t *)req->work;
    s_hw_end = req->hw_end;
    sd_rate rate;
    int write_rc;
    int page = 0;

    /* measured before the screen is drawn, so nothing changes under the reader; every call is bounded in time */
    bios_measure();
    if (work_cap >= 4u * CHUNK) {            /* 2 KB scratch + 4 KB (sd_write_check); page 4 needs 8 KB */
        sd_read_measure(&rate, scratch);
        write_rc = sd_write_check(scratch);
    } else {                                        /* never expected (card.h's work area is far larger), but a
                                                       * diagnostics screen must not assume -- it names the rc */
        rate.rc = OM_E_FIELD; rate.bytes = rate.us = 0; rate.path = "(scratch too small)"; rate.fake = 0;
        write_rc = OM_E_FIELD;
    }

    /* the entry combo's L + R are still held, past the repeat delay: without this the first om_pad_poll reads a fresh
     * R and flips to page 2 */
    om_pad_prime();
    om_text_set_inset(om_safe_margin(g_om_safe.level) / 8);   /* the pages follow the Safe area */
    s_cols = 40 - 2 * (om_safe_margin(g_om_safe.level) / 8);
    s_cut_before = om_text_cut_count();
    draw_console_page(area, &rate, write_rc);
    /* L and R count only once both have been seen released: a combo still held would auto-repeat into a page flip */
    {
        int armed = 0;
        for (;;) {
            Uint16 pressed, held;
            slSynch();
            pressed = om_pad_poll();
            held = om_pad_held();
            if (!(held & (PER_DGT_TL | PER_DGT_TR)))
                armed = 1;
            if (armed && (pressed & (PER_DGT_TR | PER_DGT_TL))) {        /* three pages, R next, L back */
                int to = (pressed & PER_DGT_TR) ? (page < LAST_PAGE ? page + 1 : LAST_PAGE) : (page > 0 ? page - 1 : 0);
                if (to != page) {
                    page = to;
                    if (page == 0) draw_console_page(area, &rate, write_rc);
                    else if (page == 1) draw_timing_page();
                    else if (page == 2) draw_boot_page();
#ifdef OMSAT_SDTEST
                    else draw_stress_page();
#endif
                }
                continue;
            }
#ifdef OMSAT_SDTEST
            if (page == 3 && (pressed & PER_DGT_TA) && work_cap >= 4u * CHUNK) {   /* A arms, A runs */
                if (s_stress.armed) stress_run(scratch);
                else s_stress.armed = 1;
                draw_stress_page();
                om_pad_prime();
                continue;
            }
#endif
            if (page == 0)
                draw_pad_ids();                       /* live: a pad swapped while this page is up shows at once */
            if (pressed & (PER_DGT_TA | PER_DGT_TB | PER_DGT_TC | PER_DGT_TX | PER_DGT_TY | PER_DGT_TZ | PER_DGT_ST
                     | PER_DGT_KU | PER_DGT_KD | PER_DGT_KL | PER_DGT_KR))
                break;
        }
    }
    om_text_set_inset(0);                          /* NBG0 back to the full grid (fatal screens, fake HUD) */
}

/* DIAG.BIN's header (popabi.h OM_DIAG_MAGIC; pop.ld puts .pophdr first): the diagnostics, the console setup run and
 * the Aether Online popup, linked by tools/sbuild.py build_popup as an overlay of their own */
extern char __pop_img_len[], __pop_bss_start[], __pop_bss_end[];
int om_psetup(const om_pop_setup_req *q);   /* psetup.c, linked into DIAG.BIN */
int om_pon_open(const om_pop_req *r, char *why, uint32_t why_cap);   /* pon.c, linked into DIAG.BIN */
uint32_t om_pon_key(uint16_t press, uint16_t rep);
void om_pon_draw(uint16_t vis, uint32_t frame);
void om_pon_close(void);
__attribute__((section(".pophdr"), used)) const om_pop_hdr om_pop_header = {
    OM_DIAG_MAGIC, OM_POP_VERSION, (uint32_t)__pop_img_len, (uint32_t)__pop_bss_start, (uint32_t)__pop_bss_end,
    om_pon_open, om_pon_key, om_pon_draw, om_pon_close, om_psetup, om_pdiag };
