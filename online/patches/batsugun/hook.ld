/* .text: the tail of the game's IP, which grows to 0x2000 bytes; its own boot code works in 0x06003184-0x060031F3. .text2: in
   00BT.BIN, over a stretch of the stream library that nothing calls. bss: over the IP's security code, dead once hook_boot
   runs. 0x06002800-0x06002D47 is Aether's return code. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003200;
    _hook_start = .;
    .text : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _hook_end = .;
    .text2 0x0601902C : { _text2 = .; *(.text2*) . = ALIGN(4); _text2_end = .; }
    .bss 0x06002100 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF8;         /* the mailbox */
_text2_max = 0x06019D54;        /* the library's next routine that something may call */
_bss_max = 0x06002800;
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_text2_end <= _text2_max, "hook .text2 runs past the dead library")
ASSERT(_bss_end <= _bss_max, "hook bss runs into Aether's return code")
