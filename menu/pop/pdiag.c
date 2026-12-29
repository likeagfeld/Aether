/* menu/pop/pdiag.c -- the hidden diagnostics screen (menu/views/diag.h), and DIAG.BIN's header. Nothing in .data: a
 * write there changes the image's CRC, and the next popup reloads. BSD-3-Clause. */
#include "pdiag.h"
#include "sgl.h"
#include "om_fmt.h"
#include "pad.h"
#include "popabi.h"
#include "safearea.h"
#include "text.h"

#define OTHER_KEYS (PER_DGT_TA | PER_DGT_TB | PER_DGT_TC | PER_DGT_TX | PER_DGT_TY | PER_DGT_TZ | PER_DGT_ST | \
                    PER_DGT_KU | PER_DGT_KD | PER_DGT_KL | PER_DGT_KR)

typedef struct {
    const om_pop_diag_req *req;
    sd_rate rate;
    int write_rc, page;
} diag_screen;

static int work_fits(const om_pop_diag_req *req) { return req->work_cap >= 4u * DIAG_CHUNK; }

static void measure(diag_screen *screen)
{   /* before the screen is drawn: nothing changes under the reader */
    uint8_t *work = (uint8_t *)screen->req->work;
    bios_measure();
    if (work_fits(screen->req)) {
        sd_read_measure(&screen->rate, work);
        screen->write_rc = sd_write_check(work);
    } else {
        screen->rate = (sd_rate){ .rc = OM_E_FIELD, .path = "(scratch too small)" };
        screen->write_rc = OM_E_FIELD;
    }
}

static void draw_page(const diag_screen *screen)
{
    switch (screen->page) {
    case 0:  draw_console_page(screen->req->area, &screen->rate, screen->write_rc); break;
    case 1:  draw_timing_page(screen->req->hw_end); break;
    case 2:  draw_boot_page(); break;
#ifdef OMSAT_SDTEST
    default: draw_stress_page(); break;
#endif
    }
}

static void turn_page(diag_screen *screen, int next)
{
    int to = next ? screen->page + 1 : screen->page - 1;
    if (to < 0 || to > DIAG_LAST_PAGE) return;
    screen->page = to;
    draw_page(screen);
}

static int stress_key(const diag_screen *screen, Uint16 pressed)
{   /* the stress page: A arms, A runs; 1: it was that */
#ifdef OMSAT_SDTEST
    if (screen->page != 3 || !(pressed & PER_DGT_TA) || !work_fits(screen->req)) return 0;
    if (g_stress_armed) stress_run((uint8_t *)screen->req->work);
    else g_stress_armed = 1;
    draw_stress_page();
    om_pad_prime();
    return 1;
#else
    (void)screen;
    (void)pressed;
    return 0;
#endif
}

void om_pdiag(const om_pop_diag_req *req)
{
    diag_screen screen = { .req = req };
    int released = 0;
    Uint16 pressed = 0;
    measure(&screen);
    om_pad_prime();                                     /* the entry's L + R, still held, are no fresh press */
    diag_pages_begin();
    draw_page(&screen);
    while (!(pressed & OTHER_KEYS)) {
        slSynch();
        pressed = om_pad_poll();
        if (!(om_pad_held() & (PER_DGT_TL | PER_DGT_TR))) released = 1;   /* held on, they would auto-repeat */
        if (released && (pressed & (PER_DGT_TR | PER_DGT_TL))) {
            turn_page(&screen, (pressed & PER_DGT_TR) != 0);
            pressed = 0;
        } else if (stress_key(&screen, pressed)) pressed = 0;
        else if (screen.page == 0) draw_pad_ids();      /* live: a pad swapped shows at once */
    }
    om_text_set_inset(0);
}

/* DIAG.BIN's header: the diagnostics, the console setup run and the Aether Online popup */
extern char __pop_img_len[], __pop_bss_start[], __pop_bss_end[];
int om_psetup(const om_pop_setup_req *q);   /* psetup.c, linked into DIAG.BIN */
int om_pon_open(const om_pop_req *r, char *why, uint32_t why_cap);   /* pon.c, linked into DIAG.BIN */
uint32_t om_pon_key(uint16_t press, uint16_t rep);
void om_pon_draw(uint16_t vis, uint32_t frame);
void om_pon_close(void);
__attribute__((section(".pophdr"), used)) const om_pop_hdr om_pop_header = {
    OM_DIAG_MAGIC, OM_POP_VERSION, (uint32_t)__pop_img_len, (uint32_t)__pop_bss_start, (uint32_t)__pop_bss_end,
    om_pon_open, om_pon_key, om_pon_draw, om_pon_close, om_psetup, om_pdiag };
