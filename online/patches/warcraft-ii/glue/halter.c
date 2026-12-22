/*
 * halter.c -- capture, quiesce, VDP2 text page, 4 rotating pages.
 *
 * Design source: DH H7 halter (findings-03 App. C, measured from dh_ip.dis);
 * text engine conventions shared by all three shipped halters: 4bpp 8x8
 * cells, 1-word pattern names, a 64-cell-wide map, tile = ASCII - 0x20,
 * CRAM colour 0 = 0x1042, colour 1 = 0x7FFF. Re-implemented here; the font
 * (font.c) is authored, not lifted.
 *
 * Hardware addresses (each per the cited manual, read this session):
 *  VDP2 regs 0x25F80000 + off; TVMD 180000H is read/write (VDP2_Manual.txt
 *    l.1268); TVSTAT 180004H bit 3 = VBLANK (l.1466-1480); PNCN0 180030H
 *    bit 15 N0PNB = 1-word pattern name (l.3690-3727).
 *  VDP2 VRAM 0x25E00000, CRAM 0x25F00000 (findings-03 App. C, measured use).
 *  VDP1 PTMR 100004H, ENDR 10000CH, EDSR 100010H at 0x25D00000 + off
 *    (VDP1_Manual.txt Table 2.1 l.1226-1238).
 *  SCU IMS 25FE00A0H, IST 25FE00A4H (SCU_Manual.txt l.1897-1899), DSTA
 *    25FE007CH (l.1877). IMS all-masked = 0xBFFF = SEGA_INT.H INT_MSK_ALL
 *    (bits 0-13 and 15, l.43-72).
 *  SMPC COMREG 2010001FH, SF 20100063H (SMPC_Manual.txt l.485-495), SSHOFF
 *    = 03H (l.721); SF protocol l.766-773.
 *  BIOS SCU-mask shadow 0x06000348 = SYS_GETSCUIM (SEGA_SYS.H l.140-141);
 *    that the game keeps it current is unverified.
 *  VDP2 register VALUES (cycle patterns 04EE/FFFF, RAMCTL 1000, PNCN0 8000,
 *    MPAB 0101, PRINA 7, zoom from TVMD) mirror the measured W16/DH tables
 *    (W16 table dumped this session from WH_lwram_image.bin +0x3764/+0x37BA:
 *    43 offset/value pairs).
 */
#include "halter.h"
#include "lockstep.h"
#include "vblank.h"
#include "net_api.h"
#include "port.h"
#include "halter_logic.h"

#define P (&XB_PORT)

u32 xb_halt_stack[XB_HALT_STACK_WORDS];
u32 xb_exc_pr;              /* PR at exception entry (glue_asm.S) */

enum {
#define XB_FIELD(id, pg, row, slot, lbl) id,
#include "halter_fields.h"
#undef XB_FIELD
    F_COUNT
};

struct xb_fdesc { u8 page, row, slot, rsvd; const char *label; };

XB_HALTER_RODATA static const struct xb_fdesc fdesc[F_COUNT] = {
#define XB_FIELD(id, pg, row, slot, lbl) { pg, row, slot, 0, lbl },
#include "halter_fields.h"
#undef XB_FIELD
};

static u32 rec_val[F_COUNT];
static u8  rec_ok[F_COUNT];
static volatile u32 rec_state;      /* 0 none, 1 capturing, 2 displayed */

#define SET(f, v) do { rec_val[f] = (u32)(v); rec_ok[f] = 1; } while (0)

/* ------------------------------------------------------------- regs --- */
#define VDP2_REG(off)   XB_REG16(0x25F80000UL + (off))
#define VDP2_TVMD       0x00
#define VDP2_TVSTAT     0x04
#define VDP2_BGON       0x20
#define VDP2_VRAM       0x25E00000UL
#define VDP2_CRAM       0x25F00000UL
#define VDP1_PTMR       0x25D00004UL
#define VDP1_ENDR       0x25D0000CUL
#define VDP1_EDSR       0x25D00010UL
#define SCU_DSTA        0x25FE007CUL
#define SCU_IMS         0x25FE00A0UL
#define SCU_IST         0x25FE00A4UL
#define SCU_IMS_ALL     0x0000BFFFUL
#define SMPC_COMREG     0x2010001FUL
#define SMPC_SF         0x20100063UL
#define SMPC_SSHOFF     0x03
#define BIOS_SCUIM      0x06000348UL

XB_HALTER_TEXT static u32 aligned_ram(const volatile void *p)
{
    u32 a = (u32)p & 0xDFFFFFFFUL;
    if ((a & 3) != 0)
        return 0;
    return (a >= 0x00200000UL && a < 0x00300000UL) ||
           (a >= 0x06000000UL && a < 0x06100000UL);
}

/* ---------------------------------------------------------- capture --- */

XB_HALTER_TEXT static void capture(u32 code, u32 pc, u32 sr, u32 sp, u32 kind)
{
    const struct xb_info *info = xb_g.info;
    u32 vbr, i;

    xb_zero(rec_ok, sizeof rec_ok);
    SET(F_ERROR, code);
    SET(F_DETAIL, xb_g.detail);
    SET(F_PCKIND, kind);
    if (kind != XB_PCK_NONE && pc != XB_PC_UNKNOWN)
        SET(F_PC, pc);
    if (kind == XB_PCK_FAULT || kind == XB_PCK_FAILPATH)
        SET(F_SR, sr);
    if (kind == XB_PCK_FAULT) {
        SET(F_SP, sp);
        SET(F_PR, xb_exc_pr);
    } else if (kind == XB_PCK_FAILPATH) {
        SET(F_SP, sp);
    }
    SET(F_NESTED, 0);
    SET(F_STEP, xb_g.step);
    SET(F_FRAME, xb_g.frame_counter);
    SET(F_PHASE, xb_g.phase);
    if (P->point && aligned_ram(P->point))
        SET(F_POINT, *P->point);
    SET(F_VBL, xb_g.vbl);
    SET(F_STALL, xb_g.stall);
    SET(F_SERVICE, xb_g.service_count);
    SET(F_RECOVER, xb_g.recovering);
    if (xb_g.step != 0) {
        SET(F_CHKM, xb_g.m.check);
        SET(F_CHKS, xb_g.s.check);
        SET(F_TAGM, xb_g.m.tag);
        SET(F_TAGS, xb_g.s.tag);
        SET(F_KINDS, ((u32)xb_g.m.kind << 24) | ((u32)xb_g.m.info << 16) |
                     ((u32)xb_g.s.kind << 8) | xb_g.s.info);
        if (xb_g.expect_tag != 0xFFFFFFFFUL)
            SET(F_TAGX, xb_g.expect_tag);
    }
    if (info && xb_ptr_in_lib(info, sizeof *info)) {
        SET(F_QUEUE, info->gameDataQueueSize);
        SET(F_RTT, info->roundTripLatency);
        SET(F_PKTSIZE, info->packetSize);
        SET(F_RECOVS, info->errorRecoveriesCount);
        SET(F_BADPKT, info->badPacketCount);
        SET(F_NODATA, info->noDataCount);
        SET(F_REDIAL, info->redialCount);
        SET(F_OVERRUN, info->overrunErrorCount);
        SET(F_PARITY, info->parityErrorCount);
        SET(F_FRAMEERR, info->frameErrorCount);
        SET(F_PACKETS, info->packetCount);
        SET(F_BYTESRD, info->bytesReadCount);
        SET(F_BYTESWR, info->bytesWrittenCount);
    }
    SET(F_RATE, P->exchange_rate);
    SET(F_CBERR, (u32)xb_g.cb_err);
    SET(F_CBCOUNT, xb_g.cb_count);
    if (xb_g.bar_ord) {
        SET(F_BARORD, xb_g.bar_ord);
        SET(F_BARHASH, xb_g.bar_hash);
    }
    SET(F_LOADS, xb_g.loads);
    if (xb_g.loads)
        SET(F_LOADARG, xb_g.load_arg);
    SET(F_BUILD, P->build_id);
    SET(F_MATCH, ((u32)(u8)P->match_id[0] << 8) | (u8)P->match_id[1]);

    SET(F_EDSR, XB_REG16(VDP1_EDSR));
    SET(F_TVSTAT, VDP2_REG(VDP2_TVSTAT));
    SET(F_IST, XB_REG32(SCU_IST));
    SET(F_DSTA, XB_REG32(SCU_DSTA));
    SET(F_IMS, XB_REG32(BIOS_SCUIM));
    vbr = xb_get_vbr();
    SET(F_VBR, vbr);
    if (aligned_ram((const void *)(vbr + (XB_VEC_VBLANK_IN << 2))))
        SET(F_VBLVEC, XB_REG32(XB_CT(vbr + (XB_VEC_VBLANK_IN << 2))));
    SET(F_VBLORIG, (u32)xb_vbl_orig);
    SET(F_GUARD, xb_g.guard_state);
    SET(F_ROLE, xb_g.role);
    for (i = 0; i < 4; i++)
        if (P->probe[i] && aligned_ram(P->probe[i]))
            SET(F_PROBE0 + i, *P->probe[i]);
    SET(F_LIBBASE, (u32)XB_LIB_BASE);
    SET(F_INFOPTR, (u32)xb_g.info);
    SET(F_LOCALA, xb_g.local_a);
    SET(F_LOCALB, xb_g.local_b);
    SET(F_PORTOK, xb_port_ok());
    SET(F_GTYPE, xb_g.game_type);
    SET(F_NOSVC, xb_g.svc_stuck);
    SET(F_LONGLIM, xb_g.long_limit);
    SET(F_DRAINTO, xb_g.drain_timeouts);
    SET(F_RECVBL, xb_g.recover_vbls);
}

/* ---------------------------------------------------------- quiesce --- */

XB_HALTER_TEXT static void quiesce(void)
{
    u32 i;
    xb_sr_mask();
    xb_g.halted = 1;
    xb_g.service = 0;               /* XBVBLTask servicing off, as W16 */
    xb_g.phase = XB_PH_HALT;
    XB_REG32(SCU_IMS) = SCU_IMS_ALL;
    for (i = 0; i < 0x40000UL && (XB_REG8(SMPC_SF) & 1); i++)
        ;
    if (!(XB_REG8(SMPC_SF) & 1)) {  /* slave SH-2 off, as DH */
        XB_REG8(SMPC_SF) = 1;
        XB_REG8(SMPC_COMREG) = SMPC_SSHOFF;
    }
    XB_REG16(VDP1_PTMR) = 0;        /* no new VDP1 draws */
    XB_REG16(VDP1_ENDR) = 1;        /* end the current one */
}

/* ------------------------------------------------------------ VDP2 ---- */

static u32 font_off, map_addr, char_base;

XB_HALTER_TEXT static void wait_vblank_edge(void)
{
    u32 n;
    for (n = 0; n < 0x100000UL && (VDP2_REG(VDP2_TVSTAT) & 0x0008); n++)
        ;
    for (n = 0; n < 0x100000UL && !(VDP2_REG(VDP2_TVSTAT) & 0x0008); n++)
        ;
}

XB_HALTER_RODATA static const u16 vdp2_fixed[][2] = {
    { 0x0E, 0x1000 },                                  /* RAMCTL CRMD=01 */
    { 0x10, 0x04EE }, { 0x12, 0xFFFF }, { 0x14, 0x04EE }, { 0x16, 0xFFFF },
    { 0x18, 0x04EE }, { 0x1A, 0xFFFF }, { 0x1C, 0x04EE }, { 0x1E, 0xFFFF },
    { 0x22, 0x0000 },                                  /* MZCTL */
    { 0x28, 0x0000 },                                  /* CHCTLA 16 col 1x1 */
    { 0x2C, 0x0000 },                                  /* BMPNA */
    { 0x30, 0x8000 },                                  /* PNCN0 1-word */
    { 0x3A, 0x0000 },                                  /* PLSZ 1x1 */
    { 0x70, 0 }, { 0x72, 0 }, { 0x74, 0 }, { 0x76, 0 }, /* SCXIN0..SCYDN0 */
    { 0x98, 0 }, { 0x9A, 0 },                          /* ZMCTL, SCRCTL */
    { 0x110, 0 },                                      /* CLOFEN */
};

XB_HALTER_TEXT static void vdp2_text_setup(void)
{
    u32 i, tvmd, plane, mpab, g, r;
    volatile u16 *v;

    font_off = P->vram_font - VDP2_VRAM;
    if (P->vram_font < VDP2_VRAM || (font_off & 0x1F) ||
        (font_off >> 5) + XB_FONT_COUNT > 0x3FFu)
        font_off = 0;
    map_addr = P->vram_map;
    if (map_addr < VDP2_VRAM || map_addr >= VDP2_VRAM + 0x80000UL ||
        (map_addr & 0x1FFF))
        map_addr = VDP2_VRAM + 0x2000UL;
    char_base = font_off >> 5;
    plane = (map_addr - VDP2_VRAM) >> 13;

    tvmd = VDP2_REG(VDP2_TVMD);
    wait_vblank_edge();
    for (i = 0; i < sizeof vdp2_fixed / sizeof vdp2_fixed[0]; i++)
        VDP2_REG(vdp2_fixed[i][0]) = vdp2_fixed[i][1];
    mpab = (plane & 0x3F) | ((plane & 0x3F) << 8);
    VDP2_REG(0x3C) = (u16)((plane >> 6) & 7);           /* MPOFN */
    VDP2_REG(0x40) = (u16)mpab;                         /* MPABN0 */
    VDP2_REG(0x42) = (u16)mpab;                         /* MPCDN0 */
    /* zoom: keep 8x8 text at 320-wide size in any mode (W16 0x002026C4) */
    VDP2_REG(0x78) = (tvmd & 0x0002) ? 0 : 1;           /* ZMXIN0 */
    VDP2_REG(0x7A) = (tvmd & 0x0002) ? 0x8000 : 0;      /* ZMXDN0 */
    VDP2_REG(0x7C) = ((tvmd & 0xC0) == 0xC0) ? 0 : 1;   /* ZMYIN0 */
    VDP2_REG(0x7E) = ((tvmd & 0xC0) == 0xC0) ? 0x8000 : 0;
    for (i = 0xD0; i <= 0xFC; i += 2)                   /* windows, sprite */
        VDP2_REG(i) = 0;                                /* ctl, colour calc, */
    VDP2_REG(0xF8) = 7;                                 /* priorities; PRINA */

    /* font: 59 cells x 32 B, colour index 1 on 0 */
    v = (volatile u16 *)(VDP2_VRAM + font_off);
    for (g = 0; g < XB_FONT_COUNT; g++) {
        for (r = 0; r < 7; r++) {
            u32 b = xb_font5x7[g][r], px = 0;
            if (b & 0x10) px |= 0x01000000UL;
            if (b & 0x08) px |= 0x00100000UL;
            if (b & 0x04) px |= 0x00010000UL;
            if (b & 0x02) px |= 0x00001000UL;
            if (b & 0x01) px |= 0x00000100UL;
            *v++ = (u16)(px >> 16);
            *v++ = (u16)px;
        }
        *v++ = 0;
        *v++ = 0;
    }
    XB_REG16(VDP2_CRAM + 0) = 0x1042;
    XB_REG16(VDP2_CRAM + 2) = 0x7FFF;
    VDP2_REG(VDP2_BGON) = 0x0101;                       /* NBG0 + N0TPON */
    VDP2_REG(VDP2_TVMD) = (u16)(tvmd | 0x8000);         /* DISP on */
}

/* ------------------------------------------------------------ text ---- */

/* XB_HALTER_PORT_PAGE: the port's page draws through these three, so they
 * exist out of line anyway; noinline keeps render() from also inlining them
 * (measured: +452 B in the halter segment without it). XB_HALTER_PEN_NOINLINE
 * (opt-in per port, 3DD val12): the same noinline as a pure size trade, for a
 * port whose halter segment is full; the halter runs only after a halt.
 * Empty otherwise (every other port's bytes are unchanged). */
#if defined(XB_HALTER_PORT_PAGE) || defined(XB_HALTER_PEN_NOINLINE)
#define XB_HALTER_PEN __attribute__((noinline))
#else
#define XB_HALTER_PEN
#endif

XB_HALTER_PEN XB_HALTER_TEXT static void put_ch(u32 x, u32 y, u32 c)
{
    if (x > 39 || y > 27)
        return;
    if (c >= 'a' && c <= 'z')
        c -= 0x20;
    if (c < XB_FONT_FIRST || c >= XB_FONT_FIRST + XB_FONT_COUNT)
        c = ' ';
    XB_REG16(map_addr + (((y << 6) + x) << 1)) = (u16)(char_base + c - XB_FONT_FIRST);
}

XB_HALTER_PEN XB_HALTER_TEXT static u32 put_s(u32 x, u32 y, const char *s, u32 max)
{
    u32 n = 0;
    if (s == XB_NULL)
        return x;
    while (s[n] && n < max) {
        put_ch(x + n, y, (u8)s[n]);
        n++;
    }
    return x + n;
}

XB_HALTER_PEN XB_HALTER_TEXT static void put_hex(u32 x, u32 y, u32 v, u32 digits)
{
    u32 i;
    if (digits == 4)
        v <<= 16;
    for (i = 0; i < digits; i++) {
        u32 nib = v >> 28;
        put_ch(x + i, y, nib < 10 ? '0' + nib : 'A' + nib - 10);
        v <<= 4;
    }
}

XB_HALTER_TEXT static void clear_map(void)
{
    volatile u16 *m = (volatile u16 *)map_addr;
    u32 i;
    for (i = 0; i < 64 * 64; i++)
        m[i] = (u16)char_base;                          /* glyph 0 = space */
}

#ifdef XB_HALTER_PORT_PAGE
XB_HALTER_RODATA static const char page5_name[] = "PORT";   /* not in A's .rodata */
XB_HALTER_RODATA static const char *const page_name[XB_HALTER_NPAGES] = { "SUMMARY", "LINK", "HISTORY", "SYSTEM", page5_name };
XB_HALTER_RODATA static const struct xb_halter_pen pen = { put_ch, put_s, put_hex };
#else
XB_HALTER_RODATA static const char *const page_name[4] = { "SUMMARY", "LINK", "HISTORY", "SYSTEM" };
#endif

XB_HALTER_TEXT static void render(u32 page)
{
    u32 f, x;

    clear_map();
    x = put_s(1, 1, P->title ? P->title : "NETWORK GLUE", 16);
    if (xb_g.game_type != XB_NETWORK_GAME)
        put_s(x + 1, 1, "LOCAL", 5);
    else
        put_s(x + 1, 1, xb_g.role ? "DIAL" : "WAIT", 4);
    put_s(24, 1, page_name[page], 7);
    put_s(33, 1, "P", 1);
    put_ch(34, 1, '1' + page);
#ifdef XB_HALTER_PORT_PAGE
    put_s(35, 1, "/5", 2);
#else
    put_s(35, 1, "/4", 2);
#endif

    for (f = 0; f < F_COUNT; f++) {
        const struct xb_fdesc *d = &fdesc[f];
        if (d->page != page)
            continue;
        if (d->slot == 0) {
            put_s(1, d->row, d->label, 9);
        } else {
            u32 g, lx = 1;
            for (g = 0; g < F_COUNT; g++)
                if (fdesc[g].page == page && fdesc[g].row == d->row &&
                    fdesc[g].slot == 0) {
                    const char *l = fdesc[g].label;
                    while (*l) { lx++; l++; }
                    lx += 3;
                    put_s(lx - 3, d->row, " / ", 3);
                }
            put_s(lx, d->row, d->label, 9);
        }
        if (rec_ok[f])
            put_hex(d->slot ? 30 : 21, d->row, rec_val[f], 8);
        else
            put_s(d->slot ? 30 : 21, d->row, "--------", 8);
    }

    if (page == 2) {
        u32 i, y = 5;
        put_s(1, 3, "STEP MA   MB   SA   SB   CHK DIFF KIND", 38);
        for (i = 0; i < XB_HIST; i++, y += 2) {
            u32 idx = xb_g.hist_pos + i;      /* oldest first */
            const struct xb_hist *h = &xb_g.hist[idx & (XB_HIST - 1)];
            if (xb_g.hist_pos + i < XB_HIST) {
                put_s(1, y, "----", 4);
                continue;
            }
            put_hex(1, y, h->step, 4);
            put_hex(6, y, h->ma, 4);
            put_hex(11, y, h->mb, 4);
            put_hex(16, y, h->sa, 4);
            put_hex(21, y, h->sb, 4);
            put_hex(26, y, h->xchk, 8);
            put_hex(35, y, h->kinds, 4);
        }
        put_s(1, 23, "OLDEST TOP. CHK DIFF 0 = IN SYNC", 38);
    }
#ifdef XB_HALTER_PORT_PAGE
    if (page == 4)
        xb_port_halter_page(&pen);   /* port rows 3..25 (halter.h) */
    put_s(1, 26, "PHOTO ALL 5 PAGES - RESET BOTH", 38);
#else
    put_s(1, 26, "PHOTO ALL 4 PAGES - RESET BOTH", 38);
#endif
}

/* BUG-G F2a (controller ruling): after the FIRST page is on screen, attempt
 * one hangup. Whether the peer notices promptly depends on the carrier
 * actually dropping (unverified; the kit models no carrier drop, C2) and on
 * the peer library's own reconnect (up to two minutes per the library manual; kept,
 * F2b). XBHangupModem may wedge (e.g. an unbounded SMPC SF spin): page 1 then
 * stays on screen and pages 2-4 never rotate.
 * The page is drawn first, so the screen is guaranteed even if the library
 * is wedged inside this call (XBHangupModem: "safe to call even if the modem
 * is already hung up", the library manual). Guards: a network session was initialised,
 * no library call is in progress (xb_lib_depth == 0: never re-enter the
 * library), not an exception halt or a nested halt. Outcome in F_HANGUP:
 * 1 sent, 5 attempting (stays 5 if the call never returns), 2 skipped: no
 * session, 3 skipped: inside a library call, 4 skipped: exception or nested
 * halt. This is the one exception to "the halter never calls the library". */
_Static_assert(XB_HL_NETWORK_GAME == XB_NETWORK_GAME, "halter_logic.h");
_Static_assert(XB_HL_EXCEPTION == XB_E_EXCEPTION, "halter_logic.h");

XB_HALTER_TEXT static void hangup_once(void)
{
    static u32 done;
    u32 st;
    if (done)
        return;
    done = 1;
    /* guard on the ERROR code (bugG-review item 1): an exception with an
     * unreadable frame has PC KIND 3, not 0 */
    st = xb_hangup_decision(xb_g.game_type, xb_g.info != XB_NULL, xb_lib_depth,
                            rec_val[F_ERROR], rec_ok[F_NESTED] ? rec_val[F_NESTED] : 0);
    if (st == XB_HU_SENT)
        st = XB_HU_ATTEMPT;
    SET(F_HANGUP, st);
    if (st != XB_HU_ATTEMPT)
        return;
    render(0);                       /* show "attempting" before the call */
    xb_hangup_modem();
    SET(F_HANGUP, XB_HU_SENT);
}

XB_HALTER_TEXT static void display(void) __attribute__((noreturn));
XB_HALTER_TEXT static void display(void)
{
    u32 page = 0, n, dwell;
    vdp2_text_setup();
    rec_state = 2;
    render(0);                       /* first page before anything else */
    hangup_once();
    for (;;) {
        render(page);
        wait_vblank_edge();
        VDP2_REG(VDP2_BGON) = 0x0101;
        VDP2_REG(VDP2_TVMD) = (u16)(VDP2_REG(VDP2_TVMD) | 0x8000);
        dwell = P->page_vbls ? P->page_vbls : 480;
        for (n = 0; n < dwell; n++)
            wait_vblank_edge();
#ifdef XB_HALTER_PORT_PAGE
        page = page + 1 < XB_HALTER_NPAGES ? page + 1 : 0;
#else
        page = (page + 1) & 3;
#endif
    }
}

/* ---------------------------------------------------------- entries --- */

XB_HALTER_TEXT void xb_halt_main(u32 code, u32 pc, u32 sr, u32 sp, u32 kind)
{
    xb_sr_mask();
    if (rec_state != 0) {
        /* fault while capturing or displaying: keep the FIRST failure */
        rec_val[F_NESTED] = code;
        rec_ok[F_NESTED] = 1;
        quiesce();               /* the first fault may have hit mid-capture */
        display();
    }
    rec_state = 1;
    capture(code, pc, sr, sp, kind);
    quiesce();
    display();
}

/* old_sp = r15 at exception entry. The frame (@old_sp = PC, @old_sp+4 = SR,
 * SH7604_Hardware.txt l.4080-4081) is read only if old_sp is aligned RAM:
 * reading a wild SP in the stub would raise another address error. */
XB_HALTER_TEXT void xb_halt_exception(u32 vec, u32 old_sp)
{
    u32 pc = XB_PC_UNKNOWN, sr = 0, kind = XB_PCK_NONE;
    if (aligned_ram((const void *)old_sp) && aligned_ram((const void *)(old_sp + 4))) {
        pc = XB_REG32(old_sp);
        sr = XB_REG32(old_sp + 4);
        kind = XB_PCK_FAULT;
    }
    xb_halt_main(XB_E_EXCEPTION | (vec & 0xFF), pc, sr, old_sp + 8, kind);
}

XB_HALTER_TEXT void xb_halt_stall_c(u32 sp)
{
    u32 pc = xb_g.pending_pc;
    (void)sp;
    xb_halt_main(xb_g.pending_code ? xb_g.pending_code : XB_E_STALL, pc, 0, 0,
                 pc == XB_PC_UNKNOWN ? XB_PCK_NONE : XB_PCK_INTERRUPTED);
}

XB_HALTER_TEXT void xb_halter_install(void)
{
    XB_HALTER_RODATA static void (*const handler[XB_NVEC])(void) = {
        xb_exc_v4, xb_exc_v6, xb_exc_v9, xb_exc_v10 };
    XB_HALTER_RODATA static const u8 vec[XB_NVEC] = { 4, 6, 9, 10 };
    u32 sr = xb_get_sr(), vbr, i;

    xb_sr_mask();
    vbr = xb_get_vbr();
    for (i = 0; i < XB_NVEC; i++) {
        u32 slot = vbr + ((u32)vec[i] << 2);
        XB_REG32(slot) = (u32)handler[i];
        XB_REG32(XB_CT(slot)) = (u32)handler[i];      /* both aliases, as DH */
    }
    xb_set_sr(sr);
}
