/* menu/views/onsignal.h -- a player's connection on the Online screens, see onsignal.c. BSD-3-Clause. */
#ifndef OM_ONSIGNAL_H
#define OM_ONSIGNAL_H
#include <stdint.h>

void on_conn_words_lost(void);                          /* VRAM was another owner's: the words are made again */
void on_ping_bars(int x, int bottom, uint16_t ms);      /* none while unknown (0 or 0xFFFF) */
uint16_t on_ping_colour(uint16_t ms);
const char *on_conn_text(uint8_t conn);                 /* conn: sbc.h SB_CONN_*; NULL for one we have no word for */
void on_conn_word(uint8_t conn, int x, int base, uint16_t ink, uint16_t paper);
int on_conn_tag(uint8_t conn, int x1, int base, uint16_t ink, uint16_t paper);   /* returns its width, 0: no tag */
#define PING_COLUMN_W 30                                /* 3 bars (8 px), a gap, "120" or "--" */
void on_ping_column(int x1, int y0, int y1, uint16_t ms, uint16_t ink, uint16_t paper);
#endif
