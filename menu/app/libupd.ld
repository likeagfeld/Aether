OUTPUT_FORMAT("elf32-sh")
/* LIBUPD.BIN (menu/app/libupd.h): a stale LIBRARY.IDX brought up to date, run in LWRAM at OM_LW_ONLINE
 * (Aether Online's window, free while the card loads) only on such a start-up. */
ENTRY(_om_lu_header)
SECTIONS
{
    .text 0x00226000 : { KEEP(*(.luhdr)) *(.text .text.*) }
    .rodata ALIGN(4) : { *(.rodata .rodata.*) . = ALIGN(4); }
    .data ALIGN(4) : { *(.data .data.*) . = ALIGN(4); ___lu_img_end = .; }
    .bss ALIGN(4) (NOLOAD) : { ___lu_bss_start = .; *(.bss .bss.*) *(COMMON) . = ALIGN(4); ___lu_bss_end = .; }
    ___lu_img_len = ___lu_img_end - 0x00226000;
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
ASSERT(___lu_bss_end <= 0x0023C000, "LIBUPD.BIN (with .bss) runs past OM_LW_ONLINE + OM_LW_ONLINE_MAX (omlayout.h)")
