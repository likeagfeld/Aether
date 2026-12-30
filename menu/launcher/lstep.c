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

/* line, cut at its last space that keeps it within the screen's width; the rest into rest, "" when all of it fits */
static void wrap(char *line, char *rest)
{
    size_t k, cut = 0;
    rest[0] = 0;
    if (om_lg_width(OM_LGF_SMALL, line) <= OM_LS_W) return;
    for (k = 1; line[k]; k++) {
        char c = line[k];
        line[k] = 0;
        if (c == ' ' && om_lg_width(OM_LGF_SMALL, line) <= OM_LS_W) cut = k;
        line[k] = c;
    }
    if (!cut) return;
    strcpy(rest, line + cut + 1);
    line[cut] = 0;
}

void say_notice(const char *line, const char *more, int row)
{
    static char all[81], rest[81];
    int f;
    if (om_lg_on) {
        all[0] = 0;
        if (line) strncat(all, line, 80);
        if (more) strncat(all, more, 80 - strlen(all));
        wrap(all, rest);
        om_ls_line(2, all, om_lg_c.err);
        om_ls_line(3, rest, om_lg_c.err);
    } else {
        put_blank_row(row);                             /* a longer notice may stand there */
        put_blank_row(row + 1);
        om_txt_puts(0, row, line, 2);
        if (more) om_txt_puts(0, row + 1, more, 2);
    }
    for (f = 0; f < 180; f++) {
        om_lgap();                                      /* one V-blank each, bounded (lgap.h) */
        if (om_lg_on) om_lg_pump(1);
    }
    if (om_lg_on) {
        om_ls_line(2, "", 0);
        om_ls_line(3, "", 0);
    }
}
