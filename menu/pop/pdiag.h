/* menu/pop/pdiag.h -- the parts of the diagnostics screen; pdiag.c runs it. BSD-3-Clause. */
#ifndef OM_PDIAG_H
#define OM_PDIAG_H
#include <stdint.h>
#include <string.h>

#ifdef OMSAT_SDTEST
#define DIAG_LAST_PAGE 3
#else
#define DIAG_LAST_PAGE 2
#endif
static inline void diag_title(char line[40], int page)
{
    static const char k_title[] = "AETHER DIAGNOSTICS  PAGE ";
    char *digit = line + sizeof k_title - 1;
    memcpy(line, k_title, sizeof k_title - 1);
    digit[0] = (char)('1' + page);
    digit[1] = '/';
    digit[2] = (char)('1' + DIAG_LAST_PAGE);
    digit[3] = 0;
}
#define DIAG_CHUNK 2048u                                /* the most one s_read gives (satiator.h) */

/* pdiagmeasure.c: once at entry, each bounded in time */
typedef struct { int rc; uint32_t bytes, us; const char *path; int fake; } sd_rate;
void sd_read_measure(sd_rate *rate, uint8_t *buf);
int sd_write_check(uint8_t *scratch);                   /* 3 chunks; 0 or an rc */
int scsp_check(void);
extern uint32_t g_bios_crc, g_bios_us;
void bios_measure(void);

/* pdiagpages.c */
void diag_pages_begin(void);
void diag_banner(int page);
void diag_add(char *line, const char *label, int n);
int diag_put(int y, const char *words);                 /* wrapped from row y; returns the next row */
void draw_console_page(uint8_t area, const sd_rate *rate, int write_rc);
void draw_pad_ids(void);                                /* live, on the console page */
void draw_timing_page(uint32_t hw_end);
void draw_boot_page(void);

/* pdiagstress.c: --sdtest only */
extern uint8_t g_stress_armed;
void draw_stress_page(void);
void stress_run(uint8_t *work);                         /* 4 chunks */
#endif
