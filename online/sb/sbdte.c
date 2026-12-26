/* sbdte.c - see sbdte.h. */
#include <saturn_io/net.h>
#include <saturn_io/uart.h>
#include "nlc.h"
#include "sbc.h"
#include "sbdte.h"

#define RATE_SECS 3u                        /* AT at a new speed, unanswered: back to 14400 */

static char s_ati[LINK_ATI_MAX + 1];

uint8_t dte_held(dte_t *d)
{
    saturn_io_detect_t f;
    uint8_t held = 0;
    saturn_io_detect_begin(&f, 0, 0, 0);
    if (saturn_io_detect_step(&f, 0) == SATURN_IO_DETECT_PRESENT) {
        saturn_uart16550_t u = { .base = f.addr.base, .stride = f.addr.stride, .retail_quirk = 1 };
        held = link_held(&u);
    }
    d->src = held ? LINK_LATCH : LINK_DEFAULT;
    d->tries = 0;
    d->pre = 0;
    return d->div = held ? held : LINK_MODEM;
}

static void redivide(dte_t *d, uint8_t div)
{
    d->div = div;
    link_redivide(saturn_io_get_uart(), div);
}

bool dte_reattach(dte_t *d, int (*hello)(void))
{
    for (d->tries = 1; ; d->tries++) {
        sbc_reattach_marker();
        int r = hello();
        if (r > 0) return true;
        if (r < 0 || d->tries == 2) return false;
        if (d->div != LINK_14400) redivide(d, LINK_14400);
    }
}

void dte_drop(dte_t *d, void (*hang_up)(void))
{
    if (saturn_io_modem_dcd() == 1) hang_up();
    if (saturn_io_modem_dcd() == 1) {
        redivide(d, link_other(d->div));
        hang_up();
    }
}

bool dte_dial(dte_t *d, bool (*open)(uint8_t div))
{
    char text[96], *l = text;
    uint32_t from = g_frames;
    d->div = LINK_MODEM;
    d->src = LINK_DEFAULT;
    d->tries = 0;
    s_ati[0] = '\0';
    if (!open(d->div)) return false;
    (void)nlc_modem_reset(0);
    (void)nlc_cmd_text("ATI0", 0, 0, text, sizeof(text));
    while (*l) {
        char *e = l;
        while (*e && *e != '\n') e++;
        bool more = *e != '\0';
        *e = '\0';
        if (link_ati_keep(s_ati, l) || !more) break;
        l = e + 1;
    }
    uint8_t div = link_of_modem(s_ati);
    if (div) d->src = LINK_ATI;
    if (d->slow && div == LINK_28800) {
        div = LINK_14400;
        d->src = LINK_SLOWED;
    }
    if (div && div != d->div) {
        if (!open(div)) return false;
        d->div = div;
        uint32_t end = g_frames + RATE_SECS * g_fps;
        bool ok;
        while (!(ok = nlc_cmd("AT", 0, 0) == NLC_OK) && before(end)) {}
        if (!ok) {
            if (!open(LINK_MODEM)) return false;
            d->div = LINK_MODEM;
            d->src = LINK_DEFAULT;
        }
    }
    d->pre = (uint16_t)(g_frames - from);
    return true;
}

void dte_report(const dte_t *d)
{
    char line[LINK_LINE_MAX];
    saturn_io_write_raw((const uint8_t*)line, link_line(line, d->div, d->src, d->tries, d->pre));
}

void dte_dialled(dte_t *d, bool answered)
{
    char line[LINK_LINE_MAX];
    if (!answered) {
        d->slow |= d->div == LINK_28800;
        return;
    }
    dte_report(d);
    saturn_io_write_raw((const uint8_t*)line, link_ati_line(line, s_ati));
}
