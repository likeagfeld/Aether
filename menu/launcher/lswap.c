/* menu/launcher/lswap.c -- the save swap in a launch: its screen and its call, see lseqparts.h. BSD-3-Clause. */
#include <stdlib.h>
#include "lseqparts.h"
#include "lgap.h"
#include "pgsutil.h"
#include "smpcpad.h"

static void say_status(const char *line)
{
    if (om_rt_on) {
        om_rt_line("Saving your game. Keep the power on.");
        if (strstr(line, "FAILED")) om_rt_notice(line, "");
        return;
    }
    if (om_lg_on) {
        om_ls_line(1, line, om_lg_c.acc2);
        pace();
        return;
    }
    put_blank_row(14);
    om_txt_puts(1, 14, line, 1);
}

/* "Save swap: step 3 of 9", a bar over the steps, the file written now */
static void show_swap_on_page(const om_pgs_prog *p)
{
    char line[41], *o = put_num(put_text(line, "Save swap: step "), p->step, 1);
    put_num(put_text(o, " of "), p->steps, 1);
    om_ls_line(1, line, om_lg_c.acc2);
    om_ls_line(2, p->file, om_lg_c.dim);
    om_ls_bar(p->step, p->steps);
    pace();
}

static void put_two(char *o, uint32_t n) { o[0] = (char)('0' + n / 10u % 10u); o[1] = (char)('0' + n % 10u); }

static void show_swap_as_text(const om_pgs_prog *p)
{
    char row[41];
    size_t n = strlen(p->stage);
    memset(row, ' ', 38);
    row[38] = 0;
    memcpy(row, "STEP", 4);
    put_two(row + 5, p->step);
    memcpy(row + 8, "OF", 2);
    put_two(row + 11, p->steps);
    memcpy(row + 14, p->stage, n < 16 ? n : 16);
    om_txt_puts(1, 17, row, 0);
    om_pgs_bar(row, 28, p->step, p->steps);
    om_txt_puts(1, 18, row, 1);
    memset(row, ' ', 38);
    row[38] = 0;
    memcpy(row, "NOW", 3);
    memcpy(row + 4, p->file, strlen(p->file));
    om_txt_puts(1, 19, row, 0);
    om_pgs_bar(row, 28, p->file_done, p->file_total);
    om_txt_puts(1, 20, p->file_total ? row : "                                       ", 1);
}

void show_swap(const om_pgs_prog *p)
{
    if (!p->steps) return;
    if (om_rt_on) om_rt_bar(p->step, p->steps);
    else if (om_lg_on) show_swap_on_page(p);
    else show_swap_as_text(p);
}

static void clear_swap(void)
{
    int row;
    if (om_rt_on) {
        om_rt_bar(0, 0);
        om_rt_notice("", "");
        om_rt_line(om_rt_home);
    } else if (om_lg_on) {
        om_ls_line(1, "", 0);
        om_ls_line(2, "", 0);
        om_ls_bar(0, 0);
    } else
        for (row = 17; row < 23; row++) put_blank_row(row);
}

/* "SWAP 2941MS ROOT 85000US REL 3000US": for a test on hardware */
static void show_times(const om_pgs_result *r)
{
    char line[48], *o;
    if (g_quiet || (!r->t_ms && !r->t_root_us && !r->t_rel_us)) return;
    o = put_num(put_text(line, "SWAP "), r->t_ms, 1);
    o = put_num(put_text(o, "MS ROOT "), r->t_root_us, 1);
    o = put_num(put_text(o, "US REL "), r->t_rel_us, 1);
    put_text(o, "US");
    if (om_lg_on) om_ls_line(3, line, om_lg_c.dim);
    else om_txt_puts(1, 21, line, 0);
}

static void show_notice(const char *notice)
{
    static char row[41];
    size_t n = strlen(notice);
    if (!n) return;
    memcpy(row, notice, n < 40 ? n : 40);
    row[n < 40 ? n : 40] = 0;
    say_notice(row, n > 40 ? notice + 40 : 0, 15);
}

static void show_result(const om_pgs_result *r)
{
    show_notice(r->notice);
    if (!om_rt_on) {                                    /* nothing wrong (pgsrun.h): not worth a wait on the way back */
        show_notice(r->more[0]);
        show_notice(r->more[1]);
    }
    show_times(r);
}

static int run_swap_in(uint8_t *arena, const om_handoff *h, om_pgs_result *r)
{
    static char date[16];
    om_pgs_env env;
    int rc;
    memset(&env, 0, sizeof env);
    om_pgs_arena_split(&env, arena);
    env.gap = gap_beat;
    env.say = say_status;
    env.prog = show_swap;
    env.nonce = om_lnonce;
    om_smpc_rtc(date);                                  /* "" when the clock was never set */
    env.backup = 1;
    env.date = date;
    env.rel = 1;
    env.now_us = om_lclock_us;
    om_lclock_slow(1);
    rc = om_pgs_run(&env, h->savetool ? 0 : h->saves, h->slot, h->gid, r);      /* a save tool gets the general set */
    om_lclock_slow(0);
    return rc;
}

/* The arena comes from the heap (launcher.ld's floor counts it) and goes back after the last call into the backup
 * library, whose buffers it holds. */
int swap_saves(const om_handoff *h, const char *game_dir, om_lerr *e)
{
    static om_pgs_result r;
    static char what[41];
    uint8_t *raw = (uint8_t *)malloc(OM_PGS_ARENA + 4u);
    int rc, back;
    if (!raw) return launch_fail(e, 3, OM_E_FULL, "SAVES: NO MEMORY FOR THE SWAP", "");
    rc = run_swap_in((uint8_t *)(((uintptr_t)raw + 3u) & ~(uintptr_t)3u), h, &r);
    back = s_chdir(aligned_path(game_dir));             /* always, and first: nothing below may run from /aether */
    free(raw);
    if (back < 0 && !rc) return launch_fail(e, 3, back, "Cannot re-enter game folder", game_dir);
    clear_swap();
    if (r.bak_notice[0]) say_notice(r.bak_notice, 0, 19);
    if (!rc) { show_result(&r); return 0; }
    strcpy(what, r.undone ? "SAVE SWAP UNDONE, SAVES AS BEFORE: " : "SAVE SWAP STOPPED: ");
    strncat(what, om_pgs_op_name(r.op), sizeof what - 1 - strlen(what));
    launch_fail(e, 3, rc, what, r.line);
    if (r.general_full) {
        e->hint[0] = "Delete some general saves in";
        e->hint[1] = "Settings > Manage saves";
    }
    return rc;
}
