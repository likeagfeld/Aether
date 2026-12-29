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

#define HWRAM_END 0x060F0000u                           /* the SGL work area's start (app.ld) */
#define LINE_CAP  96u                                   /* a line before diag_put wraps it */
#define FAIL_COLS 35u                                   /* om_msg_rc cuts the reason, never the number */
#ifdef OMSAT_FAKECARD
#define FAKE_WORD " [FAKE]"
#else
#define FAKE_WORD ""
#endif
static int s_cols;                                      /* 40 - 2 * the inset */
static uint32_t s_cut_before;                           /* om_text_cut_count at entry */
static int s_pad_row;                                   /* the live pad line, on the console page */

void diag_pages_begin(void)
{
    int inset = om_safe_margin(g_om_safe.level) / 8;    /* the pages follow the Safe area */
    om_text_set_inset(inset);
    s_cols = 40 - 2 * inset;
    s_cut_before = om_text_cut_count();
}

/* --- lines --- */
void diag_add(char *line, const char *label, int n)
{
    char number[12];
    strcat(line, label);
    strcat(line, om_itoa(number, n));
}

int diag_put(int y, const char *words)
{   /* wrapped at spaces, continuations indented 2 */
    char row[41];
    const char *rest = words;
    int first = 1;
    while (*rest || first) {
        int room = first ? s_cols : s_cols - 2, len = (int)strlen(rest), cut = len, k = 0;
        if (len > room) {
            for (cut = room; cut > 0 && rest[cut] != ' '; cut--)
                ;
            if (cut <= 0) cut = room;                   /* one word wider than a row: split it */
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

static char *hex8(char buf[12], uint32_t v)
{
    static const char k_digit[] = "0123456789ABCDEF";
    int i;
    for (i = 0; i < 8; i++) buf[i] = k_digit[(v >> (28 - 4 * i)) & 15u];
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

/* --- the console page --- */
void draw_pad_ids(void)
{   /* each port's first device: its raw ID (SMPC manual table 3.10), its extension size and SGL's count */
    char line[48], digits[12];
    int port;
    strcpy(line, "PAD ID");
    for (port = 0; port < 2; port++) {
        const PerDigital *pad = &Smpc_Peripheral[port ? 15 : 0];   /* SGL keeps 15 entries a port */
        uint8_t count = port ? Per_Connect2 : Per_Connect1;
        strcat(line, port ? " P2 " : " P1 ");
        if (!count) { strcat(line, "-- NONE"); continue; }         /* "N0" reads as "NO" on a TV */
        strcat(line, hex8(digits, pad->id) + 6);
        strcat(line, " X");
        strcat(line, hex8(digits, pad->ext) + 6);
        diag_add(line, " N", (int)count);
    }
    om_text_put(0, s_pad_row, line, 40);
}

static int put_firmware(int y)
{
    char line[LINE_CAP], firmware[32], digits[12];
    uint32_t boot;
    int rc = s_get_fw_version(firmware, sizeof firmware), boot_rc = s_get_bootloader_version(&boot);
    strcpy(line, "FW ");
    strcat(line, rc < 0 ? "n/a" : firmware);
    strcat(line, " ");
    strcat(line, om_fw_word(om_fw_status()));
    diag_add(line, " (MIN ", OM_FW_MIN_TESTED);
    strcat(line, ")");
    y = diag_put(y, line);
    strcpy(line, "BL ");
    strcat(line, boot_rc < 0 ? "n/a" : hex8(digits, boot));
    return diag_put(y, line);
}

static int put_region(int y, uint8_t area)
{
    char line[LINE_CAP];
    line[0] = 0;
    diag_add(line, "AREA=", area);
    strcat(line, " TV ");
    strcat(line, om_tv_is_pal() ? "PAL" : "NTSC");
    strcat(line, " (");
    strcat(line, area_name(area));
    strcat(line, ")");
    return diag_put(y, line);
}

static int put_bios(int y)
{   /* the CRC is the ground truth, the name a convenience */
    const om_bios_id *bios = om_bios_lookup(g_bios_crc);
    char line[LINE_CAP], digits[12];
    strcpy(line, "BIOS ");
    strcat(line, hex8(digits, g_bios_crc));
    diag_add(line, " ", (int)(g_bios_us / 1000u));
    strcat(line, "MS ");
    strcat(line, bios ? bios->name : "?");
    return diag_put(y, line);
}

static int put_read_rate(int y, const sd_rate *rate)
{
    char line[LINE_CAP];
    uint32_t ms = rate->us / 1000u;                     /* not bytes * 1000: that can overflow */
    strcpy(line, rate->fake ? "SD READ 1.5 S" FAKE_WORD " " : "SD READ 1.5 S ");
    strcat(line, rate->path);
    y = diag_put(y, line);
    if (rate->rc < 0) om_msg_rc(line, FAIL_COLS, "  FAIL: ", om_strerror(rate->rc), rate->rc);
    else {
        line[0] = 0;
        diag_add(line, "  ", (int)rate->bytes);
        diag_add(line, " B ", (int)ms);
        diag_add(line, " MS = ", (int)(ms ? rate->bytes / ms : 0u));
        strcat(line, " KB/S");
    }
    return diag_put(y, line);
}

static int put_write_check(int y, int rc)
{   /* without its path: with it the verdict falls off the screen */
    char line[LINE_CAP];
    if (rc == 0) strcpy(line, "SD WRITE+READ 4KB: OK" FAKE_WORD);
    else om_msg_rc(line, FAIL_COLS, "SD WRITE+READ 4KB: FAIL: ", om_strerror(rc), rc);
    return diag_put(y, line);
}

void draw_console_page(uint8_t area, const sd_rate *rate, int write_rc)
{
    int y;
    om_text_clear();
    diag_banner(0);
    y = diag_put(3, OM_BUILD_STRING);
    y = put_firmware(y);
    y = put_region(y, area);
    y = put_bios(y);
    y = put_read_rate(y + 1, rate);
    y = put_write_check(y + 1, write_rc);
    s_pad_row = y + 1;
    draw_pad_ids();
}

/* --- the timing page --- */
static int put_last_loading(int y)
{   /* the loading screen's film, the last run since the start (views/diag.c om_diag_record_load) */
    const om_diag_load *load = &g_om_diag_load;
    char line[LINE_CAP] = "";
    if (!load->have) return diag_put(y, "  NO LAUNCH YET THIS SESSION");
    diag_add(line, "  LATE ", (int)load->bg_late);
    strcat(line, " VBL DMA TO ");
    strcat(line, load->bg_rc == OM_LBG_E_DMA ? "YES" : "no");
    y = diag_put(y, line);
    line[0] = 0;
    diag_add(line, "  FRAMES ", (int)load->bg_frames);
    diag_add(line, " WRAPS ", (int)load->bg_wraps);
    diag_add(line, " RC ", load->bg_rc);
    return diag_put(y, line);
}

static int put_boot_steps(int y, const om_boot_timing *timing, int ms)
{
    char line[LINE_CAP];
    uint32_t step;
    strcpy(line, ms ? "MS " : "VBL");
    for (step = 0; step < OM_BT_N; step++) {
        if (!(timing->done & (1u << step))) strcat(line, " -");
        else diag_add(line, " ", (int)(ms ? (timing->us[step] + 500u) / 1000u : timing->vbl[step]));
    }
    return diag_put(y, line);
}

static int put_boot(int y)
{
    const om_boot_timing *timing = om_boot_timing_get();
    char line[LINE_CAP];
    y = diag_put(y, "BOOT: MODE LIB BG CFG SORT RAS");  /* boottime.h's six, in order */
    y = put_boot_steps(y, timing, 0);
    y = put_boot_steps(y, timing, 1);
    strcpy(line, "TOTAL ");
    if (timing->done & (1u << OM_BT_RASTER)) diag_add(line, "", (int)timing->total_vbl);
    else strcat(line, "-");
    strcat(line, timing->ui_shown ? " VBL UI" : " VBL FAST");
    diag_add(line, " SOUND ", (int)om_audio_boot_vblanks());
    strcat(line, " VBL");
    return diag_put(y, line);
}

static int put_missed_frames(int y)
{
    char line[LINE_CAP] = "", tag[3] = " =";
    uint32_t total, worst;
    om_frames_missed(&total, &tag[0], &worst);
    diag_add(line, "MISSES ", (int)total);
    strcat(line, " VBL (WORST ");
    diag_add(line, tag, (int)worst);
    strcat(line, ")");
    return diag_put(y, line);
}

static int put_memory(int y, uint32_t hw_end)
{
    char line[LINE_CAP] = "";
    diag_add(line, "FREE HWRAM ", (int)(HWRAM_END - hw_end));
    strcat(line, " B");
    y = diag_put(y, line);
    line[0] = 0;
    diag_add(line, "UI POOL ", (int)om_ut_pool_used());
    diag_add(line, "/", (int)(OM_VRAM_UI_END - OM_VRAM_UI));
    diag_add(line, " B ART ", om_art_cache_slots());
    y = diag_put(y, line);
    line[0] = 0;
    diag_add(line, "VDP1 CMDS ", (int)om_v1_count());
    diag_add(line, "/F DROPPED ", (int)om_v1_dropped());
    y = diag_put(y, line);
    return diag_put(y, scsp_check() ? "SCSP RAM @0x40000: OK" : "SCSP RAM @0x40000: FAIL");
}

static int put_flicker(int y)
{   /* vdp2theme.h om_v2_stat */
    const om_v2_stat *stat = om_v2_hwstat();
    char line[LINE_CAP] = "";
    y = diag_put(y, "NBG2/VDP1 SINCE MENU START:");
    diag_add(line, "VBL ", (int)stat->vbl);
    diag_add(line, " LATE IN ", (int)stat->late_in);
    diag_add(line, " OUT ", (int)stat->late_out);
    y = diag_put(y, line);
    line[0] = 0;
    diag_add(line, "MAXW ", (int)stat->max_w);
    diag_add(line, " CPUFL ", (int)stat->cpu_flush);
    diag_add(line, " DIRECT ", (int)stat->direct);
    y = diag_put(y, line);
    line[0] = 0;
    diag_add(line, "CARRY ", (int)stat->carry);
    diag_add(line, " RUN ", (int)stat->carry_run);
    y = diag_put(y, line);
    line[0] = 0;
    diag_add(line, "VDP1 OVER ", (int)stat->v1_over);
    return diag_put(y, line);
}

void draw_timing_page(uint32_t hw_end)
{
    char line[LINE_CAP] = "";
    int y;
    om_text_clear();
    diag_banner(1);
    om_text_put(0, 2, "LOADING BG, LAST RUN:", 40);
    y = put_last_loading(3);
    y = put_boot(y);
    y = put_missed_frames(y);
    y = put_memory(y, hw_end);
    y = put_flicker(y);
    diag_add(line, "TXT CUT ", (int)(om_text_cut_count() - s_cut_before));   /* 0: every line fits the Safe area */
    diag_put(y + 1, line);
}

/* --- the boot page --- */
static uint32_t logo_vram_crc(void)
{   /* the 152 x 101 words there now: the start-up's upload, or the saver's */
    volatile const uint16_t *vram = (volatile const uint16_t *)(OM_CT(OM_VDP1_VRAM) + OM_VRAM_BOOTANIM);
    uint32_t i, crc = 0;
    for (i = 0; i < 152u * 101u; i++) {
        uint16_t w = vram[i];
        uint8_t bytes[2] = { (uint8_t)(w >> 8), (uint8_t)w };
        crc = om_crc32(crc, bytes, 2);
    }
    return crc;
}

static void put_big_logo(int y)
{
    char line[41] = "", digits[12];
    const uint8_t *logo;
    uint32_t logo_len;
    diag_add(line, "BIGLOGO rc ", om_istl_logo(&logo, &logo_len));
    strcat(line, " VRAM ");
    strcat(line, hex8(digits, logo_vram_crc()));
    diag_put(y, line);
}

void draw_boot_page(void)
{
    char line[41];
    int y = 4, k;
    om_text_clear();
    diag_banner(2);
    om_text_put(0, 3, "BOOT ANIMATION (13b, g_bootplay):", 40);
    for (k = 1; k <= 3; k++) {
        om_bootplay_line(line, k);
        y = diag_put(y, line);
    }
    if (g_bootplay.rc) {
        om_bootplay_line(line, 0);
        y = diag_put(y, line);
    }
    om_bootplay_line(line, 4);                          /* a restart's or a re-sync's detail */
    if (line[0]) y = diag_put(y, line);
    put_big_logo(y + 1);
}
