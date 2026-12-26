/* All of it lies on the disc behind the program (0NIGHTS, which ends at 0x0607157B) and is loaded with it. The game clears its
   memory from 0x06073000 on and names nothing in between. The session's save is at 0x06002000 (hook.c), over the IP. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06071580;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06073000;
ASSERT(_bss_end <= _hook_max, "the hook runs into the memory the game clears")
