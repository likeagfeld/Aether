/* Appended to A0SYS.BIN (loaded at 0x060B0000, the game's resident program): it ends at 0x060F5BAF, and no program of the
   disc names an address from there to the end of RAM (NOTES.md, The free memory). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x060F5BB0;
    _hook_start = .;
    .text : { *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .bss 0x060F8000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x060F8000;
_bss_max = 0x060F9000;
ASSERT(_hook_end <= _hook_max, "hook code runs into its bss")
ASSERT(_bss_end <= _bss_max, "hook bss is too large")
