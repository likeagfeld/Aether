/* p2bus.h - which modem a lobby program talks to (p2bus.c; make P2LINK=1): the NetLink's UART, or an adapter on
 * controller port 2 that answers like one. Without P2LINK there is only the NetLink and these cost nothing. */
#ifndef P2BUS_H
#define P2BUS_H

#include <stdint.h>

#ifdef SB_P2LINK
/* The menu's choice, for the day it passes one: 0 the adapter if it answers, else the NetLink; 1 the NetLink;
   2 the adapter. Set before p2bus_choose. */
extern uint8_t p2bus_force;
extern int (*p2bus_need)(void);     /* set: an adapter that answered is only used when this says 1 */
int p2bus_choose(void);             /* chooses (see p2bus.c for when); 1: the adapter */
int p2bus_on(void);                 /* 1: the adapter is the modem */
int p2bus_asks(void);               /* asks a chosen adapter once whether a call is up; 1: no word yet, ask again. Else the library's first look at
                                       the carrier waits for it, up to P2_DEAD fields, and the picture stands still */
int p2bus_unused(void);             /* 1: an adapter answered and p2bus_need said no */
int p2bus_older(void);              /* 1: an adapter answered every knock, but not as this disc's: its firmware is older */
int p2bus_knock(void);              /* one knock while the NetLink stays the modem; 1: an adapter gave a whole good frame back */
void p2bus_end(void);               /* port 2 is the SMPC's again; the adapter keeps its call, p2bus_choose takes it up */
#else
#define p2bus_end() ((void)0)
#define p2bus_choose() 0
#define p2bus_on() 0
#define p2bus_asks() 0
#define p2bus_unused() 0
#define p2bus_older() 0
#endif

#endif
