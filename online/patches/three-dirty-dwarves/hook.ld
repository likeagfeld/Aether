/* .text/.data/.bss at 0x060FC100-0x06100000, above the 16 KB heap carve (hook_boot reads .text+.data from HOOK.BIN);
   the session's save 0x060FC000 and the mailbox 0x060FC0F0 below it. .text2 (hook_boot, cdboot.h, then tdd_hookfile,
   HOOK.BIN's LBA, size and CRC, last) in TDDIP.BIN's tail 0x06003400-0x06004000. See NOTES.md. */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x060FC100;
    _hook_start = .;
    .text : { *(.text) *(.text.*) *(.rodata*) }
    .data : { *(.data*) }
    . = ALIGN(4);
    _image_end = .;
    .bss : { *(.bss*) *(COMMON) }
    . = ALIGN(4);
    _hook_end = .;
    .text2 0x06003400 : { _text2 = .; *(.text2) . = ALIGN(4); *(.text2.zdesc) _text2_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06100000;         /* the top of HWRAM: the retail heaps ended here, the carve moved them down 16 KB */
_text2_max = 0x06004000;        /* 0BOOT's stack top */
ASSERT(_hook_end <= _hook_max, "hook past the top of HWRAM")
ASSERT(_text2_end <= _text2_max, "hook .text2 past 0x06004000")
ASSERT(_text2 >= 0x06002E4C, "hook .text2 on the retail AIP")
