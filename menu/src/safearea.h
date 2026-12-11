/* menu/src/safearea.h -- the overscan. BSD-3-Clause. */
#ifndef OM_SAFEAREA_H
#define OM_SAFEAREA_H
#include <stdint.h>
enum { OM_OVS_OFF, OM_OVS_STD, OM_OVS_LARGE, OM_OVS_MAX, OM_OVS_COUNT };
int om_safe_margin(uint8_t level);       /* 0, 8, 16, 24; out of range -> 8 */
const char *om_safe_key(uint8_t level);  /* "off" "8" "16" "24" */
const char *om_safe_label(uint8_t level);/* "Off" "8 px" "16 px" "24 px" */

#define OM_SAFE_DESIGN 8                /* the margin the layout table is authored at (layout.h, test_layout) */
#define OM_SAFE_BOOT   24               /* boot screens (animation tag, interstitial) always sit inside this */
typedef struct { uint8_t level, ident; int16_t m; } om_safe;
extern om_safe g_om_safe;               /* the level in force; starts at Standard */
void om_safe_set(om_safe *t, uint8_t level);   /* out of range -> Standard */
int om_safe_x(const om_safe *t, int e); /* a design edge -> a screen edge */
int om_safe_y(const om_safe *t, int e);
void om_safe_rect(const om_safe *t, int x0, int y0, int x1, int y1, int out[4]);
/* Equal to the clamped forms wherever those do not clamp. */
int om_safe_xu(const om_safe *t, int e);
int om_safe_yu(const om_safe *t, int e);
void om_safe_rect_u(const om_safe *t, int x0, int y0, int x1, int y1, int out[4]);
#endif
