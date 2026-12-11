/* menu/src/l1gate.h -- the slave-SH-2 hand-off gate's LWRAM words. BSD-3-Clause. */
#ifndef OM_L1GATE_H
#define OM_L1GATE_H
#include "omlayout.h"
#define OM_L1G_BASE    (OM_LW_HANDOFF + 0x810u)
#define OM_L1G_REQ     0x534C5647u     /* "SLVG": word 0, set by the gate harness */
#define OM_L1G_PRE     0x50524531u     /* "PRE1": word 1 while phase 1 waits */
#define OM_L1G_HALT    0x484C5444u     /* "HLTD": word 1 once halted before step 9 */
#define OM_L1G_FRAMES  600u            /* phase 1 lasts 600 V-blanks (~10 s) */
/* word 2: the launcher's om_smpc_sshoff rc (0 = slave off); word 3: "LSSH" once the launcher has issued it */
#define OM_L1G_LSSH    0x4C535348u
#define OM_L1_CHEAT_WORD 0x060E0000u
#define OM_L1_SWEEP      (OM_LW_HANDOFF + 0x808u)
#endif
