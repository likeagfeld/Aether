/* .text: the tail of the game's own IP (its code ends at 0x06002E6F), loaded with it at 0x06002000.
   .more: on the disc over the program's debug texts, which the game clears before it starts; hook_boot copies them down.
   The game (0x06010000 on) names nothing from 0x06002000 to 0x0600FFFF. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003000;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .more 0x06004000 : AT(_hook_end) { _more = .; *(.more*) . = ALIGN(4); _more_end = .; }
    .bss 0x06006000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF8;
_more_max = 0x06006000;
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_more_end <= _more_max, "hook .more runs into the variables")
ASSERT(_bss_end <= 0x06007000, "the variables run into the save")
