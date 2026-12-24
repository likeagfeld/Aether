/* COVER.BIN on a Lite disc (mkdisc.py's slot, the Card Manager's fill): found by name in the root directory and taken
 * only with its AECV header and one of the menu's two hero sizes; and the CD block left as a launch expects it on every
 * way out of the read. Build and run: aether/tests/run.sh. */

#include <stdio.h>
#include <string.h>

#include "cover.h"

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

static int rec(uint8_t* d, const char* name, uint32_t lba, uint32_t size, int dir)
{
    int n = (int)strlen(name), len = 33 + n + ((n + 1) % 2);
    memset(d, 0, (size_t)len);
    d[0] = (uint8_t)len;
    for (int k = 0; k < 4; k++) {
        d[2 + k] = (uint8_t)(lba >> (8 * k)); d[9 - k] = (uint8_t)(lba >> (8 * k));
        d[10 + k] = (uint8_t)(size >> (8 * k)); d[17 - k] = (uint8_t)(size >> (8 * k));
    }
    d[25] = dir ? 2 : 0;
    d[32] = (uint8_t)n;
    memcpy(d + 33, name, (size_t)n);
    return len;
}

static void finds_the_slot_by_name(void)
{
    uint8_t dir[4096];
    uint32_t lba = 0, size = 0;
    int at = 0;
    memset(dir, 0, sizeof dir);
    at += rec(dir + at, "\0", 18, 2048, 1);
    at += rec(dir + at, "\1", 18, 2048, 1);
    at += rec(dir + at, "0;1", 30, 4000, 0);
    at += rec(dir + at, "COVERX.BIN;1", 40, 53248, 0);
    at += rec(dir + at, "AETHER", 19, 2048, 1);
    CHECK(!cover_find(dir, 2048, &lba, &size));
    rec(dir + 2048, "COVER.BIN;1", 900, 53248, 0);                     /* records never cross a sector: the next one */
    CHECK(cover_find(dir, 4096, &lba, &size));
    CHECK(lba == 900 && size == 53248);
    rec(dir + 2048, "COVER.BIN", 901, 53248, 1);                         /* a directory of that name is not it */
    CHECK(!cover_find(dir, 4096, &lba, &size));
    rec(dir + 2048, "COVER.BIN", 902, 4096, 0);                          /* nor a file of another size */
    CHECK(!cover_find(dir, 4096, &lba, &size));
}

static void takes_only_aecv_and_the_hero_sizes(void)
{
    uint8_t h[16];
    uint16_t w = 0, ht = 0;
    static const uint8_t sq[16] = { 'A', 'E', 'C', 'V', 0, 160, 0, 160, 0, 0 };
    static const uint8_t tall[16] = { 'A', 'E', 'C', 'V', 0, 128, 0, 200, 0, 1 };
    CHECK(cover_ok(sq, &w, &ht) && w == 160 && ht == 160);
    CHECK(cover_ok(tall, &w, &ht) && w == 128 && ht == 200);
    memset(h, 0, sizeof h);
    CHECK(!cover_ok(h, &w, &ht));                                        /* the feed's zero-filled slot: NO ART */
    memcpy(h, sq, 16);
    h[0] = 'a';
    CHECK(!cover_ok(h, &w, &ht));
    memcpy(h, sq, 16);
    h[5] = 200;
    CHECK(!cover_ok(h, &w, &ht));
    CHECK(COVER_BYTES == 16u + 160u * 160u * 2u && COVER_BYTES <= 53248u);
}

/* --- a CD block behind cover.c's registers ------------------------------------------------------------------ */
#define FPS 60u
#define CMOK_T 0x0001u
#define POLLS 40u                    /* register reads or clock reads a frame */
enum { REJECT = 1, WAITS, NO_CMOK, NO_FLAG };
static struct {
    uint32_t t;                      /* polls */
    uint16_t hirq, cr[4], ans[4], due;
    uint32_t due_t;
    int unread;                      /* answer registers of the last command not read yet, a bit each */
    int skipped;                     /* commands sent before the last answer was read whole */
    int playing, settle, open, connected, part;
    uint32_t fad, data_fad, words, word;
    int op, kind, times;             /* the fault: this command (its high byte), so often (-1: always) */
    uint32_t dead_fad;               /* the drive stops delivering at this sector */
    int ncmd, n11ff, n48fc, n0600;
} F;
uint8_t cover_t_vram[COVER_SLOT];
static uint8_t disc[1100][2048];

static uint32_t now(void) { F.t++; return F.t / POLLS; }

static void answer(uint16_t a, uint16_t d, uint16_t flags)
{
    F.ans[0] = a; F.ans[1] = F.ans[2] = 0; F.ans[3] = d;
    F.due = flags;
    F.due_t = F.t + 3;
}

static void command(void)
{
    uint8_t op = (uint8_t)(F.cr[0] >> 8);
    int fault = 0;
    uint16_t st = (uint16_t)((F.playing ? 3 : F.settle ? 4 : 1) << 8), fl = CMOK_T;
    F.ncmd++;
    if (F.unread) F.skipped++;
    F.unread = 0xF;
    if (F.settle) F.settle--;
    if (F.kind && op == F.op && F.times) { fault = F.kind; if (F.times > 0) F.times--; }
    if (fault == REJECT) { answer(0xFFFF, 0, fl); return; }
    if (fault == WAITS) { answer((uint16_t)(0x8000 | st), 0, fl); return; }
    switch (op) {
    case 0x00: break;
    case 0x75: fl |= 0x200; break;
    case 0x06: if (F.open) fl |= 0x80; F.open = 0; F.n0600++; break;
    case 0x48: fl |= 0x40; F.part = 0; if (F.cr[0] & 0xFF) { F.connected = 0; F.n48fc++; } break;
    case 0x60: case 0x46: fl |= 0x40; break;
    case 0x30: fl |= 0x40; F.connected = 1; break;
    case 0x10: F.playing = 1; F.fad = (uint32_t)(F.cr[0] & 0x7F) << 16 | F.cr[1]; F.words = F.cr[3]; break;
    case 0x51:
        if (F.playing && F.connected && F.words && F.fad != F.dead_fad) {
            if (!F.part) F.data_fad = F.fad;
            F.part++; F.fad++;
            if (!--F.words) F.playing = 0;                        /* the end position: the drive pauses itself */
        }
        answer(st, (uint16_t)F.part, fl);
        return;
    case 0x63: F.open = 1; F.word = 0; F.part = 0; F.words = 0; fl |= 0x02; break;
    case 0x11: F.playing = 0; F.settle = 3; F.n11ff++; break;
    default: CHECK(!"a command the model does not know"); break;
    }
    if (fault == NO_FLAG) fl = CMOK_T;
    if (fault == NO_CMOK) fl = 0;
    answer(st, 0, fl);
}

uint16_t cover_t_rd(uint32_t reg)
{
    F.t++;
    if (F.due && F.t >= F.due_t) {
        F.hirq |= F.due;
        if (F.due & CMOK_T) memcpy(F.cr, F.ans, sizeof F.cr);
        F.due = 0;
    }
    if (reg == 0x25890008u) return F.hirq;
    reg = (reg - 0x25890018u) / 4u;
    if (reg > 3) { CHECK(!"a register the CD block does not have"); return 0; }
    F.unread &= ~(1 << reg);
    return F.cr[reg];
}
void cover_t_wr(uint32_t reg, uint16_t v)
{
    if (reg == 0x25890008u) { F.hirq &= v; return; }
    reg = (reg - 0x25890018u) / 4u;
    F.cr[reg & 3] = v;
    if (reg == 3) command();
}
uint32_t cover_t_data(void)
{
    uint32_t v, at = F.word++;
    CHECK(F.open);
    memcpy(&v, disc[(F.data_fad - 150u + at / 512u) % 1100u] + at % 512u * 4u, 4);
    return v;
}

static void cd(int op, int kind, int times)
{
    memset(&F, 0, sizeof F);
    F.hirq = CMOK_T;
    F.op = op; F.kind = kind; F.times = times;
    memset(cover_t_vram, 0, sizeof cover_t_vram);
}

static void mk_disc(const char* name, int pvd, int head)
{
    memset(disc, 0, sizeof disc);
    if (pvd) memcpy(disc[16], "\1CD001", 6);
    disc[16][158] = 20; disc[16][167] = 8;                              /* the root: lba 20, 2,048 bytes */
    rec(disc[20], name, 900, 53248, 0);
    if (head) memcpy(disc[900], "AECV\0\240\0\240", 8);
}

/* A read, whatever its fault: what it answers, and the CD block after it. */
static int run(void)
{
    uint16_t w, h;
    uint32_t t0 = now();
    int r = cover_load(0, &w, &h, now, FPS);
    CHECK(now() - t0 <= COVER_FRAMES(FPS) + FPS + 4u);                   /* the read and two clean-ups: 2.5 s at most */
    if (F.kind != NO_CMOK) CHECK(F.skipped == 0);                       /* every answer read whole, CR4 too */
    return r;
}
static void left_clean(void)
{
    CHECK(cover_left() == 0);
    CHECK(!F.playing);
    CHECK(!F.settle);
    CHECK(!F.open);
    CHECK(!F.connected);
    CHECK(F.part == 0);
    CHECK(F.n11ff > 0 && F.n48fc > 0);
    int n = F.ncmd;
    CHECK(cover_clean(now, FPS) == 0 && F.ncmd == n);                    /* nothing sent when there is nothing to do */
}
static void every_way_out_leaves_the_cd_block_clean(void)
{
    mk_disc("COVER.BIN;1", 1, 1);
    cd(0, 0, 0); CHECK(run() == 1); left_clean();                        /* the cover read */
    mk_disc("COVER.BIN;1", 1, 0);
    cd(0, 0, 0); CHECK(run() == 0); left_clean();                        /* ... with no cover in it */
    mk_disc("OTHER.BIN;1", 1, 1);
    cd(0, 0, 0); CHECK(run() == 0); left_clean();                        /* not on the disc */
    mk_disc("COVER.BIN;1", 0, 1);
    cd(0, 0, 0); CHECK(run() == 0); left_clean();                        /* no ISO volume */
    mk_disc("COVER.BIN;1", 1, 1);
    cd(0, 0, 0); F.dead_fad = 166; CHECK(run() == 0); left_clean();      /* the drive never delivers: the play is on */
    cd(0, 0, 0); F.dead_fad = 1060; CHECK(run() == 0); left_clean();     /* ... or stops inside the cover */
    cd(0x63, NO_FLAG, -1); CHECK(run() == 0); left_clean();              /* no DRDY: the transfer is open */
    CHECK(F.n0600 >= 2);
    cd(0x63, NO_CMOK, 1); CHECK(run() == 0);                             /* its answer never comes: the drive is not ours */
    CHECK(cover_left() != 0);
    static const uint8_t ops[] = { 0x48, 0x30, 0x46, 0x10, 0x51, 0x63, 0x60, 0x75 };
    for (unsigned i = 0; i < sizeof ops; i++) {
        cd(ops[i], REJECT, ops[i] == 0x48 ? 2 : -1); (void)run(); left_clean();
        cd(ops[i], WAITS, 3); CHECK(run() == 1); left_clean();           /* not taken, sent again: the cover is read */
    }
}

static void a_clean_up_that_fails_is_tried_again_and_never_silent(void)
{
    static const struct { int op, step; } t[] = { { 0x11, -2 }, { 0x48, -3 }, { 0x00, -4 } };
    mk_disc("COVER.BIN;1", 1, 1);
    for (int i = 0; i < 3; i++) {
        cd(t[i].op, REJECT, 0); F.dead_fad = 1060;
        F.times = t[i].op == 0x00 ? 40 : t[i].op == 0x48 ? 2 : 1;        /* 0x48: the opening reset, then this one */
        CHECK(run() == 0);
        left_clean();
        cd(t[i].op, REJECT, -1); F.dead_fad = 1060;                      /* never taken: said, bounded, tried later */
        CHECK(run() == 0);
        CHECK(cover_left() == t[i].step);
        CHECK(cover_clean(now, FPS) == t[i].step);
        F.times = 0;
        CHECK(cover_clean(now, FPS) == 0);
        left_clean();
    }
    cd(0x06, REJECT, -1); F.op = 0x63; F.kind = NO_FLAG;                 /* the transfer that cannot be ended */
    CHECK(run() == 0); left_clean();
    CHECK(COVER_FRAMES(60u) == 90u && COVER_FRAMES(50u) == 75u);         /* 1.5 s on both */
}

int main(void)
{
    every_way_out_leaves_the_cd_block_clean();
    a_clean_up_that_fails_is_tried_again_and_never_silent();
    finds_the_slot_by_name();
    takes_only_aecv_and_the_hero_sizes();
    printf("test_cover: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
