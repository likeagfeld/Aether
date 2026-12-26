/* .text: the tail of the game's own IP (0x13FC bytes, its variables up to 0x06003467), loaded with it at 0x06002000. .text2: on the disc behind 0.BIN, which
   ends at 0x0603C897; hook_boot copies it over the IP, which has run by then. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003480;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .text2 0x06002100 : { _text2 = .; *(.text2*) . = ALIGN(4); _text2_end = .; }
    .bss 0x06002A00 (NOLOAD) : { _save = .; . += 0x830; _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF8;
_text2_max = DEFINED(_MB_HARNESS) ? 0x06002800 : 0x06002A00;
_bss_max = 0x06003400;
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_text2_end <= _text2_max, "hook .text2 runs into the save")
ASSERT(_bss_end <= _bss_max, "hook bss runs into the code")
