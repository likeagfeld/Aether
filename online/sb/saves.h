/* saves.h - a lockstep session's shared save, as this console sends its own and takes the host's (sbc.h, bupraw.h). */

#ifndef SAVES_H
#define SAVES_H

#include <stdbool.h>
#include <stdint.h>

#include "bupraw.h"

/* Our save for this disc (n 0: there is none) to the helper; tried again while the line has not ended. */
bool saves_send(const uint8_t* save, int n);

/* The session's save into save (max bytes, at most SAVES_MAX) before GO: its length, 0 when the session has none, or SAVES_FAILED when it
 * did not arrive or is not this disc's: never start then, the others may have it. rd, name: this console's own file.
 * *own: the game may write that file. */
#define SAVES_FAILED (-1)
#define SAVES_MAX (BUPRAW_DIR + 0x3000)
int saves_take(uint8_t (*rd)(uint32_t i), const char* name, uint8_t* save, int max, bool* own);

#endif
