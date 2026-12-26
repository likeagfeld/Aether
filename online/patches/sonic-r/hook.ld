/* .text: the tail of the game's own IP (0x13FC bytes, its variables up to 0x06003467), loaded with it at 0x06002000.
   .more: on the disc behind 0.BIN, which ends at 0x0603C897, and there it stays: the courses are unpacked from 0x0603D184 on.
   .text2 and .tail: on the disc one after the other behind that; hook_boot copies them over
   the IP, which has run by then, around Aether's reset stub (0x06002800-0x06002D47). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003480;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .more 0x0603C898 : AT(_hook_end) { _more = .; *(.more*) . = ALIGN(4); _more_end = .; }
    .text2 0x06002100 : AT(_hook_end + SIZEOF(.more)) { _text2 = .; *(.text2*) . = ALIGN(4); _text2_end = .; }
    .bss 0x06002D48 (NOLOAD) : { _save = .; . += 0x17C; _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    .tail _bss_end : AT(LOADADDR(.text2) + SIZEOF(.text2)) { _tail = .; *(.tail*) . = ALIGN(4); _tail_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF8;
_more_max = 0x0603D184;
_text2_max = 0x06002800;
_tail_max = 0x06003400;
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_more_end <= _more_max, "hook .more runs into the courses")
ASSERT(_text2_end <= _text2_max, "hook .text2 runs into Aether's reset stub")
ASSERT(_tail_end <= _tail_max, "hook .tail runs into the IP's variables")
