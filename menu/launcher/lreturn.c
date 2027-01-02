/* menu/launcher/lreturn.c -- see lreturn.h. Places and colors are the start-up's (menu/src/istlgeom.h, theme.c's
 * "saturn"), so the menu's own scene comes up where this one stood. BSD-3-Clause. */
#include <string.h>
#include "istlgeom.h"
#include "lgfx.h"
#include "lorb.h"
#include "lorbpage.h"
#include "lreturn.h"
#include "onboot.h"
#include "sdwrite.h"
#include "vdp2txt.h"

#define REG(o)      (*(volatile uint16_t *)(0x25F80000u + (o)))
#define VRAM16      ((volatile uint16_t *)0x25E00000u)
#define SKY_TABLE   0x38000u                            /* after the bitmap: the back screen's color, a word a line; the
                                                         * menu draws its own in B0 while this picture stands (backhold.c) */
#define H           224
#define LINE_BASE   (OM_ISTL_CNT_MID - 4)
#define NOTICE_BASE 196
#define NOTICE_LH   13
#define SKY_TOP     RGB(0x1C3C8C)
#define SKY_BOTTOM  RGB(0x0A1438)
#define RGB(rgb)    ((uint16_t)(0x8000u | (((rgb) >> 3 & 31u) << 10) | (((rgb) >> 11 & 31u) << 5) | ((rgb) >> 19 & 31u)))

uint8_t om_rt_on, om_rt_back;
char om_rt_home[OM_BACK_LINE + 1u] = OM_RT_RETURNING;
static uint8_t s_stands;
static struct { const char *line; int bar_end; } s;

/* the start-up's gradient, its steps mixed line by line */
static uint16_t sky(int y)
{
    static const uint8_t order[4] = { 0, 8, 4, 12 };
    uint16_t c = 0;
    int k;
    if (y > H - 1) y = H - 1;
    for (k = 0; k < 15; k += 5) {
        int top = (SKY_TOP >> k) & 31, bottom = (SKY_BOTTOM >> k) & 31;
        int sixteenths = (top * 16 * (H - 1 - y) + bottom * 16 * y) / (H - 1);
        c |= (uint16_t)(((sixteenths >> 4) + ((sixteenths & 15) > order[y & 3])) << k);
    }
    return (uint16_t)(0x8000u | c);
}
static uint16_t sky_behind(void *ctx, int x, int y) { (void)ctx; (void)x; return sky(y); }

static void fill(int x0, int y0, int x1, int y1, uint16_t c)
{
    int x, y;
    for (y = y0; y <= y1; y++)
        for (x = x0; x <= x1; x++) VRAM16[y * 512 + x] = c;
}

static void show_bitmap(void)
{   /* NBG0 as a 512 x 256 RGB bitmap over the back screen; om_txt_init left every other register at 0 */
    int y;
    for (y = 0; y < 256; y++) VRAM16[SKY_TABLE / 2u + (uint32_t)y] = sky(y);
    REG(0x00E) = 0x1300;                                /* RAMCTL: banks partitioned */
    REG(0x010) = REG(0x014) = 0x4444;                   /* A0, A1: NBG0 bitmap x4, CPU */
    REG(0x012) = REG(0x016) = REG(0x018) = REG(0x01A) = REG(0x01C) = REG(0x01E) = 0xEEEE;
    REG(0x028) = 0x0032;                                /* CHCTLA */
    REG(0x0AC) = (uint16_t)(0x8000u | (SKY_TABLE / 2u) >> 16);      /* BKTAU, BKTAL: a color a line */
    REG(0x0AE) = (uint16_t)((SKY_TABLE / 2u) & 0xFFFFu);
}

void om_rt_start(void)
{
    om_txt_init();
    om_txt_display(0);
    memset(&s, 0, sizeof s);
    om_orb_clear(0, 0, 319, H - 1);
    if (om_orbp_planet(sky_behind) == 0) om_orb_planet(sky(OM_ISTL_CY));
    show_bitmap();
    om_rt_on = om_lg_used = s_stands = 1;
    om_txt_display(1);
}

void om_rt_stop(void) { om_rt_on = 0; }
int om_rt_stands(void) { return s_stands && om_lg_used; }

void om_rt_find_home(void)
{
    static uint32_t buf[65];                            /* om_sdw_read_head wants 260 B */
    const char *text = (const char *)buf;
    uint32_t n = 0, i;
    om_rt_back = OM_BACK_LIST;
    if (!om_sdw_read_head("/aether/ONLINE.INI", (uint8_t *)buf, sizeof buf, &n) && n >= 26 && text[25] == '1') {
        om_rt_back = OM_BACK_ROOM;
        strcpy(om_rt_home, "Back to your room");
        if (!om_sdw_read_head(OM_BACK_PATH, (uint8_t *)buf, sizeof buf, &n) && n && n <= OM_BACK_LINE) {
            for (i = 0; i < n && text[i] >= ' '; i++) om_rt_home[i] = text[i];
            om_rt_home[i] = 0;
        }
    }
    om_rt_line(om_rt_home);
}

static void text(const char *line, int base, uint32_t rgb)
{
    om_orb_text(om_face_get(OM_FACE_SMALL), 160 - OM_RT_W / 2, 159 + OM_RT_W / 2, base, line, RGB(rgb),
                OM_ORB_CENTER | OM_ORB_SOLID);
}

void om_rt_line(const char *line)
{
    if (!om_rt_on || (s.line && !strcmp(s.line, line))) return;
    s.line = line;
    text(line, LINE_BASE, 0xE8EEF8);
}

void om_rt_bar(uint32_t num, uint32_t den)
{
    uint16_t paper = sky(OM_ISTL_BAR_Y + 1);
    int end = !den ? 0 : OM_ISTL_BAR_X0 + (int)((OM_ISTL_BAR_X1 - OM_ISTL_BAR_X0) * (num < den ? num : den) / den);
    if (!om_rt_on || end == s.bar_end) return;
    if (!end || end < s.bar_end) fill(OM_ISTL_BAR_X0, OM_ISTL_BAR_Y, OM_ISTL_BAR_X1, OM_ISTL_BAR_Y + 2, 0);
    if (end && (!s.bar_end || end < s.bar_end))
        fill(OM_ISTL_BAR_X0, OM_ISTL_BAR_Y, OM_ISTL_BAR_X1, OM_ISTL_BAR_Y + 2, (uint16_t)(0x8000u | (paper + 0x1084u)));
    if (end > OM_ISTL_BAR_X0) fill(OM_ISTL_BAR_X0, OM_ISTL_BAR_Y, end, OM_ISTL_BAR_Y + 2, RGB(0x409CFFu));
    s.bar_end = end;
}

void om_rt_notice(const char *line, const char *more)
{
    if (!om_rt_on) return;
    text(line, NOTICE_BASE, 0xFFA08C);
    text(more ? more : "", NOTICE_BASE + NOTICE_LH, 0xFFA08C);
}
