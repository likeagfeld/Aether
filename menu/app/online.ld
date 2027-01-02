OUTPUT_FORMAT("elf32-sh")
/* Linked by tools/sbuild.py after menu.elf, against its symbols (--just-symbols); the file is .onhdr +
 * .text + .rodata + .data, the header first; .bss follows and is zeroed by the menu before init. */
ENTRY(_om_on_header)
SECTIONS
{
    .text 0x00226000 : { KEEP(*(.onhdr)) *(.text .text.*) }
    .rodata ALIGN(4) : { *(.rodata .rodata.*) . = ALIGN(4); }   /* padded here: with no .data the file (objcopy) ends
                                                              * at .rodata's last byte, short of ___on_img_end */
    .data ALIGN(4) : { *(.data .data.*) . = ALIGN(4); ___on_img_end = .; }
    .bss ALIGN(4) (NOLOAD) : { ___on_bss_start = .; *(.bss .bss.*) *(COMMON) . = ALIGN(4); ___on_bss_end = .; }
    .bss2 0x0027F800 (NOLOAD) : { ___on_bss2_start = .; *(.bss2) . = ALIGN(4); ___on_bss2_end = .; }   /* OM_LW_ONLINE2, zeroed by init */
    ___on_img_len = ___on_img_end - 0x00226000;
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
ASSERT(___on_bss_end <= 0x0023C000, "ONLINE.BIN (with .bss) runs past OM_LW_ONLINE + OM_LW_ONLINE_MAX (omlayout.h)")
ASSERT(___on_bss2_end <= 0x00280000, "ONLINE.BIN's second .bss runs past OM_LW_ONLINE2 + OM_LW_ONLINE2_MAX (omlayout.h)")
