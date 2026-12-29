/* menu/host-tests/test_uitext.c -- a text's texture never changes its width while VDP1 may still draw it: a frame that comes
 * late has the last list drawn once more (uitext.c). BSD-3-Clause. */
#include <sys/mman.h>
#include "th.h"
#include "uitext.h"
#include "v1.h"

static uint32_t s_list, s_shown;
static int s_written, s_drawn;
uint32_t om_v1_list(void) { return s_list; }
uint32_t om_v1_shown(void) { return s_shown; }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t n) { (void)off; (void)src; (void)n; s_written++; }
void om_v1_write(uint32_t off, const uint16_t *src, uint32_t n) { (void)off; (void)src; (void)n; }
void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{ (void)x; (void)y; (void)tex; (void)w; (void)h; (void)lut; (void)pmod; (void)z; s_drawn++; }
void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod, int z)
{ (void)x0; (void)y0; (void)x1; (void)y1; (void)tex; (void)w; (void)h; (void)lut; (void)gour; (void)pmod; (void)z; }
void om_v1_clip(int x0, int y0, int x1, int y1, int z) { (void)x0; (void)y0; (void)x1; (void)y1; (void)z; }

static void next_frame(void)
{
    s_shown = s_list++;
    s_written = s_drawn = 0;
    om_ut_budget_us(1 << 30);
}

/* one frame that shows text in t: 1 = its texture was written, 2 = it was drawn, 3 = both */
static int frame_in_box(om_ut *t, const char *text, int clipw)
{
    next_frame();
    (void)om_ut_text(t, OM_FACE_SMALL, text, clipw);
    om_ut_colors(t, 0xFFFF, 0x8000, 256);
    om_ut_draw(t, 0, 0, 0, 0);
    return s_written | s_drawn << 1;
}
static int frame(om_ut *t, const char *text) { return frame_in_box(t, text, 0); }

static void a_narrow_slot(void)
{   /* it only grows while it is on screen: a counter that changes in every frame waits when it gets a digit more */
    static om_ut t;
    char count[16];
    int i, waited = 0;
    CHECK_INT(om_ut_alloc(&t, 64, 12), 0);
    for (i = 1; i < 1025; i++) {
        snprintf(count, sizeof count, "%d KB", i);
        waited += frame(&t, count) != 3;
    }
    CHECK(waited <= 3);
    CHECK_INT(frame(&t, "On"), 3);
    CHECK_INT(frame(&t, "On"), 2);
}

static void a_wide_slot(void)
{
    static om_ut t;
    CHECK_INT(om_ut_alloc(&t, 304, 12), 0);
    CHECK_INT(frame(&t, "Working"), 3);
    CHECK_INT(frame(&t, "Saving"), 3);                  /* a little shorter: in the width it has */
    CHECK_INT(frame(&t, "Working - keep the power on"), 0);   /* wider: left out once, so no list has it any more */
    CHECK_INT(frame(&t, "Working - keep the power on"), 3);
    CHECK_INT(frame(&t, "OK"), 0);                      /* much shorter */
    CHECK_INT(frame(&t, "Working - keep the power on"), 2);   /* changed back: the texture is still right */
}

static void the_same_text_in_another_box(void)
{   /* a row the cursor comes to: its name is cut or scrolls there, but one that fits looks the same */
    static om_ut t;
    CHECK_INT(om_ut_alloc(&t, 200, 12), 0);
    CHECK_INT(frame_in_box(&t, "Sega Rally", 100), 3);
    CHECK_INT(frame_in_box(&t, "Sega Rally", -100), 2);
    CHECK_INT(frame_in_box(&t, "Sega Rally", 90), 2);
    CHECK_INT(frame_in_box(&t, "Sega Rally", 20), 3);   /* cut now */
    CHECK_INT(frame_in_box(&t, "Sega Rally", 100), 3);  /* and whole again */
}

static void written_before_the_list_begins(void)
{   /* the menu's rows: the frame that showed the old text is over, so one frame without it is enough */
    static om_ut t;
    CHECK_INT(om_ut_alloc(&t, 304, 12), 0);
    CHECK_INT(frame(&t, "Panzer"), 3);
    s_shown = s_list;                                   /* om_v1_synched */
    CHECK_INT(om_ut_text(&t, OM_FACE_SMALL, "Panzer Dragoon Saga (Disc 1)", 0), -1);
    s_list++;
    s_drawn = 0;
    om_ut_draw(&t, 0, 0, 0, 0);
    CHECK_INT(s_drawn, 0);
    s_shown = s_list;
    CHECK_INT(om_ut_text(&t, OM_FACE_SMALL, "Panzer Dragoon Saga (Disc 1)", 0), 1);
}

static void a_refused_text_nobody_asks_for_again(void)
{   /* a row's slot asked for the row twelve below, which is then not wanted: it still has its own name */
    static om_ut t;
    CHECK_INT(om_ut_alloc(&t, 304, 12), 0);
    CHECK_INT(frame(&t, "Panzer"), 3);
    s_shown = s_list;
    CHECK_INT(om_ut_text(&t, OM_FACE_SMALL, "Panzer Dragoon Saga (Disc 1)", 0), -1);
    next_frame();
    next_frame();
    om_ut_draw(&t, 0, 0, 0, 0);
    CHECK_INT(s_drawn, 1);
}

static void the_double_slot_comes_back(void)
{   /* there and back while the frame had no time for the text between: the first one's texture still holds it */
    static om_ut2 d;
    static om_ut other;
    CHECK_INT(om_ut_alloc(&other, 64, 12), 0);
    CHECK_INT(om_ut2_alloc(&d, 64, 12), 0);
    next_frame(); CHECK_INT(om_ut2_text(&d, OM_FACE_SMALL, "One", 0), 1); om_ut_draw(om_ut2_front(&d), 0, 0, 0, 0);
    next_frame(); CHECK_INT(om_ut2_text(&d, OM_FACE_SMALL, "Two", 0), 1); om_ut_draw(om_ut2_front(&d), 0, 0, 0, 0);
    next_frame();
    om_ut_budget_us(1);
    CHECK_INT(om_ut_text(&other, OM_FACE_SMALL, "Other", 0), 1);
    CHECK_INT(om_ut2_text(&d, OM_FACE_SMALL, "Three", 0), -1); om_ut_draw(om_ut2_front(&d), 0, 0, 0, 0);
    next_frame(); CHECK_INT(om_ut2_text(&d, OM_FACE_SMALL, "One", 0), 1);
    s_drawn = 0;
    om_ut_draw(om_ut2_front(&d), 0, 0, 0, 0);
    CHECK_INT(s_drawn, 1);
}

static void a_list_that_scrolls(void)
{   /* four rows shown, five slots: every row is there in every frame */
    static om_ut slots[5];
    static const char *const name[] = { "Anna", "Bruno", "Carla", "Dino", "Emma", "Fritz", "Gina", "Hugo" };
    int i, row, top;
    for (i = 0; i < 5; i++) CHECK_INT(om_ut_alloc(&slots[i], 64, 12), 0);
    for (i = 0; i < 40; i++) {
        top = i / 2 % 8;
        next_frame();
        for (row = 0; row < 4; row++) {
            const char *text = name[(top + row) % 8];
            om_ut *slot = om_ut_pick(slots, 5, OM_FACE_SMALL, text, 0, 0);
            CHECK(om_ut_text(slot, OM_FACE_SMALL, text, 0) >= 0);
            om_ut_draw(slot, 0, 0, 0, 0);
        }
        CHECK_INT(s_drawn, 4);
        CHECK(s_written <= (i == 0 ? 4 : 1));
    }
    next_frame();                                       /* the same text twice: a slot each */
    CHECK(om_ut_pick(slots, 5, OM_FACE_SMALL, "Anna", 0, 0) != om_ut_pick(slots, 5, OM_FACE_SMALL, "Anna", 0, 0));
}

int main(void)
{
    /* the free-running timer's registers, 0xFFFFFE12-0xFFFFFE16 */
    CHECK(mmap((void *)(uintptr_t)0xFFFFF000u, 0x1000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0)
          != MAP_FAILED);
    a_narrow_slot();
    a_wide_slot();
    the_same_text_in_another_box();
    written_before_the_list_begins();
    a_refused_text_nobody_asks_for_again();
    the_double_slot_comes_back();
    a_list_that_scrolls();
    return th_done("test_uitext");
}
