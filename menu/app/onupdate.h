/* menu/app/onupdate.h -- the adapter's own update, offered before the call (onupdate.c). BSD-3-Clause. */
#ifndef OM_ONUPDATE_H
#define OM_ONUPDATE_H
#include "onui.h"
enum { UPDATE_WAIT, UPDATE_CALL, UPDATE_LOOK };         /* again next frame; the call; the modem is to be looked for again */
int update_begin(void);                                 /* 0: nobody to ask (a modem) */
int update_step(om_onui *ui);
#endif
