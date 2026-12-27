/* Clears [p, end) but for the 1.25 KB around the stack pointer sp. Included where a hook's boot code stands;
 * ZERO_ATTR: its section, if not .text. */
#ifndef ZERO_ATTR
#define ZERO_ATTR
#endif
ZERO_ATTR static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}
