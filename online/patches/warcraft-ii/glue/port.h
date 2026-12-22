/*
 * port.h -- what a game port supplies to the generic glue.
 *
 * A port is one C file (per game) that defines `const struct xb_port XB_PORT`
 * plus the link-time symbol XB_LIB_BASE (where the patcher relocated
 * the library). Everything game-specific -- addresses of the original handlers
 * the hooks replaced, the game's pad table, its RNG, its VBL slot -- lives
 * here; the glue itself contains no game address.
 *
 * XB_PORT_SYMBOLS: XB_LIB_BASE XB_PORT
 *   (the only symbols the glue leaves undefined; tests/test_glue_lib.py (b)
 *    links the glue against exactly these and fails on anything else)
 *
 * Every member is tagged [REQ] (validated by xb_port_check() in lockstep.c;
 * a bad value halts with 0xFFFFFD1F and DETAIL = the XB_PF_* number) or
 * [OPT] (NULL/0 = feature off). tests/test_glue_lib.py checks that every
 * [REQ] member is referenced by xb_port_check() and every XB_PF_* code is
 * documented in HALTER_FIELDS.md. Zero is never a silently-valid value for a
 * [REQ] member: enums start at 1 and record indices are stored +1.
 *
 * D25 -- MACH/MACL across glue entries (prefinal-review-shared.md I1).
 * The glue is GCC-compiled C-ABI code: MACH/MACL are NOT preserved across
 * xb_synch_hook() or xb_load_hook(). Measured on the shipped objects (3DD
 * val10 -O2, ker_val6 -Os, sh-elf-objdump of 04_lockstep.o): _xb_sample,
 * reached from xb_synch_hook -> xb_frame, runs `mul.l r4,r0; sts macl,r1`
 * (rec_stride * (rec - 1); both are runtime port fields, so the D25
 * "fold into constants" remedy does not apply). xb_load_hook also calls
 * orig_load and the library, neither of which promises MAC. Hitachi SHC game
 * code expects MACH/MACL to survive a call (skill desync-checklist D25).
 * So a port whose hook site is called from SHC game code must NOT point the
 * site at these entries directly: it must wrap each one in a port entry
 * that saves MACH/MACL on entry and restores them on every return (no tail
 * call). Shipped examples: TDD_THUNK in glue/ports/three_dirty_dwarves/
 * port.c and the ker_* entries in glue/ports/keriotosse (gated by
 * tests/test_port_keriotosse.py test_d25_mac_saved_in_every_entry).
 * tests/test_xbp_spec_lint.py fails on any yaml under games/ whose sym: target
 * is xb_synch_hook or xb_load_hook. The same rule applies to any other glue
 * function a game calls (xb_fsinit_hook, a SLOT-mode xb_vbl_hook).
 */
#ifndef XB_PORT_H
#define XB_PORT_H

#include "xb_types.h"

#define XB_PORT_MAGIC 0x58425055UL   /* 'XBPU' (v2 layout) */

/* players[].console. The dialing console is the master (XBLocalIsMaster()
 * == 1; the kit manual l.155 as cited in findings-03 App. D). */
#define XB_DIAL 1
#define XB_WAIT 2

/* vbl_mode */
#define XB_VBL_SLOT   1  /* game calls a C function pointer each VBL (W16:
                            0x060FFC14, SGL slot identity unverified) */
#define XB_VBL_VECTOR 2  /* glue owns SCU V-Blank-IN vector 0x40 at VBR+0x100
                            and chains to the previous handler (as DH H7) */

/* quit_mode */
#define XB_QUIT_HANGUP 1 /* CloseSession + HangupModem: W16 measured order */
#define XB_QUIT_READY  2 /* CloseSession + ReadyToExit: the library manual order */

/* rec_port1 / rec_port2: SGL peripheral record index + 1; 0 = unset (bad) */
#define XB_REC(n)      ((u8)((n) + 1))
#define XB_NO_RECORD   0xFF           /* port deliberately not sampled */

#define XB_MAX_PLAYERS 8
#define XB_MAX_PAD_IDS 4

/* Values MEASURED from the W16 disc this project relies on but has not
 * verified against a document. A port must name them explicitly (there is no
 * default): writing XB_W16_UART_VECTOR is a recorded decision, a 0 halts. */
#define XB_W16_UART_VECTOR 0x5C   /* W16 stub SYS_SETUINT(0x5C, 0) at handoff */
#define XB_W16_PAD_ID_3D   0x16   /* accepted by W16's sampler; identity unverified */
#define XB_W16_ANALOG_HI   0xB2   /* W16 analog -> digital thresholds */
#define XB_W16_ANALOG_LO   77
#define XB_DH_STALL_VBLS   900    /* DH H7: stall > 0x383 */
#define XB_DH_PAGE_VBLS    480    /* DH H7: page dwell 0x1E0 */

struct xb_player_map {
    u8 console;   /* XB_DIAL or XB_WAIT */
    u8 port;      /* 1 = that console's port 1 (packet pad_a), 2 = port 2 (pad_b) */
    u8 player;    /* index into pad_out[] / argument to pad_write(), < 8 */
    u8 rsvd;
};

struct xb_port {
    u32 magic;                 /* [REQ] XB_PORT_MAGIC */
    const char *title;         /* [REQ] halter row 1, <= 16 chars, ASCII 0x20-0x5A */
    u32 build_id;              /* [REQ] non-zero; HELLO barrier: equal on both consoles */
    char match_id[2];          /* [REQ] R21 two ASCII digits */
    u8  exchange_rate;         /* [REQ] XBOpenSession inExchangeRate, ticks >= 1 */
    u8  vbl_mode;              /* [REQ] XB_VBL_SLOT / XB_VBL_VECTOR */

    /* ---- H6 VBlank ---- */
    void (**vbl_slot)(void);   /* [REQ] in SLOT mode: the game's VBL fn pointer */
    void (*orig_vbl)(void);    /* [REQ] in SLOT mode: called after XBVBLTask */

    /* ---- H3 / H4 / H9 originals (the code the hooks replaced) ---- */
    u32  (*orig_fsinit)(u32, u32, u32, u32); /* [OPT] H3; required only if the
                                                port routes FS init through
                                                xb_fsinit_hook (checked there) */
    void (*orig_synch)(void);                /* [REQ] H4 _slSynch */
    u32  (*orig_load)(u32, u32, u32, u32);   /* [REQ] H9 load by name */
    u8   load_name_arg;                      /* [REQ] 1..4 = which arg is the name */
    u8   quit_mode;                          /* [REQ] XB_QUIT_HANGUP / XB_QUIT_READY */
    u8   uart_vector;                        /* [REQ] frontend UART vector to retire
                                                (XB_W16_UART_VECTOR) */
    u8   cd_reset_halt_on_timeout; /* [OPT] debug builds: 1 = a CD wait that
                                  times out in xb_cd_reset_generic halts
                                  D6000009; 0 = return -1 and fall back to
                                  SYS_EXECDMP (W16 behaviour, default) */

    /* ---- local pads (SGL PerDigital records, SL_DEF.H l.1404-1412) ---- */
    void *const *per_table_pp; /* [REQ] address holding the record-array
                                  pointer (W16 *0x0600FA6C) -- or NULL and: */
    void *per_table;           /* [REQ] direct record array (one of the two) */
    u16  rec_stride;           /* [REQ] >= 10; 24 for PerDigital (SL_DEF.H) */
    u8   rec_port1;            /* [REQ] XB_REC(i) or XB_NO_RECORD */
    u8   rec_port2;            /* [REQ] XB_REC(i) or XB_NO_RECORD; != rec_port1 */
    u16  button_mask;          /* [REQ] applied to ~data; 0xFFF8 = PER_DGT 15..3 */
    u8   analog_hi, analog_lo; /* [OPT] 0/0 = analog does not drive directions;
                                  else XB_W16_ANALOG_HI / _LO */
    u8   pad_ids[XB_MAX_PAD_IDS]; /* [REQ] accepted peripheral ids, 0-terminated,
                                  pad_ids[0] != 0 (0x02 StnPad, 0x13, 0x15 per
                                  SL_DEF.H; XB_W16_PAD_ID_3D is unverified) */

    /* ---- write-in ---- */
    const struct xb_player_map *players; /* [REQ] */
    u8   n_players;            /* [REQ] 1..8 */
#ifdef XB_BARRIER_PACE
    u8   barrier_pace;         /* [OPT] 0 = off (exchanges back to back, as
                                  without the define). n: xb_barrier_ex (HELLO,
                                  SEED, sync chunks) and the clean handshake
                                  start an exchange only n VBLs or more after
                                  the previous one RETURNED (WC2 bring-up
                                  overrun, docs/wc2/bringup-overrun-rca.md:
                                  set it = exchange_rate). Keepalives are
                                  never paced. Exists only with the yaml
                                  cflag -DXB_BARRIER_PACE, so setting it
                                  without the flag is a compile error; takes
                                  one byte of rsvd2 (layout unchanged). */
    u8   rsvd2[2];
#else
    u8   rsvd2[3];
#endif
    u16 *pad_out;              /* [OPT] pad_out[player] = active-high buttons */
    void (*pad_write)(u32 player, u32 buttons, u32 present); /* [OPT] */

    /* ---- determinism hooks (R27: these move, never add, game work) ---- */
    u32  (*check_word)(void);  /* [REQ] desync word (RNG seed / checksum);
                                  must not draw RNG */
    void (*frame_rng_step)(void); /* [OPT] the draw H5 moved out of slSynch */
    u32  (*frame_advance)(void);  /* [OPT] H8 increment per frame (default 1) */
    void (*bringup_sync)(void);   /* [OPT] runs after HELLO, before the SEED
                                     barrier; may call xb_sync_block() to adopt
                                     the DIAL console's options / seed */
    u8   rng_guard;            /* [OPT] 1: 0xFD22 if check_word() moves in the lib call */
    u8   load_unmask_level; /* [OPT] 0 = off. 1..14: when a load / long-op /
                                  sync / END barrier is entered with SR.I = 15
                                  from non-interrupt code (3DD loads masked,
                                  measured by T10.3), the barrier runs with
                                  SR.I = this level; SR is restored exactly.
                                  PORT DECISION, every level incl. 14: the
                                  window admits (a) the game's OWN V-Blank-IN
                                  chain (its VBL work runs mid-load), (b) any
                                  SH-2 on-chip source at IPR priority 15, e.g.
                                  the master FRT input capture that MANSYS.TXT
                                  tells apps to set to IPRB 0FH, (c) any SCU
                                  source a game raised to level 15 with
                                  SYS_CHGUIPR. Default SCU levels: SCU_Manual
                                  Table 2.1. The port must show all of these
                                  harmless at that point (DESIGN.md).
                                  LEVEL RULE (BUG-E): choose a level BELOW
                                  every SCU source the game leaves unmasked;
                                  a latched lower source can starve
                                  V-Blank-IN (emulation: 3DD at 14 latched
                                  V-Blank-OUT and froze; at 1 it ran, check
                                  E-1). Recommended: 1. 14 is rejected
                                  (FD1F DETAIL 22) unless scu_mask_shadow
                                  shows V-Blank-OUT masked. */
    u16  stall_vbls;           /* [REQ] gameplay stall watchdog, VBLs (XB_DH_STALL_VBLS) */
    const volatile u32 *scu_mask_shadow; /* [OPT] BIOS SCU-mask copy (0x06000348,
                                  SEGA_SYS.H SYS_GETSCUIM) checked before a
                                  blocking call; NULL = not checked */

    /* ---- Quit / return to the network ---- */
    void (*quit_restore)(void); /* [OPT] restore game callback ownership (masked) */
    void (*sys_exit)(void);     /* [OPT] the port's own SYS_Exit transplant; NULL =
                                   glue xb_sys_exit_generic() (SYS_Exit(0) path) */
    s32  (*cd_reset)(void);     /* [OPT] CD-block soft reset for SYS_Exit's "IP
                                   check and run" (MANSYS.TXT sec. 2.1 step c);
                                   0 = success. W16 does it with the game's own
                                   linked CDC library (0x06020DC2, 0x0601C492,
                                   0x06020BD8, 0x06021668, 0x06021782). NULL =
                                   the generic exit cannot return to the
                                   Demo-Demo launcher and uses SYS_EXECDMP.
                                   xb_cd_reset_generic (cdreset.c) is the
                                   glue's re-implementation of W16's. */

    /* ---- halter ---- */
    u32  vram_font;            /* [REQ] VDP2 VRAM for 59 glyph cells, 32-B aligned
                                  (0x25E00000 in all three shipped halters) */
    u32  vram_map;             /* [REQ] 64x64 1-word map, 0x2000-aligned (0x25E02000) */
    const volatile u32 *point; /* [OPT] port checkpoint word (halter POINT) */
    const volatile u32 *probe[4]; /* [OPT] game-state probes (PROBE 0..3) */
    u8  *guard;                /* [OPT] canary region (0xFD42 if changed) */
    u16  guard_len;            /* [OPT] */
    u16  page_vbls;            /* [REQ] halter page dwell (XB_DH_PAGE_VBLS) */
};

/* xb_port_check() result = DETAIL of 0xFFFFFD1F (documented in HALTER_FIELDS.md) */
#define XB_PF_MAGIC        1
#define XB_PF_TITLE        2
#define XB_PF_BUILD_ID     3
#define XB_PF_MATCH_ID     4
#define XB_PF_RATE         5
#define XB_PF_VBL_MODE     6
#define XB_PF_VBL_SLOT     7
#define XB_PF_ORIG_VBL     8
#define XB_PF_ORIG_FSINIT  9
#define XB_PF_ORIG_SYNCH   10
#define XB_PF_ORIG_LOAD    11
#define XB_PF_LOAD_ARG     12
#define XB_PF_QUIT_MODE    13
#define XB_PF_UART_VECTOR  14
#define XB_PF_PER_TABLE    15
#define XB_PF_REC_STRIDE   16
#define XB_PF_REC_PORT1    17
#define XB_PF_REC_PORT2    18
#define XB_PF_REC_SAME     19
#define XB_PF_BUTTON_MASK  20
#define XB_PF_ANALOG       21
#define XB_PF_PAD_IDS      22
#define XB_PF_PLAYERS      23
#define XB_PF_N_PLAYERS    24
#define XB_PF_PLAYER_ENTRY 25
#define XB_PF_CHECK_WORD   26
#define XB_PF_STALL_VBLS   27
#define XB_PF_VRAM_FONT    29
#define XB_PF_VRAM_MAP     30
#define XB_PF_PAGE_VBLS    31
#define XB_PF_GUARD        32
#define XB_PF_UNMASK_LEVEL 34   /* load_unmask_level > 14, or 14 with
                                   V-Blank-OUT not shown masked (BUG-E) */
#define XB_PF_REC_STRIDE_MIN 33   /* stride < 10: the sampler reads bytes 8-9
                                     (PerAnalog x/y, SL_DEF.H l.1420-1421) */

extern const struct xb_port XB_PORT;

/* Long operations (videos): call xb_long_op_begin(max_vbl), then
 * xb_keepalive() from the foreground loop (e.g. once per video frame), then
 * xb_long_op_end() -- see lockstep.h and DESIGN.md "BUG-H".
 * Silent phases: never introduce a silent phase (masked load, video, any
 * blocking call -- no library call on this console) longer than
 * XB_SILENT_MAX_VBLS (480 VBL) without keepalives: the clean handshake does
 * not close the stranding window, the bound on silence does (lockstep.h). */

/* Glue-provided CD-block reset for cd_reset (cdreset.c, T10.2d): W16's
 * sequence (soft reset, status check, root dir, abort file), 0 = success.
 * Masks SR itself; must only run with no SCU/SH-2 DMA on the A-bus (true on
 * the Quit path after SYS_CHGSYSCK(0)). Timeouts return -1 unless
 * cd_reset_halt_on_timeout is set. */
s32 xb_cd_reset_generic(void);

#endif
