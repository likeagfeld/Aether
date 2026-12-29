/* menu/app/bootline.c -- om_bootplay_line (bootplay.h): the boot animation's diagnostics lines. Only the diagnostics
 * screen calls it, so the real build links it into DIAG.BIN (sbuild POP_ARCHIVE_OK), not HWRAM. BSD-3-Clause. */
#include <stdint.h>
#include "bootanim.h"
#include "bootplay.h"
#include "text.h"

/* not inlined: om_bootplay_line calls these ~60 times */
__attribute__((noinline)) static uint32_t app(char *o, uint32_t i, const char *s)
{
    while (*s && i < 40u) o[i++] = *s++;
    return i;
}

__attribute__((noinline)) static uint32_t appn(char *o, uint32_t i, int v)
{
    char n[12];
    return app(o, i, om_itoa(n, v));
}

void om_bootplay_line(char out[41], int which)
{
    const om_bootplay_diag *d = &g_bootplay;
    uint32_t i = 0;
    if (which == 0) {
        om_bootplay_fail_line(out);
        return;
    }
    if (which == 1) {
        i = app(out, i, "INTRO ");
        i = appn(out, i, (int)d->shown);
        i = app(out, i, "/");
        i = appn(out, i, (int)d->frames);
        i = app(out, i, d->skipped ? " SKIP" : "");
        i = app(out, i, " CHANT F");
        i = appn(out, i, d->chant_frame == OM_BA_NONE ? -1 : (int)d->chant_frame);
        i = app(out, i, " V");
        i = appn(out, i, d->chant_vbl == OM_BA_NONE ? -1 : (int)d->chant_vbl);
        if (d->fallback_frame != OM_BA_NONE) {
            i = app(out, i, " 30FPS@");
            i = appn(out, i, (int)d->fallback_frame);
            i = app(out, i, d->fallback_reason == 2 ? "CPU" : "CD");
        }
        else i = app(out, i, " 60FPS");
    } else if (which == 2) {                                     /* microseconds: worst@frame/average */
        i = app(out, i, "DEC ");
        i = appn(out, i, (int)d->dec_worst_us);
        i = app(out, i, "@");
        i = appn(out, i, (int)d->dec_worst_frame);
        i = app(out, i, "/");
        i = appn(out, i, d->shown ? (int)(d->dec_sum_us / d->shown) : 0);
        i = app(out, i, " UP ");
        i = appn(out, i, (int)d->up_worst_us);
        i = app(out, i, "/");
        i = appn(out, i, d->shown ? (int)(d->up_sum_us / d->shown) : 0);
        i = app(out, i, " PUMP ");
        i = appn(out, i, (int)d->pump_worst_us);
    } else if (which == 3) {                                     /* KB/s; V-blank counts */
        i = app(out, i, "CD ");
        i = appn(out, i, d->read_vblanks ? (int)(d->bytes * 60u / 1024u / d->read_vblanks) : 0);
        i = app(out, i, " PK");
        i = appn(out, i, (int)(d->peak_window / 1024u));
        i = app(out, i, " PRE");
        i = appn(out, i, (int)d->preroll_vblanks);
        i = app(out, i, " MISS");
        i = appn(out, i, (int)d->missed_vblanks);
        i = app(out, i, " UND");
        i = appn(out, i, (int)d->underruns);
        i = app(out, i, " RST");
        i = appn(out, i, (int)d->restarts);
        i = app(out, i, d->crc_last > 0 ? " CRC OK" : d->crc_last < 0 ? " CRC BAD" : " CRC -");
    } else if (which == 4 && (d->restarts || d->dropped || d->resyncs || d->chant_late)) {
        static const char why[] = "-CTSI";                       /* OM_BS_WHY_*: count, take, stall, sector info */
        char c[2];
        c[0] = why[d->rst_why < 5u ? d->rst_why : 0]; c[1] = 0;
        if (d->restarts) {
            i = app(out, i, "RST ");
            i = app(out, i, c);
            i = appn(out, i, (int)d->rst_sector);
            i = app(out, i, "V");
            i = appn(out, i, (int)d->rst_vb);
            i = app(out, i, " E");
            i = appn(out, i, d->rst_err);
            i = app(out, i, "/");
            i = appn(out, i, (int)d->rst_cdc);
            i = app(out, i, " ");
        }
        i = app(out, i, "DRP");
        i = appn(out, i, (int)d->dropped);
        i = app(out, i, " RSY");
        i = appn(out, i, (int)d->resyncs);
        if (d->resyncs) { i = app(out, i, "F"); i = appn(out, i, (int)d->resync_frame); }
        if (d->chant_late) i = app(out, i, " CL");
        i = app(out, i, d->crc_last > 0 ? " CRC OK" : d->crc_last < 0 ? " CRC BAD" : "");   /* line 3 may be cut */
    }
    out[i] = 0;
}
