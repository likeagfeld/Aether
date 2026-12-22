/*
 * halter.h -- terminal error screen (DH H7-derived design, findings-03
 * App. C "Recommendation"): CPU exception vectors, stall watchdog entry,
 * explicit fatal(code), 4 auto-rotating VDP2 text pages. Never returns,
 * never calls into the library, never depends on game state for display.
 */
#ifndef XB_HALTER_H
#define XB_HALTER_H

#include "xb_types.h"

/* Optional own linker sections for the halter (T10.2c item 7). Build with
 * -DXB_HALTER_SECTION to put halter.c code in ".xb_halter" and its const
 * tables + the font in ".xb_halter.rodata" (code and data need separate
 * sections: GCC rejects mixing them, "section type conflict"). xbp must then
 * place both as their own segment (pattern *(.xb_halter*)); string literals,
 * the glue state and the halter stack stay in the glue's .rodata/.bss, which
 * must be resident when the halter runs. Without the define both macros are
 * empty and the halter links into .text/.rodata like the rest. */
#ifdef XB_HALTER_SECTION
#define XB_HALTER_TEXT   __attribute__((section(".xb_halter")))
#define XB_HALTER_RODATA __attribute__((section(".xb_halter.rodata")))
#else
#define XB_HALTER_TEXT
#define XB_HALTER_RODATA
#endif

/* PC KIND field (review rule: "An explicit failure-path PC is not a faulting
 * native PC") */
#define XB_PCK_FAULT       0  /* PC stacked by a CPU exception */
#define XB_PCK_FAILPATH    1  /* return address of the glue's xb_fatal() call */
#define XB_PCK_INTERRUPTED 2  /* PC the VBL interrupt interrupted (watchdog) */
#define XB_PCK_NONE        3  /* not captured */
#define XB_PC_UNKNOWN      0xFFFFFFFFUL

/* SH7604 exception vectors caught (Table 4.3, SH7604_Hardware.txt
 * l.3841-3866): 4 general illegal instruction, 6 slot illegal instruction,
 * 9 CPU address error, 10 DMA address error -- the same four DH H7 installs. */
#define XB_NVEC 4

/* glue_asm.S */
void xb_fatal(u32 code) __attribute__((noreturn));
void xb_exc_v4(void);
void xb_exc_v6(void);
void xb_exc_v9(void);
void xb_exc_v10(void);
void xb_halt_stall(void) __attribute__((noreturn)); /* switches stack */
extern u32 xb_exc_pr;

/* halter.c */
void xb_halter_install(void);
void xb_halt_stall_c(u32 sp) __attribute__((noreturn));
void xb_halt_main(u32 code, u32 pc, u32 sr, u32 sp, u32 kind) __attribute__((noreturn));
void xb_halt_exception(u32 vec, u32 old_sp) __attribute__((noreturn));
extern u32 xb_halt_stack[];    /* top = &xb_halt_stack[XB_HALT_STACK_WORDS] */
#define XB_HALT_STACK_WORDS 256

/* Optional 5th page drawn by the port (opt-in, -DXB_HALTER_PORT_PAGE; used by
 * diagnostic builds only). With the define the halter rotates 5 pages
 * (P1/5..P5/5, page 5 titled PORT) and calls xb_port_halter_page(), which the
 * port MUST define (unresolved symbol otherwise), to draw rows 3..25 with the
 * pen below (cols 0..39; the title row and footer are the halter's). Without
 * the define nothing here exists and the halter is byte-for-byte the 4-page
 * one. The port callback runs inside the halter: no library call, no game
 * state that may be corrupt without a range check. */
#ifdef XB_HALTER_PORT_PAGE
#define XB_HALTER_NPAGES 5
struct xb_halter_pen {
    void (*ch)(u32 x, u32 y, u32 c);                     /* one glyph */
    u32  (*s)(u32 x, u32 y, const char *s, u32 max);     /* returns next x */
    void (*hex)(u32 x, u32 y, u32 v, u32 digits);        /* digits 4 or 8 */
};
void xb_port_halter_page(const struct xb_halter_pen *pen);
#else
#define XB_HALTER_NPAGES 4
#endif

/* font.c: 59 glyphs, ASCII 0x20..0x5A, 7 rows of 5 bits (bit 4 = left) */
#define XB_FONT_FIRST 0x20
#define XB_FONT_COUNT 59
extern const u8 xb_font5x7[XB_FONT_COUNT][7];

#endif
