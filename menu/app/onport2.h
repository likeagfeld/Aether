/* menu/app/onport2.h -- the WiFi adapter on controller port 2, looked for before the NetLink. BSD-3-Clause. */
#ifndef OM_ONPORT2_H
#define OM_ONPORT2_H

int port2_step(int late);                   /* 0: again next frame; 1: the modem is chosen. late: asked for 3 s */
void port2_give(void);                      /* port 2 is SGL's again; the adapter keeps its call */
#endif
