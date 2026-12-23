/* menu/launcher/cwxplan.h -- the pure half of the CWX boot. BSD-3-Clause. */
#ifndef OM_CWXPLAN_H
#define OM_CWXPLAN_H
#include <stdint.h>

#define OM_CWX_IP        0x06002000u   /* the IP's home (ST-040-R4 §4.3 1st Read range base) */
#define OM_CWX_IP_MIN    0x1000u       /* the smallest IP size (ST-040-R4 §4.3): never under the program */
#define OM_CWX_IP_ENTRY  0x06002100u   /* the IP code after the 256 B System ID (Kai bootstub_ipprog.S ip_ptr) */
#define OM_CWX_HW_LO     0x06004000u   /* Kai hram_reset() start (soft_reset.c, m6-research.md row 5); LWRAM temp */
#define OM_CWX_HW_END    0x06100000u
#define OM_CWX_LW_LO     0x00200000u
#define OM_CWX_TAIL      0x002FF000u   /* .cwxtail (launcher.ld): the hand-off code, the hook, the staged image */
#define OM_CWX_TAIL_END  0x002FFFF8u   /* the warm return's mark, then LWRAM's end (omlayout.h OM_WARM_MARK) */

#define OM_CWX_E_HEADER  -90           /* neither header */
#define OM_CWX_E_IPSIZE  -91           /* IP + 0xE0 is 0, over 8000H or not long-word aligned */
#define OM_CWX_E_FIRST   -92           /* the root directory has no third record, or it is a directory */
#define OM_CWX_E_ADDR    -93           /* the 1st Read Address is not long-word aligned or not in HWRAM / LWRAM */
#define OM_CWX_E_BIOS    -95           /* the return only: not the start-up table om_cwx_warm_clean reads */
#define OM_CWX_E_SIZE    -94           /* the 1st Read File would overwrite the IP's used bytes, pass HWRAM or reach the tail */

typedef struct {
    uint32_t exec;      /* the 1st Read Address as the IP gives it (0: no 1st Read File) */
    uint32_t data;      /* where the launcher reads it: exec, or OM_CWX_HW_LO for an LWRAM program (tail copies) */
    uint32_t size;      /* bytes (0 when exec is 0) */
    uint32_t fad;       /* its first sector (FAD = LBA + 150) */
    uint32_t ip_size;
} om_cwx_plan;

int om_cwx_header(const uint8_t *ip);                                                 /* 0 or OM_CWX_E_HEADER */
int om_cwx_first(const uint8_t *dir, uint32_t len, uint32_t *lba, uint32_t *size);    /* 0 or OM_CWX_E_FIRST */
/* ip: the disc's first ip_len bytes (the launcher reads 16 sectors, 8000H); the IP's used bytes are looked for in the
 * first min(ip_len, IP size) of them */
/* Aether's own IP (sbuild.py build_ip: SYS_SEC, four area codes, SYS_INIT, our AIP stub): the address of SYS_INIT, where
 * a return enters past the security code's licence screen; 0 for any other IP (the caller boots it the ordinary way). */
#define OM_CWX_WARM_INIT 0xE80u
#define OM_CWX_WARM_AIP  0xF00u
uint32_t om_cwx_warm_entry(const uint8_t *ip, uint32_t ip_len);
/* The BIOS work-area cells a BIOS start sets and a direct boot must, from the same ROM words its start-up table copies.
 * Offsets in High Work RAM. SYS_INIT (a disc's IP) hangs its patch on OM_BIOS_NMIHOOK, the Reset button's hook, and calls
 * what was there before it: run twice with no BIOS start between, it would call itself and Reset hang the console. */
#define OM_BIOS_PATCHHOME 0x260u       /* where SYS_INIT puts its patch */
#define OM_BIOS_IPPAR     0x2A0u       /* the disc's IP header E0H-FFH: +0x0C is the slave SH-2's stack */
#define OM_BIOS_IPPAR_N   0x20u
#define OM_BIOS_NMIHOOK   0x2DCu
#define OM_BIOS_UIPR      0xA80u       /* SYS_CHGUIPR's interrupt priorities */
#define OM_BIOS_UIPR_N    0x80u
#define OM_BIOS_SEM       0xB00u       /* SYS_TASSEM's bytes: a game booted directly waits for ever on one left held */
#define OM_BIOS_SEM_N     0x100u
#define OM_BIOS_ROM_N     0x1120u      /* the ROM bytes read */
/* hw: High Work RAM's base; rom: the boot ROM's first OM_BIOS_ROM_N bytes */
int om_cwx_bios_known(const uint8_t *rom);   /* 1: the start-up table is the one read below; 0: no warm entry */
void om_cwx_hook_clean(uint8_t *hw, const uint8_t *rom);                      /* the Reset button's hook only */
void om_cwx_warm_clean(uint8_t *hw, const uint8_t *rom, const uint8_t *ip);   /* the hook and every other cell above */
/* Every hand-off: warm_ip Aether's IP for the return's warm entry, NULL for a game. An unknown BIOS: nothing written. */
void om_cwx_cells(uint8_t *hw, const uint8_t *rom, const uint8_t *warm_ip);
int om_cwx_plan_make(const uint8_t *ip, uint32_t ip_len, uint32_t lba, uint32_t size, om_cwx_plan *p);
const char *om_cwx_strerror(int rc);   /* "CWX: ..." for the codes above, NULL for any other */
#endif
