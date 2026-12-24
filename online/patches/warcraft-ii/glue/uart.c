/*
 * uart.c -- H13 UART / SCU interrupt-ownership retirement. Provenance and
 * the measured W16 sequences are in uart.h. Self-contained (MMIO + one BIOS
 * vector call, no glue state) so a classic stub generator can also link it.
 */
#include "uart.h"

typedef void (*xb_setuint_fn)(u32 vector, void *handler);

static void strobe(void)
{
    XB_REG8(XB_ABUS_STROBE) = 0x00;
}

static u32 uart_rd(u32 r)
{
    u32 v = XB_REG8(XB_UART_BASE + (r << 2));
    strobe();
    return v;
}

static void uart_wr(u32 r, u32 v)
{
    XB_REG8(XB_UART_BASE + (r << 2)) = (u8)v;
    strobe();
}

static u32 sr_mask(void)
{
    u32 sr, m;
    __asm__ volatile ("stc sr,%0" : "=r"(sr));
    m = sr | 0xF0u;
    __asm__ volatile ("ldc %0,sr" : : "r"(m) : "memory");
    return sr;
}

static void sr_restore(u32 sr)
{
    __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
}

static void bios_setuint(u32 vector, void *handler)
{
    (*(xb_setuint_fn *)XB_BIOS_SETUINT)(vector, handler);
}

void xb_uart_retire_handoff(u32 frontend_vector)
{
    u32 sr = sr_mask();
    strobe();
    uart_wr(XB_UART_LCR, uart_rd(XB_UART_LCR) & 0x7Fu);  /* DLAB off */
    uart_wr(XB_UART_IER, 0);                             /* no UART IRQs */
    uart_wr(XB_UART_MCR, uart_rd(XB_UART_MCR) & 0xF7u);  /* OUT2 off */
    bios_setuint(frontend_vector, XB_NULL);
    sr_restore(sr);
}

void xb_uart_retire_quit(void)
{
    u32 v, sr = sr_mask();
    uart_wr(XB_UART_IER, 0);
    uart_wr(XB_UART_MCR, uart_rd(XB_UART_MCR) & 0xF7u);
    for (v = 0x40; v < 0x60; v++)                        /* all SCU vectors */
        bios_setuint(v, XB_NULL);
    sr_restore(sr);
}
