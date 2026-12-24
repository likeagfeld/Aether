/* p2bus.h - which modem a lobby program talks to (p2bus.c; make P2LINK=1): the NetLink's UART, or an adapter on
 * controller port 2 that answers like one. Without P2LINK there is only the NetLink and these cost nothing. */
#ifndef P2BUS_H
#define P2BUS_H

#include <stdint.h>

#ifdef SB_P2LINK
/* The menu's choice, for the day it passes one: 0 the adapter if it answers, else the NetLink; 1 the NetLink;
   2 the adapter. Set before p2bus_choose. */
extern uint8_t p2bus_force;
int p2bus_choose(void);             /* chooses (see p2bus.c for when); 1: the adapter */
int p2bus_on(void);                 /* 1: the adapter is the modem */
#else
#define p2bus_choose() 0
#define p2bus_on() 0
#endif

#endif
