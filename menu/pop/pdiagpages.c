/* menu/pop/pdiagpages.c -- the diagnostics screen's pages, NBG0 text redrawn only on a page flip. BSD-3-Clause. */
#include "pdiag.h"
#include <string.h>
#include "sgl.h"
#include "art.h"
#include "audio.h"
#include "biosid.h"
#include "bootplay.h"
#include "boottime.h"
#include "diag.h"
#include "frametime.h"
#include "fwcheck.h"
#include "fwver.h"
#include "interstitial.h"
#include "loadbg.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "pad.h"
#include "safearea.h"
#include "satiator.h"
#include "text.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"
#include "version.h"

#define HWRAM_END 0x060F0000u
static int s_cols;                                      /* 40 - 2 * the inset */
static uint32_t s_cut_before;                           /* om_text_cut_count at entry */
static int s_pad_row;                                   /* where the console page put the live PAD ID line */

void diag_pages_begin(void)
{
    int inset = om_safe_margin(g_om_safe.level) / 8;    /* the pages follow the Safe area */
    om_text_set_inset(inset);
    s_cols = 40 - 2 * inset;
    s_cut_before = om_text_cut_count();
}


int diag_put(int y, const char *words)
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

void diag_banner(int page)
{
    char line[40];
    strcpy(line, "AETHER DIAGNOSTICS  PAGE ");
    line[27] = (char)('1' + page); line[28] = '/'; line[29] = (char)('1' + DIAG_LAST_PAGE); line[30] = 0;
    om_text_put(0, 0, line, 40);
    om_text_put(0, 1, "L/R: PAGE    OTHER BUTTON: EXIT", 40);
}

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

/* Each port's first device, live: its raw peripheral ID (SMPC_Manual.txt Table 3.10: high nibble the type, low the
 * data size), its extension size and SGL's count. SGL keeps 15 entries a port, so port 2's first is entry 15 */
void draw_pad_ids(void)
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

void draw_console_page(uint8_t area, const sd_rate *rate, int write_rc)
{
    /* 96, not 41: several of the strcat chains below can run past 40 characters (a long firmware string) before putw
     * wraps them -- the C buffer itself must hold the whole string. */
    char line[96], number[12];
    uint32_t kbps;
    int y;

    om_text_clear();
    diag_banner(0);
    /* "Aether <version> <git short SHA> <commit date>" (version.h; SHA and date from tools/sbuild.sh: the
     * commit's own date rather than __DATE__, so one commit always builds the same bytes) */
    y = diag_put(3, OM_BUILD_STRING);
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
        y = diag_put(y, line);
        strcpy(line, "BL ");
        strcat(line, boot_rc < 0 ? "n/a" : hex8(number, boot));
        y = diag_put(y, line);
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
        y = diag_put(y, line);
    }
    {   /* "BIOS <crc8> <ms>MS <name or ?>": the CRC is the ground truth, the name a convenience */
        const om_bios_id *bios = om_bios_lookup(g_bios_crc);
        strcpy(line, "BIOS ");
        strcat(line, hex8(number, g_bios_crc));
        strcat(line, " ");
        om_itoa(number, (int)(g_bios_us / 1000u));
        strcat(line, number);
        strcat(line, "MS ");
        strcat(line, bios ? bios->name : "?");
        y = diag_put(y, line);
    }
    {   /* the file read (a path that does not fit wraps; its tail, the file name, is never lost) */
#ifdef OMSAT_FAKECARD                              /* no fake-build wording in --app's bytes */
        strcpy(line, rate->fake ? "SD READ 1.5 S [FAKE] " : "SD READ 1.5 S ");
#else
        strcpy(line, "SD READ 1.5 S ");
#endif
        strcat(line, rate->path);
        y = diag_put(y + 1, line);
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
    y = diag_put(y, line);

    /* the path (TMP_PATH) is deliberately not echoed: with it the OK/FAIL verdict falls off the screen */
    if (write_rc == 0) {
        strcpy(line, "SD WRITE+READ 4KB: OK");
#ifdef OMSAT_FAKECARD
        strcat(line, " [FAKE]");
#endif
    } else {
        om_msg_rc(line, 35, "SD WRITE+READ 4KB: FAIL: ", om_strerror(write_rc), write_rc);
    }
    y = diag_put(y + 1, line);
    /* a blank row before PAD ID, matching the gap every other
     * section here keeps -- without it the line sat directly under SD WRITE+READ with no separation */
    s_pad_row = y + 1;
    draw_pad_ids();                                                    /* om_pdiag redraws it every frame */
}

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

void draw_timing_page(uint32_t hw_end)
{
    char line[96], number[12];   /* see draw_console_page's comment on this size */
    uint32_t total, headroom, pool, used;
    char tag;
    uint32_t worst;
    int y;
    const om_boot_timing *timing = om_boot_timing_get();

    om_text_clear();
    diag_banner(1);

    om_text_put(0, 2, "LOADING BG, LAST RUN:", 40);    /* the loading background, the last run since the start */
    if (!g_om_diag_load.have)
        y = diag_put(3, "  NO LAUNCH YET THIS SESSION");
    else {
        /* the background's own fps (loadfilm.h g_film.file.fps) is not in om_load_out, so it is not shown */
        strcpy(line, "  LATE ");
        om_itoa(number, (int)g_om_diag_load.bg_late);
        strcat(line, number);
        strcat(line, " VBL DMA TO ");
        strcat(line, g_om_diag_load.bg_rc == OM_LBG_E_DMA ? "YES" : "no");
        y = diag_put(3, line);
        strcpy(line, "  FRAMES ");
        om_itoa(number, (int)g_om_diag_load.bg_frames);
        strcat(line, number);
        strcat(line, " WRAPS ");
        om_itoa(number, (int)g_om_diag_load.bg_wraps);
        strcat(line, number);
        strcat(line, " RC ");
        om_itoa(number, g_om_diag_load.bg_rc);
        strcat(line, number);
        y = diag_put(y, line);
    }

    y = diag_put(y, "BOOT: MODE LIB BG CFG SORT RAS");   /* boottime.h's six, in order */
    boot_steps_line(line, timing, 0);
    y = diag_put(y, line);
    boot_steps_line(line, timing, 1);
    y = diag_put(y, line);
    strcpy(line, "TOTAL ");
    strcat(line, (timing->done & (1u << OM_BT_RASTER)) ? om_itoa(number, (int)timing->total_vbl) : "-");
    strcat(line, timing->ui_shown ? " VBL UI" : " VBL FAST");
    strcat(line, " SOUND ");                             /* SOUND.BIN's load at boot */
    strcat(line, om_itoa(number, (int)om_audio_boot_vblanks()));
    strcat(line, " VBL");
    y = diag_put(y, line);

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
    y = diag_put(y, line);

    headroom = HWRAM_END - hw_end;      /* _end to the SGL work area */
    strcpy(line, "FREE HWRAM ");
    om_itoa(number, (int)headroom);
    strcat(line, number);
    strcat(line, " B");
    y = diag_put(y, line);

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
    y = diag_put(y, line);

    strcpy(line, "VDP1 CMDS ");                         /* this frame; dropped since boot */
    om_itoa(number, (int)om_v1_count());
    strcat(line, number);
    strcat(line, "/F DROPPED ");
    om_itoa(number, (int)om_v1_dropped());
    strcat(line, number);
    y = diag_put(y, line);

    strcpy(line, "SCSP RAM @0x40000: ");   /* write/read/restore, per this file's scsp_check() comment */
    strcat(line, scsp_check() ? "OK" : "FAIL");
    y = diag_put(y, line);

    {   /* flicker: the V-blank hook's NBG2 map writes, rects_end's budget and VDP1 transfer-over, since the menu
         * started (vdp2theme.h om_v2_stat) */
        const om_v2_stat *stat = om_v2_hwstat();
        y = diag_put(y, "NBG2/VDP1 SINCE MENU START:");
        strcpy(line, "VBL ");
        strcat(line, om_itoa(number, (int)stat->vbl));
        strcat(line, " LATE IN ");
        strcat(line, om_itoa(number, (int)stat->late_in));
        strcat(line, " OUT ");
        strcat(line, om_itoa(number, (int)stat->late_out));
        y = diag_put(y, line);
        strcpy(line, "MAXW ");
        strcat(line, om_itoa(number, (int)stat->max_w));
        strcat(line, " CPUFL ");
        strcat(line, om_itoa(number, (int)stat->cpu_flush));
        strcat(line, " DIRECT ");
        strcat(line, om_itoa(number, (int)stat->direct));
        y = diag_put(y, line);
        strcpy(line, "CARRY ");
        strcat(line, om_itoa(number, (int)stat->carry));
        strcat(line, " RUN ");
        strcat(line, om_itoa(number, (int)stat->carry_run));
        y = diag_put(y, line);
        strcpy(line, "VDP1 OVER ");
        strcat(line, om_itoa(number, (int)stat->v1_over));
        y = diag_put(y, line);
    }
    /* characters any page cut since this screen opened (0 = every line fits the Safe area) */
    strcpy(line, "TXT CUT ");
    strcat(line, om_itoa(number, (int)(om_text_cut_count() - s_cut_before)));
    diag_put(y + 1, line);
}

void draw_boot_page(void)
{   /* the boot animation's lines moved here from page 1, so page 1 fits 22 rows at 34 columns */
    char line[41];
    int y;
    om_text_clear();
    diag_banner(2);
    om_text_put(0, 3, "BOOT ANIMATION (13b, g_bootplay):", 40);
    om_bootplay_line(line, 1); y = diag_put(4, line);
    om_bootplay_line(line, 2); y = diag_put(y, line);
    om_bootplay_line(line, 3); y = diag_put(y, line);
    if (g_bootplay.rc) { om_bootplay_line(line, 0); y = diag_put(y, line); }
    om_bootplay_line(line, 4); if (line[0]) y = diag_put(y, line); /* restart / re-sync detail, when there was any */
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
        diag_put(y + 1, line);
    }
}
