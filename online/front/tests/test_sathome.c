#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "../sathome.h"

#define LINE_TICKS 16u      /* TVSTAT reads per scan line */
#define LINES 263u          /* NTSC 224-line mode: V-BLANK from line 224 */
#define VBL_LINE 224u

static uint32_t t_ticks;
static uint16_t hirq, cr[4], last_cmd;
static int is_sat, no_sat, gone;
static uint16_t cmds[64];
static int ncmd;
static uint32_t words[16];
static int nword;
static int comreg_n, sf_set_before, comreg_line[8];

static uint32_t line_now(void) { return (t_ticks / LINE_TICKS) % LINES; }

uint16_t sh_rd16(uint32_t a)
{
    if (a == 0x25F80004u) {                     /* TVSTAT */
        uint32_t l = line_now(), x = t_ticks % LINE_TICKS;
        t_ticks++;
        return (uint16_t)((l >= VBL_LINE ? 8u : 0u) | (x >= 12u ? 4u : 0u));
    }
    t_ticks++;                                  /* any other read takes time too */
    if (a == 0x25890008u) return hirq;
    if (a == 0x25890018u && gone == 2) return 0x2600u;    /* the periodic report: PERI, OPEN (the image gone) */
    if (a >= 0x25890018u && a <= 0x25890024u) return cr[(a - 0x25890018u) / 4u];
    return 0;
}

void sh_wr16(uint32_t a, uint16_t v)
{
    if (a == 0x25890008u) { hirq &= v; return; }
    if (a >= 0x25890018u && a <= 0x25890024u) {
        unsigned i = (a - 0x25890018u) / 4u;
        cr[i] = v;
        if (i == 0) last_cmd = v;
        if (i != 3) return;
        if (ncmd < 64) cmds[ncmd++] = last_cmd;           /* CR4: the command goes */
        if (gone == 2) gone = 3;                          /* a command after it: CR1 holds its answer again */
        hirq = 0xFFFFu;
        if (no_sat && last_cmd == 0xE000u) hirq = (uint16_t)~0x0200u;   /* nobody answers the knock: no EFLS */
        cr[0] = cr[1] = cr[2] = cr[3] = 0;
        if (last_cmd == 0x0100u) cr[2] = is_sat ? 2u : 0u;              /* the MPEG version: 2 is a Satiator */
        if (last_cmd == 0x9000u)                /* get_check_stat: -6 after s_emulate(""); the report reads OPEN */
            cr[0] = gone == 1 ? 0xFA00u : 0;
        if (last_cmd == 0x9000u && gone == 1) gone = 2;
        if (last_cmd == 0xAD00u) gone = 1;
    }
}

void sh_wr32(uint32_t a, uint32_t v) { if (a == 0x25818000u && nword < 16) words[nword++] = v; }

uint8_t sh_rd8(uint32_t a) { t_ticks++; (void)a; return 0; }     /* SF clear, SR: no INTBACK pending */

void sh_wr8(uint32_t a, uint8_t v)
{
    if (a == 0x20100063u && v == 1u) sf_set_before = 1;
    if (a == 0x2010001Fu) {
        if (comreg_n < 8) comreg_line[comreg_n] = v == 0x0Du && sf_set_before ? (int)line_now() : -1;
        comreg_n++;
        sf_set_before = 0;
    }
}

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); \
                                       printf("\n"); } } while (0)

static void reset(int sat, int nosat)
{
    t_ticks = 100u * LINE_TICKS;                /* line 100: mid-picture, outside the window */
    hirq = 0xFFFFu;
    memset(cr, 0, sizeof cr);
    is_sat = sat; no_sat = nosat; gone = 0; ncmd = nword = comreg_n = sf_set_before = 0;
}

int main(void)
{
    static const uint16_t want[] = { 0x7500, 0x0600, 0x11FF, 0x48FC, 0xE000, 0x0100, 0x0400, 0x9100, 0xAD00, 0x9000,
                                     0x9100, 0xAC00, 0x9000, 0x9300 };
    int r, i, n = (int)(sizeof want / sizeof want[0]);

    reset(1, 0);
    r = sat_home();
    CHECK(r == -3, "a console that never resets: -3 (got %d)", r);
    CHECK(ncmd == n, "%d CD-block commands (got %d)", n, ncmd);
    for (i = 0; i < n && i < ncmd; i++) CHECK(cmds[i] == want[i], "command %d is %04X (got %04X)", i, want[i], cmds[i]);
    CHECK(nword == 5 && words[0] == 0 && words[1] == 0 && words[2] == 0x2F000000u && words[3] == 0 && words[4] == 0,
          "s_emulate(\"\") then s_chdir(\"/\") words (got %d)", nword);
    CHECK(comreg_n == 5, "SYSRES five times (got %d)", comreg_n);
    for (i = 0; i < comreg_n && i < 8; i++)
        CHECK(comreg_line[i] >= (int)VBL_LINE + 5 && comreg_line[i] < (int)LINES,
              "SYSRES %d: SF set, then 0DH 300 us or more after V-BLANK-IN and before the next (line %d)", i,
              comreg_line[i]);

    reset(1, 1);
    r = sat_home();
    CHECK(r == -1, "no Satiator answers: -1 (got %d)", r);
    CHECK(comreg_n == 0, "no Satiator: no SYSRES (got %d)", comreg_n);
    CHECK(ncmd == 6 && cmds[4] == 0xE000u && cmds[5] == 0x9300u,
          "no Satiator: CD-ROM mode again after the knock, nothing else (got %d commands)", ncmd);

    reset(0, 0);
    r = sat_home();
    CHECK(r == -2, "not a Satiator: -2 (got %d)", r);
    CHECK(comreg_n == 0, "not a Satiator: no SYSRES (got %d)", comreg_n);
    CHECK(ncmd >= 1 && cmds[ncmd - 1] == 0x9300u, "not a Satiator: CD-ROM mode again last (got %04X)",
          ncmd ? cmds[ncmd - 1] : 0);

    printf("test_sathome: %s (%d failures)\n", fails ? "FAIL" : "ok", fails);
    return fails != 0;
}
