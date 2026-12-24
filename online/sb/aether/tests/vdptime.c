/* vdptime.c - see vdptime.h. screen.c and the library's command writer are compiled with -fsanitize=thread and linked with
 * the hooks below in place of its runtime: each store calls one first. */

#include <string.h>

#include "vdptime.h"

vt_t vt;
static saturn_vdp1_host_t* s_v;
static int64_t s_now, s_draw_end;
static uint8_t s_read[SATURN_VDP1_HW_VRAM_BYTES / 2u];        /* what the live list reads */
static uint8_t s_drawing[SATURN_VDP1_HW_VRAM_BYTES / 2u];     /* what the list drawn since the frame change reads */
static uint64_t s_pic, s_back, s_front;
static int s_stale, s_in_page, s_turned;
static int64_t s_word = -1;                                   /* the last store into the live list, and what was there */
static uint16_t s_word_was;

int vt_list(const uint16_t* vram, saturn_vdp1_host_t* out, uint8_t* read)
{
    uint32_t at = 0, n = 0, steps = 0;
    memcpy(out->vram, vram, sizeof(out->vram));
    out->unsupported = 0;
    if (read) memset(read, 0, SATURN_VDP1_HW_VRAM_BYTES / 2u);
    while (steps++ < 2048u) {
        const uint16_t* d = vram + at * 16u;
        int jump = (d[0] >> 12) & 3;
        if (read) read[at * 16u] = 1;
        if (d[0] & 0x8000u) { out->vram[n * 16u] = 0x8000u; return 1; }
        if (read) memset(read + at * 16u, 1, 16);
        if (!(d[0] & 0x4000u)) {
            memcpy(out->vram + n * 16u, d, 32);
            out->vram[n++ * 16u] &= 0x0FFFu;
            if ((d[0] & 15u) == 0 && read) memset(read + (d[3] * 4u) % (SATURN_VDP1_HW_VRAM_BYTES / 2u), 1, 16);
        }
        if (jump > 1) return 0;                      /* no calls here */
        at = jump ? d[1] / 4u : at + 1u;
        if (at >= SATURN_VDP1_HW_VRAM_BYTES / 32u) return 0;
    }
    return 0;
}

/* The picture of the memory as it stands, by its hash; a list without an end has none. */
static uint64_t picture(void)
{
    static saturn_vdp1_host_t flat;
    static uint16_t fb[320 * 224];
    uint64_t h = 1469598103934665603u;
    if (!s_stale) return s_pic;
    s_stale = 0;
    if (!vt_list(s_v->vram, &flat, s_read)) return s_pic = 1;
    saturn_vdp1_host_render(&flat, fb, 320, 224);
    for (int i = 0; i < 320 * 224; i++) h = (h ^ fb[i]) * 1099511628211u;
    for (const uint16_t* d = flat.vram; !(d[0] & 0x8000u); d += 16)      /* the renderer has no scaled sprites */
        for (int i = 0; (d[0] & 15u) == 1 && i < 16; i++) h = (h ^ d[i]) * 1099511628211u;
    return s_pic = h;
}

static int vblank(int64_t t) { return t % VT_FIELD >= 224 * VT_LINE; }

static void pass(int64_t ticks)
{
    for (int64_t end = s_now + ticks; s_now < end;) {
        int64_t field = s_now / VT_FIELD * VT_FIELD, change = field + vt.change_late, in = field + 224 * VT_LINE;
        int64_t next = s_now < change ? change : s_now < in ? in : change + VT_FIELD;
        if (next > end) { s_now = end; return; }
        s_now = next;
        if (next == in) { if (vt.shown) vt.shown(s_front); continue; }
        s_front = s_back;
        if (s_word >= 0) s_stale = 1;
        s_back = picture();
        memcpy(s_drawing, s_read, sizeof(s_drawing));
        s_draw_end = s_now + vt.draw_time;
        if (vt.drawn) vt.drawn(s_back);
        if (vt.shown) vt.shown(s_front);
    }
}

uint16_t vt_tvstat(void)
{
    static uint16_t flip;
    if (!s_v) return flip ^= 8u;
    pass(1);
    return vblank(s_now) ? 8u : 0u;
}

uint16_t vt_edsr(void)
{
    if (!s_v) return 2u;
    pass(1);
    return s_now >= s_draw_end ? 2u : 0u;
}

uint64_t vt_on_screen(void) { return s_front; }
uint64_t vt_drawn_last(void) { return s_back; }
int64_t vt_now(void) { return s_now; }
void vt_pass(int ticks) { pass(ticks); }

void vt_start(saturn_vdp1_host_t* v1)
{
    s_v = v1;
    s_stale = 1;
    s_front = s_back = picture();
    s_now = s_draw_end = 0;
    s_word = -1;
    memset(s_drawing, 0, sizeof(s_drawing));
}

/* The state after the store before this one. */
static void look(void)
{
    uint64_t p;
    if (s_word >= 0 && s_v->vram[s_word] != s_word_was) s_stale = 1;
    s_word = -1;
    if (!s_stale || vt.torn) return;
    p = picture();
    if (p == vt.now) return;
    if (s_turned++ || p == 1) vt.torn = 1;           /* it may change once, and vt_page_end() asks to what */
    vt.now = p;
}

static void store(void* a, unsigned bytes)
{
    uintptr_t at = (uintptr_t)a - (uintptr_t)(s_v ? s_v->vram : 0);
    uint32_t w = (uint32_t)(at / 2u);
    if (!s_v || at >= SATURN_VDP1_HW_VRAM_BYTES) return;
    if (!s_in_page) { s_stale = 1; return; }
    look();
    if (!vt.stores++) vt.first = s_now;
    vt.live_last = 0;
    for (uint32_t i = w; i < w + (bytes + 1u) / 2u; i++) {
        if (s_read[i]) { vt.live++; vt.live_last = 1; }
        if (vt.torn || (s_read[i] && bytes > 2)) s_stale = 1;
        else if (s_read[i]) { s_word = i; s_word_was = s_v->vram[i]; }
        if (s_drawing[i] && i >= 32u && (!vt.change_late || s_now < s_draw_end)) vt.left++;
        if (i >= 0x10000u / 2u && i < 0x7E000u / 2u) vt.strays++;
    }
    /* the store is made after this returns: a frame change in its time still finds the old word */
    pass(vt.store_cost);
}

void vt_page_begin(void)
{
    vt.was = vt.now = picture();
    vt.stores = vt.live = vt.live_last = vt.strays = vt.torn = vt.left = s_turned = 0;
    if (vt.was == 1) vt.torn = 1;
    vt.began = vt.first = s_now;
    s_in_page = 1;
}

void vt_page_end(void)
{
    look();
    s_in_page = 0;
    vt.ended = s_now;
    if (vt.torn) s_stale = 1;
    {
        uint64_t p = picture();
        if (p != vt.now && s_turned) vt.torn = 1;    /* what it turned to was not the page */
        vt.now = p;
    }
}

/* ---- the hooks ---- */

void __tsan_init(void);
void __tsan_init(void) {}
void __tsan_func_entry(void* p);
void __tsan_func_entry(void* p) { (void)p; }
void __tsan_func_exit(void);
void __tsan_func_exit(void) {}
#define HOOKS(n) \
    void __tsan_read##n(void* a); void __tsan_read##n(void* a) { (void)a; } \
    void __tsan_unaligned_read##n(void* a); void __tsan_unaligned_read##n(void* a) { (void)a; } \
    void __tsan_write##n(void* a); void __tsan_write##n(void* a) { store(a, n); } \
    void __tsan_unaligned_write##n(void* a); void __tsan_unaligned_write##n(void* a) { store(a, n); } \
    void __tsan_read_write##n(void* a); void __tsan_read_write##n(void* a) { store(a, n); } \
    void __tsan_unaligned_read_write##n(void* a); void __tsan_unaligned_read_write##n(void* a) { store(a, n); }
HOOKS(1) HOOKS(2) HOOKS(4) HOOKS(8) HOOKS(16)
void __tsan_read_range(void* a, unsigned long n);
void __tsan_read_range(void* a, unsigned long n) { (void)a; (void)n; }
void __tsan_write_range(void* a, unsigned long n);
void __tsan_write_range(void* a, unsigned long n) { store(a, (unsigned)n); }
void* __tsan_memset(void* a, int c, unsigned long n);
void* __tsan_memset(void* a, int c, unsigned long n) { store(a, (unsigned)n); return memset(a, c, n); }
void* __tsan_memcpy(void* a, const void* b, unsigned long n);
void* __tsan_memcpy(void* a, const void* b, unsigned long n) { store(a, (unsigned)n); return memcpy(a, b, n); }
void* __tsan_memmove(void* a, const void* b, unsigned long n);
void* __tsan_memmove(void* a, const void* b, unsigned long n) { store(a, (unsigned)n); return memmove(a, b, n); }
