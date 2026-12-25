/* linkheld.c - see linkspeed.h. */
#include <saturn_io/uart.h>
#include "linkspeed.h"

/* div 0: only read. Between the DLAB writes the data register is the latch, so no byte is lost. */
static __attribute__((noinline)) unsigned latch(const struct saturn_uart16550 *u, uint8_t div)
{
    uint8_t lcr = saturn_uart_reg_read(u, SATURN_UART_LCR);
    unsigned v;
    saturn_uart_reg_write(u, SATURN_UART_LCR, (uint8_t)(lcr | 0x80u));
    if (div) {
        saturn_uart_reg_write(u, SATURN_UART_DLL, div);
        saturn_uart_reg_write(u, SATURN_UART_DLM, 0);
    }
    v = saturn_uart_reg_read(u, SATURN_UART_DLL);
    v |= (unsigned)saturn_uart_reg_read(u, SATURN_UART_DLM) << 8;
    saturn_uart_reg_write(u, SATURN_UART_LCR, (uint8_t)(lcr & 0x7Fu));
    return v;
}

uint8_t link_held(const struct saturn_uart16550 *u)
{
    unsigned v;
    if (!(saturn_uart_reg_read(u, SATURN_UART_MSR) & SATURN_UART_MSR_DCD)) return 0;
    v = latch(u, 0);
    return v == LINK_28800 || v == LINK_14400 ? (uint8_t)v : 0;
}

void link_redivide(const struct saturn_uart16550 *u, uint8_t div) { (void)latch(u, div); }
