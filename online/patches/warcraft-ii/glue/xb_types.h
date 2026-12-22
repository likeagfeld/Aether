/*
 * xb_types.h -- freestanding fixed-width types and MMIO helpers for the
 * generic the network glue library. No libc, no libgcc helpers by design: the glue
 * avoids '/', '%', variable shifts, signed right shifts and struct copies
 * (see DESIGN.md "Freestanding rules").
 */
#ifndef XB_TYPES_H
#define XB_TYPES_H

typedef unsigned char  u8;
typedef signed char    s8;
typedef unsigned short u16;
typedef signed short   s16;
typedef unsigned long  u32;
typedef signed long    s32;

#define XB_NULL ((void *)0)

#define XB_REG8(a)  (*(volatile u8  *)(a))
#define XB_REG16(a) (*(volatile u16 *)(a))
#define XB_REG32(a) (*(volatile u32 *)(a))

/* SH7604 cache-through alias: same memory as addr, uncached when bits 31..29
 * are 001 (per SH7604_Hardware.txt sec. 7.1.5 address map, l.6560-6600). */
#define XB_CT(a) ((u32)(a) | 0x20000000UL)

/* Zero / fill through a volatile pointer so GCC cannot turn the loop into a
 * memset/memcpy call (the glue links without libc). */
static inline void xb_zero(void *p, u32 n)
{
    volatile u8 *d = (volatile u8 *)p;
    while (n--)
        *d++ = 0;
}

#endif
