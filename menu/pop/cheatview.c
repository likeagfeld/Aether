/* menu/pop/cheatview.c -- the Cheats popup: the list, a cheat's choices, its codes, and typing a name or a code.
 * BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "chedit.h"
#include "chkai.h"
#include "popaint.h"

#define DOT " \xC2\xB7 "

_Static_assert(OM_CH_MAX_CHEATS == 255u && OM_CH_MAX_CODES == 512u, "OM_CEM_FILEFULL's text names both");
static const char *editor_message(const om_ced *editor)
{
    switch (editor->msg) {
    case OM_CEM_FULL:     return "No room: turn another cheat off first";
    case OM_CEM_BAD:      return om_chk_why(editor->why);
    case OM_CEM_READONLY: return "CHEATS.PAK does not read: fix it on a PC";
    case OM_CEM_KAI:      return "A built-in cheat: its codes are read only";
    case OM_CEM_FILEFULL: return "Full: 255 cheats, 512 codes a game";
    case OM_CEM_ASK:      return pop_keys("Press \3 again to delete");
    case OM_CEM_NAME:     return "Type a name first";
    case OM_CEM_LABEL:    return "A heading, not a cheat";
    case OM_CEM_LAST:     return "A cheat needs one code: delete the cheat";
    case OM_CEM_REQ:      return "Required: on with any other cheat";
    default:              return "";
    }
}

static void code_text(const om_ch_code *code, char out[24])
{   /* chedit.c's "AAAAAAAA:VVVV:TT", spaced */
    om_ced one;
    char raw[18];
    memset(&one, 0, sizeof one);
    one.addr = code->addr;
    one.val = code->value;
    one.cmd = code->cmd;
    om_ced_code_text(&one, raw);
    raw[8] = raw[13] = 0;
    pop_cat(pop_cat(pop_cat(pop_cat(pop_cat(out, raw), " : "), raw + 9), " : "), raw + 14);
}

/* --- the list --- */
static void cheat_row(const om_ced *editor, uint32_t i)
{   /* its name, and at the right its state: On / Off, or a family's "4 on >" */
    const om_ch_cheat *cheat = &editor->f->cheat[i];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_row row = pop_row_bar(list, (int)(i - editor->top), (int)i, i == editor->row);
    int users = (cheat->flags & OM_CH_USER) != 0, right = list->x1 - (users ? 14 : 4);
    char state[24];
    if (cheat->flags & OM_CH_HEADER) {
        pop_row_name(&row, cheat->name, list->x0 + 6, list->x1 - 4, g_pop_style.acc2);
        return;
    }
    om_ced_row_state(editor, i, state, sizeof state);
    pop_row_name(&row, cheat->name, list->x0 + 6, right - 42, pop_row_ink(&row));
    pop_row_value(&row, state, right, cheat->nvar ? g_pop_style.txt : (cheat->flags & OM_CH_ON) ? GREEN : g_pop_style.dim);
    if (users) {
        om_ut_colors(&g_slot.star, g_pop_style.gold, row.bg, g_pop_vis);
        om_ut_draw(&g_slot.star, list->x1 - 11, row.y + (OM_PD_ROW_H - g_slot.star.h) / 2, 0, Z_POP_TEXT);
    }
}

static void cheat_list(const om_ced *editor)
{
    const om_pbox *list = BOX(PB_LIST_C);
    uint32_t i, n = editor->f->ncheats;
    if (!n) pop_note(editor->ro ? "CHEATS.PAK does not read" : pop_keys("No cheats yet: \4 adds one"), list);
    for (i = editor->top; i < n && i < editor->top + OM_PD_CHEAT_ROWS; i++) cheat_row(editor, i);
    pop_scroll_thumb(list, editor->top, n, OM_PD_CHEAT_ROWS);
}

static void side_code(pop_side *side, const om_ch_code *code)
{
    const om_pbox *box = side->box;
    uint16_t bg = pop_tint(POP_BLACK, 120);
    char text[24];
    pop_quad(box->x0 + 2, side->y, box->x1 - 4, side->y + OM_PD_ROW_H - 2, bg, Z_POP_BAR);
    code_text(code, text);
    if (side->n < N_SIDE)
        pop_text(&g_slot.side[side->n++], OM_FACE_SMALL, text, box->x1 - box->x0 - 10, g_pop_style.txt, bg, box->x0 + 6,
                 pop_base(side->y), 0);
    side->y += OM_PD_ROW_H;
}

static void side_codes(pop_side *side, const om_ch_file *file, const om_ch_cheat *cheat)
{   /* the first three, and what turning it on takes */
    char line[64], *o = pop_cat(line, (cheat->flags & OM_CH_USER) ? "Added by you" DOT : "Built in" DOT);
    uint32_t k;
    pop_cat_count(o, cheat->count, " code", " codes");
    pop_side_line(side, line, g_pop_style.dim);
    for (k = 0; k < cheat->count && k < 3u; k++) {
        if (side->y + OM_PD_ROW_H - 1 > side->box->y1 - 2 * OM_PD_ROW_H) break;   /* room for the slots line */
        side_code(side, &file->code[cheat->first + k]);
    }
    if (cheat->count > k) {
        pop_cat(pop_cat_n(pop_cat(line, "+"), cheat->count - k), " more");
        pop_side_line(side, line, g_pop_style.dim);
    }
    o = pop_cat(line, (cheat->flags & OM_CH_REQ) ? "On with any cheat: uses "
                      : (cheat->flags & OM_CH_ON) ? "On: uses " : "Turning it on uses ");
    pop_cat_count(o, cheat->count, " slot.", " slots.");
    pop_side_wrap(side, line, g_pop_style.dim);
}

static void side_family(pop_side *side, const om_ch_file *file, uint32_t i)
{
    char line[64], *o = pop_cat_n(pop_cat(pop_cat_n(line, om_ch_nticked(file, i)), " of "), file->cheat[i].nvar);
    om_pd_keys(o, (uint32_t)(line + sizeof line - o), " ticked. \1: the checklist");
    pop_side_wrap(side, line, g_pop_style.dim);
}

static void cheat_side(const om_ced *editor, int needs_cwx)
{
    const om_ch_file *file = editor->f;
    pop_side side;
    pop_side_open(&side, PB_SIDE_C);
    if (editor->row >= file->ncheats) {
        pop_side_title(&side, "CHEATS", g_pop_style.acc2);
        pop_side_wrap(&side, editor->ro ? "This file does not read: nothing can change."
                      : pop_keys("\4 adds your own cheat."), g_pop_style.dim);
    } else {
        const om_ch_cheat *cheat = &file->cheat[editor->row];
        pop_side_title(&side, "SELECTED", g_pop_style.acc2);
        pop_side_wrap(&side, cheat->name, g_pop_style.txt);
        if (cheat->nvar) side_family(&side, file, editor->row);
        if (cheat->flags & OM_CH_HEADER) pop_side_line(&side, "A heading", g_pop_style.dim);
        else side_codes(&side, file, cheat);
    }
    if (needs_cwx) {                                    /* on the last line */
        int last = side.box->y1 - OM_PD_ROW_H + 1;
        if (side.y < last) side.y = last;
        pop_side_line(&side, "Cheats need CWX loader", g_pop_style.err);
    }
}

/* --- a cheat's pages --- */
static void cheat_choices(const om_ced *editor)
{   /* a family's checklist: "[x] NAME" and its amount ("x 50", the highlighted "< x 50 >", "-" not ticked) */
    const om_ch_cheat *cheat = &editor->f->cheat[editor->cheat];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_side side;
    char name[OM_CED_ROW], amount[OM_CED_ROW];
    uint32_t i, top = editor->ctop;
    for (i = top; i < cheat->nvar && i < top + OM_PD_CHEAT_ROWS; i++) {
        pop_row row = pop_row_bar(list, (int)(i - top), (int)i, i == editor->crow);
        om_ced_var_text(editor, i, name, sizeof name, amount, sizeof amount);
        pop_row_name(&row, name, list->x0 + 6, list->x1 - 50, pop_row_ink(&row));
        pop_row_value(&row, amount, list->x1 - 4, amount[0] == '-' ? g_pop_style.dim : g_pop_style.txt);
    }
    pop_scroll_thumb(list, top, cheat->nvar, OM_PD_CHEAT_ROWS);
    om_ced_vars_head(editor, name, sizeof name, amount, sizeof amount);
    pop_side_open(&side, PB_SIDE_C);
    pop_side_title(&side, "CHOICES", g_pop_style.acc2);
    pop_side_wrap(&side, cheat->name, g_pop_style.txt);
    pop_side_line(&side, name, g_pop_style.dim);
    pop_side_line(&side, amount, g_pop_style.dim);
    if (om_ch_has_amounts(editor->f, editor->cheat))
        pop_side_wrap(&side, "Left/Right: the amount of a ticked one.", g_pop_style.dim);
}

static void cheat_codes(const om_ced *editor)
{
    const om_ch_cheat *cheat = &editor->f->cheat[editor->cheat];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_side side;
    uint32_t i, top = editor->ctop;
    for (i = top; i < cheat->count && i < top + OM_PD_CHEAT_ROWS; i++) {
        pop_row row = pop_row_bar(list, (int)(i - top), (int)i, i == editor->crow);
        char code[24];
        code_text(&editor->f->code[cheat->first + i], code);
        pop_row_name(&row, code, list->x0 + 8, list->x1 - 4, pop_row_ink(&row));
    }
    pop_scroll_thumb(list, top, cheat->count, OM_PD_CHEAT_ROWS);
    pop_side_open(&side, PB_SIDE_C);
    pop_side_title(&side, "CODES", g_pop_style.acc2);
    pop_side_wrap(&side, cheat->name, g_pop_style.txt);
    pop_side_line(&side, "Address : value : type", g_pop_style.dim);
}

/* --- typing --- */
#define TYPED_X (BOX(PB_LIST_C)->x0 + 10)
#define TYPED_W (BOX(PB_LIST_C)->x1 - TYPED_X)

static int typed_line(const char *line, const char *before, const char *lit, int y)
{   /* the line, lit under the cursor after `before`; returns the cursor's x */
    int cursor_x = TYPED_X + om_uf_width(&om_face_title, before), cursor_w = om_uf_width(&om_face_title, lit);
    pop_quad(cursor_x - 1, y - 2, cursor_x + cursor_w, y + om_uf_height(&om_face_title) - 1, g_pop_style.acc2, Z_POP_BAR);
    pop_text(&g_slot.typed, OM_FACE_TITLE, line, TYPED_W, g_pop_style.txt, g_pop_style.ov_eff, TYPED_X, y + om_face_title.asc,
             0);
    return cursor_x;
}

static const char k_wheel[] = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.!%&'()/:+?";   /* chedit.c's */
#define WHEEL_N (sizeof k_wheel - 1u)

static void wheel_letter(om_ut *slot, uint32_t at, int x, int base)
{
    char letter[2] = { k_wheel[at % WHEEL_N], 0 };
    if (letter[0] == ' ') letter[0] = '_';
    pop_text(slot, OM_FACE_SMALL, letter, 0, g_pop_style.dim, g_pop_style.ov_eff, x, base, 0);
}

static uint32_t wheel_find(char c)
{
    const char *found = strchr(k_wheel, c);
    return found ? (uint32_t)(found - k_wheel) : 0;
}

static void cheat_name_page(const om_ced *editor)
{   /* the letter under the cursor lit, the wheel's next and previous above and below it */
    char name[OM_CH_MAX_NAME + 2], before[OM_CH_MAX_NAME + 2], lit[2] = { 0, 0 };
    int y = BOX(PB_LIST_C)->y0 + 30, below = y + om_uf_height(&om_face_title) + 1 + om_face_small.asc;
    int k, cursor_x, at = editor->npos, n = (int)strlen(editor->name);
    uint32_t wheel;
    pop_side side;
    memcpy(name, editor->name, (size_t)n + 1);
    if (at >= n) { name[at] = ' '; name[at + 1] = 0; }
    for (k = 0; k < at; k++) before[k] = name[k] == ' ' ? '_' : name[k];
    before[k] = 0;
    lit[0] = name[at] == ' ' ? 'M' : name[at];
    cursor_x = typed_line(name, before, lit, y);
    wheel = wheel_find(name[at]);
    wheel_letter(&g_slot.up, wheel + 1u, cursor_x, y - 4);
    wheel_letter(&g_slot.down, wheel + WHEEL_N - 1u, cursor_x, below);
    pop_side_open(&side, PB_SIDE_C);
    pop_side_title(&side, editor->is_new ? "NEW CHEAT" : "RENAME", g_pop_style.acc2);
    pop_side_wrap(&side, "Up/Down change the letter, Left/Right move.", g_pop_style.dim);
    pop_side_wrap(&side, pop_keys(editor->is_new ? "\1 goes on to its first code." : "\1 keeps the name."),
                  g_pop_style.dim);
}

static void code_page_line(int i, const char *s, int clip_w, uint16_t fg, int base)
{
    pop_text(&g_slot.row[i], OM_FACE_SMALL, s, clip_w, fg, g_pop_style.ov_eff, TYPED_X, base, 0);
}

static void cheat_code_page(const om_ced *editor)
{   /* ADDRESS  VALUE  TYPE, the digit being changed lit */
    static const char *const k_type_words[4] = { "00 write once at boot", "01 keep writing 16 bits",
                                                 "03 keep writing 8 bits", "0D only while this word matches" };
    char line[18], before[18], lit[3] = { 0, 0, 0 };
    int at = editor->field + (editor->field >= 8) + (editor->field >= 12), k;
    int y = BOX(PB_LIST_C)->y0 + 26, row = y + 24;
    pop_side side;
    om_ced_code_text(editor, line);
    line[8] = line[13] = ' ';
    memcpy(before, line, (size_t)at);
    before[at] = 0;
    lit[0] = line[at];
    if (editor->field >= 12) lit[1] = line[at + 1];     /* the type: both its digits */
    typed_line(line, before, lit, y);
    code_page_line(1, "Address  Value  Type", 0, g_pop_style.dim, y - 6);
    for (k = 0; k < 4; k++)
        if (om_ced_types[k] == editor->cmd) code_page_line(2, k_type_words[k], TYPED_W, g_pop_style.acc2, pop_base(row));
    code_page_line(3, "Game RAM 06004000-060FFFFF,", TYPED_W, g_pop_style.dim, pop_base(row + OM_PD_ROW_H));
    code_page_line(4, "00200000-002FFFFF; 16-bit codes even.", TYPED_W, g_pop_style.dim, pop_base(row + 2 * OM_PD_ROW_H));
    pop_side_open(&side, PB_SIDE_C);
    pop_side_title(&side, "CODE FOR", g_pop_style.acc2);
    pop_side_wrap(&side, editor->is_new == 1 ? editor->name : editor->f->cheat[editor->cheat].name, g_pop_style.txt);
    pop_side_wrap(&side, "Left/Right pick a digit, Up/Down change it.", g_pop_style.dim);
    pop_side_wrap(&side, pop_keys("\1 checks it first."), g_pop_style.dim);
}

/* --- the popup --- */
static void bottom_line(const om_pop_state *g, const om_ced *editor)
{
    if (g->saving) pop_message("Saving CHEATS.PAK - keep the power on", g_pop_style.gold);
    else if (g->msg[0] && g->save_failed)
        pop_message(pop_keys("Not saved" DOT "\2 again leaves without saving"), g_pop_style.err);
    else if (g->msg[0]) pop_message(g->msg, g_pop_style.txt);
    else if (editor->msg != OM_CEM_NONE)
        pop_message(editor_message(editor), editor->msg == OM_CEM_ASK ? g_pop_style.gold : g_pop_style.err);
    else switch (editor->page) {
    case OM_CE_LIST:  pop_footer(editor->dirty ? PF_CHEAT_LIST_SAVE : PF_CHEAT_LIST); break;
    case OM_CE_CODES: pop_footer(PF_CHEAT_CODES); break;
    case OM_CE_VARS:  pop_footer(PF_CHEAT_VARS); break;
    case OM_CE_NAME:  pop_footer(PF_CHEAT_NAME); break;
    default:          pop_footer(PF_CHEAT_CODE); break;
    }
}

void draw_cheats(const om_pop_state *g)
{
    const om_ced *editor = &g->pc.ed;
    char left[32];
    pop_cat(pop_cat_n(left, om_ced_left(editor)), " codes left");
    pop_panel();
    pop_header(g, "CHEATS", 0);
    pop_meter(left, om_ced_active(editor), editor->cap, GREEN);
    switch (editor->page) {
    case OM_CE_CODES: cheat_codes(editor); break;
    case OM_CE_NAME:  cheat_name_page(editor); break;
    case OM_CE_CODE:  cheat_code_page(editor); break;
    case OM_CE_VARS:  cheat_choices(editor); break;
    default:          cheat_list(editor); cheat_side(editor, g->req.cheat_jhl); break;
    }
    bottom_line(g, editor);
}
