/* .text: the tail of the game's own IP (GAMEIP.BIN), loaded with it at 0x06002000. 0x06003000 up to the first program at
   0x06006000 held the retail disc's network library, which no online disc of ours loads; its calls went through pointers
   at 0x06002FA4-0x06002FF8. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003000;
    _hook_start = .;
    .text : { *(.text.*) *(.text) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .bss 0x06004000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = DEFINED(_MB_HARNESS) ? 0x06003E00 : 0x06003FF8;
_bss_max = 0x06004800;                  /* the session's save (hook.c LS_SAVE_AT), up to the main program */
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_bss_end <= _bss_max, "hook bss runs into the session's save")
