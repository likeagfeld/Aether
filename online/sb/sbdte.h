/* sbdte.h - a disc's side of linkspeed.h: the speed of the call it finds up, and of its own dial. */
#ifndef SBDTE_H
#define SBDTE_H
#include <stdbool.h>
#include <stdint.h>
#include "linkspeed.h"

/* div: the UART's, the call's once it answered. slow: a call of ours at 28800 answered nothing (this boot). */
typedef struct { uint8_t div; char src; uint8_t tries, slow; uint16_t pre; } dte_t;

/* Before saturn_io_init: the speed to open the UART at, which is a call left up's where there is one. */
uint8_t dte_held(dte_t *d);
/* The marker and hello() at that speed, once more at 14400; hello(): 1 answered, 0 not, -1 no use trying again. */
bool dte_reattach(dte_t *d, int (*hello)(void));
/* A call nobody answered on: hung up at its speed, then, still up, at the other. */
void dte_drop(dte_t *d, void (*hang_up)(void));
/* Up to the ATD: open(div) opens the UART for the dial; the modem reset, its ATI0 asked, the UART at its speed. */
bool dte_dial(dte_t *d, bool (*open)(uint8_t div));
/* The dialled call's HELLO: its report, or this boot's next dial at 14400. */
void dte_dialled(dte_t *d, bool answered);
void dte_report(const dte_t *d);
#endif
