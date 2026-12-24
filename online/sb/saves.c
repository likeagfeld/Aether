/* saves.c - see saves.h. */

#include "bupraw.h"
#include "saves.h"
#include "sbc.h"

#define SEND_TRIES 3

bool saves_send(const uint8_t* save, int n)
{
    for (int i = 0; i < SEND_TRIES; i++) {
        if (sbc_save_put(save, n)) return true;
        if (sbc_error == SB_E_CALL_ENDED) break;
    }
    return false;
}

int saves_take(uint8_t (*rd)(uint32_t i), const char* name, uint8_t* save, int max, bool* own)
{
    bool ours = false;
    int mine = bupraw_find(rd, name, save, max);
    int got = sbc_save_get(save, max, &ours);
    int n = bupraw_session(save, got, name, max);

    *own = false;
    if (got == SB_SAVE_FAILED || (got > 0 && !n)) return SAVES_FAILED;
    *own = bupraw_own(mine, got, ours);
    return n;
}
