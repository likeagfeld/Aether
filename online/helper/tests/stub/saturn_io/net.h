/* Host stand-in for saturn-io's net.h: the three calls sbc.c makes, served by csbc_main.c. */
#ifndef SATURN_IO_NET_H
#define SATURN_IO_NET_H
#include <stdint.h>
int saturn_io_read_raw(uint8_t* buf, int max);
int saturn_io_write_raw(const uint8_t* buf, int len);
int saturn_io_modem_dcd(void);
/* sbdte.c's: served by cdte_main.c */
typedef struct { uint32_t base, stride; } saturn_io_uart_addr_t;
typedef struct { saturn_io_uart_addr_t addr; } saturn_io_detect_t;
typedef enum { SATURN_IO_DETECT_PENDING, SATURN_IO_DETECT_PRESENT, SATURN_IO_DETECT_ABSENT } saturn_io_detect_result_t;
void saturn_io_detect_begin(saturn_io_detect_t* d, uint32_t at, const saturn_io_uart_addr_t* extra, int n);
saturn_io_detect_result_t saturn_io_detect_step(saturn_io_detect_t* d, uint32_t now);
const struct saturn_uart16550* saturn_io_get_uart(void);
#endif
