/* .text: the tail of the network game's own IP (VOXIP.BIN), loaded with it at 0x06002000. 0x06003000-0x06005291 held the
   retail disc's network library, which no online disc of ours loads; its calls go through the table at 0x06002F00. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003000;
    _hook_start = .;
    .text : { *(.text.*) *(.text) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .bss 0x06004000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = DEFINED(_MB_HARNESS) ? 0x06003E00 : 0x06003FF8;
_bss_max = 0x06005290;
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_bss_end <= _bss_max, "hook bss runs into the game")
