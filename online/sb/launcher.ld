/* The launcher: copied to 0x00200000 by launch.c; its first long is its entry. */
OUTPUT_FORMAT("elf32-sh")
OUTPUT_ARCH(sh)
ENTRY(_launcher_read)

SECTIONS
{
    . = 0x00200000;
    .text   : { KEEP(*(.text.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    .data   : { *(.data .data.*) }
    . = ALIGN(4);
    .bss (NOLOAD) : { *(.bss .bss.* COMMON) }
    _launcher_end = .;
    /DISCARD/ : { *(.comment) }
}
ASSERT(_launcher_end <= 0x00202000, "the launcher runs into LAUNCHER_FILE (launch.h)")
