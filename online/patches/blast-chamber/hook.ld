/* In BCIP.BIN's tail: copied with the IP's 0x2000 bytes to 0x06002000; the IP's code ends at 0x060033FB and its own
   variables at 0x0600345F, and the game loads at 0x06004000. The mailbox is the last 8 bytes. .text2 rides in
   1STPROG.BIN's last sector (past the game's 340704 bytes). The IP's own code is dead once it has called hook_boot (it
   takes its two interrupt handlers out first; nothing in the game reads 0x06002000-0x0600347F): the session's save at
   0x06002000, bss, then Aether's in-game-reset stub 0x06002800-0x06002D47, never written (a leave's guard enters it
   only whole), then .text2. */
ENTRY(_hook_synch)
SECTIONS
{
    . = 0x06003480;
    _hook_start = .;
    .text : { *(.text.hook_synch) *(.text) *(.text.*) *(.rodata*) }
    .data : { *(.data*) }
    _hook_end = .;
    .text2 0x06002D50 : { _text2 = .; *(.text2*) . = ALIGN(4); _text2_end = .; }
    .bss 0x060023C0 (NOLOAD) : { _bss_start = .; *(.bss.S) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF8;         /* the mailbox */
_text2_max = 0x06003270;        /* 1312 bytes: 1STPROG.BIN's last sector past its 340704 */
_bss_max = 0x06002800;          /* Aether's stub (menu/launcher/igr.h) */
ASSERT(_hook_end <= _hook_max, "hook code runs into the mailbox")
ASSERT(_text2_end <= _text2_max, "hook .text2 does not fit 1STPROG.BIN's last sector")
ASSERT(_bss_end <= _bss_max, "hook bss runs into Aether's stub")
