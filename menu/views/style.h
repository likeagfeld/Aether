/* menu/views/style.h -- see style.c. BSD-3-Clause. */
#ifndef OM_STYLE_H
#define OM_STYLE_H
#include <stdint.h>
#include "sgl.h"
#include "uiview.h"

extern om_style g_style;
uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t a255);
extern uint16_t g_bar_base, g_hair_base[2];
extern uint16_t g_wordmark_in, g_content_in;
#define OV_DIM    120
#define VEIL_MASK (NBG1ON | NBG2ON | BACKON)
extern uint16_t g_content_in_full;
extern int16_t g_veil[3];
extern uint16_t g_veil_opening;
void veil_update(uint32_t op);
static inline uint32_t to255(uint16_t f256) { return (f256 * 255u) >> 8; }
void hair_update(uint16_t f256);
void bar_update(uint16_t f256);
void style_update(void);
#endif
