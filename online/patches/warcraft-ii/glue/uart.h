/*
 * uart.h -- H13 interrupt-ownership retirement (plan R24; ST
 * "Interrupt ownership": "Retire callbacks and interrupt sources whose code
 * is about to be overwritten, before unmasking interrupts"; W16 "Quit
 * retires game callback/UART/SCU handler ownership before native SYS_Exit"
 * -- both unverified, relayed from the crosswalk notes sec. 6).
 *
 * Both sequences below were MEASURED this session from the W16 disc:
 *
 *  Handoff (W16 classic stub, relocated 0x060E2010-0x060E204A, literal pool
 *  0x060E2148 = 0x2589500D, 0x060E214C = 0x2582503D, 0x060E2150 = 0x06000300,
 *  read from the classic W16 program at file offset +0x40 = 0x060E2000):
 *    reg3 &= 0x7F; reg1 = 0; reg4 &= 0xF7; with a 0x00 byte written to
 *    0x2582503D around each access; then (*0x06000300)(0x5C, 0).
 *
 *  Quit (W16 glue 0x0020313C, listing build/ghidra/out/fix1/wh_all.dis
 *  l.1960-2021): XBCloseSession, XBHangupModem, SR |= 0xF0, glue service
 *  flags cleared, lib+0x648(1, 0) [reg1 = 0], lib+0x648(4, lib+0x65A(4) & ~8)
 *  [reg4 &= ~0x08], then (*0x06000300)(v, 0) for v = 0x40 .. 0x5F.
 *  lib+0x648 / +0x65A access byte register r at 0x25895001 + 4r and then
 *  write 0x00 to 0x2582503D (wh_lib.dis l.805-822, measured).
 *
 * Names, all UNVERIFIED (from the skill's netlink-reference.md l.510-519, a
 * homebrew NetLink source, not a Sega document): reg1 = 16550 IER, reg3 =
 * LCR (bit 7 DLAB), reg4 = MCR (bit 3 OUT2, which gates the UART IRQ line).
 * The skill's two references disagree on the strobe value (netlink-reference
 * 0x00, custom-networking-reference 0xFF); the measured W16 code writes 0x00.
 * 0x06000300 is the BIOS SYS_SETUINT(vector, handler) entry (per SBL
 * SEGA_SYS.H l.121-122); that handler NULL restores "no handler" is
 * unverified. That vector 0x5C is the frontend's UART interrupt is an
 * inference from the stub retiring exactly that vector after silencing the
 * UART; its identity is unverified.
 *
 * Both functions mask SR.I = 15 themselves (inline stc/ldc) and restore the
 * caller's SR, so they stay usable from a stub without the glue's asm.
 */
#ifndef XB_UART_H
#define XB_UART_H

#include "xb_types.h"

#define XB_UART_BASE   0x25895001UL   /* byte reg r at BASE + 4r (measured) */
#define XB_ABUS_STROBE 0x2582503DUL   /* written 0x00 after access (measured) */
#define XB_UART_IER    1
#define XB_UART_LCR    3
#define XB_UART_MCR    4
#define XB_BIOS_SETUINT 0x06000300UL  /* SEGA_SYS.H SYS_SETUINT */

/* At handoff, before the game unmasks. frontend_vector is a port parameter
 * (XB_PORT.uart_vector; W16 measured 0x5C = XB_W16_UART_VECTOR, identity
 * unverified). Masks SR itself and restores it on return. */
void xb_uart_retire_handoff(u32 frontend_vector);
void xb_uart_retire_quit(void);     /* at Quit, before SYS_Exit (masks too) */

#endif
