/* smpcpad.h - the pads on either port, a multitap's too, through SMPC INTBACK, no SGL and no interrupts. */

#ifndef SMPCPAD_H
#define SMPCPAD_H

#include <stdbool.h>
#include <stdint.h>

#define SMPC_COMREG 0x2010001Fu
#define SMPC_SR     0x20100061u
#define SMPC_SF     0x20100063u
#define SMPC_IREG(n) (0x20100001u + 2u * (n))
#define SMPC_OREG(n) (0x20100021u + 2u * (n))

enum { PAD_B = 1, PAD_C = 2, PAD_A = 4, PAD_START = 8,
       PAD_UP = 16, PAD_DOWN = 32, PAD_LEFT = 64, PAD_RIGHT = 128,
       PAD_L = 0x800, PAD_Z = 0x1000, PAD_Y = 0x2000, PAD_X = 0x4000, PAD_R = 0x8000 };
#define PAD_ABCS (PAD_A | PAD_B | PAD_C | PAD_START)
#define PAD_COMBO_FRAMES 8u

#define PAD_IDS 12
/* The sockets of the read pad_collect() is about to take, a multitap's too, port 1's first: the ID in each, 0xFF none. Apart
 * from it, so the programs that do not ask (the link test, short of RAM) do not carry it. */
void           pad_ids_read(void);
extern uint8_t g_pad_id[PAD_IDS];
extern int     g_pad_ids;
#ifdef SB_P2LINK
extern bool pad_port2_link;      /* the link has port 2 (the WiFi adapter): it is neither asked for nor read */
#else
#define pad_port2_link false     /* a program of the NetLink alone */
#endif
extern bool g_pad_busy;          /* an INTBACK is in flight: pad_collect() owes its answer */

bool     smpc_idle(void);        /* waits a bounded time for the SMPC */
void     pad_begin(void);        /* starts an INTBACK */
uint16_t pad_collect(void);      /* held buttons of every digital or 3D pad, a multitap's too, and sbc_remote_pad's */
/* Feed every pad read: true once per hold, when A+B+C+Start stayed held across reads PAD_COMBO_FRAMES apart. */
bool     pad_combo(uint16_t held, uint32_t frame);

#endif
