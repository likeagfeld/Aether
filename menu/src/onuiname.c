/* menu/src/onuiname.c -- the name keyboard. BSD-3-Clause. */
#include <string.h>
#include "onuiparts.h"

const char om_onui_keys[] = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ_";
static const uint8_t k_row_starts[5] = { 0, 10, 20, 30, OM_KEY_LT };   /* each key row's first key */

void onui_name_open(om_onui *ui, const char *name)
{   /* from name, the cursor after it, on A */
    onui_copy_name(ui->edit, name);
    ui->cur = (uint8_t)strlen(ui->edit);
    ui->key = 10;
    ui->sc = OM_SC_NAME;
    ui->sel = 0;
}

static void name_cancel(om_onui *ui)
{   /* renaming: back to Online settings; the first time: the call hung up */
    if (ui->sess.st == OM_SS_ONLINE) onui_go_to(ui, OM_SC_SETTINGS, 1);
    else { onui_go_offline(ui); onui_ask_link(ui, OM_LA_DISCONNECT, 0, 0); }
}

static void key_move(om_onui *ui, uint16_t keys)
{   /* the D-pad over the rows (no wrap); < > under 1 2, Delete under 3-6, Done under 7-0 */
    uint8_t row = 0, column, row_len;
    while (row < 4 && ui->key >= k_row_starts[row + 1]) row++;
    column = (uint8_t)(ui->key - k_row_starts[row]);
    row_len = (uint8_t)((row < 4 ? k_row_starts[row + 1] : OM_KEY_N) - k_row_starts[row]);
    if (row == 4) column = (uint8_t)(column < 2 ? column : column == 2 ? 2 : 6);   /* as a column of the rows above */
    if ((keys & OM_PK_LEFT) && ui->key > k_row_starts[row]) ui->key--;
    else if ((keys & OM_PK_RIGHT) && ui->key + 1u < k_row_starts[row] + row_len) ui->key++;
    else if ((keys & OM_PK_UP) && row) {
        row--;
        row_len = (uint8_t)(k_row_starts[row + 1] - k_row_starts[row]);
        ui->key = (uint8_t)(k_row_starts[row] + (column < row_len ? column : row_len - 1u));
    } else if ((keys & OM_PK_DOWN) && row < 4)
        ui->key = (uint8_t)(row < 3 ? k_row_starts[row + 1] + (column < (row < 2 ? 10 : 7) ? column : 6)
                            : OM_KEY_LT + (column < 2 ? column : column < 6 ? 2 : 3));
}

void onui_press_name(om_onui *ui, uint16_t keys)
{
    uint8_t len = (uint8_t)strlen(ui->edit), key = ui->key;
    if (keys & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)) { key_move(ui, keys); return; }
    if (keys & OM_PK_X) { name_cancel(ui); return; }         /* X, not C: C is often confirm */
    if ((keys & OM_PK_B) && !len) { name_cancel(ui); return; }
    if (keys & OM_PK_B) key = OM_KEY_DEL;                      /* the letter before the cursor */
    else if (keys & OM_PK_ST) key = OM_KEY_DONE;
    else if (!(keys & OM_PK_A)) return;
    if (key < OM_KEY_LT) {                                   /* a letter at the cursor */
        if (len >= OM_NAME_MAX) return;
        memmove(ui->edit + ui->cur + 1, ui->edit + ui->cur, (size_t)(len - ui->cur + 1u));
        ui->edit[ui->cur++] = om_onui_keys[key];
    } else if (key == OM_KEY_LT) { if (ui->cur) ui->cur--; }
    else if (key == OM_KEY_GT) { if (ui->cur < len) ui->cur++; }
    else if (key == OM_KEY_DEL) {
        if (!ui->cur) return;
        memmove(ui->edit + ui->cur - 1, ui->edit + ui->cur, (size_t)(len - ui->cur + 1u));
        ui->cur--;
    } else if (om_name_valid(ui->edit)) {                   /* Done (dimmed while the name is not valid) */
        strcpy(ui->me, ui->edit);
        onui_ask_link(ui, OM_LA_NAME, 0, 0);
        if (ui->sess.st == OM_SS_ONLINE) onui_go_to(ui, OM_SC_SETTINGS, 1);   /* F1.b7: a new name, from Online settings */
    }
}
