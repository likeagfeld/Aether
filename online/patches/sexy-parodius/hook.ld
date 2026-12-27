/* All of it lies on the disc behind the program (A.BIN, which ends at 0x060A8474; its variables go to 0x060CD128) and is
   loaded with it. The game names nothing from there to 0x060D0000. Behind the hook: 0x060CFC00 the session's save. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x060CE000;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x060CFC00;
ASSERT(_bss_end <= _hook_max, "the hook runs into the session's save")
