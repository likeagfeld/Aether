/* menu/pop/saveview.c -- the Manage saves popup: a device's saves or the card's sets, a save's options, the folders.
 * BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "bram.h"
#include "chedit.h"
#include "popaint.h"

static void device_tabs(const om_ps *saves, uint16_t vis)
{
    static const char *const k_tab_name[3] = { "Console", "Cartridge", "Card" };
    const om_pbox *box = BOX(PB_TABS);
    int x = box->x0, i;
    for (i = 0; i < 3; i++) {
        om_ut *slot = &g_slot.tab[i];
        int sel = saves->tab == i, w;
        uint16_t bg = sel ? g_style.acc : pop_mix(g_style.ov_eff, g_style.txt, 30);
        om_ut_text(slot, OM_FACE_SMALL, k_tab_name[i], 0);
        w = slot->w + 14;
        pop_quad(x, box->y0, x + w - 1, box->y1, bg, Z_POP_BAR);
        om_ut_colors(slot, sel ? g_style.txt : g_style.row, bg, vis);
        om_ut_draw_base(slot, x + 7, box->y0 + om_face_small.asc, 0, Z_POP_TEXT);
        x += w + 4;
    }
}

static void save_icon(int x, int y, int set, uint16_t bg)
{   /* a small card: a save (filled centre) or a set (an open frame) */
    uint16_t c = pop_mix(bg, g_style.acc2, 200);
    pop_quad(x, y, x + 8, y + 8, c, Z_POP_ICON + 1);
    pop_quad(x + 1, y + 1, x + 7, y + 7, pop_mix(bg, g_style.acc, 160), Z_POP_ICON);
    if (!set) pop_quad(x + 3, y + 3, x + 5, y + 5, g_style.txt, Z_POP_ICON - 1);
    else pop_quad(x + 3, y + 2, x + 4, y + 5, g_style.txt, Z_POP_ICON - 1);
}

static void save_rows(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pbox *list = BOX(PB_LIST_S);
    uint16_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->top + i < saves->nrow; i++) {
        const om_sv_item *save;
        const om_ps_set *set;
        int y = list->y0 + i * OM_PD_ROW_H, sel = saves->top + i == saves->row && saves->page == OM_PS_LIST;
        int lit = saves->top + i == saves->row;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, lit), fg = lit ? g_style.txt : g_style.row;
        char name[40], value[16];
        om_ps_row(saves, (uint16_t)(saves->top + i), &save, &set);
        if (save) {
            memcpy(name, save->d.name, 11);
            name[11] = 0;
            om_pd_size(save, value);
        } else {
            if (set->alt) strcpy(name, "Kept copies");
            else if (set->n) om_pd_bup_date(set->newest, name);
            else strcpy(name, "Empty set");
            if (set->set && !set->alt) {
                char *o = name + strlen(name);
                strcpy(o, " \xC2\xB7 slot ");
                o += strlen(o);
                *o++ = (char)('0' + g->sv->set[set->set].slot);
                *o = 0;
            }
            if (set->loaded) strcpy(value, "loaded");
            else if (set->alt) strcpy(value, "alt");
            else { char *o = value; om_ced_put_u(&o, set->n); strcpy(o, set->n == 1 ? " save" : " saves"); }
        }
        save_icon(list->x0 + 6, y + 2, set != 0, bg);
        om_ut_text(&g_slot.row_value[i], OM_FACE_SMALL, value, 0);
        om_ut_colors(&g_slot.row_value[i], set && set->loaded ? GREEN : set && set->alt ? g_style.gold : g_style.dim,
                     bg,
                     vis);
        om_ut_draw_base(&g_slot.row_value[i], list->x1 - 4 - g_slot.row_value[i].w, pop_base(y), 0, Z_POP_TEXT);
        pop_row_name(i, name, list->x0 + 19, list->x1 - 8 - g_slot.row_value[i].w, pop_base(y), sel, fg, bg, vis);
    }
    pop_scroll_thumb(list, saves->top, saves->nrow, OM_PD_SAVE_ROWS);
    if (!saves->nrow) {
        const char *why = saves->list_rc ? (om_sv_unformatted(saves->v, saves->tab)
                                            ? pop_keys("Not formatted, so no saves: \1 formats it")
                                         : om_sv_why(saves->list_rc)) : saves->tab == OM_SV_SD && saves->sdlev
                                             ? "This set is empty"
                        : saves->tab == OM_SV_SD ? "No saves on the card for this game" : "No saves here";
        pop_note(why, list, g_style.dim, vis);
    }
}

static void save_side(om_pop_state *g, uint16_t vis)
{
    om_ps *saves = &g->ps;
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    const om_sv_item *save;
    const om_ps_set *set;
    char line[64], date[12], *o;
    pop_divider(side.b);
    if (saves->page == OM_PS_ACT) {
        const om_sv_item *chosen = &saves->sel;
        uint16_t i;
        memcpy(line, chosen->d.name, 11);
        line[11] = 0;
        pop_side_line(&side, line, g_style.acc2, 1);
        o = line;
        if (chosen->d.comment[0]) { *o++ = '"'; memcpy(o, chosen->d.comment, 10); o[10] = 0; o += strlen(o); *o++ = '"';
                                    *o = 0; }
        else *o = 0;
        pop_side_line(&side, line, g_style.dim, 0);
        for (i = 0; i < saves->nact; i++) {
            const om_pbox *box = side.b;
            int sel = i == saves->act, deletes = saves->acts[i] == OM_PSA_DELETE;
            uint16_t bg = sel ? pop_bar_bg() : g_style.ov_eff;
            if (side.n >= N_SIDE || side.y + OM_PD_ROW_H - 1 > box->y1) break;
            if (sel) pop_quad(box->x0 + 1, side.y, box->x1 - 2, side.y + OM_PD_ROW_H - 1, bg, Z_POP_BAR);
            pop_text(&g_slot.side[side.n++], OM_FACE_SMALL, om_ps_act_label(saves, i), box->x1 - box->x0 - 9,
                 deletes ? (saves->armed && sel ? g_style.gold : g_style.err) : g_style.txt, bg, vis, box->x0 + 5,
                     pop_base(side.y), 0);
            side.y += OM_PD_ROW_H;
        }
        if (side.y <= side.b->y1 - 2 * OM_PD_ROW_H + 1) side.y = side.b->y1 - 2 * OM_PD_ROW_H + 1;   /* at the bottom */
        pop_side_wrap(&side, chosen->dev == OM_SV_SD ? "Delete asks twice; the older set keeps a copy."
                                          : "Delete asks twice and backs up first.", g_style.dim);
        return;
    }
    om_ps_row(saves, saves->row, &save, &set);
    if (save) {
        pop_side_line(&side, "DETAILS", g_style.acc2, 1);
        memcpy(line, save->d.name, 11);
        line[11] = 0;
        pop_side_line(&side, line, g_style.txt, 0);
        if (save->d.comment[0]) {
            o = line; *o++ = '"'; memcpy(o, save->d.comment, 10); o[10] = 0; o += strlen(o); *o++ = '"'; *o = 0;
            pop_side_line(&side, line, g_style.dim, 0);
        }
        om_pd_size(save, line);
        pop_side_line(&side, line, g_style.dim, 0);
        if (save->d.date) { om_pd_bup_date(save->d.date, date); strcpy(line, "Saved "); strcat(line, date);
                            pop_side_line(&side, line, g_style.dim, 0); }
        if (save->alt) pop_side_wrap(&side, "A kept copy: another version of a save in this set.", g_style.dim);
        pop_side_wrap(&side, pop_keys("\1 shows what you can do with it."), g_style.dim);
    } else if (set) {
        uint32_t k, n = 0;
        pop_side_line(&side, "THIS SET", g_style.acc2, 1);
        if (set->n) { om_pd_bup_date(set->newest, date); strcpy(line, "Newest "); strcat(line, date);
                      pop_side_line(&side, line, g_style.txt, 0); }
        o = line;
        *o = 0;
        for (k = 0; k < g->sv->n && n < 4u; k++)               /* its saves' names */
            if (g->sv->it[k].set == set->set && g->sv->it[k].alt == set->alt) {
                char name[12];
                memcpy(name, g->sv->it[k].d.name, 11);
                name[11] = 0;
                if (n++) strcat(line, ", ");
                strcat(line, name);
            }
        if (n) pop_side_wrap(&side, line, g_style.dim);
        if (set->loaded) pop_side_wrap(&side, "In the console now: this game's set.", g_style.dim);
        else if (set->alt) pop_side_wrap(&side, "Kept copies: other versions, never loaded.", g_style.dim);
        else if (g->sv->set[set->set].general)
            pop_side_wrap(&side, "Loads for games with no set of their own.", g_style.dim);
        else if (!g->sv->set[set->set].slot)
            pop_side_wrap(&side, "Loads next time you launch with slot 0.", g_style.dim);
        else {
            strcpy(line, "Loads when you launch with slot 0.");
            line[sizeof "Loads when you launch with slot " - 1] = (char)('0' + g->sv->set[set->set].slot);
            pop_side_wrap(&side, line, g_style.dim);
        }
    } else
        pop_side_line(&side, saves->tab == OM_SV_SD ? "THE CARD" : saves->tab == OM_SV_CART ? "CARTRIDGE" : "CONSOLE",
                      g_style.acc2, 1);
}

static void save_folders(om_pop_state *g, uint16_t vis)
{
    const om_ps *saves = &g->ps;
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side = { BOX(PB_SIDE_S), BOX(PB_SIDE_S)->y0 + 2, 0, vis };
    char line[40], *o;
    uint16_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->gtop + i <= saves->nfold; i++) {   /* row 0: the import (psave.h) */
        int y = list->y0 + i * OM_PD_ROW_H, sel = saves->gtop + i == saves->grow;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        if (saves->gtop + i == 0) {
            pop_row_name(i, "Import from Rings / Kai...", list->x0 + 19, list->x1 - 6, pop_base(y), sel, sel
                         ? g_style.txt : g_style.row,
                     bg, vis);
            continue;
        }
        save_icon(list->x0 + 6, y + 2, 1, bg);
        pop_row_name(i, om_ps_folder_name(saves, (uint16_t)(saves->gtop + i - 1u)), list->x0 + 19, list->x1 - 6,
                 pop_base(y), sel, sel ? g_style.txt : g_style.row, bg, vis);
    }
    pop_scroll_thumb(list, saves->gtop, saves->nfold + 1u, OM_PD_SAVE_ROWS);
    if (!saves->nfold && saves->gtop + 1u < OM_PD_SAVE_ROWS)
        pop_text(&g_slot.row[1], OM_FACE_SMALL, "No saves on the card yet", list->x1 - list->x0 - 10, g_style.dim,
                 g_style.ov_eff, vis,
             list->x0 + 6, pop_base(list->y0 + OM_PD_ROW_H + 1), 0);
    pop_divider(side.b);
    pop_side_line(&side, "GAMES", g_style.acc2, 1);
    o = line;
    om_ced_put_u(&o, saves->nfold);
    strcpy(o, saves->nfold == 1 ? " folder of saves" : " folders of saves");
    pop_side_line(&side, line, g_style.txt, 0);
    if (!saves->grow) {
        pop_side_wrap(&side, pop_keys("\1 picks Rings and Kai saves to copy into Aether."), g_style.dim);
        return;
    }
    pop_side_line(&side, om_ps_folder(saves, (uint16_t)(saves->grow - 1u)), g_style.dim, 0);
    pop_side_line(&side, pop_keys("\1 opens its saves."), g_style.dim, 0);
    pop_side_wrap(&side, "Console and Cartridge list every save.", g_style.dim);
}

void draw_saves(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    om_ps *saves = &g->ps;
    char meter[40], *o = meter;
    uint32_t used = 0, total = 0;
    if (saves->page == OM_PS_IMP) { draw_import(g, vis, frame); return; }   /* its own panel and meter, no BIOS query */
    *o = 0;
    if (saves->page != OM_PS_GAMES && saves->tab != OM_SV_SD && !saves->list_rc) {
        /* the device's blocks: asked of the BIOS only when the tab, the list or an operation's result changed (a
         * cartridge's BUP_Stat is slow) */
        static uint32_t asked_for, asked_used, asked_total; /* .bss: zeroed at every open */
        uint32_t now = (uint32_t)saves->tab | (uint32_t)saves->nrow << 2 | (uint32_t)saves->msgk << 12
                       | (uint32_t)(uint8_t)saves->msg[0] << 16 | (uint32_t)saves->page << 24 | 1u << 31;
        if (now != asked_for) {
            om_bram_info info;
            uint32_t free_blocks = 0, block_size = 0;
            asked_for = now;
            asked_used = asked_total = 0;
            if (om_bram_use(saves->tab == OM_SV_CART ? 1u : 0u) == 0 && om_bram_info_get(0, &info) == 0 &&
                om_bram_stat(&free_blocks, &block_size) == 0) {
                asked_total = info.totalblock;
                asked_used = asked_total > free_blocks ? asked_total - free_blocks : 0;
            }
        }
        used = asked_used;
        total = asked_total;
        if (total) { om_ced_put_u(&o, used); strcpy(o, " / "); o += 3; om_ced_put_u(&o, total); strcpy(o, " blocks"); }
    } else if (saves->page != OM_PS_GAMES && saves->tab == OM_SV_SD) {
        om_ced_put_u(&o, saves->sdlev ? saves->nrow : saves->nsets);
        strcpy(o, saves->sdlev ? (saves->nrow == 1 ? " save" : " saves") : (saves->nsets == 1 ? " save set"
                                                                      : " save sets"));
    }
    pop_panel();
    pop_header(g, "MANAGE SAVES", 0, meter[0] ? meter : 0, used, total, g_style.acc2, vis, frame);
    if (saves->page == OM_PS_GAMES) {
        save_folders(g, vis);

        if (saves->msgk != OM_PSM_NONE)
            pop_message(saves->msg, saves->msgk == OM_PSM_ERR ? g_style.err : g_style.txt, vis);
        else pop_footer(PF_SAVE_GAMES, vis);
        return;
    }
    device_tabs(saves, vis);
    save_rows(g, vis);
    save_side(g, vis);
    if (om_ps_pending(saves)) pop_message("Working - keep the power on", g_style.gold, vis);
    else if (saves->msgk != OM_PSM_NONE)
        pop_message(saves->msg, saves->msgk == OM_PSM_ERR ? g_style.err : saves->msgk == OM_PSM_ASK ? g_style.gold
                    : g_style.txt, vis);
    else if (saves->page == OM_PS_ACT) pop_footer(PF_SAVE_ACT, vis);
    else {
        int back = (saves->tab == OM_SV_SD && saves->sdlev) || saves->global, shows_sets = saves->tab == OM_SV_SD &&
            !saves->sdlev;
        pop_footer(shows_sets ? (back ? PF_SAVE_SETS_B : PF_SAVE_SETS) : (back ? PF_SAVE_LIST_B : PF_SAVE_LIST), vis);
    }
}
