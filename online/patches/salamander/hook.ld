/* Four programs take turns in work RAM: the disc's menu (A.BIN, 0x00200000) and the three games (0x06002000 up). None of them
   uses 0x002FDC00-0x002FFFFF: the hook lives there all the time. It lies on the disc in the IP's tail and is copied by hook_entry. */
ENTRY(_hook_entry)
SECTIONS
{
    . = 0x06004000;
    _hook_start = .;
    .boot : { *(.boot) . = ALIGN(4); }
    _body_lma = .;
    .text 0x002FDC00 : AT(_body_lma) { _body_start = .; *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); _body_end = .; }
    _hook_end = _body_lma + SIZEOF(.text);
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06006000;
ASSERT(_bss_end <= (DEFINED(_MB_HARNESS) ? 0x002FFD00 : 0x00300000), "the hook runs into the rig's mailbox, or past low RAM")
