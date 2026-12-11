/* menu/launcher/lcheat.c -- see lcheat.h. BSD-3-Clause. */
#include <stdlib.h>
#include <string.h>
#include "lcheat.h"
#include "cheatfile.h"
#include "settings.h"
#include "vdp2txt.h"
#include "lgfx.h"
#include "lscreen.h"

/* heap, 4-aligned (the launcher's .bss is the save swap's floor, launcher.ld): the record's staging, the record decoded */
static uint8_t *s_in;
static om_ch_file *s_f;

static void *s_raw[2];
static uint32_t s_nraw;
static uint8_t *alloc4(uint32_t n)
{
    uint8_t *p = (uint8_t *)malloc(n + 4u);
    if (p && s_nraw < 2u) s_raw[s_nraw++] = p;
    return p ? (uint8_t *)(((uintptr_t)p + 3u) & ~(uintptr_t)3u) : 0;
}

static void put_u(char **o, uint32_t v)
{
    char d[12];
    int k = 0;
    do { d[k++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (k) *(*o)++ = d[--k];
}

void om_lch_load(const om_handoff *h, om_chk_plan *p, int x, int y)
{
    char l[32], *o;                                    /* "CHEATS: 30 CODES, 12 NEED CWX" */
    int rc = 0;
    memset(p, 0, sizeof *p);
    if (!h->cheats)
        return;
    s_nraw = 0;
    s_raw[0] = s_raw[1] = 0;
    if (!h->ckey[0])
        p->status = OM_CHS_NOREC;
    else if (!(s_in = alloc4(OM_CP_STAGE)) || !(s_f = (om_ch_file *)alloc4(sizeof *s_f)))
        p->status = OM_CHS_ERR;
    else {
        if ((rc = om_cf_load(h->ckey, s_in, OM_CP_STAGE, s_f)) == OM_SDW_NOFILE)
            p->status = OM_CHS_NOREC;
        else if (rc < 0)
            p->status = OM_CHS_ERR;
        else if (rc == 0)
            p->status = OM_CHS_NOREC;
        else {
            om_chk_default_master(s_f);
            if (h->loader == OM_LDR_CWX)
                om_chk_plan_make(s_f, p);
            else if (om_chk_plan_jhl(s_f, p) == OM_CHS_ARMED)    /* 0.2: armed by the JHL hook (igr.c) */
                (void)om_chk_jhl_check(p, om_chk_bios_rom16);       /* this BIOS: said now, not after the boot */
        }
    }
    free(s_raw[0]);                                    /* the heap back for the boot (nothing else allocates after) */
    free(s_raw[1]);
    s_raw[0] = s_raw[1] = 0;
    s_in = 0;
    s_f = 0;
    o = l;
    memcpy(o, "CHEATS: ", 8); o += 8;
    switch (p->status) {
    case OM_CHS_ARMED:    put_u(&o, (uint32_t)p->ncache + p->nboot + (p->en_addr != 0)); strcpy(o, " CODES");
                          if (p->nskip) { o += 6; strcpy(o, ", "); o += 2; put_u(&o, p->nskip); strcpy(o, " NEED CWX"); }
                          break;
    case OM_CHS_NEED_CWX: strcpy(o, "NEED CWX"); break;
    case OM_CHS_JHL_ONLY: strcpy(o, "KAI: JHL ONLY"); break;
    case OM_CHS_NOTSUP:   strcpy(o, "NOT HERE"); break;
    case OM_CHS_ERR:      strcpy(o, "FILE ERROR"); break;
    case OM_CHS_NONE:     strcpy(o, "NONE ON"); break;
    default:              strcpy(o, "NONE"); break;
    }
    if (om_lg_on)
        om_ls_meta(1, l, p->status == OM_CHS_ARMED ? om_lg_c.ok : p->status == OM_CHS_ERR ? om_lg_c.err : om_lg_c.dim);
    else
        om_txt_puts(x, y, l, p->status == OM_CHS_ARMED ? 1 : p->status == OM_CHS_ERR ? 2 : 0);
}
