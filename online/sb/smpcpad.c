/* smpcpad.c - see smpcpad.h. */

#include "nlc.h"
#include "sbc.h"
#include "smpcpad.h"

#ifndef REG8                     /* host tests map the SMPC registers onto an array */
#define REG8(a) (*(volatile uint8_t*)(a))
#endif

#define TAP_STATUS  0x16         /* a port's status byte: multitap ID 1, six sockets (SMPC manual, Table 3.21) */
#define TAP_SOCKETS 6

bool g_pad_busy;
uint8_t g_pad_id[PAD_IDS];
int g_pad_ids;
#ifdef SB_P2LINK
bool pad_port2_link;
static bool s_asked_one;         /* the request in flight asked port 1 only: its answer has one block */
#define ASKED(v) (s_asked_one = (v))
#else
#define s_asked_one false
#define ASKED(v) ((void)(v))
#endif

bool smpc_idle(void)
{
    for (uint32_t i = 0; i < 200000u; i++)
        if (!(REG8(SMPC_SF) & 1)) return true;
    return false;
}

void pad_begin(void)
{
    REG8(SMPC_SF) = 1;
    REG8(SMPC_IREG(0)) = 0x00;   /* no SMPC status */
    ASKED(pad_port2_link);
    REG8(SMPC_IREG(1)) = s_asked_one ? 0xC8 : 0x08;   /* peripheral data, 15-byte mode; a port 2 the link has: 0-byte mode */
    REG8(SMPC_IREG(2)) = 0xF0;
    REG8(SMPC_COMREG) = 0x10;    /* INTBACK */
    g_pad_busy = true;
}

void pad_ids_read(void)
{
    int n = 0;
    for (int port = 0, o = 0; port < (s_asked_one ? 1 : 2) && o < 32; port++) {
        int k = REG8(SMPC_OREG(o++)) & 0x0F;
        if (!k && n < PAD_IDS) g_pad_id[n++] = 0xFF;
        for (; k && o < 32 && n < PAD_IDS; k--) {
            uint8_t id = REG8(SMPC_OREG(o));
            o += id == 0xFF ? 1 : 1 + (id & 0x0F);
            g_pad_id[n++] = id;
        }
    }
    g_pad_ids = n;
}

/* The buttons on a multitap's pads; o goes behind its last socket. An empty socket is FFh, an unknown device F0h to FEh: neither has data. */
static uint16_t tap_held(int* o)
{
    uint16_t held = 0;
    for (int k = 0; k < TAP_SOCKETS && *o < 32; k++) {
        uint8_t id = REG8(SMPC_OREG(*o));
        if ((id == 0x02 || id == 0x16) && *o + 2 < 32)
            held |= (uint16_t)~((REG8(SMPC_OREG(*o + 2)) << 8) | REG8(SMPC_OREG(*o + 1)));
        *o += id >= 0xF0 ? 1 : 1 + (id & 0x0F);
    }
    return held;
}

/* The bench's virtual pad may sit on port 2. So may the WiFi adapter: to the SMPC it has no ID of its own, and read
 * inside one of its frames it can show a pad's (pad_port2_link, set by the link before its first frame). */
uint16_t pad_collect(void)
{
    uint16_t held = 0;
    g_pad_busy = false;
    int o = 0;
    /* 0-byte mode: no block for port 2. Behind a tap its pad may be cut off: it needs four of the 32 bytes. */
    for (int port = 0; port < (s_asked_one ? 1 : 2) && o < 29; port++) {
        uint8_t st = REG8(SMPC_OREG(o++));
        if (st == TAP_STATUS) { held |= tap_held(&o); continue; }
        if ((st & 0xF0) != 0xF0 || (st & 0x0F) == 0) continue;
        uint8_t id = REG8(SMPC_OREG(o));
        uint16_t raw = (uint16_t)((REG8(SMPC_OREG(o + 2)) << 8) | REG8(SMPC_OREG(o + 1)));
        if ((st & 0x0F) == 1 && (id == 0x02 || id == 0x16)) held |= (uint16_t)~raw;
        o += 1 + (id & 0x0F);
    }
    if (REG8(SMPC_SR) & 0x20) REG8(SMPC_IREG(0)) = 0x40;   /* break the rest */
    return held | sbc_remote_pad(g_frames);
}

bool pad_combo(uint16_t held, uint32_t frame)
{
    static bool on, fired;
    static uint32_t since;
    if ((held & PAD_ABCS) != PAD_ABCS) { on = fired = false; return false; }
    if (!on) { on = true; since = frame; return false; }
    if (fired || frame - since < PAD_COMBO_FRAMES) return false;
    fired = true;
    return true;
}
