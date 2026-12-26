/* linkspeed.h - the speed of the line between a Saturn and its modem, as the UART's divisor: one value a link, the same
 * for every program on a call (the modem keeps the rate it was dialled at). */
#ifndef LINKSPEED_H
#define LINKSPEED_H

#include <stdint.h>

#define LINK_14400        8u
#define LINK_28800        4u
/* each kind of link's own; a modem that is not listed (linkspeed.c) is LINK_MODEM */
#define LINK_MODEM        LINK_14400
#define LINK_SEGA_NETLINK LINK_28800
#define LINK_MISTER       LINK_14400
#define LINK_EMULATOR     LINK_MISTER       /* the emulator kit's modem is the MiSTer's daemon */

#define LINK_ATI_MAX  40u
#define LINK_LINE_MAX 56u

/* who said so: the player's setting, the modem's ATI0, nobody, the UART's own latch, the card's dte=, a call that came
 * up at 28800 and answered nothing */
enum { LINK_SET = 'M', LINK_ATI = 'A', LINK_DEFAULT = 'D', LINK_LATCH = 'L', LINK_CARD = 'C', LINK_SLOWED = 'H' };

uint8_t link_of_modem(const char *ati);     /* its ATI0 text's entry, exact but for spaces around it; 0: not listed */
uint8_t link_other(uint8_t div);            /* the only other speed a call of ours can be at */
/* a line of ATI0's answer kept in dst (LINK_ATI_MAX + 1): printable, '+' and '}' as '?', trimmed; 0: not its text */
int link_ati_keep(char *dst, const char *line);
/* The helper's log lines (DteDiag), after HELLO. sum: the bytes before its space mod 256 in hex. Each returns its length.
 * "SBDTE <div> <src> <tries> <pre> <sum>\r\n": tries 0 dialled here, else the re-attach's; pre: fields before the dial.
 * "SBATI <text> <sum>\r\n" */
int link_line(char *out, uint8_t div, char src, uint8_t tries, uint16_t pre);
int link_ati_line(char *out, const char *ati);

struct saturn_uart16550;
/* linkheld.c. The speed of the call this UART holds, read off its divisor latch: 0 when no call is up or the latch is not
 * one of ours (the MiSTer core reads back a constant). Ask before the UART is opened: that writes the latch. */
uint8_t link_held(const struct saturn_uart16550 *u);
/* The open UART at another speed; the call stays up. */
void link_redivide(const struct saturn_uart16550 *u, uint8_t div);
#endif
