/* All of it lies on the disc behind the program (1STREAD.PRG, which ends at 0x0607E453) and is loaded with it. The game names
   nothing from there to 0x06088000. Behind the hook: 0x06080000 the two picture buffers and the BIOS's save library, which share what was at 0x06002000 (mkspf.py),
   0x06086000 the session's save. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x0607E460;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_buffer_1 = 0x06080000;
_buffer_2 = 0x06083000;
_save_work = 0x06084000;
_hook_max = 0x06080000;
ASSERT(_bss_end <= _hook_max, "the hook runs into the picture buffers")
