OUTPUT_FORMAT("elf32-sh")
/* LAUNCHER.BIN body: runs at 0x00200000 in LWRAM (spec §7.1 launch step 2; docs/ledger.md "M2 memory plan").
 * The 4 KB OMSATLNC header is prepended by tools/sbuild.py and is not loaded. HWF-12, HWF-19. */
/* LENGTH 0x7B000 ends the image where the 16 KB stack begins; OM_LAUNCHER_MAX (0x7F000, omlayout.h) is the format cap. */
ENTRY(_lstart)
MEMORY { lwram (rwx) : ORIGIN = 0x00200000, LENGTH = 0x0007B000 }
SECTIONS
{
    /* the files listed here, and in .lui below, are the screens' (.lui); uifont.c stays here: the step-9 page draws text
     * with it after .lui is gone (lorb.h) */
    .text 0x00200000 : { KEEP(*(.lstart)) *(EXCLUDE_FILE(*launcher_lgfx.o *launcher_lgfile.o *launcher_lgdraw.o *launcher_lscreen.o *launcher_lcheat.o *launcher_lorbpage.o *src_biglogo.o *src_logoblend.o *src_uifont_data.o *src_loadbg.o *src_bootanim.o *src_marquee.o *src_cheatpak.o *src_cheatrec.o *src_cheatvar.o *src_cheatarm.o) .text EXCLUDE_FILE(*launcher_lgfx.o *launcher_lgfile.o *launcher_lgdraw.o *launcher_lscreen.o *launcher_lcheat.o *launcher_lorbpage.o *src_biglogo.o *src_logoblend.o *src_uifont_data.o *src_loadbg.o *src_bootanim.o *src_marquee.o *src_cheatpak.o *src_cheatrec.o *src_cheatvar.o *src_cheatarm.o) .text.*) } > lwram
    .rodata ALIGN(4) : { *(EXCLUDE_FILE(*launcher_lgfx.o *launcher_lgfile.o *launcher_lgdraw.o *launcher_lscreen.o *launcher_lcheat.o *launcher_lorbpage.o *src_biglogo.o *src_logoblend.o *src_uifont_data.o *src_loadbg.o *src_bootanim.o *src_marquee.o *src_cheatpak.o *src_cheatrec.o *src_cheatvar.o *src_cheatarm.o) .rodata EXCLUDE_FILE(*launcher_lgfx.o *launcher_lgfile.o *launcher_lgdraw.o *launcher_lscreen.o *launcher_lcheat.o *launcher_lorbpage.o *src_biglogo.o *src_logoblend.o *src_uifont_data.o *src_loadbg.o *src_bootanim.o *src_marquee.o *src_cheatpak.o *src_cheatrec.o *src_cheatvar.o *src_cheatarm.o) .rodata.*) } > lwram
    .data ALIGN(4) : { *(.data .data.*) } > lwram
    .hop ALIGN(16) : { __hop_start = .; KEEP(*(.hop)) __hop_end = .; } > lwram
    .igrhook 0x06009700 : ALIGN(4) { ___igr_hook_start = .; KEEP(*(.igrhook)) . = ALIGN(4); ___igr_hook_end = .; } AT> lwram
    .igrstub 0x06002800 : ALIGN(4) { ___igr_stub_start = .; KEEP(*(.igrstub)) . = ALIGN(4); ___igr_code_end = .;
                                     . = 0x544; LONG(0) ___igr_stub_end = .; } AT> lwram
    /* the guard, stored right after the stub so the JHL hook stages hook + stub + guard as one image; copied to
     * OM_IGR_GUARD (0x060003C0, the BIOS copyright text, HWF-80) by the JHL hook or by cwxboot.c */
    .igrguard 0x060003C0 : { ___igr_guard_start = .; KEEP(*(.igrguard)) . = ALIGN(4); ___igr_guard_end = .; } AT> lwram
    /* the eraser (igr.c): the hook's last step, at a fixed home past the window, below l1sweep.h's table */
    .igrerase 0x06009FA0 : { ___igr_erase_start = .; KEEP(*(.igrerase)) . = ALIGN(4); ___igr_erase_end = .; } AT> lwram
    ___igr_erase_lma = LOADADDR(.igrerase);
    ___igr_lma = LOADADDR(.igrhook);
    ___igr_stub_lma = LOADADDR(.igrstub);
    ___igr_guard_lma = LOADADDR(.igrguard);
    ___igr_stub_longs = (___igr_stub_end - ___igr_stub_start) / 4;
    ___igr_guard_longs = (___igr_guard_end - ___igr_guard_start) / 4;
    .cwxtail 0x002FF000 : ALIGN(4) { ___cwx_tail_start = .; KEEP(*(.cwxtail)) . = ALIGN(4); ___cwx_tail_end = .; } AT> lwram
    ___cwx_tail_lma = LOADADDR(.cwxtail);
    ___cwx_img = ___cwx_tail_end;
    /* Kai's cheat block (chkai.h, at most OM_CHK_MAX = 400 B) is staged right after the IGR stub image */
    ___cwx_chimg = ___cwx_img + (___igr_stub_end - ___igr_stub_start);
    /* The screens (lgfx.h): code and fonts that run only while High Work RAM is the launcher's -- the
     * editors, and a launch until step 9 zeroes or loads over it. */
    .lui 0x06010000 : ALIGN(4) { ___lui_start = .;
        KEEP(*(.lui .lui.*)) *(.text .text.* .rodata .rodata.*)
        . = ALIGN(4); ___lui_end = .; } AT> lwram
    ___lui_lma = LOADADDR(.lui);
    ___lnch_body_end = LOADADDR(.lui) + SIZEOF(.lui);   /* igr.c om_igr_ret_patch; sbuild.py checks it against body.bin */
    ___lui_longs = SIZEOF(.lui) / 4;
    /* .bss sits at the top, under the stack (__bss_base: tools/sbuild.py links twice, first to measure .bss), so the
     * heap runs from .lui's load image up to it */
    .bss __bss_base (NOLOAD) : { __bss_start = .; *(.bss .bss.*) *(COMMON) __bss_end = .; }
    __heap_start = ALIGN(LOADADDR(.lui), 16);
    __stack_top = 0x0027F000;
    __heap_end = __bss_base;
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
ASSERT(_lstart == 0x00200000, "launcher entry must be the first byte of the LAUNCHER.BIN body")
ASSERT(__hop_start >= 0x00201000, ".hop must sit above the 4 KB that get_mpeg_rom(2,2,0x200000) overwrites (HWF-19)")
ASSERT(__ld_probe || __heap_end - __heap_start >= 0x10000 + 0x28000, "launcher heap below 64 KB + the save swap's arena")
ASSERT(__ld_probe || __bss_end <= __stack_top - 0x4000, "launcher .bss runs into the stack")
ASSERT(__ld_probe || LOADADDR(.lui) + SIZEOF(.lui) <= __bss_base, ".lui's load image overlaps .bss (zeroed before lmain copies it)")
ASSERT(___lui_end <= 0x06040000, ".lui past its home (lgfx.h OM_LUI_END)")
ASSERT(LOADADDR(.igrstub) == LOADADDR(.igrhook) + SIZEOF(.igrhook), "igr: hook and stub load images must be contiguous")
ASSERT(___igr_stub_end == 0x06002D48, "igr: the stub image must fill its home exactly (OM_IGR_STUB_END, the seal)")
ASSERT(___igr_code_end <= 0x06002D44, "igr: stub code runs into the seal word")
ASSERT(LOADADDR(.igrguard) == LOADADDR(.igrstub) + SIZEOF(.igrstub), "igr: stub and guard load images must be contiguous")
ASSERT(___igr_guard_start == 0x060003C0 && ___igr_guard_end <= 0x06000400, "igr: guard past the BIOS copyright text (0x060003C0-0x060003FF)")
ASSERT(___igr_erase_start == 0x06009FA0 && ___igr_erase_end <= 0x06009FC0, "igr: eraser past its home (igr.h OM_IGR_ERASE_END)")
ASSERT(SIZEOF(.igrhook) <= 0x110 || DEFINED(_om_bram_l1_roundtrip), "igr: hook past 0x110 B (omsat/igrfit.py HOOK, the shipped per-game fit; the L1 harness copy adds its canaries)")
ASSERT(___igr_stub_longs > 0, "igr: empty stub")
ASSERT(___cwx_tail_start == 0x002FF000, "cwx: tail must start at OM_CWX_TAIL (cwxplan.h)")
ASSERT(___cwx_img + (___igr_stub_end - ___igr_stub_start) <= 0x002FFFF8, "cwx: tail + staged IGR stub into the warm return's mark (omlayout.h OM_WARM_MARK)")
ASSERT(___cwx_chimg + 400 <= 0x002FFFF8, "cwx: tail + staged IGR stub + cheat block (OM_CHK_MAX) into OM_WARM_MARK")
ASSERT(LOADADDR(.cwxtail) + SIZEOF(.cwxtail) <= 0x0027B000, "cwx: tail load image overlaps the stack")
