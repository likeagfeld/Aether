/* menu/host-tests/test_uitext.c -- a text never changes its texture while VDP1 may still draw it: a frame that comes late
 * has the last list drawn once more (uitext.h). BSD-3-Clause. */
#include <sys/mman.h>
#include "th.h"
#include "uitext.h"
#include "v1.h"

static uint32_t s_lists;
static int s_written, s_drawn;
uint32_t om_v1_lists(void) { return s_lists; }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t n) { (void)off; (void)src; (void)n; s_written++; }
void om_v1_write(uint32_t off, const uint16_t *src, uint32_t n) { (void)off; (void)src; (void)n; }
void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{ (void)x; (void)y; (void)tex; (void)w; (void)h; (void)lut; (void)pmod; (void)z; s_drawn++; }
void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod, int z)
{ (void)x0; (void)y0; (void)x1; (void)y1; (void)tex; (void)w; (void)h; (void)lut; (void)gour; (void)pmod; (void)z; }
void om_v1_clip(int x0, int y0, int x1, int y1, int z) { (void)x0; (void)y0; (void)x1; (void)y1; (void)z; }

/* one frame that shows text in t: 1 = its texture was written, 2 = it was drawn, 3 = both */
static int frame(om_ut *t, const char *text)
{
    s_written = s_drawn = 0;
    s_lists++;
    om_ut_budget_us(1 << 30);
    (void)om_ut_text(t, OM_FACE_SMALL, text, 0);
    om_ut_colors(t, 0xFFFF, 0x8000, 256);
    om_ut_draw(t, 0, 0, 0, 0);
    return s_written | s_drawn << 1;
}

int main(void)
{
    static om_ut t;
    static const char *const cycled[] = { "Vol 1", "Vol 2", "Vol 3", "Vol 4" };
    int i;
    /* the free-running timer's registers, 0xFFFFFE12-0xFFFFFE16 */
    CHECK(mmap((void *)(uintptr_t)0xFFFFF000u, 0x1000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0)
          != MAP_FAILED);
    CHECK_INT(om_ut_alloc(&t, 64, 12), 0);
    CHECK_INT(frame(&t, "Vol 10"), 3);
    CHECK_INT(frame(&t, "Vol 10"), 2);
    CHECK_INT(frame(&t, "Vol 9"), 0);                   /* left out once, so no list has it any more */
    CHECK_INT(frame(&t, "Vol 9"), 3);
    CHECK_INT(frame(&t, "Vol 8"), 0);
    CHECK_INT(frame(&t, "Vol 9"), 2);                   /* changed back: the texture is still right */
    for (i = 0; i < 4; i++) {                           /* a new text every frame: written only when no list has it */
        int did = frame(&t, cycled[i]);
        CHECK(did == 0 || did == 3);
    }
    return th_done("test_uitext");
}
