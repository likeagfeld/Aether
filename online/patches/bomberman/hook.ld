/* HOOK.BIN (.text/.rodata/.data, to _image_end) and its state (.bss, zeroed by hook_boot) at HOME: work RAM nothing
   else uses (NOTES.md, "RAM"), never where Hudson's library was (0x06002F00-0x06005FFF: nothing loads it now). The
   switchboard's START seed is the home's last word (mkdisc --mailbox). .text2 (hook_boot, cdboot.h, then bomb_hookfile:
   HOOK.BIN's LBA, size and CRC, last) is BOMBIP.BIN's tail after SAMPLEIP.BIN's 0xF00 bytes, run once at boot. */
ENTRY(_hook_boot)
HOME = 0x002F7000;
HOME_END = 0x002F9000;
SECTIONS
{
    . = HOME;
    _hook_start = .;
    .text : { *(.text.hook_getper) *(.text.*) *(.text) *(.rodata*) }
    .data : { *(.data*) }
    . = ALIGN(4);
    _image_end = .;
    .bss : { *(.bss.S) *(.bss*) *(COMMON) }
    . = ALIGN(4);
    _hook_end = .;
    .text2 0x06002F00 : { _text2 = .; *(.text2) . = ALIGN(4); *(.text2.zdesc) _text2_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_bomb_seed = HOME_END - 4;           /* the switchboard's START seed (mkdisc --mailbox); the session seed before it */
_text2_max = 0x06003800;        /* SAMPLEIP.BIN's own IP size, 0x1800 */
ASSERT(_hook_end <= HOME_END - 8, "the hook runs into the seeds")
ASSERT(_text2_end <= _text2_max, "hook_boot runs past the IP's size")
