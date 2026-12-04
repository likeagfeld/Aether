/* menu/app/onabi.h -- Aether Online's overlay: what the menu (online.c, HWRAM) and ONLINE.BIN (menu/app/onnet.c with
 * R11's client online/ and saturn-io, and the screens menu/src/on*.c, linked to run in LWRAM at OM_LW_ONLINE) agree on.
 * ONLINE.BIN is built in the menu's own --app step against menu.elf's symbols and shipped in the menu's disc image;
 * tools/sbuild.py patches its CRC-32 into the menu's om_online_crc word, so a menu only ever runs the overlay it was
 * built with. A launch overwrites 0x200000.., so the overlay is never assumed alive after one. BSD-3-Clause. */
#ifndef OM_ONABI_H
#define OM_ONABI_H
#include <stdint.h>
#include "uiview.h"
#include "browse.h"

#define OM_ON_MAGIC    "OMSATONL"
#define OM_ON_VERSION  7u          /* 4: launch (the launch gate), om_online_keep; 5: GO, CHIP, keep.idx; 6: PICK; 7: ROOM */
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
#define OM_ON_F_GO     256u                 /* the room's game started (the helper's LOAD): launch library entry
                                             * om_online_keep.idx, with the call kept */
#define OM_ON_F_CHIP   512u                 /* online in the library: the status chip over the menu's header */
#define OM_ON_F_PICK   1024u                /* New room's game: the library picks it (its online folder revealed at
                                             * om_online_keep.idx); A sends OM_ON_KEY_PICK, B goes to Online */
#define OM_ON_F_XBAND  2048u                /* A on the Lobby's "Classic NetLink / XBAND games": the library opens
                                             * its XBAND & NetLink folder (om_browse_open_bucket(OM_BK_XBAND)), once */
#define OM_ON_F_ROOM   4096u                /* with PICK: a room's Change game, om_online_fill's list (browse.h
                                             * om_browse_open_fill); A on a row it takes sends OM_ON_KEY_PICK */
#define OM_ON_KEY_ROW  0x0001u              /* press: A on the library's Online row (SGL's PER_DGT_* leave bit 0 free) */
#define OM_ON_KEY_PICK 0x0002u              /* press: A on a game while OM_ON_F_PICK (om_online_keep.idx, bit 1 free) */
#define OM_ON_KEY_AUTO 0x0004u              /* press: at boot, Online settings' "Go online at start" (bit 2 free) */
#define OM_ON_KEY_BACK (OM_ON_KEY_AUTO | OM_ON_KEY_ROW)   /* press: at boot after a room's game (ONLINE.INI ret=1):
                                             * online at once, on our room (never sent otherwise: ROW is not AUTO's) */

typedef struct {
    char magic[8];
    uint32_t version;
    uint32_t img_len;                       /* bytes of the file: header, code, data */
    uint32_t bss_start, bss_end;            /* zeroed by the menu before init */
    int (*init)(void);                      /* < 0: Online could not start */
    uint32_t (*tick)(uint32_t frame);       /* once a frame while OM_ON_F_ON (the link's poll); OM_ON_F_* */
    uint32_t (*press)(uint16_t press, uint16_t rep);   /* fresh presses (SGL PER_DGT_* bits, or OM_ON_KEY_ROW) */
    void (*draw)(const om_style *s, uint16_t vis, uint32_t frame);   /* inside the menu's frame, while OM_ON_F_SCREEN */
    const char *(*badge)(void);             /* the Online row's line: "OFF", "ONLINE . n", "n INVITE" */
    void (*prelaunch)(void);                /* before LAUNCHER.BIN's body is read: LOADING sent, the UART quiet (launch
                                             * runs it when it lets a game start while online) */
    void (*shutdown)(void);                 /* hang up, the UART released */
    uint32_t (*launch)(uint8_t kind);       /* a game or tool asks to start while online (onsess.h OM_LK_*): flags with
                                             * OM_ON_F_LAUNCH (prelaunch done), or the question shows (OM_ON_F_SCREEN)
                                             * and its A hangs up */
} om_on_hdr;

/* the call across a launch (prelaunch writes it; init reads it after a failed or canceled one: the overlay was read
 * again): resident in the menu (online.c), so it outlives OM_LW_ONLINE */
typedef struct {
    uint32_t game;                          /* the game LOADING named (0: none) */
    uint8_t up;                             /* a call was left up for the game */
    uint16_t idx;                           /* OM_ON_F_GO: the LIBRARY.IDX entry to launch */
} om_on_keep;
extern om_on_keep om_online_keep;
extern om_browse_fill_fn om_online_fill;   /* OM_ON_F_ROOM's list: ONLINE.BIN's, set before it raises the flag */
#endif
