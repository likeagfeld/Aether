/* menu/launcher/lreturn.h -- the screen of a return to Aether: the menu's start-up scene, at rest, with one line under it
 * and a bar. BSD-3-Clause. */
#ifndef OM_LRETURN_H
#define OM_LRETURN_H
#include <stdint.h>

#define OM_RT_W 272                     /* a line's room */
#define OM_RT_RETURNING "Returning to Aether"
extern uint8_t om_rt_on;                /* it is up, and .lui (lgfx.h), which it draws with, in High Work RAM */
/* VDP2 is the game's until here. Nothing of it comes from the card: the logo and the fonts are LAUNCHER.BIN's */
void om_rt_start(void);
void om_rt_stop(void);                  /* before High Work RAM goes: nothing is drawn any more, the picture stays */
void om_rt_line(const char *line);      /* drawn only when it changes */
void om_rt_bar(uint32_t num, uint32_t den);     /* the same; den 0: no bar */
void om_rt_notice(const char *line, const char *more);  /* under the bar, in the error color; both "": gone */
#endif
