/*
 * wc2_abi.h -- SHC -> GCC entry rules for every glue function the
 * WarCraft II game (SHC-built) calls: the 8 NET_DRIVER slots (wc2_net.c)
 * and the port hooks reached through redirected pool literals (port.c).
 *
 * SHC treats MACH/MACL as callee-saved (SHCCOMP.PDF §2 Table 2-5, relayed
 * from the Task 2 review); GCC's SH ABI treats them as call-clobbered and the
 * `renesas` attribute does not save them around calls into ordinary GCC
 * functions (measured in Task 2). So each such entry saves MACH/MACL on entry
 * and restores them before every return. tests/test_wc2_net.py and
 * tests/test_port_wc2.py check the -S output of every entry. Native host
 * builds compile the macros to nothing.
 */
#ifndef WC2_ABI_H
#define WC2_ABI_H

#if defined(__sh__)
#define WC2_MAC_SAVE \
    u32 wc2_mach_, wc2_macl_; \
    __asm__ volatile ("sts mach,%0\n\tsts macl,%1" : "=r"(wc2_mach_), "=r"(wc2_macl_) :: "memory")
#define WC2_MAC_RESTORE \
    __asm__ volatile ("lds %0,mach\n\tlds %1,macl" :: "r"(wc2_mach_), "r"(wc2_macl_) : "memory")
#else
#define WC2_MAC_SAVE    do { } while (0)
#define WC2_MAC_RESTORE do { } while (0)
#endif

#endif
