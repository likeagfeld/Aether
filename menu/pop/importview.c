/* menu/pop/importview.c -- Manage saves > Import from Rings / Kai: the card read, the games ticked, the copying, its
 * counts. BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "popaint.h"

static void tick_pill(int x, int y, int on)
{   /* green with the knob right when on */
    uint16_t track = on ? GREEN : pop_tint(g_pop_style.txt, 70);
    pop_quad(x + 1, y, x + 12, y + 6, track, Z_POP_BAR - 2);
    pop_quad(x, y + 1, x + 13, y + 5, track, Z_POP_BAR - 2);
    if (on) pop_quad(x + 8, y + 1, x + 12, y + 5, g_pop_style.txt, Z_POP_ICON);
    else pop_quad(x + 1, y + 1, x + 5, y + 5, pop_tint(g_pop_style.txt, 200), Z_POP_ICON);
}

static char *a_of_b(char *o, const char *what, uint32_t a, uint32_t b)
{
    return pop_cat_n(pop_cat(pop_cat_n(pop_cat(o, what), a), " of "), b);
}

/* --- the progress lines: three, two rows apart --- */
static void progress_bar(int x0, int x1, int y, uint32_t done, uint32_t total)
{
    uint32_t fill_w;
    if (done > total) done = total;
    while (total > 0xFFFFFu) { total >>= 4; done >>= 4; }          /* x 256 px never overflows */
    fill_w = total ? (uint32_t)(x1 - x0 + 1) * done / total : 0;
    pop_quad(x0, y, x1, y + 3, pop_tint(g_pop_style.txt, 40), Z_POP_BAR);
    if (fill_w) pop_quad(x0, y, x0 + (int)fill_w - 1, y + 3, g_pop_style.acc2, Z_POP_BAR - 1);
}

static void progress_line(int i, const char *words, const char *value, uint16_t ink, uint32_t done, uint32_t total)
{   /* value 0: none */
    const om_pbox *list = BOX(PB_LIST_S);
    int x0 = list->x0 + 6, x1 = list->x1 - 6, words_x1 = x1;
    pop_row row = { i, list->y0 + 2 + i * 2 * OM_PD_ROW_H, 0, g_pop_style.ov_eff };
    if (value) {
        pop_row_value(&row, value, x1 - 1, g_pop_style.dim);
        words_x1 = x1 - 8 - g_slot.row_value[i].w;
    }
    pop_scroll_text(&g_slot.row[i], g_scroll[SCROLL_ROW + i], OM_FACE_SMALL, words, x0, words_x1, pop_base(row.y), ink,
                    row.bg, Z_POP_MARQUEE - 6 - 2 * i);
    progress_bar(x0, x1, row.y + OM_PD_ROW_H + 1, done, total);
}

static void import_scan(const om_pgs_prog *progress)
{   /* before the picker: one folder can take seconds on a big card */
    pop_side side;
    char line[48];
    a_of_b(line, "Folder ", progress->games_done, progress->games_total);
    progress_line(0, line, progress->game, g_pop_style.txt, progress->games_done, progress->games_total);
    pop_side_open(&side, PB_SIDE_S);
    pop_side_title(&side, "FROM RINGS / KAI", g_pop_style.acc2);
    pop_side_wrap(&side, "Reading Kai's and Rings' folders. On a big card each can take a few seconds.", g_pop_style.dim);
    pop_side_wrap(&side, pop_keys("\2 stops: nothing is copied."), g_pop_style.dim);
}

static void import_run(const om_ps *saves, const om_pgs_prog *progress)
{
    uint32_t saves_done = progress->saves_done > saves->picked_saves ? saves->picked_saves : progress->saves_done;
    uint32_t game = progress->games_done < progress->games_total ? progress->games_done + 1u : progress->games_done;
    pop_side side;
    char line[64], sizes[24];
    a_of_b(line, "Game ", game, progress->games_total);
    progress_line(0, line, progress->game, g_pop_style.txt, progress->games_done, progress->games_total);
    a_of_b(line, "Saves ", saves_done, saves->picked_saves);
    progress_line(1, line, 0, g_pop_style.txt, saves_done, saves->picked_saves);
    sizes[0] = 0;
    if (progress->file_total)
        pop_cat(pop_cat_n(pop_cat(pop_cat_n(sizes, progress->file_done / 1024u), " / "),
                          (progress->file_total + 1023u) / 1024u), " KB");
    pop_cat(pop_cat(line, "Now "), progress->file[0] ? progress->file : "reading the folders");
    progress_line(2, line, sizes, g_pop_style.row, progress->file_done, progress->file_total);
    pop_side_open(&side, PB_SIDE_S);
    pop_side_title(&side, "IMPORTING", g_pop_style.acc2);
    pop_side_line(&side, "Copies only.", g_pop_style.txt);
    pop_side_wrap(&side, "Keep the power on until it is done.", g_pop_style.dim);
    pop_side_wrap(&side, pop_keys("\2 stops it after the file it is on: what is copied stays."), g_pop_style.dim);
}

/* --- the picker --- */
static void pick_row(const om_ps *saves, int i)
{   /* row 0: the import itself */
    const om_pbox *list = BOX(PB_LIST_S);
    int at = saves->pick_top + i;
    const om_isc_row *game;
    pop_row row = pop_row_bar(list, i, at, at == saves->pick_row);
    char value[24];
    if (!at) {
        pop_cat_count(value, saves->n_picked, " game", " games");
        pop_row_value(&row, value, list->x1 - 5, g_pop_style.acc2);
        pop_row_name(&row, "Import the ticked games", list->x0 + 19, list->x1 - 8 - g_slot.row_value[row.slot].w,
                     row.sel ? g_pop_style.txt : g_pop_style.acc2);
        return;
    }
    game = &saves->import->rows[at - 1];
    tick_pill(list->x0 + 3, row.y + 4, game->on);
    pop_cat_count(value, game->n, " save", " saves");
    pop_row_value(&row, value, list->x1 - 5, g_pop_style.dim);
    pop_row_name(&row, saves->import->u.scan.title[at - 1], list->x0 + 22, list->x1 - 8 - g_slot.row_value[row.slot].w,
                 row.sel ? g_pop_style.txt : game->on ? g_pop_style.row : g_pop_style.dim);
}

static void import_pick(const om_ps *saves)
{
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side;
    char line[64];
    int i;
    if (saves->n_games) {
        for (i = 0; i < (int)OM_PD_SAVE_ROWS && saves->pick_top + i <= saves->n_games; i++) pick_row(saves, i);
        pop_scroll_thumb(list, saves->pick_top, saves->n_games + 1u, OM_PD_SAVE_ROWS);
    } else if (!om_ps_pending(saves))
        pop_note(saves->msg_kind == OM_PSM_ERR ? "The card did not answer" : "No Kai or Rings saves on the card", list);
    pop_side_open(&side, PB_SIDE_S);
    pop_side_title(&side, "FROM RINGS / KAI", g_pop_style.acc2);
    if (om_ps_pending(saves)) return;
    pop_cat(a_of_b(line, "", saves->n_picked, saves->n_games), " games ticked");
    pop_side_line(&side, line, g_pop_style.txt);
    pop_cat_count(line, saves->picked_saves, " save to copy", " saves to copy");
    pop_side_line(&side, line, g_pop_style.dim);
    pop_side_wrap(&side, "Copies only: their folders stay as they are.", g_pop_style.dim);
    pop_side_wrap(&side, pop_keys("\1 ticks a game. Start imports."), g_pop_style.dim);
}

/* --- done --- */
static void result_rows(const om_pgs_imp *result)
{
    const om_pbox *list = BOX(PB_LIST_S);
    uint32_t count[OM_PD_IMP_N] = { result->kai, result->rings, result->present, result->conflicts, result->older,
                                    result->skipped, result->cart, result->alternates };
    int i;
    for (i = 0; i < OM_PD_IMP_N && i < (int)OM_PD_SAVE_ROWS; i++) {
        pop_row row = pop_row_bar(list, i, i, 0);
        char value[12];
        pop_cat_n(value, count[i]);
        pop_row_value(&row, value, list->x1 - 7, count[i] ? g_pop_style.txt : g_pop_style.dim);
        pop_row_name(&row, om_pd_imp_lab[i], list->x0 + 6, list->x1 - 14 - g_slot.row_value[row.slot].w,
                     count[i] ? g_pop_style.row : g_pop_style.dim);
    }
}

static void side_skipped(pop_side *side, const char *path)
{   /* its folder and its file on a line each: never clipped */
    const char *slash = strrchr(path, '/');
    char folder[48];
    pop_side_line(side, "First skipped:", g_pop_style.dim);
    if (slash) {
        pop_cat_max(folder, path, (uint32_t)(slash + 1 - path));
        pop_side_line(side, folder, g_pop_style.dim);
        path = slash + 1;
    }
    pop_side_line(side, path, g_pop_style.dim);
}

static void import_done(const om_ps_iwork *work)
{
    const om_pgs_imp *result = &work->result;
    pop_side side;
    result_rows(result);
    pop_side_open(&side, PB_SIDE_S);
    if (result->canceled) {
        pop_side_title(&side, "IMPORT STOPPED", g_pop_style.gold);
        pop_side_wrap(&side, "What was copied is kept, whole.", g_pop_style.txt);
        pop_side_wrap(&side, "Run it again to finish: nothing is copied twice.", g_pop_style.dim);
    } else if (result->rc) {
        char line[48];
        pop_cat_n(pop_cat(line, result->rc < 0 ? "Card error, rc -" : "Card error, rc "),
                  (uint32_t)(result->rc < 0 ? -result->rc : result->rc));
        pop_side_title(&side, "IMPORT FAILED", g_pop_style.err);
        pop_side_line(&side, line, g_pop_style.txt);
        pop_side_wrap(&side, "Run it again: nothing is copied twice.", g_pop_style.dim);
    } else {
        pop_side_title(&side, "IMPORT DONE", GREEN);
        pop_side_wrap(&side, "SAVES/IMPORT.TXT has these counts.", g_pop_style.dim);
    }
    if (work->first_skipped[0]) side_skipped(&side, work->first_skipped);
}

/* --- the page --- */
static void bottom_line(const om_ps *saves)
{
    if (saves->import_step == OM_PSI_SCAN && saves->stop_asked) pop_message("Stopping...", g_pop_style.gold);
    else if (saves->import_step == OM_PSI_SCAN) pop_footer(PF_IMP_SCAN);
    else if (saves->import_step == OM_PSI_RUN && saves->stop_asked)
        pop_message("Stopping after this file...", g_pop_style.gold);
    else if (saves->import_step == OM_PSI_RUN) pop_footer(PF_IMP_RUN);
    else if (saves->msg_kind != OM_PSM_NONE)
        pop_message(saves->msg, saves->msg_kind == OM_PSM_ERR ? g_pop_style.err : g_pop_style.txt);
    else pop_footer(saves->import_step == OM_PSI_DONE ? PF_IMP_DONE : saves->n_games ? PF_IMP_PICK : PF_IMP_NONE);
}

void draw_import(const om_pop_state *g)
{
    const om_ps *saves = &g->ps;
    const om_pgs_prog *progress = &saves->import->progress;
    pop_panel();
    pop_header(g, "IMPORT SAVES", "Rings and Kai saves");
    if (saves->import_step == OM_PSI_RUN || saves->import_step == OM_PSI_DONE) {
        uint32_t done = progress->saves_done, total = saves->picked_saves;
        char words[40];
        pop_cat(a_of_b(words, "", done > total ? total : done, total), " saves");
        pop_meter(words, done, total, g_pop_style.acc2);
    }
    switch (saves->import_step) {
    case OM_PSI_RUN:  import_run(saves, progress); break;
    case OM_PSI_DONE: import_done(saves->import); break;
    case OM_PSI_SCAN: import_scan(progress); break;
    default:          import_pick(saves); break;
    }
    bottom_line(saves);
}
