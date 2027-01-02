/* menu/ui/pad.h -- pad 1 through SGL's per-frame peripheral data. BSD-3-Clause. */
#ifndef OM_PAD_H
#define OM_PAD_H
#include "sgl.h"
#define OM_PAD_REPEAT_DELAY 18   /* frames before auto-repeat */
#define OM_PAD_REPEAT_RATE  4
Uint16 om_pad_poll(void);
Uint16 om_pad_peek(void);   /* new presses since the last poll/peek, latched for the next om_pad_poll */
Uint16 om_pad_held(void);
/* The keys in the last om_pad_poll's result that were only an auto-repeat of a held key, not a fresh press (the
 * lists wrap past their ends on a fresh press only) */
Uint16 om_pad_repeated(void);
/* Takes what is held now as already seen, so a button held across a screen change (the boot animation's skip) is not
 * a fresh press on the next screen's first om_pad_poll. Does not advance the fake pad script. */
void om_pad_prime(void);
/* A+B+C+Start pressed unevenly is no Start: the last om_pad_poll's presses with Start held back until it comes up, at
 * most OM_PAD_START_WAIT polls, and dropped if A, B or C is down. Called after every poll while its screen shows */
#define OM_PAD_START_WAIT 4
Uint16 om_pad_start_alone(Uint16 fresh);
int om_pad_soft_reset(Uint16 held);         /* A+B+C+Start */
/* the buttons that auto-repeat when held (default: Up, Down, L, R); the menu sets Up/Down and wherever the button map
 * put Page up / Page down, so a button that means Play or Back never repeats */
void om_pad_set_repeat(Uint16 mask);
/* SGL's peripheral ID byte for port 1, for padkind.h's om_pad_kind; the fake build overrides it
 * (menu/app/fake/fakepad.c) */
Uint8 om_pad_port1_id(void);
/* Aether Online's remote pad (DEBUG.INI; ONLINE.BIN writes it each tick), PER_DGT_* bits ORed into pad 1's until the
 * V-blank count om_pad_remote_end */
extern Uint16 om_pad_remote;
extern Uint32 om_pad_remote_end;
#endif
