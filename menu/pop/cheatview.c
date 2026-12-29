/* menu/pop/cheatview.c -- the Cheats popup: the list, a cheat's choices, its codes, and typing a name or a code.
 * BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "chedit.h"
#include "chkai.h"
#include "popaint.h"

static const char *editor_message(const om_ced *e)
{
    switch (e->msg) {
    case OM_CEM_FULL:     return "No room: turn another cheat off first";
    case OM_CEM_BAD:      return om_chk_why(e->why);
    case OM_CEM_READONLY: return "CHEATS.PAK does not read: fix it on a PC";
    case OM_CEM_KAI:      return "A built-in cheat: its codes are read only";
    case OM_CEM_FILEFULL: return "Full: 128 cheats, 512 codes a game";
    case OM_CEM_ASK:      return pop_keys("Press \3 again to delete");
    case OM_CEM_NAME:     return "Type a name first";
    case OM_CEM_LABEL:    return "A heading, not a cheat";
    case OM_CEM_LAST:     return "A cheat needs one code: delete the cheat";
    case OM_CEM_REQ:      return "Required: on with any other cheat";
    default:              return "";
    }
}

static void code_text(const om_ch_code *c, char out[24])
{
    om_ced one;
    char raw[18];
    memset(&one, 0, sizeof one);
    one.addr = c->addr; one.val = c->value; one.cmd = c->cmd;
    om_ced_code_text(&one, raw);                                    /* "AAAAAAAA:VVVV:TT" */
    memcpy(out, raw, 8); memcpy(out + 8, " : ", 3); memcpy(out + 11, raw + 9, 4); memcpy(out + 15, " : ", 3);
    memcpy(out + 18, raw + 14, 2); out[20] = 0;
}

static void cheat_list(om_pop_state *g, uint16_t vis)
{
    const om_ced *editor = &g->pc.ed;
    const om_ch_file *file = editor->f;
    const om_pbox *list = BOX(PB_LIST_C);
    uint32_t top = editor->top, i, vis_rows = OM_PD_CHEAT_ROWS;   /* the model's window (pcheat.c: ed.vpage) */
    if (!file->ncheats)
        pop_note(editor->ro ? "CHEATS.PAK does not read" : pop_keys("No cheats yet: \4 adds one"), list, g_style.dim,
                 vis);
    for (i = top; i < file->ncheats && i < top + vis_rows; i++) {
        const om_ch_cheat *cheat = &file->cheat[i];
        int r = (int)(i - top), y = list->y0 + r * OM_PD_ROW_H, sel = i == editor->row,
            heading = (cheat->flags & OM_CH_HEADER) != 0;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        if (heading) {
            pop_row_name(r, cheat->name, list->x0 + 6, list->x1 - 4, pop_base(y), sel, g_style.acc2, bg, vis);
            continue;
        }
        {   /* the name, and at the right its state: On / Off, a family's "4 on >" (A opens its checklist) */
            char state[24];
            int right = (cheat->flags & OM_CH_USER) ? list->x1 - 14 : list->x1 - 4;
            om_ced_row_state(editor, i, state, sizeof state);
            pop_row_name(r, cheat->name, list->x0 + 6, right - 42, pop_base(y), sel, sel ? g_style.txt : g_style.row,
                         bg, vis);
            pop_text(&g_slot.row_value[r], OM_FACE_SMALL, state, 0, cheat->nvar ? g_style.txt
                     : (cheat->flags & OM_CH_ON)
                     ? GREEN : g_style.dim, bg, vis,
                 right, pop_base(y), 1);
        }
        if (cheat->flags & OM_CH_USER) {
            om_ut_colors(&g_slot.star, g_style.gold, bg, vis);
            om_ut_draw(&g_slot.star, list->x1 - 11, y + (OM_PD_ROW_H - g_slot.star.h) / 2, 0, Z_POP_TEXT);
        }
    }
    pop_scroll_thumb(list, top, file->ncheats, vis_rows);
}

/* a family's checklist: "[x] NAME" and its amount at the right ("x 50", the highlighted "< x 50 >", "-" not ticked) */
static void cheat_choices(om_pop_state *g, uint16_t vis)
{
    const om_ced *editor = &g->pc.ed;
    const om_ch_cheat *cheat = &editor->f->cheat[editor->cheat];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    char name[OM_CED_ROW], amount[OM_CED_ROW];
    uint32_t i, top = editor->ctop;
    for (i = top; i < cheat->nvar && i < top + OM_PD_CHEAT_ROWS; i++) {
        int r = (int)(i - top), y = list->y0 + r * OM_PD_ROW_H, sel = i == editor->crow;
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        om_ced_var_text(editor, i, name, sizeof name, amount, sizeof amount);
        pop_row_name(r, name, list->x0 + 6, list->x1 - 50, pop_base(y), sel, sel ? g_style.txt : g_style.row, bg, vis);
        pop_text(&g_slot.row_value[r], OM_FACE_SMALL, amount, 0, amount[0] == '-' ? g_style.dim : g_style.txt, bg, vis,
                 list->x1 - 4, pop_base(y), 1);
    }
    pop_scroll_thumb(list, top, cheat->nvar, OM_PD_CHEAT_ROWS);
    pop_divider(side.b);
    om_ced_vars_head(editor, name, sizeof name, amount, sizeof amount);
    pop_side_line(&side, "CHOICES", g_style.acc2, 1);
    pop_side_wrap(&side, cheat->name, g_style.txt);
    pop_side_line(&side, name, g_style.dim, 0);
    pop_side_line(&side, amount, g_style.dim, 0);
    if (om_ch_has_amounts(editor->f, editor->cheat))
        pop_side_wrap(&side, "Left/Right: the amount of a ticked one.", g_style.dim);
}

static void cheat_side(om_pop_state *g, uint16_t vis)
{
    const om_ced *editor = &g->pc.ed;
    const om_ch_file *file = editor->f;
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    char line[64], *o;
    uint32_t k;
    pop_divider(side.b);
    if (!file->ncheats || editor->row >= file->ncheats) {
        pop_side_line(&side, "CHEATS", g_style.acc2, 1);
        pop_side_wrap(&side, editor->ro ? "This file does not read: nothing can change."
                      : pop_keys("\4 adds your own cheat."), g_style.dim);
    } else {
        const om_ch_cheat *cheat = &file->cheat[editor->row];
        pop_side_line(&side, "SELECTED", g_style.acc2, 1);
        pop_side_wrap(&side, cheat->name, g_style.txt);
        if (cheat->nvar) {                                  /* version 3: a family -- how many ticked, A opens it */
            o = line;
            om_ced_put_u(&o, om_ch_nticked(file, editor->row));
            strcpy(o, " of ");
            o += 4;
            om_ced_put_u(&o, cheat->nvar);
            om_pd_keys(o, (uint32_t)(line + sizeof line - o), " ticked. \1: the checklist");
            pop_side_wrap(&side, line, g_style.dim);
        }
        if (cheat->flags & OM_CH_HEADER) pop_side_line(&side, "A heading", g_style.dim, 0);
        else {
            o = line;
            strcpy(o, (cheat->flags & OM_CH_USER) ? "Added by you \xC2\xB7 " : "Built in \xC2\xB7 ");
            o += strlen(o);
            om_ced_put_u(&o, cheat->count);
            strcpy(o, cheat->count == 1 ? " code" : " codes");
            pop_side_line(&side, line, g_style.dim, 0);
            for (k = 0; k < cheat->count && k < 3u; k++) {
                char code[24];
                if (side.y + OM_PD_ROW_H - 1 > side.b->y1 - 2 * OM_PD_ROW_H) break;   /* room for the slots line */
                pop_quad(side.b->x0 + 2, side.y, side.b->x1 - 4, side.y + OM_PD_ROW_H - 2,
                         pop_mix(g_style.ov_eff, 0x8000u, 120), Z_POP_BAR);
                code_text(&file->code[cheat->first + k], code);
                if (side.n < N_SIDE) {
                    om_ut *t = &g_slot.side[side.n++];
                    pop_text(t, OM_FACE_SMALL, code, side.b->x1 - side.b->x0 - 10, g_style.txt,
                             pop_mix(g_style.ov_eff, 0x8000u, 120), vis,
                         side.b->x0 + 6, pop_base(side.y), 0);
                }
                side.y += OM_PD_ROW_H;
            }
            if (cheat->count > k) {
                o = line; *o++ = '+'; om_ced_put_u(&o, cheat->count - k); strcpy(o, " more");
                pop_side_line(&side, line, g_style.dim, 0);
            }
            o = line;
            strcpy(o, (cheat->flags & OM_CH_REQ) ? "On with any cheat: uses " : (cheat->flags & OM_CH_ON) ? "On: uses "
                                                                                          : "Turning it on uses ");
            o += strlen(o);
            om_ced_put_u(&o, cheat->count);
            strcpy(o, cheat->count == 1 ? " slot." : " slots.");
            pop_side_wrap(&side, line, g_style.dim);
        }
    }
    if (g->req.cheat_jhl) {                                       /* the last line: why they will not run */
        side.y = side.b->y1 - OM_PD_ROW_H + 1 > side.y ? side.b->y1 - OM_PD_ROW_H + 1 : side.y;
        pop_side_line(&side, "Cheats need CWX loader", g_style.err, 0);
    }
}

static void cheat_codes(om_pop_state *g, uint16_t vis)
{   /* a user cheat's codes, one a row */
    const om_ced *editor = &g->pc.ed;
    const om_ch_cheat *cheat = &editor->f->cheat[editor->cheat];
    const om_pbox *list = BOX(PB_LIST_C);
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    uint32_t i, top = editor->ctop;
    for (i = top; i < cheat->count && i < top + OM_PD_CHEAT_ROWS; i++) {
        int r = (int)(i - top), y = list->y0 + r * OM_PD_ROW_H, sel = i == editor->crow;
        char code[24];
        uint16_t bg = pop_row_bar(list->x0, list->x1, y, sel);
        code_text(&editor->f->code[cheat->first + i], code);
        pop_row_name(r, code, list->x0 + 8, list->x1 - 4, pop_base(y), sel, sel ? g_style.txt : g_style.row, bg, vis);
    }
    pop_scroll_thumb(list, top, cheat->count, OM_PD_CHEAT_ROWS);
    pop_divider(side.b);
    pop_side_line(&side, "CODES", g_style.acc2, 1);
    pop_side_wrap(&side, cheat->name, g_style.txt);
    pop_side_line(&side, "Address : value : type", g_style.dim, 0);
}

static void cheat_name_page(om_pop_state *g, uint16_t vis)
{   /* the cheat's name on a character wheel: the letter under the cursor lit, the next and previous above and below */
    static const char k_wheel[] = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.!%&'()/:+?";   /* chedit.c's wheel */
    const om_ced *editor = &g->pc.ed;
    const om_pbox *list = BOX(PB_LIST_C);
    char name[OM_CH_MAX_NAME + 2], before[OM_CH_MAX_NAME + 2], one[2] = { 0, 0 };
    int x0 = list->x0 + 10, y = list->y0 + 30, cursor_x, cursor_w, k, n = (int)strlen(editor->name);
    const char *found;
    uint32_t at, wheel_n = sizeof k_wheel - 1u;
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    memcpy(name, editor->name, (size_t)n + 1);
    if (editor->npos >= n) { name[editor->npos] = ' '; name[editor->npos + 1] = 0; }
    for (k = 0; k < editor->npos; k++) before[k] = name[k] == ' ' ? '_' : name[k];
    before[k] = 0;
    cursor_x = x0 + om_uf_width(&om_face_title, before);
    one[0] = name[editor->npos] == ' ' ? 'M' : name[editor->npos];
    cursor_w = om_uf_width(&om_face_title, one);
    pop_quad(cursor_x - 1, y - 2, cursor_x + cursor_w, y + om_uf_height(&om_face_title) - 1, g_style.acc2, Z_POP_BAR);
    pop_text(&g_slot.typed, OM_FACE_TITLE, name, list->x1 - x0, g_style.txt, g_style.ov_eff, vis, x0,
             y + om_face_title.asc,
             0);
    found = strchr(k_wheel, name[editor->npos]);
    at = found ? (uint32_t)(found - k_wheel) : 0;
    one[0] = k_wheel[(at + 1u) % wheel_n];
    pop_text(&g_slot.up, OM_FACE_SMALL, one[0] == ' ' ? "_" : one, 0, g_style.dim, g_style.ov_eff, vis, cursor_x, y - 4,
             0);
    one[0] = k_wheel[(at + wheel_n - 1u) % wheel_n];
    pop_text(&g_slot.down, OM_FACE_SMALL, one[0] == ' ' ? "_" : one, 0, g_style.dim, g_style.ov_eff, vis, cursor_x,
         y + om_uf_height(&om_face_title) + 1 + om_face_small.asc, 0);
    pop_divider(side.b);
    pop_side_line(&side, editor->is_new ? "NEW CHEAT" : "RENAME", g_style.acc2, 1);
    pop_side_wrap(&side, "Up/Down change the letter, Left/Right move.", g_style.dim);
    pop_side_wrap(&side, pop_keys(editor->is_new ? "\1 goes on to its first code." : "\1 keeps the name."),
                  g_style.dim);
}

static void cheat_code_page(om_pop_state *g, uint16_t vis)
{   /* ADDRESS : VALUE : TYPE, the digit being changed lit */
    static const char *const k_type_words[4] = { "00 write once at boot", "01 keep writing 16 bits",
                                                 "03 keep writing 8 bits",
                                       "0D only while this word matches" };
    const om_ced *editor = &g->pc.ed;
    const om_pbox *list = BOX(PB_LIST_C);
    char raw[18], show[24], before[24];
    int cur = editor->field + (editor->field >= 8) + (editor->field >= 12), k, o = 0, x0 = list->x0 + 10,
        y = list->y0 + 26, cursor_x, cursor_w, type;
    pop_side side = { BOX(PB_SIDE_C), BOX(PB_SIDE_C)->y0 + 2, 0, vis };
    om_ced_code_text(editor, raw);
    for (k = 0; raw[k]; k++) show[o++] = raw[k] == ':' ? ' ' : raw[k];
    show[o] = 0;
    memcpy(before, show, (size_t)cur);
    before[cur] = 0;
    cursor_x = x0 + om_uf_width(&om_face_title, before);
    {
        char one[3] = { show[cur], editor->field >= 12 ? show[cur + 1] : 0, 0 };
        cursor_w = om_uf_width(&om_face_title, one);
    }
    pop_quad(cursor_x - 1, y - 2, cursor_x + cursor_w, y + om_uf_height(&om_face_title) - 1, g_style.acc2, Z_POP_BAR);
    pop_text(&g_slot.typed, OM_FACE_TITLE, show, list->x1 - x0, g_style.txt, g_style.ov_eff, vis, x0,
             y + om_face_title.asc,
             0);
    pop_text(&g_slot.row[1], OM_FACE_SMALL, "Address  Value  Type", 0, g_style.dim, g_style.ov_eff, vis, x0, y - 6, 0);
    for (type = 0; type < 4; type++)
        if (om_ced_types[type] == editor->cmd)
            pop_text(&g_slot.row[2], OM_FACE_SMALL, k_type_words[type], list->x1 - x0, g_style.acc2, g_style.ov_eff,
                     vis, x0,
                     pop_base(y + 24), 0);
    pop_text(&g_slot.row[3], OM_FACE_SMALL, "Game RAM 06004000-060FFFFF,", list->x1 - x0, g_style.dim, g_style.ov_eff,
             vis,
             x0,
         pop_base(y + 24 + OM_PD_ROW_H), 0);
    pop_text(&g_slot.row[4], OM_FACE_SMALL, "00200000-002FFFFF; 16-bit codes even.", list->x1 - x0, g_style.dim,
             g_style.ov_eff, vis, x0,
         pop_base(y + 24 + 2 * OM_PD_ROW_H), 0);
    pop_divider(side.b);
    pop_side_line(&side, "CODE FOR", g_style.acc2, 1);
    pop_side_wrap(&side, editor->is_new == 1 ? editor->name : editor->f->cheat[editor->cheat].name, g_style.txt);
    pop_side_wrap(&side, "Left/Right pick a digit, Up/Down change it.", g_style.dim);
    pop_side_wrap(&side, pop_keys("\1 checks it first."), g_style.dim);
}

void draw_cheats(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    const om_ced *editor = &g->pc.ed;
    char meter[32], *o = meter;
    uint32_t active = om_ced_active(editor);
    om_ced_put_u(&o, om_ced_left(editor));
    strcpy(o, " codes left");
    pop_panel();
    pop_header(g, "CHEATS", 0, meter, active, editor->cap, GREEN, vis, frame);
    switch (editor->page) {
    case OM_CE_CODES: cheat_codes(g, vis); break;
    case OM_CE_NAME:  cheat_name_page(g, vis); break;
    case OM_CE_CODE:  cheat_code_page(g, vis); break;
    case OM_CE_VARS:  cheat_choices(g, vis); break;
    default:          cheat_list(g, vis); cheat_side(g, vis); break;
    }
    if (g->saving) pop_message("Saving CHEATS.PAK - keep the power on", g_style.gold, vis);
    else if (g->msg[0])
        pop_message(g->save_failed ? pop_keys("Not saved \xC2\xB7 \2 again leaves without saving") : g->msg,
                                g->save_failed ? g_style.err : g_style.txt, vis);
    else if (editor->msg != OM_CEM_NONE)
        pop_message(editor_message(editor), editor->msg == OM_CEM_ASK ? g_style.gold : g_style.err, vis);
    else if (editor->page == OM_CE_LIST) pop_footer(editor->dirty ? PF_CHEAT_LIST_SAVE : PF_CHEAT_LIST, vis);
    else if (editor->page == OM_CE_CODES) pop_footer(PF_CHEAT_CODES, vis);
    else if (editor->page == OM_CE_VARS) pop_footer(PF_CHEAT_VARS, vis);
    else pop_footer(editor->page == OM_CE_NAME ? PF_CHEAT_NAME : PF_CHEAT_CODE, vis);
}
