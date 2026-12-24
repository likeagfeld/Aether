/* saves.c - see saves.h. With SB_CAP_SAVE_PACKED a save goes by its CRC first and then packed (savepack.h); without it
 * plain, in sbc_save_put's and sbc_save_get's pieces. */

#include <string.h>

#include "savepack.h"
#include "saves.h"
#include "sbc.h"

#define SEND_TRIES 3

typedef char fits_savepack[SAVES_MAX == SAVEPACK_MAX ? 1 : -1];

static uint8_t         s_packed[SAVES_MAX];
static savepack_work_t s_work;

static bool send_packed(const uint8_t* save, int n)
{
    uint32_t crc = sbc_disc_id(save, (uint32_t)n);
    int have = sbc_save_have(n, crc);
    if (have) return have > 0;
    int packed = savepack(save, n, s_packed, n - 1, &s_work);
    return sbc_save_zput(packed ? s_packed : save, packed ? packed : n, n, crc);
}

bool saves_send(const uint8_t* save, int n)
{
    bool pack = (sbc_helper_caps & SB_CAP_SAVE_PACKED) != 0;
    for (int i = 0; i < SEND_TRIES; i++) {
        if (pack && i < SEND_TRIES - 1 ? send_packed(save, n) : sbc_save_put(save, n)) return true;
        if (sbc_error == SB_E_CALL_ENDED) break;
    }
    return false;
}

/* This console's file is in save (mine bytes): when it is the session's own, nothing more is read. */
static int take_packed(uint8_t* save, int max, int mine, uint32_t mine_crc, bool* ours, uint32_t* crc)
{
    sb_save_head_t h;
    int got;
    if (mine > 0) {
        if ((got = sbc_save_zget(0, max, &h)) < 0) return got;
        if (h.own && h.total == mine && h.crc == mine_crc) { *ours = true; *crc = h.crc; return mine; }
    }
    if ((got = sbc_save_zget(s_packed, max, &h)) < 0) return mine > 0 ? SB_SAVE_FAILED : got;   /* there was one */
    if (h.packed < h.total) got = savepack_unpack(s_packed, got, save, max);
    else memcpy(save, s_packed, (size_t)got);
    if (got != h.total) return SB_SAVE_FAILED;
    *crc = sbc_disc_id(save, (uint32_t)got);
    if (got && *crc != h.crc) return SB_SAVE_FAILED;
    *ours = h.own;
    return got;
}

int saves_take(uint8_t (*rd)(uint32_t i), const char* name, uint8_t* save, int max, bool* own)
{
    bool ours = false;
    uint32_t mine_crc = 0, crc = 0;

    *own = false;
    if (max > SAVES_MAX) return SAVES_FAILED;
    int got, mine = bupraw_find(rd, name, save, max);
    if (mine > 0) mine_crc = sbc_disc_id(save, (uint32_t)mine);
    if (sbc_helper_caps & SB_CAP_SAVE_PACKED) {
        got = take_packed(save, max, mine, mine_crc, &ours, &crc);
    } else {
        got = sbc_save_get(save, max, &ours);
        if (got > 0) crc = sbc_disc_id(save, (uint32_t)got);
    }
    int n = bupraw_session(save, got, name, max);
    if (got == SB_SAVE_FAILED || (got > 0 && !n)) return SAVES_FAILED;
    *own = bupraw_own(mine, mine_crc, got, crc, ours);
    return n;
}
