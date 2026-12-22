/* The hook image (HOOK.BIN, read by hook_boot to 0x002D0100) and hook_boot (.text2, WC2IP.BIN's tail at 0x06003000).
   0x002D0100: the glue's canary (XB_PORT.guard, 0x100 zero bytes); 0x002D0200 (XB_LIB_BASE): link.c's span (0x2400),
   the info record at +0x200; 0x002D2600: the glue, the port and boot.c's .text, then .bss. 1.BIN's capped 2.BIN load
   ends at 0x002D0000. See NOTES.md "Memory". */
OUTPUT_FORMAT("elf32-sh")
OUTPUT_ARCH(sh)
ENTRY(_hook_boot)
SECTIONS
{
    .guard 0x002D0100 : { _hook_start = .; BYTE(0); . = 0x100; }
    .lib 0x002D0200 : { _XB_LIB_BASE = .; BYTE(0); . = 0x200; KEEP(*(.fixed)) build/link.o(.text .text.* .rodata .rodata.* .data) }
    _lib_end = .;
    .text 0x002D2600 : { *(.text) *(.text.*) *(.rodata) *(.rodata.*) }
    .data : { *(.data) *(.data.*) }
    . = ALIGN(4);
    __xbp_data_end = .;
    _image_end = .;
    .bss (NOLOAD) : { _bss_start = .; *(.bss) *(.bss.*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    _end = .;
    _hook_end = .;
    .text2 0x06003000 : { _text2 = .; *(.text2) . = ALIGN(4); *(.text2.zdesc) _text2_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) *(.note*) }
}
ASSERT(_lib_end <= 0x002D2600, "link.c past its span (XB_LIB_BASE + 0x2400)")
ASSERT(_hook_end <= 0x002FF000, "hook image past the home's top 0x002FF000")
ASSERT(_text2_end <= 0x06003FF8, "hook_boot runs into the mailbox at 0x06003FF8")
