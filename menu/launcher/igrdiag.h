/* menu/launcher/igrdiag.h -- a line per launch in /aether/IGRDIAG.TXT. BSD-3-Clause. */
#ifndef OM_IGRDIAG_H
#define OM_IGRDIAG_H
#include <stdint.h>

#define OM_IGRD_PATH  "/aether/IGRDIAG.TXT"
#define OM_IGRD_CAP   4096u                 /* the file's bound: the oldest lines go first */
#define OM_IGRD_LINE  200u

typedef struct {
    char loader;                            /* 'J' or 'C' */
    uint8_t want, cheats;                   /* the hand-off's igr byte; Kai's cheats armed (not in the JHL window) */
    int rd;                                 /* the IP's read from the image: 0, else its error (ip_rc is then -1) */
    int ip_rc;                              /* OM_IGR_*: OM_IGR_E_OFF when not wanted */
    uint32_t ip_size, first, window;        /* window: the JHL staging's address, 0 none */
    uint8_t guard, stub;                    /* what step 9 installs: SYS_EXECDMP's guard, the sealed stub */
    uint32_t seal, body, area;              /* the stub image as arming writes it: its sum, om_igr_ret_patch's longs */
    uint32_t execdmp, now, flags;           /* SYS_EXECDMP once armed (now = the BIOS's when nothing is), the hand-off's */
    const char *image;
} om_igrd;

/* as jhboot.c boot_disc (JHL) and cwxboot.c handoff (CWX) decide it, from ip (0x8000 bytes, NULL when d->rd) and the
 * JHL staging's size: fills ip_rc, ip_size, first, window, guard, stub, execdmp */
void om_igrd_decide(om_igrd *d, const uint8_t *ip, uint32_t need);
uint32_t om_igrd_format(char *out, uint32_t cap, const om_igrd *d);   /* the file's line, '\n' included: its length */
uint32_t om_igrd_short(char *out, uint32_t cap, const om_igrd *d);    /* the screen's, at most 31 characters */
/* a return that ends in a console reset: "F step=9 rc=-44 warm=-43 t=34 at=005117\n"; from, to: YYYYMMDD-HHMMSS, "" unknown
 * (t=-1) */
uint32_t om_igrd_failed(char *out, uint32_t cap, int step, int rc, int warm, const char *from, const char *to);
/* buf: len bytes of the file, room for cap; appends line[0..n), dropping the oldest whole lines to stay within cap */
uint32_t om_igrd_append(uint8_t *buf, uint32_t len, uint32_t cap, const char *line, uint32_t n);
/* the desc (satiator.h seg_desc_t, little-endian) segment with a file that holds FAD 150: its name and the byte offset of
 * that sector's user data. 0, or -1 */
int om_igrd_desc_ip(const uint8_t *desc, uint32_t len, char *name, uint32_t cap, uint32_t *off, uint32_t *secsize);

#ifndef OM_IGRD_HOST
#include "handoff.h"
void om_igrd_note(const char *line, uint32_t n, void (*gap)(void));   /* a whole line into the file, API mode */
/* reads the desc and the IP, appends the line (never stops the launch); the short line into scr */
void om_igrd_record(const om_handoff *h, const char *desc, int cheats, void (*gap)(void), char *scr, uint32_t scap);
#endif
#endif
