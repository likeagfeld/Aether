/* menu/src/settings.h -- SETTINGS.INI. The settings are listed in contract/settings.json, from which settings_list.h and
 * .c are made; the merge-writer keeps every other line of the file byte-for-byte. BSD-3-Clause. */
#ifndef OM_SETTINGS_H
#define OM_SETTINGS_H
#include <stdint.h>
#include "remap.h"
#include "settings_list.h"
#define OM_SETTINGS_MAX 8192u

typedef struct {
    OM_SETTINGS_FIELDS
    om_remap pad;          /* the button map (remap.h); always a permutation after om_settings_parse */
    char anim_bad[16];     /* an unrecognised anim= value as read ("" = none), for a named message */
    char bad_key[16];      /* the first key whose value was not recognized ("" = none) */
    uint8_t pad_bad;       /* 1 = the pad_* keys named one button twice: defaults used */
    uint8_t other;         /* 1 = om_settings_other was applied: saves is the other-menu choice */
    uint8_t saves_main;    /* then: the file's saves= value, written back as it was */
} om_settings;

enum { OM_KIND_TEXT, OM_KIND_SWITCH, OM_KIND_CHOICE, OM_KIND_NUMBER, OM_KIND_REGIONS, OM_KIND_BUTTON };
#define OM_SETF_REPORT  1u      /* a value it doesn't know goes into bad_key */
#define OM_SETF_WHEN_ON 2u      /* written only while it is on */
/* number: what the field holds; label: what the menu shows (NULL: never shown) */
typedef struct { const char *value, *label; uint8_t number; } om_choice;
typedef struct {
    const char *key;
    const om_choice *choices;   /* a text's: its default alone */
    uint8_t kind, at;           /* at: its field's place in om_settings */
    uint8_t def, min, max;      /* max: a number's highest, a text's longest, how many choices */
    uint8_t flags;
} om_setting;
extern const om_setting om_setting_list[OM_SET_COUNT];
extern const char *const om_button_label[OM_ACT_COUNT];

void om_settings_default(om_settings *s);
/* This run was launched from another menu: saves becomes the other-menu choice. Once; a second call changes nothing. */
void om_settings_other(om_settings *s);
int om_settings_parse(om_settings *s, const char *text, uint32_t len);
int om_settings_merge(const om_settings *s, const char *old, uint32_t old_len, char *out, uint32_t cap, uint32_t *out_len);
/* A choice or switch (id: OM_SET_*) and a number its field holds; a number it doesn't have counts as the default. */
const char *om_setting_value(uint8_t id, uint8_t number);           /* as in the file */
const char *om_setting_label(uint8_t id, uint8_t number);           /* as the menu shows it */
uint8_t om_setting_next(uint8_t id, uint8_t number, int dir);       /* the choice after it (dir < 0: before), round */
uint8_t om_region_mask(const char *letters);
#endif
