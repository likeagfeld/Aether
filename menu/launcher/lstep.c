/* menu/launcher/lstep.c -- what a launch says, see lseqparts.h. BSD-3-Clause. */
#include "lseqparts.h"
#include "lgap.h"

uint8_t g_quiet;
static volatile int s_step;
int om_lseq_step(void) { return s_step; }

const char *aligned_path(const char *path)
{
    static uint32_t name[76];
    size_t n = strlen(path);
    if (n > 255) n = 255;
    memcpy(name, path, n);
    ((char *)name)[n] = 0;
    return (const char *)name;
}

void put_blank_row(int row) { om_txt_puts(0, row, "                                        ", 0); }

void say_step(int n, const char *what)
{
    static const char *const shown[10] = { "", "Preparing", "Preparing", "Reading the disc image", "Starting the game",
                                           "Starting the game", "Starting the game", "Changing the disc",
                                           "Starting the game", "Starting the game" };
    s_step = n;
    if (g_quiet) return;
    if (om_lg_on) {
        om_ls_line(0, shown[n < 10 ? n : 9], om_lg_c.txt);
        pace();
        return;
    }
    om_txt_puts(0, 3 + n, "step", 0);
    om_txt_putn(5, 3 + n, n, 0);
    om_txt_puts(8, 3 + n, what, 0);
}

int launch_fail(om_lerr *e, int step, int rc, const char *what, const char *detail)
{
    e->step = step;
    e->rc = rc;
    e->what = what;
    e->detail = detail;
    e->hint[0] = e->hint[1] = 0;
    return rc ? rc : -1;
}

void om_text_screen(void)
{
    if (om_txt_ready && !om_lg_used) return;
    if (om_lg_on && om_lui_ok) om_lg_stop();
    om_rt_stop();
    om_txt_init();
    om_lg_used = 0;
}

/* line, cut at its last space that keeps it within width; the rest into rest, "" when all of it fits */
static void wrap(char *line, char *rest, int width)
{
    size_t k, cut = 0;
    rest[0] = 0;
    if (om_lg_width(OM_LGF_SMALL, line) <= width) return;
    for (k = 1; line[k]; k++) {
        char c = line[k];
        line[k] = 0;
        if (c == ' ' && om_lg_width(OM_LGF_SMALL, line) <= width) cut = k;
        line[k] = c;
    }
    if (!cut) return;
    strcpy(rest, line + cut + 1);
    line[cut] = 0;
}

/* a first row filled up with spaces is a sentence of its own, and the second one the next */
static int are_sentences(char *line, const char *more, int width)
{
    size_t n = strlen(line), end = n;
    while (end && line[end - 1] == ' ') end--;
    if (end == n || om_lg_width(OM_LGF_SMALL, more) > width) return 0;
    line[end] = 0;
    return om_lg_width(OM_LGF_SMALL, line) <= width;
}

static void notice_lines(const char *line, const char *more)
{
    if (om_rt_on) {
        om_rt_notice(line, more);
        return;
    }
    om_ls_line(2, line, om_lg_c.err);
    om_ls_line(3, more, om_lg_c.err);
}

void say_notice(const char *line, const char *more, int row)
{
    static char all[81], rest[81];
    int f, width = om_rt_on ? OM_RT_W : OM_LS_W;
    if (om_lg_on || om_rt_on) {
        all[0] = 0;
        if (line) strncat(all, line, 80);
        if (more && are_sentences(all, more, width)) {
            notice_lines(all, more);
        } else {
            if (more) strncat(all, more, 80 - strlen(all));
            wrap(all, rest, width);
            notice_lines(all, rest);
        }
    } else {
        om_text_screen();
        put_blank_row(row);                             /* a longer notice may stand there */
        put_blank_row(row + 1);
        om_txt_puts(0, row, line, 2);
        if (more) om_txt_puts(0, row + 1, more, 2);
    }
    for (f = 0; f < 180; f++) {
        om_lgap();                                      /* one V-blank each, bounded (lgap.h) */
        if (om_lg_on) om_lg_pump(1);
    }
    if (om_lg_on || om_rt_on) notice_lines("", "");
}
