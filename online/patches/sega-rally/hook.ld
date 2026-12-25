/* .text: the tail of the game's own IP (RALLY_IP.BIN, 0xF00 bytes), loaded with it at 0x06002000. .text2: put before the
   race program in 0RALLY.DAT and loaded with it. 0x06003000 up to the race program at 0x06009000 held the retail disc's
   network library, which no online disc of ours loads. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003000;
    _hook_start = .;
    .text : { *(.text.*) *(.text) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .text2 0x06008000 : { _text2 = .; *(.text2*) _text2_end = .; }
    .bss 0x06004000 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = DEFINED(_MB_HARNESS) ? 0x06003E00 : 0x06003FF8;
_text2_max = 0x06009000;
_bss_max = 0x06006000;                  /* the session's save (hook.c LS_SAVE_AT), to 0x060073EC */
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_text2_end <= _text2_max, "hook .text2 runs into the race program")
ASSERT(_bss_end <= _bss_max, "hook bss runs into the session's save")
