/* .text, the boot part, lies behind 00LOAD.BIN (0x060F0000-0x060F997F) in its last sector. .text2, the rest, lies in the 8 KB that
   SYS.BIN keeps for unpacking .PCA and .SHP files, of which this disc has none (NOTES.md, Memory). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x060F9980;
    _hook_start = .;
    .text : { *(.boot) . = ALIGN(4); }
    _hook_end = .;
    . = 0x06007864;
    _text2 = .;
    .text2 : { *(.text .text.*) *(.rodata*) *(.data*) . = ALIGN(4); }
    _text2_end = .;
    .bss (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_mb_harness = 0x06006C00;       /* HARNESS: in zeros of the same kind */
_image_end = _hook_end;
_hook_max = 0x060FA000;
_save = 0x06009000;
_igr_copy = 0x06009300;
ASSERT(_hook_end <= _hook_max, "the boot part is too big")
ASSERT(_bss_end <= _save, "the hook is too big")
