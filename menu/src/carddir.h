/* menu/src/carddir.h -- the menu's folder on the SD card. BSD-3-Clause. */
#ifndef OM_CARDDIR_H
#define OM_CARDDIR_H
#define OM_CARD_NAME     "aether"
#define OM_CARD_DIR      "/" OM_CARD_NAME          /* no trailing '/': s_chdir and f_stat refuse one */
#define OM_CARD_ROOT     OM_CARD_DIR "/"
#define OM_CARD_OLD_NAME "vibemenu"                /* the folder before the rename: hidden, detected, never written */
#endif
