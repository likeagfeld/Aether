/* menu/launcher/chedit.h -- the cheat editor's model. BSD-3-Clause. */
#ifndef OM_CHEDIT_H
#define OM_CHEDIT_H
#include <stdint.h>
#include "cheatpak.h"

/* the launcher pad's bits (smpcpad.c: SGL's PER_DGT_* layout, SL_DEF.H:1250-1262) */
#define OM_CK_R     (1u << 15)
#define OM_CK_L     (1u << 14)
#define OM_CK_D     (1u << 13)
#define OM_CK_U     (1u << 12)
#define OM_CK_START (1u << 11)
#define OM_CK_A     (1u << 10)
#define OM_CK_C     (1u << 9)
#define OM_CK_B     (1u << 8)
#define OM_CK_X     (1u << 6)
#define OM_CK_Y     (1u << 5)
#define OM_CK_Z     (1u << 4)
#define OM_CK_TR    (1u << 7)      /* the R trigger (PER_DGT_TR): the checklist's next page */
#define OM_CK_TL    (1u << 3)      /* the L trigger (PER_DGT_TL): its previous page */
#define OM_CK_REP   (1u << 0)      /* with U/D: a held key's repeat -- a list stops at its ends, a fresh press wraps */

enum { OM_CE_LIST, OM_CE_NAME, OM_CE_CODE, OM_CE_CODES, OM_CE_VARS };
/* what the last key did (the view's message line) */
enum { OM_CEM_NONE, OM_CEM_FULL, OM_CEM_BAD, OM_CEM_READONLY, OM_CEM_KAI, OM_CEM_FILEFULL, OM_CEM_ASK, OM_CEM_NAME,
       OM_CEM_LABEL, OM_CEM_LAST, OM_CEM_REQ };   /* OM_CEM_REQ: a required cheat (OM_CH_REQ), not switched */
#define OM_CE_VIS   15u            /* rows on screen */
#define OM_CE_FIELDS 13u           /* 8 address digits, 4 value digits, the type */

typedef struct {
    om_ch_file *f;
    uint8_t page, ro, dirty, armed, msg, why, field, is_new, npos;
    uint8_t vpage;                 /* the view's rows: top / ctop's window and a page's step; 0: OM_CE_VIS */
    uint16_t row, top, crow, ctop, cheat, code, cap;
    uint32_t addr; uint16_t val; uint8_t cmd;
    char name[OM_CH_MAX_NAME + 1];
} om_ced;

/* file_state: 0 read, 1 none (a new record), 2 corrupt (read only) */
void om_ced_open(om_ced *e, om_ch_file *f, int file_state);
/* one press (OM_CK_*): 1 = B on the list (done: save when e->dirty), else 0 */
int om_ced_key(om_ced *e, uint16_t keys);
uint32_t om_ced_active(const om_ced *e);
/* "30 - 29 = 1 SLOT LEFT" */
void om_ced_slots(const om_ced *e, char *out, uint32_t cap);
#define OM_CED_ROW 96u
void om_ced_row_text(const om_ced *e, uint32_t i, char *out, uint32_t cap);
void om_ced_row_state(const om_ced *e, uint32_t i, char *out, uint32_t cap);
int om_ced_is_var(const om_ced *e);
uint32_t om_ced_left(const om_ced *e);
void om_ced_var_text(const om_ced *e, uint32_t v, char *name, uint32_t ncap, char *amt, uint32_t acap);
void om_ced_vars_head(const om_ced *e, char *head, uint32_t hcap, char *corner, uint32_t ccap);
/* the CODE page's line, "ADDR:VALUE:TYPE" with the cursor's digit index (0..12) */
void om_ced_code_text(const om_ced *e, char out[18]);
extern const uint8_t om_ced_types[4];   /* 0x00, 0x01, 0x03, 0x0D */

void om_ced_put_u(char **o, uint32_t v);
#endif
