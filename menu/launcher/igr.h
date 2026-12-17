/* menu/launcher/igr.h -- in-game reset. BSD-3-Clause. */
#ifndef OM_IGR_H
#define OM_IGR_H
#include <stdint.h>

#define OM_IGR_EXECDMP      0x0600026Cu   /* SYS_EXECDMP pointer (SEGA_SYS.H) */
#define OM_IGR_READ1ST      0x06000284u   /* BIOS "read first program" vector (= 0x1C90 on every retail BIOS) */
#define OM_IGR_SEC_CELL     0x06002270u   /* security-code literal: the address of the read vector (IP + 0x270) */
#define OM_IGR_COPYVEC      0x06000238u   /* BIOS copy-routine vector (= 0x2BC), called by loadcd_boot's last step */
#define OM_IGR_IP           0x06002000u
#define OM_IGR_STUB         0x06002800u   /* stub home: dead compressed-logo data, IP + 0x800 (Kai location code) */
#define OM_IGR_STUB_END     0x06002D48u   /* Kai's documented end; 0x06002D7C.. is live after the read */
#define OM_IGR_STAGE        0x06009700u
#define OM_IGR_STAGE_END    0x0600A000u
/* OM_IGR_STAGE is the hook's link address only. */
#define OM_IGR_ERASE        0x06009FA0u   /* below l1sweep.h's table 0x06009FC8 */
#define OM_IGR_ERASE_END    0x06009FC0u
#define OM_IGR_AIP          0x00000F00u   /* ST-040-R4 Table 4.1: ID 100H + security code D00H + area codes <= 100H */
/* The eraser may stay in an IP's zero tail only when no long of the IP's code points within OM_IGR_NEAR
 * below its home or past it. */
#define OM_IGR_NEAR         0x00001000u
#define OM_IGR_GUARD        0x060003C0u
#define OM_IGR_GUARD_END    0x06000400u
#define OM_IGR_SEAL         0xFFFFFFA5u   /* not 0 and not -1, so a zero- or 0xFF-filled home never passes */
/* TEMPORARY diagnostic (R11 #20 2026-12-12, proposal B; remove once the return hang is understood): the stub paints the
 * back screen per stage, so a stuck screen names it. 0 = black throughout, as before. */
#ifndef OM_IGR_STAGE_COLOURS
#define OM_IGR_STAGE_COLOURS 1
#endif
#define OM_IGR_COL_CD       0x001Fu       /* red: the CD block quiesced (from screen()) */
#define OM_IGR_COL_SAT      0xFF80u       /* light blue: the Satiator commands (auth, emulation stop, disc gone) */
#define OM_IGR_COL_LOAD     0x48FCu       /* magenta: LAUNCHER.BIN's load (armed); not cyan 0xFFE0 (like 0xFF80 on a TV)
                                           * nor green 0x0200 (G16 only: may read as black); the stub's Reset Selector
                                           * pool word, so no new literal */
#define OM_IGR_COL_SYSRES   0xFFFFu       /* white: the SYSRES fallback */
/* held CAP_HOLD frames before SYSRES when a step failed every try, stage colours or not */
#define OM_IGR_COL_F_API    0x03FFu       /* yellow: Satiator API mode (E000, MPEG version 2) */
#define OM_IGR_COL_F_OPEN   0x11FFu       /* orange: LAUNCHER.BIN's open (the Seek FAD 0xFFFFFF pool word) */
#define OM_IGR_COL_F_SEEK   0x7500u       /* blue: the seek past its header (the Abort File pool word) */
#define OM_IGR_COL_F_READ   0x03E0u       /* green: a read, or the body's size is not the armed one */
uint32_t om_igr_bios_execdmp_of(uint32_t v);

/* A stub armed with body size 0 resets the console as before. */
#define OM_IGR_RET_LOAD     0x00200000u   /* OM_LAUNCHER_LOAD */
#define OM_IGR_RET_MARK     0x0027F000u   /* OM_LW_HANDOFF: above the launcher's stack */
#define OM_IGR_RET_MAGIC    0x4F4D5254u   /* "OMRT" */
#define OM_IGR_RET_OFF      0x1000u       /* OM_LNCH_HDR */
#define OM_IGR_RET_PATH_B   20u           /* strlen("/aether/LAUNCHER.BIN"), igrstub.c's om_igr_path */
/* writes {body size, area} into a stub image (the longs at om_igr_ret) before it is sealed; om_igr_set_area first */
void om_igr_set_area(uint8_t area);
void om_igr_ret_patch(uint32_t *stub_img);

/* om_igr_ip_check: why IGR cannot be armed for this IP (0 = it can). Pure; host-tested. */
enum { OM_IGR_OK = 0, OM_IGR_E_OFF = 1, OM_IGR_E_HEADER = 2, OM_IGR_E_SECWORD = 3, OM_IGR_E_IPSIZE = 4,
       OM_IGR_E_CHEATS = 5 /* JHL: room for the cheats or the in-game reset, not both; the cheats won (jhboot.c) */ };
int om_igr_ip_check(const uint8_t *ip, uint32_t stage_bytes);
uint32_t om_igr_place(const uint8_t *ip, uint32_t need, uint32_t avoid_lo, uint32_t avoid_hi);
const char *om_igr_strerror(int why);
uint32_t om_igr_seal(uint32_t *img, uint32_t longs);
void om_igr_guard(void);           /* the guard (igrguard.c); never returns on the Saturn */

/* The stub's sequence, a plain function so a host test can run it against a fake register bank (IGR_HOST_TEST).
 * On the Saturn it never returns (the launcher, or SYSRES). */
void om_igr_run(void);

/* Launcher side (igr.c; not in host builds). */
int om_igr_install(void);          /* checks the IP at 0x06002000 and sets *(0x06000238); returns OM_IGR_* */
int om_igr_install_mode(int igr);
void om_igr_set_cheats(const uint8_t *img, uint32_t len, uint32_t place, uint32_t master, uint16_t trapa, uint8_t vec);
void om_igr_uninstall(void);       /* loadcd_boot returned (failure): put 0x06000238 back */
uint32_t om_igr_jhl_need(int igr); /* the JHL window's bytes without cheats */
/* the stub image as arming writes it, into img (OM_IGR_STUB_END - OM_IGR_STUB bytes): sealed, with the BIOS's
 * SYS_EXECDMP (JHL) and om_igr_ret_patch's longs; returns the guard's sum of it */
uint32_t om_igr_stub_preview(uint32_t *img, int jhl, uint32_t execdmp, uint32_t *body, uint32_t *area);
#endif
