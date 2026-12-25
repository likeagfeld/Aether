/* .text: DAIP.BIN's tail (the game's IP is 0x1800 bytes, copied with the tail to 0x06002000; the mailbox is its last
   8 bytes), after the shared save. .text2: the end of the grown 00EXEC.EXE, under the event programs at 0x06056000.
   bss lies in the IP's security code, dead once hook_boot runs; 0x06002800-0x06002D47 is Aether's stub. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003240;
    _hook_start = .;
    .text : { *(.text.hook_synch) *(.text.*) *(.text) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .text2 0x06055780 : { _text2 = .; *(.text2*) _text2_end = .; }
    .bss 0x06002100 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = DEFINED(_MB_HARNESS) ? 0x06003E00 : 0x06003FF8;      /* rig/lsharness.py's mailbox, else the switchboard's */
_text2_max = 0x06056000;        /* the event programs */
_bss_max = 0x06002800;          /* Aether's stub */
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_text2_end <= _text2_max, "hook .text2 runs into the event programs")
ASSERT(_bss_end <= _bss_max, "hook bss runs into Aether's stub")
