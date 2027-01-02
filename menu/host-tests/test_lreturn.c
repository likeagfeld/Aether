/* menu/host-tests/test_lreturn.c -- the return's screen over the real save swap, VDP2's memory and registers mapped where
 * the console has them: one line and a bar, nothing of the text screen, and not one card command more. BSD-3-Clause. */
#define _GNU_SOURCE
#include <sys/mman.h>
#include <sys/stat.h>
#include "th.h"
#include "istlgeom.h"
#include "lgap.h"
#include "lseqparts.h"
#include "onboot.h"
#include "satiator.h"
#include "smpcpad.h"
#include "uifont.h"

#define VRAM     ((volatile uint16_t *)0x25E00000u)
#define VDP2(o)  (*(volatile uint16_t *)(0x25F80000u + (o)))
#define NOTE_Y0  184
#define NOTE_Y1  214

extern int fake_c_open, fake_c_stat, fake_c_dirent, fake_c_opendir, fake_c_write, fake_c_rename, fake_c_unlink, fake_c_close,
    fake_c_chdir, fake_mkdir_calls, fake_bram_calls, fake_mut_n, fake_mut_fail, fake_mut_fail_rc;
extern long fake_rbytes, fake_wbytes;
void fake_reboot(void);
void fake_bram_reset(void);
void fake_bram_del(const char *name);
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date);

/* --- the launcher's other parts ----------------------------------------------------------------------------------- */
void (*s_wait_fn)(volatile uint16_t *hirq, uint16_t bit);
volatile uint8_t om_lg_on, om_lg_used, om_lg_disp;
volatile int om_lui_ok;
om_lg_sty om_lg_c;
static uint32_t s_nonce, s_fields, s_notice_fields;
static int pixels(int y0, int y1);
static uint16_t s_notice[NOTE_Y1 - NOTE_Y0 + 1][320];
static void take_notice(void)
{
    int x, y;
    for (y = NOTE_Y0; y <= NOTE_Y1; y++)
        for (x = 0; x < 320; x++) s_notice[y - NOTE_Y0][x] = VRAM[y * 512 + x];
}
void om_lgap(void)
{
    if (!s_fields) take_notice();
    s_fields++;
    s_notice_fields += pixels(NOTE_Y0, NOTE_Y1) > 0;
}
void om_txt_wait_vblank(void) { }
uint32_t om_lnonce(void) { return 0xC0570000u + ++s_nonce; }
void om_lclock_slow(int on) { (void)on; }
uint32_t om_lclock_us(void) { return 0; }
int om_smpc_rtc(char out[16]) { out[0] = 0; return 0; }
int om_lg_width(int face, const char *s) { return om_uf_width(om_face_get(face), s); }
void om_lg_stop(void) { om_lg_on = 0; }
void om_lg_pump(int may_read) { (void)may_read; }
void om_lg_pace(void) { }
int om_lg_busy(volatile uint16_t *stop, uint16_t bit) { (void)stop; (void)bit; return 0; }
int om_lg_preloaded(void) { return 0; }
void om_ls_line(int i, const char *s, uint16_t c) { (void)i; (void)s; (void)c; }
void om_ls_bar(uint32_t num, uint32_t den) { (void)num; (void)den; }

/* --- what the screen shows ---------------------------------------------------------------------------------------- */
static uint16_t s_rest[224][320];                       /* the scene with its first line */
static int pixels(int y0, int y1)
{
    int x, y, n = 0;
    for (y = y0; y <= y1; y++)
        for (x = 0; x < 320; x++) n += (VRAM[y * 512 + x] & 0x8000u) != 0;
    return n;
}
static int changed(int y0, int y1)
{
    int x, y, n = 0;
    for (y = y0; y <= y1; y++)
        for (x = 0; x < 320; x++) n += VRAM[y * 512 + x] != s_rest[y][x];
    return n;
}
static int text_cells(void)
{   /* a character of the text screen in the bitmap: no RGB pixel has bit 15 clear and another bit set */
    int i, n = 0;
    for (i = 0; i < 224 * 512; i++) n += i % 512 < 320 && VRAM[i] && !(VRAM[i] & 0x8000u);
    return n;
}
static int bar_end(void)
{
    int x = OM_ISTL_BAR_X1;
    uint16_t full = VRAM[OM_ISTL_BAR_Y * 512 + OM_ISTL_BAR_X0];
    while (x > OM_ISTL_BAR_X0 && VRAM[OM_ISTL_BAR_Y * 512 + x] != full) x--;
    return full ? x : 0;
}

/* --- a game's start with its own saves, a save made, the return ---------------------------------------------------- */
static long commands(void)
{
    return fake_c_open + fake_c_stat + fake_c_dirent + fake_c_opendir + fake_c_write + fake_c_rename + fake_c_unlink
           + fake_c_close + fake_c_chdir + fake_mkdir_calls + fake_bram_calls + fake_rbytes + fake_wbytes;
}

static void card_and_memory(void)
{
    char root[] = "/tmp/omsat_lreturn_XXXXXX", p[64];
    static const uint8_t save[600] = { 1, 2, 3 };
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/aether", root); mkdir(p, 0755);
    snprintf(p, sizeof p, "%s/game", root); mkdir(p, 0755);
    fake_reboot();
    fake_bram_reset();
    fake_bram_put("GENERAL_01", save, sizeof save, 1000);
}

static int swap(uint8_t saves, om_lerr *e)
{
    om_handoff h;
    memset(&h, 0, sizeof h);
    memset(e, 0, sizeof *e);
    h.saves = saves;
    strcpy(h.gid, "MK-81020@U");
    return swap_saves(&h, "/game", e);
}

static long a_return(int with_screen)
{   /* its card commands */
    static const uint8_t save[900] = { 9, 8, 7 };
    om_lerr e;
    long before;
    card_and_memory();
    g_quiet = 1;
    om_text_screen();
    CHECK_INT(swap(OM_HO_SAVES_SHARE, &e), 0);
    fake_bram_put("NIGHTS_DATA", save, sizeof save, 2000);
    if (with_screen) {
        om_rt_start();
        om_rt_line(OM_RT_RETURNING);
        for (int y = 0; y < 224; y++)
            for (int x = 0; x < 320; x++) s_rest[y][x] = VRAM[y * 512 + x];
    }
    before = commands();
    CHECK_INT(swap(0, &e), 0);
    return commands() - before;
}

static int s_bar_last;
static void watch(const om_pgs_prog *p)
{
    show_swap(p);
    CHECK_INT(text_cells(), 0);
    CHECK(bar_end() >= s_bar_last);
    s_bar_last = bar_end();
}

static void test_swap(void)
{
    long with = a_return(1), without;
    CHECK_INT(text_cells(), 0);
    CHECK_INT(changed(0, 223), 0);                      /* the swap over: the scene as it was */
    CHECK_INT(VDP2(0x000), 0x8000);
    CHECK_INT(VDP2(0x020), 0x0001);                     /* NBG0 alone, an RGB bitmap */
    CHECK_INT(VDP2(0x028), 0x0032);
    om_rt_stop();
    without = a_return(0);
    CHECK(without > 0);
    CHECK_INT(with, without);
}

static void test_bar(void)
{
    static const om_pgs_prog steps[] = { { .step = 1, .steps = 7 }, { .step = 2, .steps = 7 }, { .step = 2, .steps = 7 },
                                         { .step = 5, .steps = 7 }, { .step = 7, .steps = 7 } };
    unsigned i;
    om_rt_start();
    for (i = 0; i < sizeof steps / sizeof steps[0]; i++) watch(&steps[i]);
    CHECK_INT(s_bar_last, OM_ISTL_BAR_X1);
}

/* the picture of a notice's first field against the two lines it should have */
static int reads(const char *row, const char *more, const char *line, const char *second)
{
    static uint16_t want[NOTE_Y1 - NOTE_Y0 + 1][320];
    om_rt_notice(line, second);
    take_notice();
    memcpy(want, s_notice, sizeof want);
    om_rt_notice("", "");
    s_fields = 0;
    say_notice(row, more, 15);
    return !memcmp(want, s_notice, sizeof want);
}

static void test_notices(void)
{
    om_rt_start();
    s_fields = s_notice_fields = 0;
    say_notice("CONSOLE SAVES CHANGED SINCE LAST TIME.  ", "COPY KEPT ON THE CARD: _QUARANTINE/3", 15);
    CHECK_INT(s_fields, 180);                           /* as long as on the text screen, and gone */
    CHECK_INT(s_notice_fields, 180);
    CHECK_INT(pixels(NOTE_Y0, NOTE_Y1), 0);
    CHECK_INT(text_cells(), 0);
    /* a filled-up first row: each sentence keeps its line */
    CHECK_INT(reads("GENERAL SAVES PUT BACK FROM THE CARD.   ", "DELETE: MANAGE SAVES, CARD",
                    "GENERAL SAVES PUT BACK FROM THE CARD.", "DELETE: MANAGE SAVES, CARD"), 1);
    CHECK_INT(reads("SAVE WITH A BAD NAME IN CONSOLE MEMORY: ", "LEFT THERE, NOT COPIED",
                    "SAVE WITH A BAD NAME IN CONSOLE MEMORY:", "LEFT THERE, NOT COPIED"), 1);
    CHECK_INT(reads("UNFORMATTED SAVE MEMORY, SAVES SKIPPED: ", "FORMAT IN MANAGE SAVES",
                    "GENERAL SAVES PUT BACK FROM THE CARD.", "FORMAT IN MANAGE SAVES"), 0);
    om_rt_stop();
    CHECK_INT(om_lg_used, 1);
    say_notice("RESET BUTTON STILL ON", 0, 15);         /* after High Work RAM went: the text screen, set up again */
    CHECK_INT(om_lg_used, 0);
    CHECK_INT(VDP2(0x028), 0);
    CHECK_INT(VRAM[15 * 64] & 0xFFF, 0x200 + 'R');
}

static uint32_t fields_of_put_back(int on_the_way_back)
{   /* the general saves were deleted from the console: they come back from the card, which is no fault */
    om_lerr e;
    card_and_memory();
    g_quiet = 1;
    CHECK_INT(swap(OM_HO_SAVES_SHARE, &e), 0);
    CHECK_INT(swap(0, &e), 0);
    fake_bram_del("GENERAL_01");
    CHECK_INT(swap(OM_HO_SAVES_SHARE, &e), 0);
    om_text_screen();
    if (on_the_way_back) om_rt_start();
    s_fields = 0;
    CHECK_INT(swap(0, &e), 0);
    om_rt_stop();
    return s_fields;
}

static void test_no_fault_no_notice(void)
{
    uint32_t with = fields_of_put_back(0), without = fields_of_put_back(1);
    CHECK_INT(with - without, 180);                     /* 3 s less on the way back */
}

static void card_file(const char *path, const char *text)
{
    char p[128];
    FILE *f;
    snprintf(p, sizeof p, "%s%s", getenv("FAKE_SD_ROOT"), path);
    if (!text) { remove(p); return; }
    f = fopen(p, "w");
    fputs(text, f);
    fclose(f);
}

static int home(const char *ini, const char *back, int to, const char *line)
{
    strcpy(om_rt_home, OM_RT_RETURNING);
    card_file("/aether/ONLINE.INI", ini);
    card_file("/aether/BACK.TXT", back);
    om_rt_start();
    om_rt_find_home();
    CHECK_INT(om_rt_stands(), 1);
    om_rt_stop();
    return om_rt_back == to && !strcmp(om_rt_home, line);
}

static void test_home(void)
{   /* only ret=1 makes it a room's return; BACK.TXT may be an old one */
    CHECK_INT(home(0, 0, OM_BACK_LIST, OM_RT_RETURNING), 1);
    CHECK_INT(home("at_start=1\npop_all=1\nret=0\n", "Back to your room", OM_BACK_LIST, OM_RT_RETURNING), 1);
    CHECK_INT(home("at_start=0\npop_all=1\nret=1\n", "Back to R11MACMACMAC's room", OM_BACK_ROOM, "Back to R11MACMACMAC's room"), 1);
    CHECK_INT(home("at_start=0\npop_all=1\nret=1\n", 0, OM_BACK_ROOM, "Back to your room"), 1);
    CHECK_INT(home("at_start=0\npop_all=1\nret=1\n", "a line that is longer than the forty-seven the note has", OM_BACK_ROOM,
                   "Back to your room"), 1);
    strcpy(om_rt_home, OM_RT_RETURNING);
}

static void test_failed_swap(void)
{   /* every change of the card and the memory failing in turn: an undoing is said for as long as it takes */
    static const uint8_t save[900] = { 9, 8, 7 };
    int k, undone = 0, silent = 0, stray = 0;
    om_lerr e;
    for (k = 0; k < 60; k++) {
        card_and_memory();
        CHECK_INT(swap(OM_HO_SAVES_SHARE, &e), 0);
        fake_bram_put("NIGHTS_DATA", save, sizeof save, 2000);
        om_rt_start();
        s_notice_fields = 0;
        fake_mut_n = 0;
        fake_mut_fail = k;
        fake_mut_fail_rc = -FR_DISK_ERR;
        if (swap(0, &e) && !strncmp(e.what, "SAVE SWAP UNDONE", 16)) {
            undone++;
            silent += !s_notice_fields;
        }
        fake_mut_fail = -1;
        stray += text_cells();
    }
    CHECK(undone > 0);
    CHECK_INT(silent, 0);
    CHECK_INT(stray, 0);
}

static void map(uintptr_t at, size_t bytes)
{
    if (mmap((void *)at, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) != (void *)at) {
        perror("mmap");
        exit(2);
    }
}

int main(void)
{
    map(0x25E00000u, 0x80000);
    map(0x25F00000u, 0x10000);
    map(0x25F80000u, 0x10000);
    map(0x060E0000u, 0x10000);                          /* lgfx.h OM_LG_FREE, and its cache-through address */
    map(0x260E0000u, 0x10000);
    test_swap();
    test_bar();
    test_notices();
    test_home();
    test_no_fault_no_notice();
    test_failed_swap();
    return th_done("test_lreturn");
}
