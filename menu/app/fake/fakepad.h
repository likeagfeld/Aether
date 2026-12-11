/* menu/app/fake/fakepad.h -- --app-fake only: a frame-scripted pad that tours the Folders view. BSD-3-Clause. */
#ifndef OM_FAKEPAD_H
#define OM_FAKEPAD_H
#include "sgl.h"
void om_fakepad_tick(void);          /* once per frame, from om_pad_poll */
Uint16 om_fakepad_held(void);        /* pressed = 1, PER_DGT_* layout (HWF-14) */
Uint16 om_fakepad_peek(void);        /* the keys now, between polls (V-blank-timed scripts; else held) */
const char *om_fakepad_label(void);  /* "NN WHAT" of the step on screen, "" before the first */
Uint8 om_fakepad_port1_id(void);
#endif
