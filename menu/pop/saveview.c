/* menu/pop/saveview.c -- the Manage saves popup: a device's saves or the card's sets, a save's options, the folders.
 * BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "bram.h"
#include "popaint.h"

#define NAME_LEN    11u                                 /* a save's name and comment (bupfile.h om_bup_dir) */
#define COMMENT_LEN 10u
#define SLOT_DIGIT(slot) ((char)('0' + (slot)))

static void device_tabs(const om_ps *saves)
{
    static const char *const k_tab_name[3] = { "Console", "Cartridge", "Card" };
    const om_pbox *box = BOX(PB_TABS);
    int x = box->x0, i, x1;
    for (i = 0; i < 3; i++, x = x1 + 5) {
        om_ut *slot = &g_slot.tab[i];
        int sel = saves->tab == i;
        uint16_t bg = sel ? g_pop_style.acc : pop_tint(g_pop_style.txt, 30);
        om_ut_text(slot, OM_FACE_SMALL, k_tab_name[i], 0);
        x1 = x + slot->w + 13;
        pop_quad(x, box->y0, x1, box->y1, bg, Z_POP_BAR);
        om_ut_colors(slot, sel ? g_pop_style.txt : g_pop_style.row, bg, g_pop_vis);
        om_ut_draw_base(slot, x + 7, box->y0 + om_face_small.asc, 0, Z_POP_TEXT);
    }
}

static void save_icon(int x, int y, int set, uint16_t bg)
{   /* a small card: a save (filled centre) or a set (an open frame) */
    pop_quad(x, y, x + 8, y + 8, pop_mix(bg, g_pop_style.acc2, 200), Z_POP_ICON + 1);
    pop_quad(x + 1, y + 1, x + 7, y + 7, pop_mix(bg, g_pop_style.acc, 160), Z_POP_ICON);
    if (set) pop_quad(x + 3, y + 2, x + 4, y + 5, g_pop_style.txt, Z_POP_ICON - 1);
    else pop_quad(x + 3, y + 3, x + 5, y + 5, g_pop_style.txt, Z_POP_ICON - 1);
}

/* --- the list --- */
static void set_words(const om_sv *sv, const om_ps_set *set, char name[40], char value[16])
{
    if (set->alt) strcpy(name, "Kept copies");
    else if (set->n) om_pd_bup_date(set->newest, name);
    else strcpy(name, "Empty set");
    if (set->set && !set->alt) {
        char *o = pop_cat(name + strlen(name), " \xC2\xB7 slot ");
        o[0] = SLOT_DIGIT(sv->set[set->set].slot);
        o[1] = 0;
    }
    if (set->loaded) strcpy(value, "loaded");
    else if (set->alt) strcpy(value, "alt");
    else pop_cat_count(value, set->n, " save", " saves");
}

static void save_row(const om_sv *sv, const om_ps *saves, int i)
{
    const om_pbox *list = BOX(PB_LIST_S);
    int at = saves->top + i;
    pop_row row = pop_row_bar(list, i, at, at == saves->row);
    uint16_t ink = pop_row_ink(&row), value_ink = g_pop_style.dim;
    const om_sv_item *save;
    const om_ps_set *set;
    char name[40], value[16];
    om_ps_row(saves, (uint16_t)at, &save, &set);
    if (save) {
        pop_cat_max(name, save->d.name, NAME_LEN);
        om_pd_size(save, value);
    } else {
        set_words(sv, set, name, value);
        value_ink = set->loaded ? GREEN : set->alt ? g_pop_style.gold : g_pop_style.dim;
    }
    save_icon(list->x0 + 6, row.y + 2, set != 0, row.bg);
    pop_row_value(&row, value, list->x1 - 5, value_ink);
    row.sel = row.sel && saves->page == OM_PS_LIST;     /* behind a save's options its name stands still */
    pop_row_name(&row, name, list->x0 + 19, list->x1 - 8 - g_slot.row_value[row.slot].w, ink);
}

static const char *why_empty(const om_ps *saves)
{
    if (saves->list_rc)
        return om_sv_unformatted(saves->sv, saves->tab) ? pop_keys("Not formatted, so no saves: \1 formats it")
                                                       : om_sv_why(saves->list_rc);
    if (saves->tab != OM_SV_SD) return "No saves here";
    return saves->in_set ? "This set is empty" : "No saves on the card for this game";
}

static void save_list(const om_sv *sv, const om_ps *saves)
{
    const om_pbox *list = BOX(PB_LIST_S);
    int i;
    for (i = 0; i < (int)OM_PD_SAVE_ROWS && saves->top + i < saves->n_rows; i++) save_row(sv, saves, i);
    pop_scroll_thumb(list, saves->top, saves->n_rows, OM_PD_SAVE_ROWS);
    if (!saves->n_rows) pop_note(why_empty(saves), list);
}

/* --- the side panel --- */
static void side_action(pop_side *side, const om_ps *saves, uint16_t i)
{
    const om_pbox *box = side->box;
    int sel = i == saves->act_row;
    uint16_t bg = sel ? pop_bar_bg() : g_pop_style.ov_eff, ink = g_pop_style.txt;
    if (saves->acts[i] == OM_PSA_DELETE) ink = saves->armed && sel ? g_pop_style.gold : g_pop_style.err;
    if (sel) pop_quad(box->x0 + 1, side->y, box->x1 - 2, side->y + OM_PD_ROW_H - 1, bg, Z_POP_BAR);
    pop_text(&g_slot.side[side->n++], OM_FACE_SMALL, om_ps_act_label(saves, i), box->x1 - box->x0 - 9, ink, bg,
             box->x0 + 5, pop_base(side->y), 0);
    side->y += OM_PD_ROW_H;
}

static void side_actions(pop_side *side, const om_ps *saves)
{
    const om_sv_item *save = &saves->chosen;
    int two_lines = side->box->y1 - 2 * OM_PD_ROW_H + 1;
    char line[NAME_LEN + 1], comment[COMMENT_LEN + 3];
    uint16_t i;
    pop_cat_max(line, save->d.name, NAME_LEN);
    pop_side_title(side, line, g_pop_style.acc2);
    comment[0] = 0;
    if (save->d.comment[0]) pop_cat_quoted(comment, save->d.comment, COMMENT_LEN);
    pop_side_line(side, comment, g_pop_style.dim);
    for (i = 0; i < saves->n_acts && pop_side_fits(side); i++) side_action(side, saves, i);
    if (side->y < two_lines) side->y = two_lines;
    pop_side_wrap(side, save->dev == OM_SV_SD ? "Delete asks twice; the older set keeps a copy."
                  : "Delete asks twice and backs up first.", g_pop_style.dim);
}

static void side_dated(pop_side *side, const char *what, uint32_t minutes, uint16_t ink)
{
    char line[24];
    om_pd_bup_date(minutes, pop_cat(line, what));
    pop_side_line(side, line, ink);
}

static void side_save(pop_side *side, const om_sv_item *save)
{
    char line[24];
    pop_side_title(side, "DETAILS", g_pop_style.acc2);
    pop_cat_max(line, save->d.name, NAME_LEN);
    pop_side_line(side, line, g_pop_style.txt);
    if (save->d.comment[0]) {
        pop_cat_quoted(line, save->d.comment, COMMENT_LEN);
        pop_side_line(side, line, g_pop_style.dim);
    }
    om_pd_size(save, line);
    pop_side_line(side, line, g_pop_style.dim);
    if (save->d.date) side_dated(side, "Saved ", save->d.date, g_pop_style.dim);
    if (save->alt) pop_side_wrap(side, "A kept copy: another version of a save in this set.", g_pop_style.dim);
    pop_side_wrap(side, pop_keys("\1 shows what you can do with it."), g_pop_style.dim);
}

static void side_set_names(pop_side *side, const om_sv *sv, const om_ps_set *set)
{   /* its first four saves */
    char line[64], *o = line;
    uint32_t i, n = 0;
    for (i = 0; i < sv->n && n < 4u; i++) {
        const om_sv_item *save = &sv->it[i];
        if (save->set != set->set || save->alt != set->alt) continue;
        if (n++) o = pop_cat(o, ", ");
        o = pop_cat_max(o, save->d.name, NAME_LEN);
    }
    if (n) pop_side_wrap(side, line, g_pop_style.dim);
}

static void side_set(pop_side *side, const om_sv *sv, const om_ps_set *set)
{
    static const char k_loads[] = "Loads when you launch with slot ";
    const om_sv_set *card_set = &sv->set[set->set];
    char line[sizeof k_loads + 2], *o;
    const char *when = line;
    pop_side_title(side, "THIS SET", g_pop_style.acc2);
    if (set->n) side_dated(side, "Newest ", set->newest, g_pop_style.txt);
    side_set_names(side, sv, set);
    if (set->loaded) when = "In the console now: this game's set.";
    else if (set->alt) when = "Kept copies: other versions, never loaded.";
    else if (card_set->general) when = "Loads for games with no set of their own.";
    else if (!card_set->slot) when = "Loads next time you launch with slot 0.";
    else {
        o = pop_cat(line, k_loads);
        *o++ = SLOT_DIGIT(card_set->slot);
        pop_cat(o, ".");
    }
    pop_side_wrap(side, when, g_pop_style.dim);
}

static void save_side(const om_sv *sv, const om_ps *saves)
{
    pop_side side;
    const om_sv_item *save;
    const om_ps_set *set;
    pop_side_open(&side, PB_SIDE_S);
    if (saves->page == OM_PS_ACT) {
        side_actions(&side, saves);
        return;
    }
    om_ps_row(saves, saves->row, &save, &set);
    if (save) side_save(&side, save);
    else if (set) side_set(&side, sv, set);
    else pop_side_title(&side, saves->tab == OM_SV_SD ? "THE CARD" : saves->tab == OM_SV_CART ? "CARTRIDGE" : "CONSOLE",
                        g_pop_style.acc2);
}

/* --- Settings > Manage saves: the card's folders --- */
static void folder_row(const om_ps *saves, int i)
{   /* row 0: the import (psave.h) */
    const om_pbox *list = BOX(PB_LIST_S);
    int at = saves->folder_top + i;
    pop_row row = pop_row_bar(list, i, at, at == saves->folder_row);
    if (at) save_icon(list->x0 + 6, row.y + 2, 1, row.bg);
    pop_row_name(&row, at ? om_ps_folder_name(saves, (uint16_t)(at - 1)) : "Import from Rings / Kai...", list->x0 + 19,
                 list->x1 - 6, pop_row_ink(&row));
}

static void save_folders(const om_ps *saves)
{
    const om_pbox *list = BOX(PB_LIST_S);
    pop_side side;
    char line[40];
    uint32_t i;
    for (i = 0; i < OM_PD_SAVE_ROWS && saves->folder_top + i <= saves->n_folders; i++) folder_row(saves, (int)i);
    pop_scroll_thumb(list, saves->folder_top, saves->n_folders + 1u, OM_PD_SAVE_ROWS);
    if (!saves->n_folders && saves->folder_top + 1u < OM_PD_SAVE_ROWS)
        pop_text(&g_slot.row[1], OM_FACE_SMALL, "No saves on the card yet", list->x1 - list->x0 - 10, g_pop_style.dim,
                 g_pop_style.ov_eff, list->x0 + 6, pop_base(list->y0 + OM_PD_ROW_H + 1), 0);
    pop_side_open(&side, PB_SIDE_S);
    pop_side_title(&side, "GAMES", g_pop_style.acc2);
    pop_cat_count(line, saves->n_folders, " folder of saves", " folders of saves");
    pop_side_line(&side, line, g_pop_style.txt);
    if (!saves->folder_row) {
        pop_side_wrap(&side, pop_keys("\1 picks Rings and Kai saves to copy into Aether."), g_pop_style.dim);
        return;
    }
    pop_side_line(&side, om_ps_folder(saves, (uint16_t)(saves->folder_row - 1u)), g_pop_style.dim);
    pop_side_line(&side, pop_keys("\1 opens its saves."), g_pop_style.dim);
    pop_side_wrap(&side, "Console and Cartridge list every save.", g_pop_style.dim);
}

/* --- the popup --- */
typedef struct { uint32_t used, total; } blocks;

static blocks device_blocks(const om_ps *saves)
{   /* a cartridge's BUP_Stat is slow: asked only when the tab, the list or an operation's result changed */
    static uint32_t s_asked_for;
    static blocks s_answer;
    uint32_t now = (uint32_t)saves->tab | (uint32_t)saves->n_rows << 2 | (uint32_t)saves->msg_kind << 12
                   | (uint32_t)(uint8_t)saves->msg[0] << 16 | (uint32_t)saves->page << 24 | 1u << 31;
    om_bram_info info;
    uint32_t free_blocks = 0, block_size = 0;
    if (now == s_asked_for) return s_answer;
    s_asked_for = now;
    s_answer.used = s_answer.total = 0;
    if (om_bram_use(saves->tab == OM_SV_CART ? 1u : 0u) == 0 && om_bram_info_get(0, &info) == 0 &&
        om_bram_stat(&free_blocks, &block_size) == 0) {
        s_answer.total = info.totalblock;
        s_answer.used = info.totalblock > free_blocks ? info.totalblock - free_blocks : 0;
    }
    return s_answer;
}

static blocks meter_of(const om_ps *saves, char words[40])
{
    blocks device = { 0, 0 };
    words[0] = 0;
    if (saves->page == OM_PS_GAMES) return device;
    if (saves->tab == OM_SV_SD) {
        if (saves->in_set) pop_cat_count(words, saves->n_rows, " save", " saves");
        else pop_cat_count(words, saves->n_sets, " save set", " save sets");
    } else if (!saves->list_rc) {
        device = device_blocks(saves);
        if (device.total) pop_cat(pop_cat_n(pop_cat(pop_cat_n(words, device.used), " / "), device.total), " blocks");
    }
    return device;
}

static void bottom_line(const om_ps *saves)
{
    int in_set = saves->tab == OM_SV_SD && saves->in_set, sets = saves->tab == OM_SV_SD && !saves->in_set;
    if (saves->page != OM_PS_GAMES && om_ps_pending(saves)) pop_message("Working - keep the power on", g_pop_style.gold);
    else if (saves->msg_kind != OM_PSM_NONE)
        pop_message(saves->msg, saves->msg_kind == OM_PSM_ERR ? g_pop_style.err
                    : saves->msg_kind == OM_PSM_ASK && saves->page != OM_PS_GAMES ? g_pop_style.gold : g_pop_style.txt);
    else if (saves->page == OM_PS_GAMES) pop_footer(PF_SAVE_GAMES);
    else if (saves->page == OM_PS_ACT) pop_footer(PF_SAVE_ACT);
    else if (sets) pop_footer(saves->global ? PF_SAVE_SETS_B : PF_SAVE_SETS);
    else pop_footer(in_set || saves->global ? PF_SAVE_LIST_B : PF_SAVE_LIST);
}

void draw_saves(const om_pop_state *g)
{
    const om_ps *saves = &g->ps;
    char words[40];
    blocks device;
    if (saves->page == OM_PS_IMP) {
        draw_import(g);
        return;
    }
    device = meter_of(saves, words);
    pop_panel();
    pop_header(g, "MANAGE SAVES", 0);
    if (words[0]) pop_meter(words, device.used, device.total, g_pop_style.acc2);
    if (saves->page == OM_PS_GAMES) save_folders(saves);
    else {
        device_tabs(saves);
        save_list(g->sv, saves);
        save_side(g->sv, saves);
    }
    bottom_line(saves);
}
