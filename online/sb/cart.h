/* cart.h - what is in the cartridge slot: the RAM cartridges' ID byte, 5A for 1 MB, 5C for 4 MB. */
#ifndef SB_CART_H
#define SB_CART_H
#include <stdint.h>

#ifndef CART_ID
#define CART_ID    (*(volatile uint8_t *)0x24FFFFFFu)
#define CART_ASR0  (*(volatile uint32_t *)0x25FE00B0u)
#endif
#define CART_SLOW  0x2FF01FF0u      /* the A-bus as a game's own test of a RAM cartridge sets it ... */
#define CART_MODEM 0x00000021u      /* ... and as loader.c leaves it; the register is for writing only */

static inline int cart_ram4(void)
{
    int yes;

    CART_ASR0 = CART_SLOW;
    yes = CART_ID == 0x5C;
    CART_ASR0 = CART_MODEM;
    return yes;
}

#endif
