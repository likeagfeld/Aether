/* menu/app/onabi.h -- Aether Online's overlay. BSD-3-Clause. */
#ifndef OM_ONABI_H
#define OM_ONABI_H
#include <stdint.h>
#include "uiview.h"
#include "browse.h"

#define OM_ON_MAGIC    "OMSATONL"
#define OM_ON_VERSION  13u
#define OM_ON_ISO_NAME "ONLINE.BIN"         /* in the menu disc's root directory */

/* tick / press results */
#define OM_ON_F_SCREEN 1u                   /* an Online screen or dialog owns the keys and the picture */
#define OM_ON_F_ON     2u                   /* not offline: the menu ticks it every frame (the link's poll) */
#define OM_ON_F_MOVE   4u                   /* the press's sound */
#define OM_ON_F_OK     8u
#define OM_ON_F_BACK   16u
#define OM_ON_F_BODY   32u                  /* an Online screen covers the library (not a dialog over it): no panels */
#define OM_ON_F_ISTL   64u                  /* the connect screen: the start-up interstitial's scene (interstitial.h) */
#define OM_ON_F_LAUNCH 128u                 /* launch: the game may start now (else "Disconnect to play this?" shows) */
#define OM_ON_F_GO     256u
#define OM_ON_F_CHIP   512u                 /* online in the library: the status chip over the menu's header */
#define OM_ON_F_PICK   1024u
#define OM_ON_F_CLASSIC  2048u
#define OM_ON_F_ROOM   4096u
#define OM_ON_F_RESORT 8192u
#define OM_ON_F_HOLD   16384u               /* on the way back to the room, its call kept: the return's picture stays, badge() is
                                             * a word about a wait ("": none) */
#define OM_ON_KEY_ROW  0x0001u              /* press: A on the library's Online row (SGL's PER_DGT_* leave bit 0 free) */
#define OM_ON_KEY_PICK 0x0002u              /* press: A on a game while OM_ON_F_PICK (om_online_keep.idx, bit 1 free) */
#define OM_ON_KEY_AUTO 0x0004u              /* press: at boot, Online settings' "Go online at start" (bit 2 free) */
#define OM_ON_KEY_HOST (OM_ON_KEY_PICK | OM_ON_KEY_ROW)
#define OM_ON_KEY_BACK (OM_ON_KEY_AUTO | OM_ON_KEY_ROW)

typedef struct {
    char magic[8];
    uint32_t version;
    uint32_t img_len;                       /* bytes of the file: header, code, data */
    uint32_t bss_start, bss_end;            /* zeroed by the menu before init */
    int (*init)(void);                      /* < 0: Online could not start */
    uint32_t (*tick)(uint32_t frame);       /* once a frame while OM_ON_F_ON (the link's poll); OM_ON_F_* */
    uint32_t (*press)(uint16_t press, uint16_t rep);   /* fresh presses (SGL PER_DGT_* bits, or OM_ON_KEY_ROW) */
    void (*draw)(const om_style *s, uint16_t vis, uint32_t frame, uint32_t fps);   /* inside the menu's frame, while
                                             * OM_ON_F_SCREEN; fps x100 for the marquees, 0: Animations Off */
    const char *(*badge)(void);             /* the Online row's line: "OFF", "ONLINE . n", "n INVITE" */
    void (*prelaunch)(void);
    void (*shutdown)(void);                 /* hang up, the UART released */
    uint32_t (*launch)(uint8_t kind);
} om_on_hdr;

/* the call across a launch (prelaunch writes it; init reads it after a failed or canceled one: the overlay was read
 * again): resident in the menu (online.c), so it outlives OM_LW_ONLINE */
typedef struct {
    uint32_t game;                          /* the game LOADING named (0: none) */
    uint8_t up;                             /* a call was left up for the game */
    uint8_t cwx;                            /* OM_ON_F_GO: the room's game boots with CWX (ONLINE.IDX), else JHL */
    uint16_t idx;                           /* OM_ON_F_GO: the LIBRARY.IDX entry to launch; at launch: the entry starting */
    uint8_t debug;
    uint8_t cart_id;                        /* the cartridge's ID byte as the menu started (main.c) */
    char room_of[13];                       /* OM_ON_F_GO: the room's host ("": ours), for the way back's line */
    uint8_t relist;                         /* g_card.lib is another list now (no drive: the helper's games) */
} om_on_keep;
extern om_on_keep om_online_keep;
#define OM_CART_RAM4 0x5Cu                 /* cart_id with the 4 MB RAM cartridge */
extern om_browse_fill_fn om_online_fill;   /* OM_ON_F_ROOM's list: ONLINE.BIN's, set before it raises the flag */
#endif
