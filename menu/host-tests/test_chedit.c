/* menu/host-tests/test_chedit.c -- the launcher's cheat editor model (menu/launcher/chedit.h): explicit toggles, the
 * cap and its slots line, adding and editing a code with validation and its reason, Kai's cheats read only, deletes
 * asked twice, a corrupt file read only, a missing file started fresh, a full record (0.2: 255 cheats, 512 codes).
 * The file side is test_cheatfile.c (the console appends one record, format version 2). BSD-3-Clause. */
#include "th.h"
#include "chedit.h"
#include "chkai.h"
#include "cheatpak.h"
#include "om_fmt.h"

static om_ch_file f, g;
static om_ced e;
static uint32_t stage32[OM_CP_STAGE / 4];

/* a game's record from a whole file in memory, as the card reader finds it (cheatpak.h om_cp_find) */
static const uint8_t *s_mem;
static uint32_t s_memn;
static int memrd(void *ctx, uint32_t off, uint8_t *dst, uint32_t len)
{
    (void)ctx;
    if (off > s_memn || len > s_memn - off) return OM_E_RANGE;
    memcpy(dst, s_mem + off, len);
    return OM_OK;
}
static int find_mem(const uint8_t *d, uint32_t n, const char *k, om_ch_file *x)
{
    om_cp_hit h;
    int rc;
    s_mem = d;
    s_memn = n;
    if ((rc = om_cp_find(memrd, 0, n, k, (uint8_t *)stage32, &h, 0)) <= 0) return rc;
    return om_cp_decode((uint8_t *)stage32, h.len, x) < 0 ? -1 : 1;
}

static int key(uint16_t k) { return om_ced_key(&e, k); }
static void keys(uint16_t k, int n) { while (n--) key(k); }

static void one_code_cheat(om_ch_file *x, const char *name, int on, uint32_t addr)
{
    om_ch_cheat *c = &x->cheat[x->ncheats++];
    strcpy(c->name, name);
    c->flags = on ? OM_CH_ON : 0;
    c->first = x->ncodes;
    c->count = 1;
    x->code[x->ncodes].addr = addr;
    x->code[x->ncodes].value = 1;
    x->code[x->ncodes].cmd = 1;
    x->ncodes++;
}

static void fixture_list(void)
{
    uint32_t n;
    uint8_t *d = th_load(FIX("tiny.cheats.pak"), &n);
    CHECK_INT(find_mem(d, n, "GS-9001", &f), 1);
    CHECK_INT(find_mem(d, n, "NOPE", &g), 0);
    om_ced_open(&e, &f, 0);
    CHECK_INT(e.f->ncheats, 4);
    CHECK_INT(e.row, 0);
    key(OM_CK_A);                                          /* row 0 is a label row ("PLAYER 1") */
    CHECK_INT(e.msg, OM_CEM_LABEL);
    CHECK_INT(e.dirty, 0);
    key(OM_CK_D);
    CHECK_INT(e.row, 1);
    CHECK_INT(f.cheat[1].flags & OM_CH_ON, 0);             /* a cursor move never changes `on` */
    CHECK_INT(e.dirty, 0);
    key(OM_CK_A);
    CHECK_INT(f.cheat[1].flags & OM_CH_ON, OM_CH_ON);
    CHECK_INT(e.dirty, 1);
    key(OM_CK_A);
    CHECK_INT(f.cheat[1].flags & OM_CH_ON, 0);
    key(OM_CK_Y);                                          /* Kai's cheat: read only */
    CHECK_INT(e.msg, OM_CEM_KAI);
    CHECK_INT(e.page, OM_CE_LIST);
    key(OM_CK_Z);
    CHECK_INT(e.msg, OM_CEM_KAI);
    CHECK_INT(f.ncheats, 4);
    keys(OM_CK_D, 2);                                      /* "MY CODE", added by the user */
    CHECK_INT(e.row, 3);
    key(OM_CK_D);
    CHECK_INT(e.row, 0);                                   /* Down on the last row: the first (it wraps) */
    key(OM_CK_U);
    CHECK_INT(e.row, 3);                                   /* and Up on the first: the last */
    key(OM_CK_Y);
    CHECK_INT(e.page, OM_CE_CODES);
    key(OM_CK_B);
    CHECK_INT(e.page, OM_CE_LIST);
    key(OM_CK_Z);
    CHECK_INT(e.msg, OM_CEM_ASK);
    CHECK_INT(f.ncheats, 4);
    key(OM_CK_U);                                          /* any other key disarms */
    key(OM_CK_D);
    key(OM_CK_Z);
    key(OM_CK_Z);
    CHECK_INT(f.ncheats, 3);
    CHECK_INT(f.ncodes, 3);
    CHECK_INT(e.row, 2);
    CHECK_INT(key(OM_CK_B), 1);
    free(d);
}

/* the cap: 29 one-code cheats on, a 2-code cheat refused with the slots left, then allowed once one is off */
static void cap_limit(void)
{
    char s[48];
    int i;
    memset(&f, 0, sizeof f);
    om_chk_default_master(&f);
    for (i = 0; i < 29; i++) one_code_cheat(&f, "ONE", 1, 0x06070000u + 2u * (uint32_t)i);
    {
        om_ch_cheat *c = &f.cheat[f.ncheats++];
        strcpy(c->name, "TWO");
        c->first = f.ncodes;
        c->count = 2;
        f.code[f.ncodes].addr = 0x06071000u; f.code[f.ncodes].value = 1; f.code[f.ncodes++].cmd = 1;
        f.code[f.ncodes].addr = 0x06071002u; f.code[f.ncodes].value = 1; f.code[f.ncodes++].cmd = 1;
    }
    om_ced_open(&e, &f, 0);
    CHECK_INT(e.cap, 30);
    CHECK_INT(om_ced_active(&e), 29);
    om_ced_slots(&e, s, sizeof s);
    CHECK_STR(s, "30 - 29 = 1 SLOT LEFT");
    keys(OM_CK_D, 29);
    CHECK_INT(e.row, 29);
    key(OM_CK_A);
    CHECK_INT(e.msg, OM_CEM_FULL);
    CHECK_INT(f.cheat[29].flags & OM_CH_ON, 0);
    CHECK_INT(e.dirty, 0);
    key(OM_CK_U);
    key(OM_CK_A);                                          /* one off: 28 */
    om_ced_slots(&e, s, sizeof s);
    CHECK_STR(s, "30 - 28 = 2 SLOTS LEFT");
    key(OM_CK_D);
    key(OM_CK_A);
    CHECK_INT(f.cheat[29].flags & OM_CH_ON, OM_CH_ON);
    CHECK_INT(om_ced_active(&e), 30);
    /* Kai's own small cache: cache=1 at Kai's own place -> 4 */
    memset(&f, 0, sizeof f);
    f.flags = OM_CP_G_MASTER | OM_CP_G_CWX;
    f.master_addr = 0x06000914u; f.master_value = 0xC305; f.location = 0x060FF000u; f.cache4 = 1;
    for (i = 0; i < 5; i++) one_code_cheat(&f, "ONE", i < 4, 0x06070000u + 2u * (uint32_t)i);
    om_ced_open(&e, &f, 0);
    CHECK_INT(e.cap, 4);
    om_ced_slots(&e, s, sizeof s);
    CHECK_STR(s, "4 - 4 = 0 SLOTS LEFT");
    keys(OM_CK_D, 4);
    key(OM_CK_A);
    CHECK_INT(e.msg, OM_CEM_FULL);
}

static void set_code(uint32_t addr, uint16_t val, int type_steps)
{   /* the D-pad way: each digit from its current value, Right to the next field */
    int d;
    while (e.field) key(OM_CK_L);
    for (d = 0; d < 8; d++) {
        uint32_t want = (addr >> (28 - 4 * d)) & 15u, have = (e.addr >> (28 - 4 * d)) & 15u;
        while (have != want) { key(OM_CK_U); have = (e.addr >> (28 - 4 * d)) & 15u; }
        key(OM_CK_R);
    }
    for (d = 0; d < 4; d++) {
        uint32_t want = (val >> (12 - 4 * d)) & 15u, have = (e.val >> (12 - 4 * d)) & 15u;
        while (have != want) { key(OM_CK_D); have = (e.val >> (12 - 4 * d)) & 15u; }
        key(OM_CK_R);
    }
    CHECK_INT(e.field, 12);
    keys(OM_CK_U, type_steps);
}

static void add_flow(void)
{
    char t[18];
    memset(&f, 0, sizeof f);
    om_ced_open(&e, &f, 1);                                /* no record: an empty list */
    CHECK_INT(f.ncheats, 0);
    key(OM_CK_A);
    CHECK_INT(e.dirty, 0);
    key(OM_CK_X);
    CHECK_INT(e.page, OM_CE_NAME);
    key(OM_CK_B);                                          /* cancel: nothing added */
    CHECK_INT(e.page, OM_CE_LIST);
    CHECK_INT(f.ncheats, 0);
    key(OM_CK_X);
    key(OM_CK_A);                                          /* an empty name is refused */
    CHECK_INT(e.msg, OM_CEM_NAME);
    CHECK_INT(e.page, OM_CE_NAME);
    keys(OM_CK_U, 16);                                     /* ' ' -> 'P' */
    key(OM_CK_R);
    keys(OM_CK_U, 2);                                      /* 'B' */
    key(OM_CK_R);
    key(OM_CK_D);                                          /* ' ' -> the wheel's last character */
    key(OM_CK_U);                                          /* back to ' ' */
    key(OM_CK_R);
    CHECK_STR(e.name, "PB ");
    key(OM_CK_A);
    CHECK_INT(e.page, OM_CE_CODE);
    om_ced_code_text(&e, t);
    CHECK_STR(t, "06000000:0000:01");
    key(OM_CK_A);                                          /* the template is the BIOS area: refused, with why */
    CHECK_INT(e.msg, OM_CEM_BAD);
    CHECK_INT(e.why, OM_CHV_GUARD);
    CHECK_INT(f.ncheats, 0);
    set_code(0x0607FFFFu, 0x0001, 0);
    key(OM_CK_A);
    CHECK_INT(e.why, OM_CHV_ODD);
    set_code(0x06002600u, 0x0001, 0);
    key(OM_CK_A);
    CHECK_INT(e.why, OM_CHV_BLOB);
    set_code(0x05000000u, 0x0001, 0);
    key(OM_CK_A);
    CHECK_INT(e.why, OM_CHV_RANGE);
    CHECK_INT(f.ncheats, 0);
    set_code(0x06078A5Cu, 0x0080, 0);
    om_ced_code_text(&e, t);
    CHECK_STR(t, "06078A5C:0080:01");
    key(OM_CK_U);                                          /* type 01 -> 03 -> 0D -> 00 -> 01 */
    om_ced_code_text(&e, t);
    CHECK_STR(t, "06078A5C:0080:03");
    keys(OM_CK_U, 3);
    CHECK_INT(e.cmd, 0x01);
    key(OM_CK_A);
    CHECK_INT(e.page, OM_CE_LIST);
    CHECK_INT(f.ncheats, 1);
    CHECK_STR(f.cheat[0].name, "PB");                      /* trailing spaces trimmed */
    CHECK_INT(f.cheat[0].flags, OM_CH_USER);               /* added off */
    CHECK_INT(f.cheat[0].count, 1);
    CHECK_INT(f.code[0].addr, 0x06078A5Cu);
    CHECK_INT(f.code[0].value, 0x0080);
    CHECK_INT(f.code[0].cmd, 0x01);
    CHECK_INT(f.flags & OM_CP_G_MASTER, OM_CP_G_MASTER);   /* a new record gets Kai's default master */
    CHECK_INT(f.master_addr, OM_CHK_DEF_MASTER);
    CHECK_INT(e.dirty, 1);
    key(OM_CK_A);
    CHECK_INT(f.cheat[0].flags, OM_CH_USER | OM_CH_ON);
    /* its codes: add one, edit it, delete it (asked twice), the last one stays */
    key(OM_CK_Y);
    CHECK_INT(e.page, OM_CE_CODES);
    key(OM_CK_X);
    CHECK_INT(e.page, OM_CE_CODE);
    set_code(0x06078B50u, 0x0080, 0);
    key(OM_CK_A);
    CHECK_INT(e.page, OM_CE_CODES);
    CHECK_INT(f.cheat[0].count, 2);
    CHECK_INT(f.ncodes, 2);
    CHECK_INT(f.code[1].addr, 0x06078B50u);
    key(OM_CK_D | OM_CK_REP);                              /* held on the last code: it stays */
    key(OM_CK_A);
    set_code(0x06078B52u, 0x00FF, 1);
    key(OM_CK_A);
    CHECK_INT(f.code[1].addr, 0x06078B52u);
    CHECK_INT(f.code[1].cmd, 0x03);
    key(OM_CK_A);
    key(OM_CK_B);                                          /* edit cancelled: unchanged */
    CHECK_INT(f.code[1].addr, 0x06078B52u);
    key(OM_CK_Z);
    key(OM_CK_Z);
    CHECK_INT(f.cheat[0].count, 1);
    CHECK_INT(f.ncodes, 1);
    key(OM_CK_Z);
    key(OM_CK_Z);
    CHECK_INT(e.msg, OM_CEM_LAST);
    CHECK_INT(f.cheat[0].count, 1);
    key(OM_CK_Y);                                          /* rename */
    CHECK_INT(e.page, OM_CE_NAME);
    CHECK_STR(e.name, "PB");
    key(OM_CK_A);
    CHECK_INT(e.page, OM_CE_CODES);
    key(OM_CK_B);
    CHECK_INT(key(OM_CK_B), 1);
}

/* a code added to a cheat that is on counts against the cap at once */
static void add_code_cap(void)
{
    int i;
    memset(&f, 0, sizeof f);
    om_chk_default_master(&f);
    for (i = 0; i < 30; i++) one_code_cheat(&f, "ONE", 1, 0x06070000u + 2u * (uint32_t)i);
    f.cheat[0].flags |= OM_CH_USER;
    om_ced_open(&e, &f, 0);
    key(OM_CK_Y);
    key(OM_CK_X);
    CHECK_INT(e.msg, OM_CEM_FULL);
    CHECK_INT(e.page, OM_CE_CODES);
}

static void readonly_and_full(void)
{
    int i;
    memset(&f, 0, sizeof f);
    om_ced_open(&e, &f, 2);
    CHECK_INT(e.ro, 1);
    key(OM_CK_X);
    CHECK_INT(e.msg, OM_CEM_READONLY);
    CHECK_INT(f.ncheats, 0);
    key(OM_CK_A);
    CHECK_INT(e.msg, OM_CEM_READONLY);
    CHECK_INT(key(OM_CK_B), 1);
    CHECK_INT(e.dirty, 0);
    memset(&f, 0, sizeof f);
    om_chk_default_master(&f);
    for (i = 0; i < (int)OM_CH_MAX_CHEATS; i++) one_code_cheat(&f, "ONE", 0, 0x06070000u);
    om_ced_open(&e, &f, 0);
    key(OM_CK_X);
    CHECK_INT(e.msg, OM_CEM_FILEFULL);
    CHECK_INT(e.page, OM_CE_LIST);
    CHECK_INT(f.ncheats, OM_CH_MAX_CHEATS);
    for (i = 0; i < 20; i++) key(OM_CK_D);
    CHECK_INT(e.row, 20);
    CHECK(e.top <= e.row && e.row < e.top + OM_CE_VIS);    /* the window follows */
    e.vpage = 10;                                           /* the popup's 10 rows: its window (pdraw.c reads top) */
    key(OM_CK_D);
    CHECK_INT(e.row, 21); CHECK_INT(e.top, 12);
    key(OM_CK_U | OM_CK_REP);
    for (i = 0; i < 9; i++) key(OM_CK_U);
    CHECK_INT(e.row, 11); CHECK_INT(e.top, 11);
    for (i = 0; i < 11; i++) key(OM_CK_U);
    CHECK_INT(e.row, 0); CHECK_INT(e.top, 0);
    key(OM_CK_U);                                           /* the first row's Up wraps: the last window, full */
    CHECK_INT(e.row, OM_CH_MAX_CHEATS - 1); CHECK_INT(e.top, OM_CH_MAX_CHEATS - 10);
}

/* the list wraps on a fresh press (the last row's Down goes to the top, the first row's Up to the bottom); a held
 * key's repeat stops at the ends */
static void wraps(void)
{
    uint32_t n;
    uint8_t *d = th_load(FIX("tiny.cheats.pak"), &n);
    CHECK_INT(find_mem(d, n, "GS-9001", &f), 1);
    om_ced_open(&e, &f, 0);
    key(OM_CK_U);
    CHECK_INT(e.row, 3);                                   /* Up on the first row: the last */
    key(OM_CK_D);
    CHECK_INT(e.row, 0);                                   /* Down on the last: the first */
    key(OM_CK_U | OM_CK_REP);
    CHECK_INT(e.row, 0);                                   /* a repeat stops at the top */
    keys(OM_CK_D | OM_CK_REP, 9);
    CHECK_INT(e.row, 3);                                   /* and at the bottom */
    CHECK_INT(e.dirty, 0);
}

/* version 3: the list shows On / Off, a family "N on >"; A opens its checklist: Up/Down move, the triggers a page,
 * A ticks within the cap, Left/Right the amount of a ticked one, B back; read only refuses changes; saved and kept */
static void checklist(void)
{
    uint32_t n, m, v;
    char t[OM_CED_ROW], a[OM_CED_ROW];
    uint8_t *d = th_load(FIX("tiny.cheats.var.pak"), &n);
    static uint8_t out[OM_CP_MAX_REC];
    CHECK_INT(find_mem(d, n, "GS-9010", &f), 1);
    om_ced_open(&e, &f, 0);
    om_ced_row_state(&e, 1, t, sizeof t);
    CHECK_STR(t, "1 on \xE2\x80\xBA");
    om_ced_row_state(&e, 2, t, sizeof t);
    CHECK_STR(t, "Off");
    om_ced_row_state(&e, 5, t, sizeof t);
    CHECK_STR(t, "On");
    om_ced_row_text(&e, 1, t, sizeof t);
    CHECK_STR(t, "PLAYER 1 IS");
    CHECK_INT(om_ced_left(&e), 30 - 6);
    key(OM_CK_D);
    CHECK_INT(om_ced_is_var(&e), 1);
    key(OM_CK_A);                                                   /* opens, changes nothing */
    CHECK_INT(e.page, OM_CE_VARS);
    CHECK_INT(e.cheat, 1);
    CHECK_INT(e.dirty, 0);
    om_ced_var_text(&e, 0, t, sizeof t, a, sizeof a);
    CHECK_STR(t, "[ ] RYU");
    CHECK_STR(a, "");                                               /* no amounts on this one */
    om_ced_vars_head(&e, t, sizeof t, a, sizeof a);
    CHECK_STR(t, "1 on \xC2\xB7 24 codes left");
    CHECK_STR(a, "1 of 3");
    key(OM_CK_D);
    key(OM_CK_D);
    key(OM_CK_A);                                                   /* SAGAT ticked */
    CHECK_INT(om_ch_nticked(&f, 1), 2);
    CHECK_INT(e.dirty, 1);
    key(OM_CK_D);                                                   /* wraps */
    CHECK_INT(e.crow, 0);
    key(OM_CK_B);
    CHECK_INT(e.page, OM_CE_LIST);
    om_ced_row_state(&e, 1, t, sizeof t);
    CHECK_STR(t, "2 on \xE2\x80\xBA");
    CHECK_INT(om_cp_encode(&f, out, sizeof out, &m), OM_OK);
    CHECK_INT(om_cp_decode(out, m, &g), OM_OK);
    CHECK_INT(om_ch_nticked(&g, 1), 2);
    /* amounts: T-0050G's HAVE ITEMS */
    CHECK_INT(find_mem(d, n, "T-0050G", &f), 1);
    om_ced_open(&e, &f, 0);
    key(OM_CK_A);
    CHECK_INT(e.page, OM_CE_VARS);
    om_ced_var_text(&e, 0, t, sizeof t, a, sizeof a);
    CHECK_STR(t, "[ ] ITEM 0");
    CHECK_STR(a, "-");                                              /* not ticked */
    key(OM_CK_R);                                                   /* the amount of an unticked one: nothing */
    CHECK_INT(e.dirty, 0);
    key(OM_CK_D);
    om_ced_var_text(&e, 1, t, sizeof t, a, sizeof a);
    CHECK_STR(a, "< x 50 >");
    om_ced_var_text(&e, 4, t, sizeof t, a, sizeof a);
    CHECK_STR(t, "[x] ITEM 4");
    CHECK_STR(a, "x 99");
    key(OM_CK_R);
    om_ced_var_text(&e, 1, t, sizeof t, a, sizeof a);
    CHECK_STR(a, "< x 99 >");
    key(OM_CK_L);
    key(OM_CK_L);
    om_ced_var_text(&e, 1, t, sizeof t, a, sizeof a);
    CHECK_STR(a, "< x 10 >");
    CHECK_INT(om_ch_code_of(&f, 0, 1, 0).value, 10);
    CHECK_INT(om_ced_active(&e), 3);                                /* an amount costs no slot */
    /* paging and the cap: T-0300G's CHARACTER A, 150 one-code variants, 2 ticked */
    CHECK_INT(find_mem(d, n, "T-0300G", &f), 1);
    om_ced_open(&e, &f, 0);
    key(OM_CK_A);
    key(OM_CK_TR);
    CHECK_INT(e.crow, OM_CE_VIS);
    CHECK(e.ctop <= e.crow && e.crow < e.ctop + OM_CE_VIS);
    key(OM_CK_TL);
    CHECK_INT(e.crow, 0);
    key(OM_CK_TL);
    CHECK_INT(e.crow, 0);
    for (v = 0; v < 20; v++) key(OM_CK_TR);
    CHECK_INT(e.crow, 149);
    e.vpage = 5;                                                    /* the launcher shows 5 rows: a page is 5 */
    key(OM_CK_TL);
    CHECK_INT(e.crow, 144);
    e.vpage = 10;                                                   /* the popup 10 */
    key(OM_CK_TL);
    CHECK_INT(e.crow, 134);
    e.vpage = 0;
    key(OM_CK_U);
    for (v = 1; v < 149; v++) { if (!om_ch_ticked(&f, 0, e.crow)) key(OM_CK_A); key(OM_CK_U); }
    CHECK_INT(om_ced_active(&e), OM_CH_MAX_ACTIVE);
    CHECK_INT(om_ch_nticked(&f, 0), OM_CH_MAX_ACTIVE);
    while (om_ch_ticked(&f, 0, e.crow)) key(OM_CK_U);
    key(OM_CK_A);
    CHECK_INT(e.msg, OM_CEM_FULL);                                  /* the 31st: refused, with the slots line */
    CHECK_INT(om_ch_nticked(&f, 0), OM_CH_MAX_ACTIVE);
    om_ced_slots(&e, t, sizeof t);
    CHECK_STR(t, "30 - 30 = 0 SLOTS LEFT");
    /* read only: the checklist opens and moves, A and the amounts refused */
    CHECK_INT(find_mem(d, n, "T-0050G", &f), 1);
    om_ced_open(&e, &f, 0);
    e.ro = 1;
    key(OM_CK_A);
    CHECK_INT(e.page, OM_CE_VARS);
    key(OM_CK_D);
    key(OM_CK_A);
    CHECK_INT(e.msg, OM_CEM_READONLY);
    key(OM_CK_R);
    CHECK_INT(e.msg, OM_CEM_READONLY);
    CHECK_INT(om_ch_amount_value(&f, 0, 1), 0x32);
    free(d);
}

/* 0.2: a required cheat (OM_CH_REQ) is not the user's to switch: A says why and changes nothing; its state reads "Auto";
 * the Launch Options count leaves it out (a record with only it shows "None") */
static void required_row(void)
{
    static uint8_t out[OM_CP_MAX_REC];
    uint32_t m, on = 9, n = 9;
    char st[24];
    memset(&f, 0, sizeof f);
    one_code_cheat(&f, "Required: bypass check", 0, 0x06002EB0u);
    f.cheat[0].flags = OM_CH_REQ;
    CHECK_INT(om_cp_encode(&f, out, sizeof out, &m), OM_OK);
    CHECK_INT(om_cp_count(out, m, &on, &n), OM_OK);
    CHECK_INT(n, 0);
    CHECK_INT(on, 0);
    one_code_cheat(&f, "HP", 1, 0x0604A6CCu);
    CHECK_INT(om_cp_encode(&f, out, sizeof out, &m), OM_OK);
    CHECK_INT(om_cp_count(out, m, &on, &n), OM_OK);
    CHECK_INT(n, 1);
    CHECK_INT(on, 1);
    om_ced_open(&e, &f, 0);
    om_ced_row_state(&e, 0, st, sizeof st);
    CHECK_STR(st, "Auto");
    key(OM_CK_A);
    CHECK_INT(e.msg, OM_CEM_REQ);
    CHECK_INT(f.cheat[0].flags, OM_CH_REQ);
    CHECK_INT(e.dirty, 0);
    CHECK_INT(om_ced_active(&e), 2);                       /* it rides with the on cheat */
}

int main(void)
{
    fixture_list();
    wraps();
    checklist();
    cap_limit();
    add_flow();
    add_code_cap();
    readonly_and_full();
    required_row();
    printf("test_chedit: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
