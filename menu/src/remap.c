/* menu/src/remap.c -- see remap.h. The table is a permutation of 8 actions
 * over 8 buttons, so a conflict is always resolved by swapping. BSD-3-Clause. */
#include "remap.h"
#include "settings.h"

typedef char acts_are_buttons[(int)OM_ACT_COUNT == (int)OM_BTN_COUNT ? 1 : -1];
static const char k_letter[OM_BTN_COUNT] = { 'A', 'B', 'C', 'X', 'Y', 'Z', 'L', 'R' };

void om_remap_default(om_remap *m)
{
    uint32_t i;
    for (i = 0; i < OM_ACT_COUNT; i++) m->btn[i] = (uint8_t)i;
}

int om_remap_valid(const om_remap *m)
{
    uint32_t i, seen = 0;
    for (i = 0; i < OM_ACT_COUNT; i++) {
        if (m->btn[i] >= OM_BTN_COUNT || ((seen >> m->btn[i]) & 1u)) return 0;
        seen |= 1u << m->btn[i];
    }
    return 1;
}

int om_remap_assign(om_remap *m, uint8_t act, uint8_t btn)
{
    uint32_t i;
    uint8_t old;
    if (act >= OM_ACT_COUNT || btn >= OM_BTN_COUNT) return -1;
    old = m->btn[act];
    for (i = 0; i < OM_ACT_COUNT; i++)
        if (i != act && m->btn[i] == btn) { m->btn[i] = old; m->btn[act] = btn; return (int)i; }
    m->btn[act] = btn;
    return -1;
}

uint16_t om_remap_acts(const om_remap *m, uint16_t pad, const uint16_t mask[OM_BTN_COUNT])
{
    uint16_t a = 0;
    uint32_t i;
    for (i = 0; i < OM_ACT_COUNT; i++)
        if (m->btn[i] < OM_BTN_COUNT && (pad & mask[m->btn[i]])) a = (uint16_t)(a | (1u << i));
    return a;
}

uint16_t om_remap_mask(const om_remap *m, uint8_t act, const uint16_t mask[OM_BTN_COUNT])
{
    return act < OM_ACT_COUNT && m->btn[act] < OM_BTN_COUNT ? mask[m->btn[act]] : 0;
}

uint16_t om_remap_relabel(const om_remap *m, uint16_t pad, const uint16_t mask[OM_BTN_COUNT])
{
    uint16_t out = pad, on = 0;
    uint32_t i;
    for (i = 0; i < OM_ACT_COUNT; i++) {          /* action i's default button is button i */
        out = (uint16_t)(out & ~mask[i]);
        if (m->btn[i] < OM_BTN_COUNT && (pad & mask[m->btn[i]])) on = (uint16_t)(on | mask[i]);
    }
    return (uint16_t)(out | on);
}

char om_btn_letter(uint8_t btn) { return btn < OM_BTN_COUNT ? k_letter[btn] : '?'; }

int om_btn_parse(const char *v)
{
    uint32_t i;
    char c;
    if (!v[0] || v[1]) return -1;
    c = (char)(v[0] >= 'a' && v[0] <= 'z' ? v[0] - 32 : v[0]);
    for (i = 0; i < OM_BTN_COUNT; i++) if (k_letter[i] == c) return (int)i;
    return -1;
}

const char *om_act_key(uint8_t act) { return act < OM_ACT_COUNT ? om_setting_list[OM_SET_PAD_OK + act].key : ""; }
const char *om_act_label(uint8_t act) { return act < OM_ACT_COUNT ? om_button_label[act] : ""; }
