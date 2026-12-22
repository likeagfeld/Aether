/*
 * cdreset.c -- generic CD-block reset for SYS_Exit's "IP check and run"
 * (T10.2d). A port sets XB_PORT.cd_reset = xb_cd_reset_generic (or its own).
 *
 * Model: W16's exit module calls FUN_00203B80 (build/ghidra/out/rt/
 * rt_00203B80.txt, rt_00203C00.txt, rt_00203C2E.txt, rt_00203C86.txt), which
 * uses five functions of the SBL CDC library linked into the Winter Heat exe.
 * Measured with ghidra/sh2dis.py over build/ghidra/in/WH_rt_exe.bin (base
 * 0x06004000), and re-measured by the T10.2d reviewer:
 *   0x06020DC2(1,0,0)  CDC_CdInit(1,0,0,0): command word CR1 = 0x04 << 8 |
 *                      initflg, CR2 = stbytim, CR4 = ecc << 8 | retry; for a
 *                      soft reset a 0x2904-iteration delay first, end flag
 *                      ESEL; afterwards HIRQREQ = 0x0BE1 (0x0601C4B2).
 *                      Matches MANSYS.TXT sec. 8 sample "Soft reset:
 *                      CDC_CdInit(1, 0, 0, 0)" + waitHirq(CDC_HIRQ_ESEL).
 *   0x0601C492         CDC_GetHirqReq: 16-bit read of 0x25890008.
 *   0x06020BD8         CDC_GetCurStat: command word 0x00, status in CR1 high.
 *   0x06021668(0x17,-1) command 0x70, CR3/CR4 = filter 0x17 | fid 0xFFFFFF
 *                      (CDC_NUL_FID = root, SEGA_CDC.H l.53), end flag EFLS.
 *   0x06021782         command 0x75, end flag EFLS.
 *   Identities CDC_ChgDir / CDC_AbortFile: corroborated by order and arity
 *   matching SEGA_CDC.H l.405-410 (ChgDir(filtno, fid) .. AbortFile(void)),
 *   not stated in any local doc. ST-38-R1 sec. 8.1 gives the reversed
 *   CDC_ChgDir(fid, filtno); the 1995 header and the binary agree, so the
 *   1993 spec is the outlier.
 * W16's B80 order: CdInit -> wait ESEL -> GetCurStat, fail on status
 * OPEN / NODISC / FATAL -> fail if HIRQ DCHG -> command 0x70 -> command 0x75.
 *
 * Low-level exchange (SBL 0x0601C568, measured): wait CMOK, write HIRQREQ =
 * ~(end flags | CMOK) (write-0-to-clear: "Only '0' (clear) can be written to
 * bits", ST-38-R1 sec. 3.2 (3)), write CR1..CR4 = 0x25890018/1C/20/24, poll
 * CMOK, read CR1..CR4, status 0xFF = REJECT, bit 0x80 = WAIT (SEGA_CDC.H
 * l.141-144).
 * Sources by item: HIRQREQ / HIRQMSK names, write-0 rule and bits 0-5 (CMOK
 * DRDY CSCT BFUL PEND DCHG) per ST-38-R1 sec. 3.2 Table 3.1 and (3)/(4).
 * ESEL (0x0040) and EFLS (0x0200) per SEGA_CDC.H l.35 / l.38 and the W16
 * measurement only -- ST-38-R1 sec. 3.2 (3) defines just bits 0-6 and calls
 * bit 6 "MPEG"; the documents disagree, the 1995 header and W16 agree.
 * Register addresses and CR1-CR4 are in no local document: measured from
 * W16's linked library only. Status codes per SEGA_CDC.H l.128-144.
 *
 * Preconditions (the function enforces the first):
 *  - SR.I = 15 during command/response: ST-38-R1 sec. 3.1 "all interruptions
 *    are forbidden" during it; SBL raises SR around every exchange. The
 *    function masks SR itself and restores it on return.
 *  - No SCU/SH-2 DMA live on the A-bus (Tech Bulletin No. 08, MANCDC.TXT
 *    sec. 3): satisfied on the Quit path because SYS_CHGSYSCK(0) runs first
 *    (MANSYS.TXT sec. 4 resets the SCU). A port calling it elsewhere must
 *    guarantee it.
 *
 * Timeouts (T10.2d fix round 1, controller ruling): as W16, a wait that
 * runs out returns -1, so the exit falls back to SYS_EXECDMP (CD player)
 * rather than showing a halter whose display after SYS_CHGSYSCK (VDP2 reset,
 * MANSYS.TXT sec. 4) is unproven. The failing step | phase is kept in
 * xb_g.cd_step (it reaches the D6000008 DETAIL if EXECDMP returns). Only a
 * port that sets cd_reset_halt_on_timeout (debug builds) halts D6000009.
 *
 * Poll bounds are matched in wall time, not count (fix round 1): W16's ESEL
 * wait (FUN_00203C00 -> FUN_00203BC0 -> 0x0601C492) is 26 instructions per
 * poll and SBL's CMOK wait (0x0601C630-C644) 8; the glue's three wait loops
 * are the hand-written xb_cd_poll loop in glue_asm.S: 5 instructions per
 * poll (mov.w / tst / bf / dt / bf), independent of the port's cflags (the
 * C loop's shape varied with -O2 / -Os; Keriotosse builds -Os). Counts scaled
 * by 26/5 and 8/5 (15,080,000 and 3,774,873 polls); a gate disassembles the
 * linked image under -O2 and -Os and checks the 5 / 2 instruction loops. MANSYS.TXT sec. 8
 * calls the 2,900,000-poll sample "4s"; at 26 MHz that is ~104M cycles, i.e.
 * ~36 cycles per W16 poll (an estimate: CS2 read wait states not measured).
 * Each loop has exactly one HIRQREQ read, like the model's; if that read's
 * wait states dominate, instruction scaling makes the glue's bound LONGER
 * than W16's, never shorter. Every hardware behaviour here is UNVERIFIED
 * until emulated / on hardware.
 *
 * Returns 0 on success, -1 on a refused command, a timeout, or a disc state
 * that cannot be booted.
 */
#include "lockstep.h"
#include "halter.h"
#include "vblank.h"
#include "port.h"

#define P (&XB_PORT)

#define CD_HIRQREQ 0x25890008UL
#define CD_HIRQMSK 0x2589000CUL
#define CD_CR1     0x25890018UL
#define CD_CR2     0x2589001CUL
#define CD_CR3     0x25890020UL
#define CD_CR4     0x25890024UL

#define CD_HIRQ_CMOK 0x0001u      /* SEGA_CDC.H CDC_HIRQ_CMOK; ST-38-R1 bit 0 */
#define CD_HIRQ_DCHG 0x0020u      /* CDC_HIRQ_DCHG; ST-38-R1 bit 5 */
#define CD_HIRQ_ESEL 0x0040u      /* CDC_HIRQ_ESEL (ST-38-R1 says bit 6 MPEG) */
#define CD_HIRQ_EFLS 0x0200u      /* CDC_HIRQ_EFLS (not in ST-38-R1) */

#define CDC_ST_OPEN   0x06        /* SEGA_CDC.H l.134 */
#define CDC_ST_NODISC 0x07        /* l.135 */
#define CDC_ST_FATAL  0x0A        /* l.138 */
#define CDC_ST_WAIT   0x80        /* l.143 */
#define CDC_ST_REJECT 0xFF        /* l.144 */

/* W16 SBL literal 0x06020E4E = 0x2904 iterations of a 6-instruction loop
 * (0x06020FD6); xb_cd_delay's loop is 2 instructions (dt / bf). */
#define CD_RESET_DELAY (0x2904UL * 6 / 2)
/* W16 SBL literal 0x0601C690 = 0x240000 polls at 8 instr/poll; glue <= 5 */
#define CD_CMD_TRIES   (0x240000UL * 8 / 5)
/* MANSYS TMOUT_HIRQREQ = W16 literal 0x00203CD8 = 2,900,000 polls at 26
 * instr/poll; glue 5 */
#define CD_HIRQ_TRIES  (2900000UL * 26 / 5)
/* CdInit retries on WAIT (drive BUSY, ST-38-R1 sec. 4.1 (4)): an improvement
 * over W16, which gives up at once. Bounded. */
#define CD_INIT_RETRIES 8u

/* step numbers = DETAIL of XB_E_CD_TIMEOUT / xb_g.cd_step (HALTER_FIELDS.md) */
#define CD_STEP_INIT   0x01
#define CD_STEP_ESEL   0x02
#define CD_STEP_STAT   0x03
#define CD_STEP_CHGDIR 0x04
#define CD_STEP_ABORT  0x05
#define CD_PH_READY    0x10       /* waiting for CMOK before issuing */
#define CD_PH_RESP     0x20       /* waiting for CMOK after issuing */

static s32 cd_wait(u32 mask, u32 tries, u32 step)
{
    if (xb_cd_poll(CD_HIRQREQ, mask, tries))  /* fixed 5-instr loop, glue_asm.S */
        return 0;
    xb_g.cd_step = step;
    if (P->cd_reset_halt_on_timeout) {      /* debug builds only */
        xb_g.detail = step;
        xb_fatal(XB_E_CD_TIMEOUT);
    }
    return -1;                              /* W16: fall back to EXECDMP */
}

static s32 cd_cmd(u32 c1, u32 c2, u32 c3, u32 c4, u32 end_mask, u32 *status,
                  u32 step)
{
    u32 st;
    if (cd_wait(CD_HIRQ_CMOK, CD_CMD_TRIES, step | CD_PH_READY))
        return -3;
    XB_REG16(CD_HIRQREQ) = (u16)~(end_mask | CD_HIRQ_CMOK);
    XB_REG16(CD_CR1) = (u16)c1;
    XB_REG16(CD_CR2) = (u16)c2;
    XB_REG16(CD_CR3) = (u16)c3;
    XB_REG16(CD_CR4) = (u16)c4;
    if (cd_wait(CD_HIRQ_CMOK, CD_CMD_TRIES, step | CD_PH_RESP))
        return -3;
    st = XB_REG16(CD_CR1);
    (void)XB_REG16(CD_CR2);
    (void)XB_REG16(CD_CR3);
    (void)XB_REG16(CD_CR4);
    st = (st >> 8) & 0xFFu;
    *status = st;
    if (st == CDC_ST_REJECT)
        return -5;
    if (st & CDC_ST_WAIT)
        return -6;
    return 0;
}

static void cd_delay(void)
{
    xb_cd_delay(CD_RESET_DELAY);             /* fixed 2-instr loop, glue_asm.S */
}

static s32 cd_reset_body(void)
{
    u32 st, k;
    s32 r = -6;

    for (k = 0; k < CD_INIT_RETRIES && r == -6; k++) {
        cd_delay();
        r = cd_cmd(0x0401, 0x0000, 0x0000, 0x0000, CD_HIRQ_ESEL, &st, CD_STEP_INIT);
    }
    if (r)
        return -1;
    XB_REG16(CD_HIRQREQ) = 0x0BE1;            /* as SBL after a soft reset */
    if (cd_wait(CD_HIRQ_ESEL, CD_HIRQ_TRIES, CD_STEP_ESEL))
        return -1;
    if (cd_cmd(0x0000, 0x0000, 0x0000, 0x0000, 0, &st, CD_STEP_STAT))
        return -1;
    st &= 0x0Fu;
    if (st == CDC_ST_OPEN || st == CDC_ST_NODISC || st == CDC_ST_FATAL)
        return -1;
    if (XB_REG16(CD_HIRQREQ) & CD_HIRQ_DCHG)  /* disc changed */
        return -1;
    (void)cd_cmd(0x7000, 0x0000, 0x17FF, 0xFFFF, CD_HIRQ_EFLS, &st, CD_STEP_CHGDIR);
    (void)cd_cmd(0x7500, 0x0000, 0x0000, 0x0000, CD_HIRQ_EFLS, &st, CD_STEP_ABORT);
    return 0;                                  /* W16 ignores both results */
}

s32 xb_cd_reset_generic(void)
{
    u32 sr = xb_get_sr();
    s32 r;
    xb_sr_mask();                              /* ST-38-R1 sec. 3.1 */
    xb_g.cd_step = 0;
    r = cd_reset_body();
    xb_set_sr(sr);
    return r;
}
