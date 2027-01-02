/* menu/ui/backhold.h -- the way back from a game: the launcher's picture stays on the screen until the menu draws the same
 * one. BSD-3-Clause. */
#ifndef OM_BACKHOLD_H
#define OM_BACKHOLD_H
#include <stdint.h>
int om_back_take(void);                 /* before anything writes LWRAM: where the return goes (onboot.h OM_BACK_*) */
int om_back_to(void);
const char *om_back_line(void);         /* the line on the picture */
void om_back_save(void);                /* before slInitSystem, which clears VDP2's memory */
void om_back_hold(void);                /* right after it: the picture again */
void om_back_release(void);             /* NBG0 is the text layer again */
#endif
