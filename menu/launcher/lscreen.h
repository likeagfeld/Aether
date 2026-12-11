/* menu/launcher/lscreen.h -- the launcher's pages on the loading screen's layout. BSD-3-Clause. */
#ifndef OM_LSCREEN_H
#define OM_LSCREEN_H
#include <stdint.h>

#define OM_LS_X0     16                 /* the text column (LD_TEXT) */
#define OM_LS_X1     181
#define OM_LS_W      (OM_LS_X1 - OM_LS_X0 + 1)
#define OM_LS_LINES  4                  /* body lines, 11 px apart from y 142 */

/* the whole page: left column cleared, label (letter-spaced, with its underline), title (two lines at most), the
 * wordmark and the cover (dimmed when dim) */
void om_ls_page(const char *label, const char *title, int cover_dim);
void om_ls_title(const char *title);                     /* the title again (one or two lines) */
void om_ls_meta(int line, const char *s, uint16_t c);   /* line 0 or 1, under the title */
void om_ls_line(int i, const char *s, uint16_t c);      /* body line 0..OM_LS_LINES-1 */
void om_ls_bar(uint32_t num, uint32_t den);             /* den 0: no bar */
void om_ls_status(const char *s, uint16_t c);           /* the hint row */
void om_ls_hints(int x, int base, int x1, const char *s, uint16_t c);
#endif
