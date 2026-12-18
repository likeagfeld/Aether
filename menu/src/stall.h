/* menu/src/stall.h -- the hang watchdog's rule (menu/app/hang.h runs it from the V-blank hook): the menu's frame beat
 * (every om_pad_poll) not moving for OM_STALL_VB V-blanks shows the stall once; the beat moving again clears it, so
 * only a stall still going on stays on screen. Pure: the host test drives it with made-up beats.
 * Hardware 2026-11-27 (477 GB exFAT card, FW163: no timeout, one command held ~2.5 s): a V-blank inside a Satiator
 * command (satiator.h s_diag.busy) is the card's time, not the menu's: it does not count toward OM_STALL_VB. One
 * command busy OM_STALL_HINT_VB V-blanks shows the "card busy" hint until it answers; busy OM_STALL_BUSY_VB, the HANG.
 * BSD-3-Clause. */
#ifndef OM_STALL_H
#define OM_STALL_H
#include <stdint.h>

#define OM_STALL_VB 240u            /* ~4 s at 60 Hz of the menu's own time with no frame */
#define OM_STALL_HINT_VB 45u        /* 0.75 s in one Satiator command: the hint */
#define OM_STALL_BUSY_VB 1200u      /* 20 s in one command: the HANG (a timeout is ~28 s) */

typedef struct { uint32_t beat, n, b; uint8_t shown; } om_stall;   /* n: own V-blanks, b: this command's; shown 1 hint, 2 HANG */
enum { OM_STALL_NONE, OM_STALL_SHOW, OM_STALL_CLEAR, OM_STALL_HINT, OM_STALL_UNHINT };

/* one V-blank: the beat as it is now and whether a Satiator command is waiting. OM_STALL_SHOW once (OM_STALL_VB own
 * V-blanks, or OM_STALL_BUSY_VB in one command), OM_STALL_CLEAR when the beat moves after it; OM_STALL_HINT /
 * OM_STALL_UNHINT the hint on and off (off when the command answers or the beat moves) */
int om_stall_step(om_stall *s, uint32_t beat, int busy);
/* out = label, then each of v[0..n) as " xxxxxxxx" (n <= 4 with a label of up to 4 characters: <= 40 columns) */
void om_stall_hex(char *out, const char *label, const uint32_t *v, int n);
#endif
