/* menu/pop/pdiag.c -- the hidden diagnostics screen (menu/views/diag.h), and DIAG.BIN's header. Nothing in .data: a
 * write there changes the image's CRC, and the next popup reloads. BSD-3-Clause. */
#include "pdiag.h"
#include "sgl.h"
#include "om_fmt.h"
#include "pad.h"
#include "popabi.h"
#include "safearea.h"
#include "text.h"

void om_pdiag(const om_pop_diag_req *req)
{
    uint8_t area = req->area;
    uint32_t work_cap = req->work_cap;
    uint8_t *scratch = (uint8_t *)req->work;
    sd_rate rate;
    int write_rc;
    int page = 0;

    /* measured before the screen is drawn, so nothing changes under the reader; every call is bounded in time */
    bios_measure();
    if (work_cap >= 4u * DIAG_CHUNK) {            /* 2 KB scratch + 4 KB (sd_write_check); page 4 needs 8 KB */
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
    diag_pages_begin();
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
                int to = (pressed & PER_DGT_TR) ? (page < DIAG_LAST_PAGE ? page + 1 : DIAG_LAST_PAGE)
                    : (page > 0 ? page - 1 : 0);
                if (to != page) {
                    page = to;
                    if (page == 0) draw_console_page(area, &rate, write_rc);
                    else if (page == 1) draw_timing_page(req->hw_end);
                    else if (page == 2) draw_boot_page();
#ifdef OMSAT_SDTEST
                    else draw_stress_page();
#endif
                }
                continue;
            }
#ifdef OMSAT_SDTEST
            if (page == 3 && (pressed & PER_DGT_TA) && work_cap >= 4u * DIAG_CHUNK) {   /* A arms, A runs */
                if (g_stress_armed) stress_run(scratch);
                else g_stress_armed = 1;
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
