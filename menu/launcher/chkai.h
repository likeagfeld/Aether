/* menu/launcher/chkai.h -- Pseudo Saturn Kai's cheat method under the CWX boot. BSD-3-Clause. */
#ifndef OM_CHKAI_H
#define OM_CHKAI_H
#include <stdint.h>
#include "cheatpak.h"

#define OM_RES_BASE      0x06002580u
#define OM_RES_END       0x06002800u
#define OM_CHK_SEC_CRC   0xA0DBEDFFu
#define OM_CHK_CFG       64u           /* Kai's ct_config_t */
#define OM_CHK_BOOT      40u           /* the bootstrap: CHEATS_BOOTSTRAP_IHR_SIZE */
#define OM_CHK_HDLR      96u           /* the in-RAM handler: CHEATS_INRAM_HANDLER_SIZE */
#define OM_CHK_SLOT      32u           /* ct_config_t.master_patch_opc: the displaced instruction */
#define OM_CHK_P_HDLR    40u           /* ct_hdlr_location (the bootstrap's mov.l @(..,pc),r0) */
#define OM_CHK_P_CFG     44u           /* cfg_location (the bootstrap's mov.l @(..,pc),r4) */
#define OM_CHK_EN_ADDR   48u
#define OM_CHK_EN_VAL    52u
#define OM_CHK_COUNT     58u           /* user_codes_cnt */
#define OM_CHK_MAX       (OM_CHK_CFG + OM_CH_MAX_ACTIVE * 8u + OM_CHK_HDLR)   /* 400 B */
#define OM_CHK_GUARD      76u
#define OM_CHK_GUARD_HOME 0x06000034u
#define OM_CHK_STAGE      (OM_CHK_MAX + OM_CHK_GUARD)   /* a JHL boot's staged block and guard (igr.c) */
#define OM_CHK_DEF_MASTER 0x06000914u
#define OM_CHK_DEF_OPC    0xC305u
/* Kai's 06000924:FFFF (jsr @r0 there, which may not run moved) arms too */
#define OM_CHK_JHL_MASTER 0x06000914u
#define OM_CHK_JHL_OPC    0xC307u

/* where a launch's codes may write (om_chk_code_ok) -- the editor refuses the rest, with the reason */
enum { OM_CHV_OK = 0, OM_CHV_CMD, OM_CHV_RANGE, OM_CHV_ODD, OM_CHV_GUARD, OM_CHV_BLOB };
int om_chk_code_ok(uint32_t addr, uint8_t cmd);
const char *om_chk_why(int v);                                  /* one line for the editor */

/* the cheats line on the launch screen / the arming result */
enum { OM_CHS_OFF = 0, OM_CHS_ARMED, OM_CHS_NONE, OM_CHS_NEED_CWX, OM_CHS_JHL_ONLY, OM_CHS_NOTSUP, OM_CHS_NOREC,
       OM_CHS_ERR, OM_CHS_NOHOOK, OM_CHS_BADCODE };

uint32_t om_chk_place(uint32_t location);                       /* 0 = refuse */
uint32_t om_chk_jhl_place(const om_ch_file *f);
int om_chk_op_safe(uint16_t op, uint16_t prev);                 /* the master's instruction may run moved (1) */
uint16_t om_chk_master_opc(uint16_t value);                     /* (value & 0xFFF0) == 0xC300 ? value : 0xC305 */
/* the most codes of enabled cheats a launch takes: OM_CH_MAX_ACTIVE, or Kai's cache (4 x cache4) at Kai's own place */
uint32_t om_chk_cap(const om_ch_file *f);
uint32_t om_chk_active(const om_ch_file *f);                    /* codes of the enabled cheats (what the cap counts) */
/* a record that has no master gets Kai's default (OM_CHK_DEF_*), location 0 (-> OM_RES_BASE), cache 8 x 4 */
void om_chk_default_master(om_ch_file *f);

typedef struct {
    uint32_t place, len, master;   /* the block's home and size; the master address (real, after the tail's copy) */
    uint16_t opc, saved;           /* the trapa opcode; the displaced instruction (filled by om_chk_arm) */
    uint8_t vec, ncache, nboot, status;
    uint8_t nskip;                 /* om_chk_plan_jhl: enabled cheats left out for a 0x00 code */
    uint32_t en_addr; uint16_t en_val;
    om_ch_code boot[OM_CH_MAX_ACTIVE], cache[OM_CH_MAX_ACTIVE];
} om_chk_plan;
/* Whole cheats past the cap are left out (Kai's cheat.c:2680-2690 drops a cheat that does not fit). */
int om_chk_plan_make(const om_ch_file *f, om_chk_plan *p);
/* The same plan for a JHL boot, armed by the in-game-reset hook (igr.c) after the BIOS warm re-init and
 * before the game's first read. */
int om_chk_plan_jhl(const om_ch_file *f, om_chk_plan *p);
#define OM_CHK_DISP_LO  OM_CP_DISP_LO /* the BIOS SCU dispatcher's RAM copy (ROM 0xEF4 + OM_CHK_ROM_OFF) */
#define OM_CHK_DISP_HI  OM_CP_DISP_HI
#define OM_CHK_ROM_OFF  0x05FFFA00u   /* RAM = ROM + this for 0x06000220..0x06000AFF, as the warm re-init copies it */
/* Returns the block's length, or 0 with p->status OM_CHS_NOTSUP / OM_CHS_ERR. */
/* the guard's 76 bytes for a block of `longs` longs (1..127) at place summing to sum (mod 2^32), the master at master
 * holding saved before the trapa */
void om_chk_guard(uint8_t out[OM_CHK_GUARD], uint32_t place, uint32_t sum, uint32_t master, uint16_t saved, uint32_t longs);
/* the JHL arm (the IGR hook installs it): the block, then its guard (OM_CHK_GUARD B) right after it in img (cap >= the
 * block + OM_CHK_GUARD); the block's length, 0 refused */
uint32_t om_chk_arm_jhl(om_chk_plan *p, uint16_t (*rom16)(uint32_t), uint8_t *img, uint32_t cap, const uint8_t *boot,
                        uint32_t boot_len, const uint8_t *hdlr, uint32_t hdlr_len);
/* om_chk_arm_jhl's BIOS checks alone (the dispatcher's signature, the displaced instruction), for the launch screen
 * before the boot: OM_CHS_ARMED with p->saved filled, else p->status = OM_CHS_NOTSUP */
int om_chk_jhl_check(om_chk_plan *p, uint16_t (*rom16)(uint32_t));
/* the BIOS ROM through its cache-through alias (jhboot.c) */
uint16_t om_chk_bios_rom16(uint32_t a);
/* Lay the config out at p->place in img (img[0] = place): Kai's bootstrap with p->saved at +32, the two
 * pointers, the enable code, the count, the cache and the handler right after it. */
uint32_t om_chk_build(uint8_t *img, uint32_t cap, const om_chk_plan *p, const uint8_t *boot, uint32_t boot_len,
                      const uint8_t *hdlr, uint32_t hdlr_len);

/* om_chk_arm's memory (host tests pass a simulated one): 16-bit reads/writes at an address */
typedef struct {
    uint16_t (*rd16)(uint32_t a);
    void (*wr16)(uint32_t a, uint16_t v);
} om_chk_mem;
/* Returns the block's length, or 0. */
uint32_t om_chk_arm(om_chk_plan *p, const om_chk_mem *m, uint32_t exec, uint32_t data, uint32_t size, uint8_t *img,
                    uint32_t cap, const uint8_t *boot, uint32_t boot_len, const uint8_t *hdlr, uint32_t hdlr_len);
/* where address a is while the program still sits at its read address (an LWRAM program's HWRAM copy) */
uint32_t om_chk_xlat(uint32_t a, uint32_t exec, uint32_t data, uint32_t size);
#endif
