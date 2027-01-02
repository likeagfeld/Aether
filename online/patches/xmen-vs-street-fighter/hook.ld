/* In zeros of the boot program "0" (0x06008000-0x06013B9F), which stays in memory: behind the places its directory cache
   has for the disc's files, up to its sector buffer at 0x0600F69C. .text2: behind the boot program, in its last sector
   (NOTES.md, Memory). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x0600E500;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    . = 0x06013BA0;
    _text2 = .;
    .text2 : { *(.text2*) . = ALIGN(4); }
    _text2_end = .;
    . = 0x06001C00;             /* above the boot program's stack, and the adapter's module */
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_mb_harness = 0x06001A00;       /* HARNESS: a room's disc has the adapter's module there */
_image_end = _hook_end;
_hook_max = 0x0600F69C;
ASSERT(_hook_end <= _hook_max, "the hook is too big")
ASSERT(_text2_end <= 0x06014000, "the save's code runs into the game's program")
ASSERT(_bss_end <= 0x06001EF0, "the variables reach the arcade program's own stack")
