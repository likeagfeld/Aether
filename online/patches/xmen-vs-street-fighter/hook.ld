/* In zeros inside the boot program "0" (0x06008000-0x06013B9F), which stays in memory: behind the places its directory
   cache has for the disc's files, up to its sector buffer at 0x0600F69C (NOTES.md, Memory). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x0600E500;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_mb_harness = 0x06013C00;       /* HARNESS: between the boot program and the game's */
_hook_max = 0x0600F69C;
ASSERT(_bss_end <= _hook_max, "the hook is too big")
