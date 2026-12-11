/* menu/pop/pgeom.c -- see pgeom.h. BSD-3-Clause. */
#include <string.h>
#include "pabout.h"
#include "pgeom.h"
#include "chedit.h"

const om_pbox om_pd_box[PB_N] = {
    [PB_PANEL]   = {  12,  12, 307, 211 },
    [PB_HDR]     = {  13,  13, 306,  50 },
    [PB_COVER]   = {  18,  16,  41,  47 },
    [PB_LABEL]   = {  48,  16, 131,  29 },
    [PB_TITLE]   = {  48,  31, 300,  48 },
    [PB_METER_T] = { 136,  16, 257,  29 },
    [PB_METER_B] = { 262,  21, 301,  24 },
    [PB_TABS]    = {  16,  53, 303,  65 },
    [PB_LIST_S]  = {  13,  68, 186, 193 },
    [PB_LIST_C]  = {  13,  53, 186, 192 },
    [PB_SIDE_S]  = { 192,  68, 306, 193 },
    [PB_SIDE_C]  = { 192,  53, 306, 192 },
    [PB_FOOT]    = {  13, 196, 306, 210 },
};

static const om_pd_hint k_cheat_list[4] = { { OM_PDK_OK, "Open / on-off" }, { OM_PDK_X, "Add" },
                                            { OM_PDK_Y, "Edit codes" }, { OM_PDK_Z, "Delete" } };
static const om_pd_hint k_cheat_codes[4] = { { OM_PDK_OK, "Edit" }, { OM_PDK_X, "Add code" },
                                             { OM_PDK_Y, "Rename" }, { OM_PDK_Z, "Delete" } };
static const om_pd_hint k_next[1] = { { OM_PDK_OK, "Next" } };
static const om_pd_hint k_cheat_vars[4] = { { OM_PDK_OK, "Tick" }, { 0, "< > Amount" }, { OM_PDK_PGUP, "" },
                                            { OM_PDK_PGDN, "Page" } };
static const om_pd_hint k_done[1] = { { OM_PDK_OK, "Done" } };
static const om_pd_hint k_save_list[2] = { { 0, "Left/Right: tabs" }, { OM_PDK_OK, "Options" } };
static const om_pd_hint k_save_sets[2] = { { 0, "Left/Right: tabs" }, { OM_PDK_OK, "Open" } };
static const om_pd_hint k_choose[1] = { { OM_PDK_OK, "Choose" } };
static const om_pd_hint k_open[1] = { { OM_PDK_OK, "Open" } };
static const om_pd_hint k_about[2] = { { 0, "Up/Down: scroll" }, { 0, "Left/Right: page" } };
static const om_pd_hint k_imp_pick[2] = { { OM_PDK_OK, "Tick" }, { 0, "Start: import" } };

const om_pd_footer om_pd_footers[PF_N] = {
    [PF_CHEAT_LIST]      = { k_cheat_list, 4, { OM_PDK_BACK, "Done" } },
    [PF_CHEAT_LIST_SAVE] = { k_cheat_list, 4, { OM_PDK_BACK, "Save" } },
    [PF_CHEAT_CODES]     = { k_cheat_codes, 4, { OM_PDK_BACK, "Back" } },
    [PF_CHEAT_NAME]      = { k_next, 1, { OM_PDK_BACK, "Cancel" } },
    [PF_CHEAT_CODE]      = { k_done, 1, { OM_PDK_BACK, "Cancel" } },
    [PF_CHEAT_VARS]      = { k_cheat_vars, 4, { OM_PDK_BACK, "Done" } },
    [PF_SAVE_LIST]       = { k_save_list, 2, { OM_PDK_BACK, "Done" } },
    [PF_SAVE_LIST_B]     = { k_save_list, 2, { OM_PDK_BACK, "Back" } },
    [PF_SAVE_SETS]       = { k_save_sets, 2, { OM_PDK_BACK, "Done" } },
    [PF_SAVE_SETS_B]     = { k_save_sets, 2, { OM_PDK_BACK, "Back" } },
    [PF_SAVE_ACT]        = { k_choose, 1, { OM_PDK_BACK, "Back" } },
    [PF_SAVE_GAMES]      = { k_open, 1, { OM_PDK_BACK, "Done" } },
    [PF_ABOUT]           = { k_about, 2, { OM_PDK_BACK, "Done" } },
    [PF_IMP_PICK]        = { k_imp_pick, 2, { OM_PDK_BACK, "Back" } },
    [PF_IMP_NONE]        = { 0, 0, { OM_PDK_BACK, "Back" } },
    [PF_IMP_RUN]         = { 0, 0, { OM_PDK_BACK, "Stop after this file" } },
    [PF_IMP_DONE]        = { 0, 0, { OM_PDK_OK, "Done" } },
    [PF_IMP_SCAN]        = { 0, 0, { OM_PDK_BACK, "Stop" } },
    [PF_ONLINE]          = { k_choose, 1, { OM_PDK_BACK, "Back" } },
};

const char *const om_pd_imp_lab[OM_PD_IMP_N] = { "Copied from Kai", "Copied from Rings", "Already on the card",
                                                 "Conflicts (yours kept)", "Older copies kept apart",
                                                 "Skipped (see IMPORT.TXT)", "Cart-only (in CART/)", "Kept as alternates" };

int om_pd_footer_w(const om_pd_footer *f)
{
    int w = 8, i;
    for (i = 0; i <= f->n; i++) {
        const om_pd_hint *h = i < f->n ? &f->left[i] : &f->right;
        if (h->key) w += om_icon_badge_a.w + 3;          /* every letter badge is as wide */
        if (!h->label[0]) continue;
        w += om_uf_width(&om_face_small, h->label);
        if (i < f->n) w += 9;
    }
    return w;
}


static int leap(uint32_t y) { return y % 4u == 0 && (y % 100u || y % 400u == 0); }

void om_pd_bup_date(uint32_t m, char out[12])
{   /* minutes since 1980-01-01 00:00 (ST-162-R1 BupDate) */
    static const uint8_t dm[12] = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    uint32_t days = m / 1440u, y = 1980, mo, hm = m % 1440u;
    while (days >= 365u + (uint32_t)leap(y)) { days -= 365u + (uint32_t)leap(y); y++; }
    for (mo = 0; mo < 11u; mo++) {
        uint32_t d = dm[mo] + (mo == 1u && leap(y));
        if (days < d) break;
        days -= d;
    }
    out[0] = (char)('0' + (mo + 1u) / 10u); out[1] = (char)('0' + (mo + 1u) % 10u); out[2] = '/';
    out[3] = (char)('0' + (days + 1u) / 10u); out[4] = (char)('0' + (days + 1u) % 10u); out[5] = ' ';
    out[6] = (char)('0' + hm / 600u); out[7] = (char)('0' + hm / 60u % 10u); out[8] = ':';
    out[9] = (char)('0' + hm % 60u / 10u); out[10] = (char)('0' + hm % 10u); out[11] = 0;
}

void om_pd_size(const om_sv_item *x, char out[12])
{
    char *o = out;
    if (x->d.blocks) { om_ced_put_u(&o, x->d.blocks); strcpy(o, " blk"); }
    else { om_ced_put_u(&o, (x->d.datasize + 1023u) / 1024u); strcpy(o, " KB"); }
}

uint32_t om_pd_slot_bytes(int cap, int h)
{
    uint32_t c = ((uint32_t)cap + 7u) & ~7u;
    return 32u + ((c / 2u * (uint32_t)h + 31u) & ~31u) + (c >= 128u ? 96u : 0u);
}

int om_pd_slots_online(om_pd_slotfn a, void *x)
{   /* ponline.h: test_ponline.c checks the widths (a function of its own: only DIAG.BIN links it) */
    int i, e = 0, hs = om_uf_height(&om_face_small), ht = om_uf_height(&om_face_title);
    e |= a(x, PS_LABEL, 0, 40, hs);                                 /* the pill: "ONLINE" / "OFFLINE" */
    e |= a(x, PS_TITLE, 0, 160, ht);                                /* the connect item's line */
    for (i = 0; i < 3; i++) { e |= a(x, PS_ROW, i, 96, hs); e |= a(x, PS_RVAL, i, 64, hs); }   /* the tiles */
    e |= a(x, PS_MSG, 0, 224, hs);                                  /* the note */
    e |= a(x, PS_UP, 0, om_icon_wordmark_s.w, om_icon_wordmark_s.h);
    e |= a(x, PS_DN, 0, om_icon_wordmark_online.w, om_icon_wordmark_online.h);
    for (i = 0; i < 2; i++) { e |= a(x, PS_FOOT, i, 40, hs); e |= a(x, PS_BADGE, i, 16, 11); }
    return e;
}

int om_pd_slots(int about, om_pd_slotfn a, void *x)
{   /* the widths: what each slot's longest text needs (test_popslots.c), within OM_PD_POOL_BYTES */
    int i, e = 0, hs = om_uf_height(&om_face_small), ht = om_uf_height(&om_face_title);
    if (about) {
        int h = om_uf_height(&om_face_label) > hs ? om_uf_height(&om_face_label) : hs;
        e |= a(x, PS_LABEL, 0, 88, h);
        e |= a(x, PS_TITLE, 0, 128, ht);
        e |= a(x, PS_ABY, 0, 192, h);
        e |= a(x, PS_ALINK, 0, 192, h);
        e |= a(x, PS_AHEAD, 0, 288, h);
        for (i = 0; i < (int)OM_PA_ROWS; i++) e |= a(x, PS_AROW, i, 288, h);
        for (i = 0; i < OM_PD_NFOOT; i++) { e |= a(x, PS_FOOT, i, 72, h); e |= a(x, PS_BADGE, i, 16, 11); }
        return e;
    }
    e |= a(x, PS_LABEL, 0, 88, hs);
    e |= a(x, PS_TITLE, 0, 320, ht);         /* a game's name whole, for its marquee (GAMES.DB's widest: 283 px) */
    e |= a(x, PS_METER, 0, 128, hs);
    for (i = 0; i < 3; i++) e |= a(x, PS_TAB, i, 56, hs);
    for (i = 0; i < OM_PD_NROW; i++) {                              /* row 0 also holds an empty list's note */
        e |= a(x, PS_ROW, i, i ? 168 : 336, hs);
        e |= a(x, PS_RVAL, i, 48, hs);
    }
    for (i = 0; i < OM_PD_NSIDE; i++) e |= a(x, PS_SIDE, i, 112, hs);
    for (i = 0; i < OM_PD_NSMQ; i++) e |= a(x, PS_SMQ, i, 192, hs);
    for (i = 0; i < OM_PD_NFOOT; i++) { e |= a(x, PS_FOOT, i, 72, hs); e |= a(x, PS_BADGE, i, 16, 11); }
    e |= a(x, PS_MSG, 0, 288, hs);
    e |= a(x, PS_STAR, 0, 16, om_icon_star.h);
    e |= a(x, PS_UP, 0, 8, hs);
    e |= a(x, PS_DN, 0, 8, hs);
    e |= a(x, PS_BIG, 0, 248, ht);                                  /* the name and code pages' line, title face */
    return e;
}
