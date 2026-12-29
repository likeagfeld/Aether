/* menu/pop/importview.c -- Manage saves > Import from Rings / Kai: the card read, the games ticked, the copying, its
 * counts. BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "chedit.h"
#include "popaint.h"

static void tick_pill(int x, int y, int on)
{   /* a pill: green with the knob right when on */
    uint16_t track = on ? GREEN : pop_mix(g_style.ov_eff, g_style.txt, 70);
    pop_quad(x + 1, y, x + 12, y + 6, track, Z_POP_BAR - 2);
    pop_quad(x, y + 1, x + 13, y + 5, track, Z_POP_BAR - 2);
    if (on) pop_quad(x + 8, y + 1, x + 12, y + 5, g_style.txt, Z_POP_ICON);
    else pop_quad(x + 1, y + 1, x + 5, y + 5, pop_mix(g_style.ov_eff, g_style.txt, 200), Z_POP_ICON);
}

static void put_a_of_b(char **o, const char *what, uint32_t a, uint32_t b)
{   /* "<what> a of b" */
    strcpy(*o, what);
    *o += strlen(*o);
    om_ced_put_u(o, a);
    strcpy(*o, " of ");
    *o += 4;
    om_ced_put_u(o, b);
    **o = 0;
}

static void progress_bar(int x0, int x1, int y, uint32_t done, uint32_t total)
{   /* a progress bar, 4 px tall: its track, then its fill (32-bit: no libgcc division in the overlay) */
    uint32_t fill_w;
    if (done > total) done = total;
    while (total > 0xFFFFFu) { total >>= 4; done >>= 4; }          /* x 256 px never overflows */
    fill_w = total ? (uint32_t)(x1 - x0 + 1) * done / total : 0;
    pop_quad(x0, y, x1, y + 3, pop_mix(g_style.ov_eff, g_style.txt, 40), Z_POP_BAR);
    if (fill_w) pop_quad(x0, y, x0 + (int)fill_w - 1, y + 3, g_style.acc2, Z_POP_BAR - 1);
}

static void import_scan(om_pop_state *g, uint16_t vis)
{   /* the card read before the picker (one folder can take seconds on a big card) */
    const om_pgs_prog *progress = &g->ps.iw->ip;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    int x0 = list->x0 + 6, x1 = list->x1 - 6, y = list->y0 + 2;
    char line[48], *o = line;
    put_a_of_b(&o, "Folder ", progress->games_done, progress->games_total);
    pop_row_value(0, progress->game, g_style.dim, g_style.ov_eff, x1, y, vis);
    pop_scroll_text(&g_slot.row[0], g_scroll[SCROLL_ROW], OM_FACE_SMALL, line, x0, x1 - 8 - g_slot.row_value[0].w,
                    pop_base(y),
                    g_style.txt, g_style.ov_eff, vis, Z_POP_MARQUEE - 6);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, progress->games_done, progress->games_total);
    pop_divider(side.b);
    pop_side_line(&side, "FROM RINGS / KAI", g_style.acc2, 1);
    pop_side_wrap(&side, "Reading Kai's and Rings' folders. On a big card each can take a few seconds.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\2 stops: nothing is copied."), g_style.dim);
}

static void import_pick(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    char line[64], value[24], *o;
    uint16_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->itop + i <= saves->in && saves->in; i++) {
        uint16_t row = (uint16_t)(saves->itop + i);
        int y = list->y0 + i * OM_PD_ROW_H, sel = row == saves->irow;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        o = value;
        if (!row) {                                                  /* row 0: the import itself */
            om_ced_put_u(&o, saves->ipicked);
            strcpy(o, saves->ipicked == 1 ? " game" : " games");
            pop_row_value(i, value, g_style.acc2, bg, list->x1 - 4, y, vis);
            pop_row_name(i, "Import the ticked games", list->x0 + 19, list->x1 - 8 - g_slot.row_value[i].w, pop_base(y),
                         sel,
                     sel ? g_style.txt : g_style.acc2, bg, vis);
            continue;
        }
        {
            const om_isc_row *game = &saves->iw->rows[row - 1u];
            tick_pill(list->x0 + 3, y + 4, game->on);
            om_ced_put_u(&o, game->n);
            strcpy(o, game->n == 1 ? " save" : " saves");
            pop_row_value(i, value, g_style.dim, bg, list->x1 - 4, y, vis);
            pop_row_name(i, saves->iw->u.scan.title[row - 1u], list->x0 + 22, list->x1 - 8 - g_slot.row_value[i].w,
                         pop_base(y), sel,
                     sel ? g_style.txt : game->on ? g_style.row : g_style.dim, bg, vis);
        }
    }
    if (saves->in) pop_scroll_thumb(list, saves->itop, saves->in + 1u, OM_PD_SAVE_ROWS);
    if (!saves->in && !om_ps_pending(saves))
        pop_note(saves->msgk == OM_PSM_ERR ? "The card did not answer" : "No Kai or Rings saves on the card", list,
                 g_style.dim,
                  vis);
    pop_divider(side.b);
    pop_side_line(&side, "FROM RINGS / KAI", g_style.acc2, 1);
    if (om_ps_pending(saves)) return;
    o = line;
    put_a_of_b(&o, "", saves->ipicked, saves->in);
    strcpy(o, " games ticked");
    pop_side_line(&side, line, g_style.txt, 0);
    o = line;
    om_ced_put_u(&o, saves->isaves);
    strcpy(o, saves->isaves == 1 ? " save to copy" : " saves to copy");
    pop_side_line(&side, line, g_style.dim, 0);
    pop_side_wrap(&side, "Copies only: their folders stay as they are.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\1 ticks a game. Start imports."), g_style.dim);
}

static void import_run(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pgs_prog *progress = &saves->iw->ip;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    int x0 = list->x0 + 6, x1 = list->x1 - 6, y = list->y0 + 2;
    char line[64], value[24], *o;
    uint32_t saves_done = progress->saves_done > saves->isaves ? saves->isaves : progress->saves_done;
    o = line;
    put_a_of_b(&o, "Game ", progress->games_done < progress->games_total ? progress->games_done + 1u
               : progress->games_done, progress->games_total);
    pop_row_value(0, progress->game, g_style.dim, g_style.ov_eff, x1, y, vis);
    pop_scroll_text(&g_slot.row[0], g_scroll[SCROLL_ROW], OM_FACE_SMALL, line, x0, x1 - 8 - g_slot.row_value[0].w,
                    pop_base(y),
                    g_style.txt, g_style.ov_eff, vis, Z_POP_MARQUEE - 6);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, progress->games_done, progress->games_total);
    y += 2 * OM_PD_ROW_H;
    o = line;
    put_a_of_b(&o, "Saves ", saves_done, saves->isaves);
    pop_scroll_text(&g_slot.row[1], g_scroll[SCROLL_ROW + 1], OM_FACE_SMALL, line, x0, x1, pop_base(y), g_style.txt,
                    g_style.ov_eff, vis, Z_POP_MARQUEE - 8);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, saves_done, saves->isaves);
    y += 2 * OM_PD_ROW_H;
    o = value;
    om_ced_put_u(&o, progress->file_done / 1024u);
    strcpy(o, " / ");
    o += 3;
    om_ced_put_u(&o, (progress->file_total + 1023u) / 1024u);
    strcpy(o, " KB");
    pop_row_value(2, progress->file_total ? value : "", g_style.dim, g_style.ov_eff, x1, y, vis);
    strcpy(line, "Now ");
    strcat(line, progress->file[0] ? progress->file : "reading the folders");
    pop_scroll_text(&g_slot.row[2], g_scroll[SCROLL_ROW + 2], OM_FACE_SMALL, line, x0, x1 - 8 - g_slot.row_value[2].w,
                    pop_base(y), g_style.row, g_style.ov_eff, vis,
            Z_POP_MARQUEE - 10);
    progress_bar(x0, x1, y + OM_PD_ROW_H + 1, progress->file_done, progress->file_total);
    pop_divider(side.b);
    pop_side_line(&side, "IMPORTING", g_style.acc2, 1);
    pop_side_line(&side, "Copies only.", g_style.txt, 0);
    pop_side_wrap(&side, "Keep the power on until it is done.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\2 stops it after the file it is on: what is copied stays."), g_style.dim);
}

static void import_done(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pgs_imp *result = &saves->iw->ir;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    uint32_t count[OM_PD_IMP_N], i;
    char value[12], *o;
    count[0] = result->kai; count[1] = result->rings; count[2] = result->present; count[3] = result->conflicts;
    count[4] = result->older; count[5] = result->skipped; count[6] = result->cart; count[7] = result->alternates;
    for (i = 0; i < OM_PD_IMP_N && i < OM_PD_SAVE_ROWS; i++) {
        int y = list->y0 + (int)i * OM_PD_ROW_H;
        o = value;
        om_ced_put_u(&o, count[i]);
        *o = 0;
        pop_row_value((int)i, value, count[i] ? g_style.txt : g_style.dim, g_style.ov_eff, list->x1 - 6, y, vis);
        pop_row_name((int)i, om_pd_imp_lab[i], list->x0 + 6, list->x1 - 14 - g_slot.row_value[i].w, pop_base(y), 0,
                     count[i]
                     ? g_style.row : g_style.dim,
                 g_style.ov_eff, vis);
    }
    pop_divider(side.b);
    if (result->canceled) {
        pop_side_line(&side, "IMPORT STOPPED", g_style.gold, 1);
        pop_side_wrap(&side, "What was copied is kept, whole.", g_style.txt);
        pop_side_wrap(&side, "Run it again to finish: nothing is copied twice.", g_style.dim);
    } else if (result->rc) {
        char line[48], *o = line;
        pop_side_line(&side, "IMPORT FAILED", g_style.err, 1);
        strcpy(o, "Card error, rc ");
        o += strlen(o);
        if (result->rc < 0) *o++ = '-';
        om_ced_put_u(&o, (uint32_t)(result->rc < 0 ? -result->rc : result->rc));
        *o = 0;
        pop_side_line(&side, line, g_style.txt, 0);
        pop_side_wrap(&side, "Run it again: nothing is copied twice.", g_style.dim);
    } else {
        pop_side_line(&side, "IMPORT DONE", GREEN, 1);
        pop_side_wrap(&side, "SAVES/IMPORT.TXT has these counts.", g_style.dim);
    }
    if (saves->iw->skip[0]) {                                        /* ".../_BACKUP/" then the file: never clipped */
        const char *skipped = saves->iw->skip, *slash = strrchr(skipped, '/');
        char folder[48];
        pop_side_line(&side, "First skipped:", g_style.dim, 0);
        if (slash) {
            memcpy(folder, skipped, (size_t)(slash + 1 - skipped));
            folder[slash + 1 - skipped] = 0;
            pop_side_line(&side, folder, g_style.dim, 0);
            skipped = slash + 1;
        }
        pop_side_line(&side, skipped, g_style.dim, 0);
    }
}

void draw_import(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    om_ps *saves = &g->ps;
    char meter[40], *o = meter;
    uint32_t used = 0, total = 0;
    *o = 0;
    if (saves->ist == OM_PSI_RUN || saves->ist == OM_PSI_DONE) {             /* the header's meter: the saves handled */
        used = saves->iw->ip.saves_done;
        total = saves->isaves;
        put_a_of_b(&o, "", used > total ? total : used, total);
        strcpy(o, " saves");
    }
    pop_panel();
    pop_header(g, "IMPORT SAVES", "Rings and Kai saves", meter[0] ? meter : 0, used, total, g_style.acc2, vis, frame);
    if (saves->ist == OM_PSI_RUN) import_run(g, vis);
    else if (saves->ist == OM_PSI_DONE) import_done(g, vis);
    else if (saves->ist == OM_PSI_SCAN) import_scan(g, vis);
    else import_pick(g, vis);
    if (saves->ist == OM_PSI_SCAN) {
        if (saves->istop) pop_message("Stopping...", g_style.gold, vis);
        else pop_footer(PF_IMP_SCAN, vis);
    } else if (saves->ist == OM_PSI_RUN) {
        if (saves->istop) pop_message("Stopping after this file...", g_style.gold, vis);
        else pop_footer(PF_IMP_RUN, vis);
    } else if (saves->msgk != OM_PSM_NONE)
        pop_message(saves->msg, saves->msgk == OM_PSM_ERR ? g_style.err : g_style.txt, vis);
    else pop_footer(saves->ist == OM_PSI_DONE ? PF_IMP_DONE : saves->in ? PF_IMP_PICK : PF_IMP_NONE, vis);
}
