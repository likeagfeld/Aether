/* menu/app/onmodem.h -- the call over the modem, or over the WiFi adapter that stands in for it. BSD-3-Clause. */
#ifndef OM_ONMODEM_H
#define OM_ONMODEM_H
#include <stdint.h>

#define MODEM_WAIT 2
int modem_open(void);                       /* 1: a call is up, the UART at its speed; MODEM_WAIT: again next frame */
int modem_dial_begin(void);
int modem_is_open(void);
void modem_let_go(void);                    /* the line's registers alone: nothing is hung up */
int modem_adapter_open(void);               /* 1: the adapter on port 2 is there and its line open; 0: again next frame */
int modem_dial_step(void);
void modem_hangup(void);
int modem_redivide(uint8_t div);            /* the open UART at another speed, the call left up: 0 done */
uint8_t modem_div(void);
void modem_drop(void);                      /* a call nobody answered on: hung up at its speed, then at the other */
void modem_silent(void);                    /* a call we dialled answered nothing: at 28800, the next are at 14400 */
void modem_report(uint8_t tries);           /* after HELLO, for the helper's log; tries 0: dialled here */
int modem_handover(void);                   /* the UART quiet and let go, the call left up for the game: 1 = up */
void modem_forget(void);                    /* the modem is the game's now */
uint16_t modem_bps(void);                   /* 0: no call */
extern uint8_t g_modem_slowed;              /* a call at 28800 answered nothing: the next are at 14400 */
#endif
