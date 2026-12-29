/* menu/views/status.h -- see status.c. BSD-3-Clause. */
#ifndef OM_STATUS_H
#define OM_STATUS_H
#include <stdint.h>
#include "anim.h"
#include "remap.h"
#include "uifont.h"

extern char g_status[OM_TOAST_MSG];
extern uint32_t g_status_serial;
extern om_toast g_toast;
void om_status_show(const char *msg);
void status_queue(const char *msg);
int status_queued(void);
void status_next(void);
void status_auto(const char *msg);
void om_status_soft(const char *msg);
void prepare_toast(void);
void toast_bar(int x0, int y0, int x1, int y1, uint16_t col, int z);
void toast_offer(void);
void draw_footer(void);
extern const uint16_t k_button_mask[OM_BTN_COUNT];
const om_icon *om_act_badge(uint8_t act);
char om_act_letter(uint8_t act);
void hint_badges(void);
void toast_start(void);
void clock_status(void);
void footer_alloc(void);
#endif
