/* menu/launcher/chedit.c -- see chedit.h. BSD-3-Clause. */
#include <string.h>
#include "chedit.h"
#include "chkai.h"
#include "om_fmt.h"

const uint8_t om_ced_types[4] = { 0x00, 0x01, 0x03, 0x0D };
static const char k_wheel[] = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.!%&'()/:+?";
#define WHEEL (sizeof k_wheel - 1u)

static void clamp_list(om_ced *e)
{
    uint16_t n = e->f->ncheats;
    if (e->row >= n) e->row = n ? (uint16_t)(n - 1u) : 0;
    if (e->row < e->top) e->top = e->row;
    if (e->row >= e->top + OM_CE_VIS) e->top = (uint16_t)(e->row - OM_CE_VIS + 1u);
}

/* the checklist page's window over cheat e->cheat's variants */
static void clamp_vars(om_ced *e)
{
    uint16_t n = e->f->cheat[e->cheat].nvar;
    if (e->crow >= n) e->crow = n ? (uint16_t)(n - 1u) : 0;
    if (e->crow < e->ctop) e->ctop = e->crow;
    if (e->crow >= e->ctop + OM_CE_VIS) e->ctop = (uint16_t)(e->crow - OM_CE_VIS + 1u);
}

static void clamp_codes(om_ced *e)
{
    uint16_t n = e->f->cheat[e->cheat].count;
    if (e->crow >= n) e->crow = n ? (uint16_t)(n - 1u) : 0;
    if (e->crow < e->ctop) e->ctop = e->crow;
    if (e->crow >= e->ctop + OM_CE_VIS) e->ctop = (uint16_t)(e->crow - OM_CE_VIS + 1u);
}

void om_ced_open(om_ced *e, om_ch_file *f, int file_state)
{
    memset(e, 0, sizeof *e);
    e->f = f;
    if (file_state == 2) {
        memset(f, 0, sizeof *f);                       /* nothing shown, nothing saved */
        e->ro = 1;
    } else if (file_state == 1)
        memset(f, 0, sizeof *f);
    e->cap = (uint16_t)om_chk_cap(f);
}

uint32_t om_ced_active(const om_ced *e) { return om_chk_active(e->f); }

static void put_u(char **o, uint32_t v)
{
    char d[12];
    int k = 0;
    do { d[k++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (k) *(*o)++ = d[--k];
}

void om_ced_slots(const om_ced *e, char *out, uint32_t cap)
{
    char t[48], *o = t;
    uint32_t a = om_ced_active(e), left = a < e->cap ? e->cap - a : 0;
    put_u(&o, e->cap);
    memcpy(o, " - ", 3); o += 3;
    put_u(&o, a);
    memcpy(o, " = ", 3); o += 3;
    put_u(&o, left);
    strcpy(o, left == 1 ? " SLOT LEFT" : " SLOTS LEFT");
    strncpy(out, t, cap - 1);
    out[cap - 1] = 0;
}

int om_ced_is_var(const om_ced *e)
{
    return e->page == OM_CE_LIST && e->row < e->f->ncheats && e->f->cheat[e->row].nvar != 0;
}

void om_ced_row_text(const om_ced *e, uint32_t i, char *out, uint32_t cap)
{
    strncpy(out, e->f->cheat[i].name, cap - 1);
    out[cap - 1] = 0;
}

void om_ced_row_state(const om_ced *e, uint32_t i, char *out, uint32_t cap)
{
    char t[24], *o = t;
    const om_ch_cheat *c = &e->f->cheat[i];
    if (c->flags & OM_CH_HEADER)
        t[0] = 0;
    else if (c->flags & OM_CH_REQ)                     /* armed with any other cheat (chkai.c) */
        strcpy(t, "Auto");
    else if (c->nvar) {                                /* a family: how many ticked, and that A opens it */
        put_u(&o, om_ch_nticked(e->f, i));
        strcpy(o, " on \xE2\x80\xBA");
    } else
        strcpy(t, (c->flags & OM_CH_ON) ? "On" : "Off");
    strncpy(out, t, cap - 1);
    out[cap - 1] = 0;
}

uint32_t om_ced_left(const om_ced *e)
{
    uint32_t a = om_ced_active(e);
    return a < e->cap ? e->cap - a : 0u;
}

void om_ced_var_text(const om_ced *e, uint32_t v, char *name, uint32_t ncap, char *amt, uint32_t acap)
{
    char t[OM_CH_MAX_NAME + 8], lb[OM_CH_MAX_NAME + 1], a[16], *o;
    const om_ch_file *f = e->f;
    uint32_t i = e->cheat;
    int on = om_ch_ticked(f, i, v);
    strcpy(t, on ? "[x] " : "[ ] ");
    o = t + 4;
    if (om_ch_label(f, i, v, lb)) strcpy(o, lb);
    else { *o++ = '#'; put_u(&o, v + 1u); *o = 0; }
    o = a;
    if (!om_ch_has_amounts(f, i))
        *o = 0;
    else if (!on)
        strcpy(o, "-");
    else {
        int sel = v == e->crow;
        if (sel) { memcpy(o, "< ", 2); o += 2; }
        memcpy(o, "x ", 2); o += 2;
        put_u(&o, om_ch_amount_value(f, i, v));
        if (sel) { memcpy(o, " >", 2); o += 2; }
        *o = 0;
    }
    strncpy(name, t, ncap - 1);
    name[ncap - 1] = 0;
    strncpy(amt, a, acap - 1);
    amt[acap - 1] = 0;
}

void om_ced_vars_head(const om_ced *e, char *head, uint32_t hcap, char *corner, uint32_t ccap)
{
    char t[40], *o = t;
    put_u(&o, om_ch_nticked(e->f, e->cheat));
    strcpy(o, " on \xC2\xB7 ");
    o += strlen(o);
    put_u(&o, om_ced_left(e));
    strcpy(o, " codes left");
    strncpy(head, t, hcap - 1);
    head[hcap - 1] = 0;
    o = t;
    put_u(&o, e->crow + 1u);
    strcpy(o, " of ");
    o += 4;
    put_u(&o, e->f->cheat[e->cheat].nvar);
    *o = 0;
    strncpy(corner, t, ccap - 1);
    corner[ccap - 1] = 0;
}

void om_ced_code_text(const om_ced *e, char out[18])
{
    static const char hx[] = "0123456789ABCDEF";
    int i;
    for (i = 0; i < 8; i++) out[i] = hx[(e->addr >> (28 - 4 * i)) & 15u];
    out[8] = ':';
    for (i = 0; i < 4; i++) out[9 + i] = hx[(e->val >> (12 - 4 * i)) & 15u];
    out[13] = ':';
    out[14] = hx[e->cmd >> 4];
    out[15] = hx[e->cmd & 15u];
    out[16] = 0;
}

static void changed(om_ced *e)
{
    e->dirty = 1;
    om_chk_default_master(e->f);                       /* a record with no master gets Kai's default (chkai.h) */
    e->cap = (uint16_t)om_chk_cap(e->f);
}

/* remove `count` codes at `at` from the code table, and every cheat's first index after them */
static void codes_cut(om_ch_file *f, uint16_t at, uint16_t count)
{
    uint16_t i;
    memmove(&f->code[at], &f->code[at + count], (size_t)(f->ncodes - at - count) * sizeof f->code[0]);
    f->ncodes = (uint16_t)(f->ncodes - count);
    for (i = 0; i < f->ncheats; i++)
        if (f->cheat[i].first > at) f->cheat[i].first = (uint16_t)(f->cheat[i].first - count);
}

/* open a gap of one code at `at`; cheats starting at or after it move on (the owner, ending there, grows) */
static void codes_gap(om_ch_file *f, uint16_t at, uint16_t owner)
{
    uint16_t i;
    memmove(&f->code[at + 1], &f->code[at], (size_t)(f->ncodes - at) * sizeof f->code[0]);
    f->ncodes++;
    for (i = 0; i < f->ncheats; i++)
        if (i != owner && f->cheat[i].first >= at) f->cheat[i].first++;
}

static void start_code(om_ced *e, int is_new, const om_ch_code *c)
{
    e->page = OM_CE_CODE;
    e->field = 0;
    e->is_new = (uint8_t)is_new;
    if (c) {
        e->addr = c->addr; e->val = c->value; e->cmd = c->cmd;
    } else {
        e->addr = 0x06000000u; e->val = 0; e->cmd = 0x01;
    }
}

static int key_list(om_ced *e, uint16_t k)
{
    om_ch_file *f = e->f;
    om_ch_cheat *c = f->ncheats ? &f->cheat[e->row] : 0;
    int armed = e->armed;
    e->armed = 0;
    if (k & OM_CK_B)
        return 1;
    if (k & OM_CK_U) { if (e->row) e->row--; else if (!(k & OM_CK_REP) && f->ncheats) e->row = f->ncheats - 1u;
                       clamp_list(e); return 0; }
    if (k & OM_CK_D) { if (e->row + 1u < f->ncheats) e->row++; else if (!(k & OM_CK_REP)) e->row = 0;
                       clamp_list(e); return 0; }
    if ((k & OM_CK_A) && c && c->nvar) {               /* version 3: a family opens its checklist (read only too) */
        e->page = OM_CE_VARS;
        e->cheat = e->row;
        e->crow = e->ctop = 0;
        return 0;
    }
    if (!(k & (OM_CK_A | OM_CK_X | OM_CK_Y | OM_CK_Z)))
        return 0;
    if (e->ro) { e->msg = OM_CEM_READONLY; return 0; }
    if (k & OM_CK_X) {
        if (f->ncheats >= OM_CH_MAX_CHEATS || f->ncodes >= OM_CH_MAX_CODES) { e->msg = OM_CEM_FILEFULL; return 0; }
        e->page = OM_CE_NAME;
        e->is_new = 1;
        e->name[0] = 0;
        e->npos = 0;
        return 0;
    }
    if (!c)
        return 0;
    if (k & OM_CK_A) {
        if (c->flags & OM_CH_HEADER) { e->msg = OM_CEM_LABEL; return 0; }
        if (c->flags & OM_CH_REQ) { e->msg = OM_CEM_REQ; return 0; }
        if (!(c->flags & OM_CH_ON) && om_ced_active(e) + c->count > e->cap) { e->msg = OM_CEM_FULL; return 0; }
        c->flags ^= OM_CH_ON;
        changed(e);
        return 0;
    }
    if (!(c->flags & OM_CH_USER)) { e->msg = OM_CEM_KAI; return 0; }
    if (k & OM_CK_Y) {
        e->page = OM_CE_CODES;
        e->cheat = e->row;
        e->crow = e->ctop = 0;
        return 0;
    }
    if (!armed) { e->armed = 1; e->msg = OM_CEM_ASK; return 0; }   /* Z: asks twice */
    codes_cut(f, c->first, c->count);
    memmove(c, c + 1, (size_t)(f->ncheats - e->row - 1u) * sizeof *c);
    f->ncheats--;
    clamp_list(e);
    changed(e);
    return 0;
}

static void key_name(om_ced *e, uint16_t k)
{
    size_t n = strlen(e->name);
    if (k & OM_CK_B) { e->page = e->is_new ? OM_CE_LIST : OM_CE_CODES; return; }
    if (k & (OM_CK_U | OM_CK_D)) {
        const char *w = strchr(k_wheel, e->npos < n ? e->name[e->npos] : ' ');
        uint32_t i = w ? (uint32_t)(w - k_wheel) : 0;
        i = (k & OM_CK_U) ? (i + 1u) % WHEEL : (i + WHEEL - 1u) % WHEEL;
        e->name[e->npos] = k_wheel[i];
        if (e->npos >= n) e->name[e->npos + 1] = 0;
        return;
    }
    if (k & OM_CK_L) { if (e->npos) e->npos--; return; }
    if (k & OM_CK_R) { if (e->npos < n && e->npos + 1u < OM_CH_MAX_NAME) e->npos++; return; }
    if (k & OM_CK_A) {
        while (n && e->name[n - 1] == ' ') e->name[--n] = 0;
        if (!n) { e->msg = OM_CEM_NAME; return; }
        if (e->is_new) { start_code(e, 1, 0); return; }
        strcpy(e->f->cheat[e->cheat].name, e->name);
        changed(e);
        e->page = OM_CE_CODES;
    }
}

static void key_code(om_ced *e, uint16_t k)
{
    om_ch_file *f = e->f;
    int v;
    if (k & OM_CK_B) { e->page = e->is_new == 1 ? OM_CE_LIST : OM_CE_CODES; return; }
    if (k & OM_CK_L) { if (e->field) e->field--; return; }
    if (k & OM_CK_R) { if (e->field + 1u < OM_CE_FIELDS) e->field++; return; }
    if (k & (OM_CK_U | OM_CK_D)) {
        int up = (k & OM_CK_U) != 0;
        if (e->field < 8) {
            uint32_t sh = 28u - 4u * e->field, d = (e->addr >> sh) & 15u;
            d = (d + (up ? 1u : 15u)) & 15u;
            e->addr = (e->addr & ~(15u << sh)) | (d << sh);
        } else if (e->field < 12) {
            uint32_t sh = 12u - 4u * (e->field - 8u), d = ((uint32_t)e->val >> sh) & 15u;
            d = (d + (up ? 1u : 15u)) & 15u;
            e->val = (uint16_t)((e->val & ~(15u << sh)) | (d << sh));
        } else {
            uint32_t i;
            for (i = 0; i < 4 && om_ced_types[i] != e->cmd; i++) ;
            e->cmd = om_ced_types[(i + (up ? 1u : 3u)) % 4u];
        }
        return;
    }
    if (!(k & OM_CK_A))
        return;
    if ((v = om_chk_code_ok(e->addr, e->cmd)) != OM_CHV_OK) {
        e->msg = OM_CEM_BAD;
        e->why = (uint8_t)v;
        return;
    }
    if (e->is_new == 1) {                              /* a new cheat with its first code, added off */
        om_ch_cheat *c = &f->cheat[f->ncheats];
        memset(c, 0, sizeof *c);
        strcpy(c->name, e->name);
        c->flags = OM_CH_USER;
        c->first = f->ncodes;
        c->count = 1;
        f->code[f->ncodes].addr = e->addr;
        f->code[f->ncodes].value = e->val;
        f->code[f->ncodes].cmd = e->cmd;
        f->ncodes++;
        f->ncheats++;
        e->row = (uint16_t)(f->ncheats - 1u);
        clamp_list(e);
        e->page = OM_CE_LIST;
    } else {
        om_ch_cheat *c = &f->cheat[e->cheat];
        uint16_t at;
        if (e->is_new == 2) {                          /* a code added after the cheat's last */
            at = (uint16_t)(c->first + c->count);
            codes_gap(f, at, e->cheat);
            c->count++;
            e->crow = (uint16_t)(c->count - 1u);
        } else
            at = (uint16_t)(c->first + e->crow);
        f->code[at].addr = e->addr;
        f->code[at].value = e->val;
        f->code[at].cmd = e->cmd;
        clamp_codes(e);
        e->page = OM_CE_CODES;
    }
    changed(e);
}

static void key_codes(om_ced *e, uint16_t k)
{
    om_ch_file *f = e->f;
    om_ch_cheat *c = &f->cheat[e->cheat];
    int armed = e->armed;
    e->armed = 0;
    if (k & OM_CK_B) { e->page = OM_CE_LIST; return; }
    if (k & OM_CK_U) { if (e->crow) e->crow--; else if (!(k & OM_CK_REP) && c->count) e->crow = c->count - 1u;
                       clamp_codes(e); return; }
    if (k & OM_CK_D) { if (e->crow + 1u < c->count) e->crow++; else if (!(k & OM_CK_REP)) e->crow = 0;
                       clamp_codes(e); return; }
    if (k & OM_CK_A) { start_code(e, 0, &f->code[c->first + e->crow]); return; }
    if (k & OM_CK_X) {
        if (f->ncodes >= OM_CH_MAX_CODES || c->count >= 255) { e->msg = OM_CEM_FILEFULL; return; }
        if ((c->flags & OM_CH_ON) && om_ced_active(e) + 1u > e->cap) { e->msg = OM_CEM_FULL; return; }
        start_code(e, 2, 0);
        return;
    }
    if (k & OM_CK_Y) {
        strcpy(e->name, c->name);
        e->npos = 0;
        e->is_new = 0;
        e->page = OM_CE_NAME;
        return;
    }
    if (k & OM_CK_Z) {
        if (c->count <= 1) { e->msg = OM_CEM_LAST; return; }
        if (!armed) { e->armed = 1; e->msg = OM_CEM_ASK; return; }
        codes_cut(f, (uint16_t)(c->first + e->crow), 1);
        c->count--;
        clamp_codes(e);
        changed(e);
    }
}

/* the checklist: Up/Down move, L/R (the triggers) a page, A ticks (each ticked variant its own slots), Left/Right
 * the amount of a ticked one, B back to the list */
static void key_vars(om_ced *e, uint16_t k)
{
    om_ch_file *f = e->f;
    om_ch_cheat *c = &f->cheat[e->cheat];
    uint16_t n = c->nvar;
    if (k & OM_CK_B) { e->page = OM_CE_LIST; return; }
    if (k & OM_CK_U) { if (e->crow) e->crow--; else if (!(k & OM_CK_REP)) e->crow = (uint16_t)(n - 1u);
                       clamp_vars(e); return; }
    if (k & OM_CK_D) { if (e->crow + 1u < n) e->crow++; else if (!(k & OM_CK_REP)) e->crow = 0;
                       clamp_vars(e); return; }
    if (k & (OM_CK_TL | OM_CK_TR)) {                  /* a page: the rows the view shows, so none is skipped */
        uint16_t pg = e->vpage ? e->vpage : (uint16_t)OM_CE_VIS;
        if (k & OM_CK_TL) e->crow = e->crow > pg ? (uint16_t)(e->crow - pg) : 0;
        else e->crow = (uint16_t)(e->crow + pg < n ? e->crow + pg : n - 1u);
        clamp_vars(e);
        return;
    }
    if (!(k & (OM_CK_A | OM_CK_L | OM_CK_R)))
        return;
    if (e->ro) { e->msg = OM_CEM_READONLY; return; }
    if (k & OM_CK_A) {
        int on = om_ch_ticked(f, e->cheat, e->crow);
        if (!on && om_ced_active(e) + c->count > e->cap) { e->msg = OM_CEM_FULL; return; }
        om_ch_tick(f, e->cheat, e->crow, !on);
        changed(e);
        return;
    }
    if (om_ch_has_amounts(f, e->cheat) && om_ch_ticked(f, e->cheat, e->crow)) {   /* the amount: a value, the same
                                                                                   * one code, so the same slots */
        om_ch_amount_step(f, e->cheat, e->crow, (k & OM_CK_R) ? 1 : -1);
        changed(e);
    }
}

int om_ced_key(om_ced *e, uint16_t keys)
{
    if (!keys)
        return 0;
    e->msg = OM_CEM_NONE;
    switch (e->page) {
    case OM_CE_LIST:  return key_list(e, keys);
    case OM_CE_NAME:  key_name(e, keys); break;
    case OM_CE_CODE:  key_code(e, keys); break;
    case OM_CE_VARS:  key_vars(e, keys); break;
    default:          key_codes(e, keys); break;
    }
    return 0;
}
