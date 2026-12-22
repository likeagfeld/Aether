/* HOOK.BIN (.text/.rodata/.data, to _image_end) and its state (.bss, zeroed by hook_boot) at HOME, RAM the game never
   writes: on the retail disc Hudson's library sits at 0x06002F00-0x06005192 and the game calls into it every field, so
   none of its own data goes there (NOTES.md, "The home"); nothing loads that library now. LWRAM and work RAM high gaps
   that two vanilla runs left untouched are the game's at a game over's load (measured), so they are not used. The
   switchboard's START seed is the home's last word (mkdisc --mailbox). .text2 (hook_boot, cdboot.h, then bomb_hookfile:
   HOOK.BIN's LBA, size and CRC, last) is BOMBIP.BIN's tail after SAMPLEIP.BIN's 0xF00 bytes, run once at boot. */
ENTRY(_hook_boot)
HOME = 0x06003400;
HOME_END = 0x06006000;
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
_bomb_seed = HOME_END - 4;      /* the switchboard's START seed (mkdisc --mailbox); the session seed before it */
_text2_max = HOME;              /* hook_boot runs while it reads HOOK.BIN to HOME */
ASSERT(_hook_end <= HOME_END - 8, "the hook runs into the seeds")
ASSERT(_text2_end <= _text2_max, "hook_boot runs into the home it reads HOOK.BIN to")
