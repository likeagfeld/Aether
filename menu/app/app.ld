OUTPUT_FORMAT("elf32-sh")
ENTRY(___Start)
SECTIONS
{
    SLSTART 0x06004000 : { ___Start = .; KEEP(*(SLSTART)) }
    .text ALIGN(0x20) : { KEEP(*SEGA_SYS.A:*(.text)) KEEP(*LIBCD.A:*(.text)) KEEP(*LIBSGL.A:*(.text))
                          *(.text .text.*) KEEP(*(.strings)) __etext = .; }
    SLPROG ALIGN(0x20) : { __slprog_start = .; KEEP(*(SLPROG)) __slprog_end = .; }
    .tors ALIGN(0x10) : { ___ctors = .; KEEP(*(.ctors)) ___ctors_end = .; ___dtors = .; KEEP(*(.dtors)) ___dtors_end = .; }
    .rodata ALIGN(0x20) : { KEEP(*SEGA_SYS.A:*(.rodata)) KEEP(*LIBCD.A:*(.rodata)) KEEP(*LIBSGL.A:*(.rodata))
                            *(.rodata .rodata.*) }
    .data ALIGN(0x10) : { KEEP(*SEGA_SYS.A:*(.data)) KEEP(*LIBCD.A:*(.data)) KEEP(*LIBSGL.A:*(.data))
                          *(.data .data.*) __edata = .; }
    .bss ALIGN(0x10) (NOLOAD) : { __bstart = .; KEEP(*SEGA_SYS.A:*(.bss)) KEEP(*LIBCD.A:*(.bss)) KEEP(*LIBSGL.A:*(.bss))
                                  *(.bss .bss.*) *(COMMON) __bend = .; _end = .; }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
ASSERT(_end <= 0x060F0000, "menu image + bss overlaps the SGL work area at 0x060F0000 (docs/ledger.md, HWF-12)")
