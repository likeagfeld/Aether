/*
 * net_api.h -- the ten network calls the glue makes, and the library-shaped data it reads back.
 *
 * LikeAGFeld's glue was written against the old network library's call set; on this disc every call is a plain C
 * function in link.c over Aether's lockstep wire (patches/common/lsnet.h, chan.h, run.h), compiled into the same
 * image. Names, argument and return types are the glue's own; XBErr results are `short`, sign-extended by the
 * caller's (s16) casts as before. Error codes, the game types and the 32-byte info record keep the values the glue
 * was written for.
 *
 * XB_LIB_BASE (the linker script) is the start of link.c's span: the info record lies at XB_LIB_BASE + 0x200 and the
 * receive counts the glue's masked-load drain reads at XB_LIB_BASE + 0x226 / 0x227 (barrier.c).
 */
#ifndef NET_API_H
#define NET_API_H

#include "xb_types.h"

extern const u8 XB_LIB_BASE[];
#define XB_LIB_SPAN 0x2400u     /* link.c's span from XB_LIB_BASE (the glue starts right after it) */

/* game types (xb_init_net) */
#define XB_LOCAL_GAME   0
#define XB_NETWORK_GAME 2

/* results (`short`; the wrappers sign-extend) */
#define XB_NO_ERR                 0
#define XB_SESSION_CLOSED      (-405)
#define XB_NO_DIALTONE         (-416)
#define XB_CONNECTION_LOST     (-421)
#define XB_PARITY_ERROR        (-423)
#define XB_FRAME_ERROR         (-424)
#define XB_OVERRUN_ERROR       (-425)
#define XB_TIMEOUT             (-426)
#define XB_BAD_PACKET          (-601)
#define XB_NO_DATA             (-602)
#define XB_REMOTE_DATA_IN_TRANSIT (-607)
#define XB_OUT_OF_SYNC         (-612)
#define XB_SERIAL_FIFO_ERROR   (-613)
#define XB_MISMATCHED_RATE     (-712)
#define XB_MISMATCHED_SIZES    (-713)

/* the info record, in this order (32 bytes) */
struct xb_info {
    u16 gameDataQueueSize;
    u16 roundTripLatency;
    u16 packetSize;
    u16 errorRecoveriesCount;
    u16 badPacketCount;
    u16 noDataCount;
    u16 redialCount;
    u16 overrunErrorCount;
    u16 parityErrorCount;
    u16 frameErrorCount;
    u32 bytesReadCount;
    u32 bytesWrittenCount;
    u32 packetCount;
};
_Static_assert(sizeof(struct xb_info) == 32, "the 32-byte info record");

struct xb_game_results {
    s32  masterScore;
    s32  slaveScore;
    char userData[32];
};

/* The error callback takes the full register; the glue sign-extends (lockstep.c xb_error_cb). */
typedef void (*xb_error_callback)(u32 raw_err);

/* None may be called from an interrupt handler except xb_vbl_task() (every V-Blank). */
s32  xb_init_net(void);                         /* network or local game: call once */
s32  xb_local_is_master(void);                  /* the room's host */
s32  xb_open_session(s32 size, s32 rate);
s32  xb_exchange(const void *local, void *out_master, void *out_slave);
s32  xb_close_session(void);
const struct xb_info *xb_get_info(void);
void xb_set_error_callback(xb_error_callback cb);
void xb_vbl_task(void);
void xb_hangup_modem(void);
void xb_ready_to_exit(void);

/* 256 zero bytes in .data that the span checksum skips (port.c wc2_span_once); nothing writes them on this disc. */
#define XB_FRONTEND_NAMES_SIZE 256
extern u8 xb_frontend_names[XB_FRONTEND_NAMES_SIZE];

/* > 0 while any network call runs (foreground or xb_vbl_task); the halter hangs up only at 0. */
extern volatile u32 xb_lib_depth;

/* 1 if p lies inside [XB_LIB_BASE, XB_LIB_BASE + XB_LIB_SPAN - len]. */
s32  xb_ptr_in_lib(const void *p, u32 len);

#endif
