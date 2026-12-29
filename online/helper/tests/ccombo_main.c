/* ccombo_main.c - smpcpad.c on the host for test_combo, the SMPC registers an array (REG8), with sbc.c for PAD.
 * Lines on stdin:
 *   FRAME HELD               pad_combo(HELD, FRAME); prints FRAME when it fires
 *   r FRAME HELD FIELDS      a PAD body (next seq) to sbc_pad_in at FRAME, after a WELCOME with SB_CAP_DEBUG
 *   p FRAME HELD             port 1's pad answers HELD; prints "h FRAME <pad_collect()>", then FRAME if the combo fired
 *   q FRAME HELD KIND HELD2 LINK   as p after a pad_begin(), with port 2 as KIND says: n nothing, p a digital pad
 *                            holding HELD2, m a 6P multitap with that pad in its first connector, a the WiFi
 *                            adapter read inside one of its frames (a pad's ID, HELD2 on the two lines it drives).
 *                            LINK 1: the link has port 2 (pad_port2_link). The answer is laid out as IREG1 asked:
 *                            no block for a port in 0-byte mode (SMPC manual, Figure 3.11). Prints
 *                            "h FRAME <pad_collect()> <IREG1>". LINK 2: the link has port 2 at the request and
 *                            gives it back before the answer is read; LINK 3: the other way round */
#include <stdio.h>
#include <string.h>

#include "nlc.h"
#include "sbc.h"
#include "smpcpad.h"

volatile uint8_t host_smpc[0x80];
uint32_t g_frames, g_fps = 60;

void tick_quiet(void) {}
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
void nlc_drain(void) {}
int saturn_io_read_raw(uint8_t* buf, int max) { return 0; }
int saturn_io_write_raw(const uint8_t* buf, int len) { return len; }
int saturn_io_modem_dcd(void) { return 1; }

static void port1(uint16_t held)
{
    memset((void*)host_smpc, 0, sizeof(host_smpc));
    host_smpc[0x21] = 0xF1;                     /* OREG0: connected, one peripheral */
    host_smpc[0x23] = 0x02;                     /* OREG1: a digital pad, 2 data bytes */
    host_smpc[0x25] = (uint8_t)~held;           /* active low */
    host_smpc[0x27] = (uint8_t)(~held >> 8);
    host_smpc[0x29] = 0xF0;                     /* port 2: nothing */
}

/* The answer to the request pad_begin() just wrote. */
static void both(uint16_t held, char kind, uint16_t held2)
{
    uint8_t ireg1 = host_smpc[0x03];
    int o;
    port1(held);
    host_smpc[0x03] = ireg1;
    o = 0x29;
    if ((ireg1 >> 6) == 3) {                    /* port 2 in 0-byte mode: its block is not there */
        host_smpc[o] = 0xF1;                    /* what an earlier answer left, a pad with every button held: */
        host_smpc[o + 2] = 0x02; host_smpc[o + 4] = 0x00; host_smpc[o + 6] = 0x00;   /* not to be read */
        return;
    }
    if (kind == 'n') { host_smpc[o] = 0xF0; return; }
    if (kind == 'm') {                          /* 16H: a 6P multitap (Table 3.21); its first connector's pad */
        host_smpc[o] = 0x16; o += 2;
    } else {
        host_smpc[o] = 0xF1; o += 2;
    }
    host_smpc[o] = 0x02;
    host_smpc[o + 2] = (uint8_t)~held2;
    host_smpc[o + 4] = (uint8_t)(~held2 >> 8);
}

int main(void)
{
    char line[128];
    unsigned f, held, fields, held2, link;
    char kind;
    uint8_t seq = 0;
    sbc_helper_caps = SB_CAP_DEBUG;
    while (fgets(line, sizeof(line), stdin)) {
        if (sscanf(line, "r %u %x %u", &f, &held, &fields) == 3) {
            uint8_t b[4] = { ++seq, (uint8_t)(held >> 8), (uint8_t)held, (uint8_t)fields };
            g_frames = f;
            sbc_pad_in(b, 4);
        } else if (sscanf(line, "q %u %x %c %x %u", &f, &held, &kind, &held2, &link) == 5) {
            pad_port2_link = link == 1 || link == 2;
            pad_begin();
            both((uint16_t)held, kind, (uint16_t)held2);
            if (link >= 2) pad_port2_link = link == 3;
            g_frames = f;
            uint16_t now = pad_collect();
            printf("h %u %x %x\n", f, now, (unsigned)host_smpc[0x03]);
            if (pad_combo(now, f)) printf("%u\n", f);
        } else if (sscanf(line, "p %u %x", &f, &held) == 2) {
            port1((uint16_t)held);
            g_frames = f;
            uint16_t now = pad_collect();
            printf("h %u %x\n", f, now);
            if (pad_combo(now, f)) printf("%u\n", f);
        } else if (sscanf(line, "%u %x", &f, &held) == 2) {
            if (pad_combo((uint16_t)held, f)) printf("%u\n", f);
        }
    }
    return 0;
}
