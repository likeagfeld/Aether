/* All of it lies on the disc behind the program (AAAAAAAA.BIN, whose variables end at 0x060F11FC) and is loaded with it.
   0x060F2000-0x060FFE55: the backup library, then a mission's map; .boot runs there before the game does, and puts .text2 in
   its home, under the main stack (0x06004000 down). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x060F1200;
    _hook_start = .;
    .text : { _more = .; *(.text .text.*) . = ALIGN(4); _more_end = .; }
    .boot 0x060F2000 : { *(.boot) . = ALIGN(4); _body_lma = .; }
    .text2 0x06002D48 : AT(_body_lma) { _text2 = .; *(.text2) *(.rodata*) *(.data*) . = ALIGN(4); _text2_end = .; }
    _hook_end = _body_lma + SIZEOF(.text2);
    .bss 0x06002100 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_more_max = 0x060F2000;
_text2_max = 0x06003400;        /* the main stack: 3 KB from here up */
_bss_max = 0x06002800;          /* Aether's return code */
ASSERT(_more_end <= _more_max, "the hook runs into the backup library's place")
ASSERT(_text2_end <= _text2_max, "the hook leaves the main stack too little")
ASSERT(_bss_end <= _bss_max, "the hook's variables run into Aether's return code")
