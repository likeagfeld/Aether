/* .text: the tail of the game's own IP (DUKEIP.BIN), loaded with it at 0x06002000. 0x06003000 up to the game at 0x0600A300
   held the retail disc's network library, which no online disc of ours loads; its calls go through the table at
   0x06002F00-0x06002F7F, which hook_boot fills. .head: what fits before it. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06002E30;
    _hook_start = .;
    .head : { *(.head) }
    _head_end = .;
    .text 0x06003000 : { *(.text.*) *(.text) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .bss 0x06004000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = DEFINED(_MB_HARNESS) ? 0x06003FF4 : 0x06003FF8;
_bss_max = 0x06004800;                  /* the session's save (hook.c LS_SAVE_AT), up to the main program */
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_bss_end <= _bss_max, "hook bss runs into the session's save")
ASSERT(_head_end <= 0x06002F00, "the head runs into the library's table")
