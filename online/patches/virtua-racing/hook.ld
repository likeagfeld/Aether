/* .text: the tail of the game's own IP (its code ends at 0x06002F0B), loaded with it at 0x06002000.
   .late: a file of its own over VRSRCDIR/CARS0000/TEMPTITL, which nothing reads; hook_loaded has the game's loader fetch it.
   The game (0x06010000 on) names nothing from 0x06002000 to 0x0600FFFF. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003000;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .late 0x06004000 : AT(_hook_end) { _text2 = .; *(.late_mark) *(.late*) . = ALIGN(4); _text2_end = .; }
    .bss 0x06006000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF8;
_text2_max = 0x06006000;
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_text2_end <= _text2_max, "hook .late runs into the variables")
ASSERT(_bss_end <= 0x06007000, "the variables run into the save")
