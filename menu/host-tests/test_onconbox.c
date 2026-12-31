/* menu/host-tests/test_onconbox.c -- a box over the connect screen (the adapter's update offered, under way, failed; a name taken): its
 * words stay out of the eye's own memory (istlscene.c), all of them are drawn, and the eye passes behind it. BSD-3-Clause. */
#include <string.h>
#include <sys/mman.h>
#include "omlayout.h"
#include "ondraw.h"
#include "th.h"
#include "../views/onpaint.c"

#define SCENE_FRONT 126                                 /* istlscene.c's nearest, Z_SCENE_TEXT with s_z_nearer */
static uint32_t s_list, s_shown;
static int s_in_scene, s_words, s_behind, s_box_seen, s_empty;
static uint8_t s_written[0x80000];

uint32_t om_v1_list(void) { return s_list; }
uint32_t om_v1_shown(void) { return s_shown; }
static void wrote(uint32_t off, uint32_t bytes)
{
    CHECK(off + bytes <= sizeof s_written);
    s_in_scene += off < CONNECT_SCENE_END && off + bytes > OM_VRAM_SAVER;
    memset(s_written + off, 1, bytes);
}
void om_v1_write(uint32_t off, const uint16_t *src, uint32_t n) { (void)src; wrote(off, n * 2u); }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t bytes) { (void)src; wrote(off, bytes); }

void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{
    (void)x; (void)w; (void)pmod;
    if (h > 11) s_words++;                              /* a badge has 11 rows */
    if (y >= 57 && y < 140 && z >= SCENE_FRONT) s_behind++;
    s_empty += !s_written[tex] || !s_written[lut];
}
void om_v1_quad(int x0, int y0, int x1, int y1, uint16_t colour, uint32_t gour, uint16_t pmod, int z)
{
    (void)x1; (void)y1; (void)colour; (void)gour; (void)pmod;
    if (x0 < 50 || y0 < 57 || y0 > 140) return;         /* the box's own, not the body, the chip or the bar */
    s_box_seen++;
    if (z >= SCENE_FRONT) s_behind++;
}

static om_onui ui;
static om_odlobby lobby;
static om_style style;

static void box(const char *what, int kind, const char *title, const char *line, int words)
{   /* words: the texts to be seen, the chip's and "Getting you online" among them */
    static uint32_t at = 5000;
    int i;
    ui.dl = (uint8_t)kind; ui.dl_title = title; ui.dl_line = line;
    ui.upd_bar = kind == OM_DL_UPDATING && !*line ? 41 : 0;
    s_in_scene = s_behind = 0;
    for (i = 0; i < 4; i++) {
        s_words = s_box_seen = s_empty = 0;
        s_shown = s_list++;
        om_ut_budget_us(1 << 30);
        om_ondraw(&ui, &lobby, &style, 256, at++);
    }
    printf("%s: in the eye %d, behind it %d, words %d\n", what, s_in_scene, s_behind, s_words);
    CHECK_INT(s_in_scene, 0);
    CHECK_INT(s_behind, 0);
    CHECK_INT(s_words, words);
    CHECK_INT(s_empty, 0);
    CHECK((s_box_seen > 0) == (kind != OM_DL_NONE));
}

int main(void)
{
    CHECK(mmap((void *)(uintptr_t)0xFFFFF000u, 0x1000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0)
          != MAP_FAILED);                               /* the free-running timer's registers */
    style.txt = 0xFFFF; style.acc = 0x83E0; style.acc2 = 0xFC00; style.dim = 0xA108; style.row = 0xBDEF;
    strcpy(ui.me, "MMMMMMMMMMMM");
    ui.sc = OM_SC_CONNECT;
    ui.sess.st = OM_SS_CONNECTING;
    box("no box", OM_DL_NONE, "", "", 2);
    box("offered", OM_DL_UPDATE, "Adapter update 0.1.1 is ready.", "Update now", 5);
    box("loaded already", OM_DL_UPDATE, "Adapter update 10.10.10 is ready.", "Restart now", 5);
    box("under way", OM_DL_UPDATING, "Updating the adapter.", "Don't switch off.", 4);
    box("restarting", OM_DL_UPDATING, "Restarting the adapter", "", 3);
    box("failed", OM_DL_UPDATING, "The update didn't work.", "Going online with the current version.", 4);
    box("a name taken", OM_DL_NAME_TAKEN, "", "", 4);
    box("closed", OM_DL_NONE, "", "", 2);
    return th_done("test_onconbox");
}
