/* On the disc all of it follows the program ("0", which ends at 0x0603FD17); the game unpacks files over that place later.
   .boot runs there and copies .text to 0x06004000, memory the game never names (nor 0x06002EB0-0x06007FFF as a whole). */
ENTRY(_hook_boot)
SECTIONS
{
    .boot 0x0603FD18 : { _hook_start = .; *(.boot*) . = ALIGN(4); _hook_load = .; }
    .text 0x06004000 : AT(_hook_load) { _text2 = .; *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); _text2_end = .; }
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_end = _hook_load + (_text2_end - _text2);
_hook_max = 0x06042800;
_text2_max = 0x06007000;
_bss_max = 0x06007FF0;
ASSERT(_text2_end <= _text2_max, "the hook's code runs into its variables")
ASSERT(_bss_end <= _bss_max, "the hook's variables run into the program")
