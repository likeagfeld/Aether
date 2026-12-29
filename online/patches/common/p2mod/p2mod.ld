/* BASE: where the game leaves room for it (tools/adapterfile.py GAMES). The state is in the file, as zeros, but for the link's
   (rings and all): that lies at STATE and is not loaded. */
ENTRY(_p2m_rd)
SECTIONS
{
    .state STATE (NOLOAD) : { *(.state) }
    ASSERT(SIZEOF(.state) <= 0xC0, "adapterfile.py STATE_END")
    . = BASE;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) . = ALIGN(4); }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
