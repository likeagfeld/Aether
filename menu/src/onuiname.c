/* menu/src/onuiname.c -- the name keyboard. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

const char om_onui_keys[] = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ_";
#define LAST_ROW 4                      /* < > Delete Done */
static const uint8_t k_row_starts[LAST_ROW + 1] = { 0, 10, 20, 30, OM_KEY_LT };   /* each key row's first key */

void onui_name_open(om_onui *ui, const char *name)
{   /* from name, the cursor after it, on A */
    onui_copy_name(ui->edit, name);
    ui->cur = (uint8_t)strlen(ui->edit);
    ui->key = k_row_starts[1];
    onui_go_to(ui, OM_SC_NAME, 0);
}

static void name_cancel(om_onui *ui)
{   /* renaming: back to Online settings; the first time: the call hung up */
    if (ui->sess.st == OM_SS_ONLINE) onui_go_to(ui, OM_SC_SETTINGS, 1);
    else { onui_go_offline(ui); onui_ask_link(ui, OM_LA_DISCONNECT, 0, 0); }
}

static uint8_t key_row(uint8_t key)
{
    uint8_t row = 0;
    while (row < LAST_ROW && key >= k_row_starts[row + 1]) row++;
    return row;
}

static uint8_t row_end(uint8_t row) { return row < LAST_ROW ? k_row_starts[row + 1] : OM_KEY_N; }

static uint8_t key_above(uint8_t row, uint8_t column)
{   /* the last row's keys as columns of the rows above: < > under 1 2, Delete under 3-6, Done under 7-0 */
    uint8_t len;
    if (row == LAST_ROW) column = (uint8_t)(column < 2 ? column : column == 2 ? 2 : 6);
    row--;
    len = (uint8_t)(row_end(row) - k_row_starts[row]);
    return (uint8_t)(k_row_starts[row] + (column < len ? column : len - 1u));
}

static uint8_t key_below(uint8_t row, uint8_t column)
{
    uint8_t len;
    if (row + 1 == LAST_ROW) return (uint8_t)(OM_KEY_LT + (column < 2 ? column : column < 6 ? 2 : 3));
    row++;
    len = (uint8_t)(row_end(row) - k_row_starts[row]);
    return (uint8_t)(k_row_starts[row] + (column < len ? column : len - 1u));
}

static void key_move(om_onui *ui, uint16_t keys)
{   /* no wrap */
    uint8_t row = key_row(ui->key), column = (uint8_t)(ui->key - k_row_starts[row]);
    if ((keys & OM_PK_LEFT) && column) ui->key--;
    else if ((keys & OM_PK_RIGHT) && ui->key + 1u < row_end(row)) ui->key++;
    else if ((keys & OM_PK_UP) && row) ui->key = key_above(row, column);
    else if ((keys & OM_PK_DOWN) && row < LAST_ROW) ui->key = key_below(row, column);
}

static void insert_letter(om_onui *ui, char letter)
{
    size_t len = strlen(ui->edit);
    if (len >= OM_NAME_MAX) return;
    memmove(ui->edit + ui->cur + 1, ui->edit + ui->cur, len - ui->cur + 1u);
    ui->edit[ui->cur++] = letter;
}

static void delete_letter(om_onui *ui)
{   /* the one before the cursor */
    if (!ui->cur) return;
    memmove(ui->edit + ui->cur - 1, ui->edit + ui->cur, strlen(ui->edit) - ui->cur + 1u);
    ui->cur--;
}

static void name_done(om_onui *ui)
{   /* dimmed while the name is not valid */
    if (!om_name_valid(ui->edit)) return;
    strcpy(ui->me, ui->edit);
    onui_ask_link(ui, OM_LA_NAME, 0, 0);
    if (ui->sess.st == OM_SS_ONLINE) onui_go_to(ui, OM_SC_SETTINGS, 1);
}

static void use_key(om_onui *ui, uint8_t key)
{
    switch (key) {
    case OM_KEY_LT: if (ui->cur) ui->cur--; break;
    case OM_KEY_GT: if (ui->edit[ui->cur]) ui->cur++; break;
    case OM_KEY_DEL: delete_letter(ui); break;
    case OM_KEY_DONE: name_done(ui); break;
    default: insert_letter(ui, om_onui_keys[key]); break;
    }
}

void onui_press_name(om_onui *ui, uint16_t keys)
{   /* X cancels, not C: C is often confirm */
    if (keys & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)) key_move(ui, keys);
    else if ((keys & OM_PK_X) || ((keys & OM_PK_B) && !ui->edit[0])) name_cancel(ui);
    else if (keys & OM_PK_B) delete_letter(ui);
    else if (keys & OM_PK_ST) name_done(ui);
    else if (keys & OM_PK_A) use_key(ui, ui->key);
}
