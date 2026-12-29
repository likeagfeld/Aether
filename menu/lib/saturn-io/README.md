# saturn-io (vendored)

NetLink modem I/O by R11 (Rudger), from saturn-libs `saturn-io/` at commit 060f2d3, MIT (LICENSE), unmodified but
for two guards: `include/saturn_io/uart.h`'s `SATURN_UART_NO_SETTLE` (built with the bus hooks, the menu still makes no read of
0x2580502D, as without them), and `src/saturn_io_internal.h`'s `SATURN_IO_TX_BUFFER_MAX` may be set by the build (ONLINE.BIN configures
no TX buffer, `advanced.tx_buffer_size` 0, so tools/sbuild.py sets it to 4 and saves 2 KB of the overlay's 48 KB).
Only what ONLINE.BIN needs: `src/net.c` (compile this one; it includes `src/at.c`) and its headers. Polled mode,
the library's default (`use_irq = false`), as switchboard's own menu uses it.
