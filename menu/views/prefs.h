/* menu/views/prefs.h -- see prefs.c. BSD-3-Clause. */
#ifndef OM_PREFS_H
#define OM_PREFS_H
#include <stdint.h>
#include "card.h"
#include "sgl.h"

void apply_sort_filter(const om_card *c);
void settle_saves_mode(int ask);
#define ACT(a) (1u << (a))
uint16_t overlay_keys(Uint16 p, uint16_t a);
void pad_map_changed(void);
void apply_sound_settings(void);
void save_settings(void);
void show_theme(uint16_t i);
void apply_theme(uint16_t i);
void close_overlay(const om_card *c, int flags, uint8_t kind);
int settings_key(uint16_t k, Uint16 p);
#endif
