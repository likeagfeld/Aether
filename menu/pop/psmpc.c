/* menu/pop/psmpc.c -- the overlays' backup-library reset guard (bram.c's smpcpad.h calls), linked into POPUP.BIN (Manage
 * saves) and DIAG.BIN (the console setup run). BSD-3-Clause. */
#include "sgl.h"
#include "audio.h"
#include "smpcpad.h"
#include "vdp2theme.h"

/* --- the backup library's reset guard, through SGL (bram.c's smpcpad.h calls): never a raw SMPC command while SGL's
 * per-frame INTBACK owns the SMPC. RESD is read from SGL's status copy (refreshed every frame, rtc.c HWF-40); a change
 * is requested through slRequestCommand and confirmed in that copy within ~10 V-blanks, else it is refused (bram.c then
 * writes nothing). ---------------------------------------------------------------------------------------------- */
int om_smpc_resd(void) { return (Smpc_Status->cond & SMPC_MASK_RESD) ? 1 : 0; }

int om_smpc_cmd_b(uint8_t cmd)
{
    int want = cmd == OM_SMPC_RESDISA ? 1 : cmd == OM_SMPC_RESENAB ? 0 : -1;
    uint32_t v0, t;
    if (want < 0) return OM_SMPC_E_BUSY;
    if (om_smpc_resd() == want) return 0;
    for (t = 0; t < 4u && slRequestCommand(want ? SMPC_RESDIS : SMPC_RESENA, SMPC_NO_WAIT) != OK; t++) {
        v0 = om_v2_vblanks();
        while (om_v2_vblanks() == v0) om_audio_tick_low();   /* the music refilled while it waits */
    }
    for (t = 0; t < 12u; t++) {
        v0 = om_v2_vblanks();
        while (om_v2_vblanks() == v0) om_audio_tick_low();   /* the music refilled while it waits */
        if (om_smpc_resd() == want) return 0;
    }
    return OM_SMPC_E_BUSY;
}
