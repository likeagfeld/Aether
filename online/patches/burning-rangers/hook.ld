/* hook_boot lives in BRIP.BIN's tail (the IP's 0x1800 bytes end at 0x060037FF; BRIP.BIN is 0x2000), dead once the game
   runs (its CD buffer is 0x06002000-0x06003FFF). The resident hook rides past 0.BIN's 429216 bytes in the file, its
   sections one after another (their load addresses follow hook_boot's end), and hook_boot copies each to its home:
     .text2 0x060D0800-0x060D35FF  the code that runs every frame, data and bss, above the map's polygon pool as the hook
                                   caps it (NOTES.md, Code space); the rig's mailbox is 0x06001400-0x0600157F
     .slow  0x002FF200-            touch16 (read at boot only, before _keep: never stashed), then the session's
                                   patch tables (Bo's words and the literals stay in BRIP.BIN's tail with hook_boot), then
     .cold  -0x002FFFFF            the code that runs at boot, at arming or at a game event (work RAM low)
   A mission's end copies 8 KB over 0x002FE000-0x002FFFFF until the next load: _keep to _cold_end is saved in
   _stash (its hole below) and put back around both copies (hook.c).
   Low RAM's top 3.5 KB is canary-clean from hook_boot itself through every phase reached, and outside the movies'
   buffer 0x00200000-0x002A65FF, which overwrote the cold code at its first home 0x0029DC20 (NOTES.md, The home). */
ENTRY(_hook_boot)
SECTIONS
{
    . = 0x06003800;
    _hook_start = .;
    .text : { *(.boot) . = ALIGN(4); *(.rodata.bo) *(.rodata.lits) }   /* Bo's words and the literals: read at boot only */
    .data : { . = ALIGN(4); }
    _hook_end = .;
    _body_lma = .;
    .tail 0x0606CCA0 : AT(_body_lma) {    /* 0.BIN's own load puts it here: the file's next bytes, no copy */
        _tail = .; *(.text.vs_menu) *(.text.row_draw) *(.text.ttl_task) *(.text.versus) *(.text.team) *(.text.hurt_touch)
        *(.text.igr_put) *(.igrp) . = ALIGN(4); *(.igrt) . = ALIGN(4); _tail_end = .; }
    .slow 0x002FF200 : AT(LOADADDR(.tail) + SIZEOF(.tail)) {
        _slow = .; *(.rodata.touch16) . = ALIGN(4); _keep = .; *(.rodata.sess16) *(.rodata.sess32) . = ALIGN(4); _slow_end = .; }
    .cold _slow_end : AT(LOADADDR(.slow) + SIZEOF(.slow)) {
        _cold = .;
        *(.text.apply16) *(.text.apply32) *(.text.rtc) *(.text.teleport) *(.text.drop_in) *(.text.join_p2) *(.text.warp_before) *(.text.warp_after) *(.text.cam_shift) *(.text.pit) *(.text.hook_fall)
        *(.text.hook_box) *(.text.hook_rescue) *(.text.hook_death) *(.text.ls_sysres) *(.text.ls_bup) *(.text.hook_bup_init)
        *(.text.vs_hurt)
        . = ALIGN(4); _cold_end = .; }
    .hbss _hbss_at (NOLOAD) : { _hbss_start = .; *(.hbss) *(.hbss2) . = ALIGN(4); _hbss_end = .; }   /* above the pool's cap
                                                  (hook.c POOL_CAP, HBSS_AT): Aether's stub part, lsnet's S */
    .hcode _hbss_end : AT(LOADADDR(.cold) + SIZEOF(.cold)) {      /* small functions in what .hbss leaves */
        _hcode = .; *(.hcode) *(.text.leave_watch) *(.text.ls_drain) . = ALIGN(4); _hcode_end = .; }
    .text2 0x060D0800 : AT(LOADADDR(.hcode) + SIZEOF(.hcode)) {
        _text2 = .; _body_start = .; *(.text*) *(.rodata*) *(.data*) . = ALIGN(4); _body_end = .; _text2_end = .; }
    _body_lma_end = LOADADDR(.text2) + SIZEOF(.text2); _hcode_lma = LOADADDR(.hcode);
    _tail_lma = LOADADDR(.tail); _cold_lma = LOADADDR(.cold); _slow_lma = LOADADDR(.slow); _text2_lma = LOADADDR(.text2);
    .bss _text2_end (NOLOAD) : { _bss_start = .; *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
    /* the hook's bytes over a mission end's stash, then the two camera copies: past the game's cartridge save buffer
       (0x060EE970, 0x740 B), under its render tables at 0x060F0000; no init, for the game clears it after hook_boot
       (NOTES.md, The hole past the save buffers) */
    .hole 0x060EF0B0 (NOLOAD) : { _stash = .; . += _cold_end - _keep; _stash_end = .; *(.hole) _hole_end = .; }
    .mbox 0x06001400 (NOLOAD) : { *(.mbox) }   /* the rig's mailbox: HARNESS builds only (LS_MB); rig/lsharness.py's mb */
    /* the margin under the object pool 0x060D3800 holds only part of Aether's stub copy (br_igr.h: a damaged copy is
       never put back); 0 SH-2 stores there from hook_boot through the A/B route (NOTES.md, In-game reset) */
    .igrm 0x060D3600 (NOLOAD) : { *(.igrm) _igrm_end = .; }
    /* past the session's save (lssave.h at 0x060F8800, 0x76C bytes) in its 2 KB home: no-init variables, zeroed by
       the game's own clear of 0x060DC000-0x060FFFFF after hook_boot (NOTES.md, The host's save) */
    .savetail 0x060F8F70 (NOLOAD) : { *(.savetail) _savetail_end = .; }
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
_hook_max = 0x06003FF0;         /* the START mailbox at 0x06003FF8 */
_bss_max = 0x060D3600;          /* then the 512 B margin (part of Aether's stub copy) */
_text2_max = _bss_max;
ASSERT(_hook_end <= _hook_max, "hook_boot runs into the START mailbox")
ASSERT(_text2_end <= _text2_max, "the resident hook does not fit its home")
ASSERT(_bss_end <= _bss_max, "the hook's bss runs into the margin")
ASSERT(_hcode_end <= 0x060D0800, ".hbss or .hcode runs into the home")
ASSERT(_savetail_end <= 0x060F9000, "the save home's tail runs past 0x060F8FFF")
ASSERT(_hole_end <= 0x060F0000, "the hole past the save buffers runs into the game's render tables")
ASSERT(_igrm_end <= 0x060D3800, "the stub copy's margin part runs into the object pool")
ASSERT(_tail_end <= 0x0606D400, "the tail code does not fit 0x0606CCA0-0x0606D3FF (the character models from 0x0606D400)")
ASSERT(_cold_end <= 0x00300000, "the tables and the cold code do not fit 0x002FF200-0x002FFFFF")
