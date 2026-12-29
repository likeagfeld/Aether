/* menu/pop/psavenames.c -- Settings > Manage saves: the card's folders, and a folder's and a picked game's shown name.
 * BSD-3-Clause. */
#include "psave.h"
#include <string.h>
#include "match.h"
#include "psaveparts.h"

#define UNREAD_AT  (OM_PS_TITLE - 1)                    /* a name's last byte, 1: om_ps_idle has its folder to read */
#define TITLE_MAX  (OM_PS_TITLE - 2)

void ps_list_folders(om_ps *saves)
{
    if (om_sv_folders(saves->sv, saves->folders, saves->folders_cap, &saves->n_folders)) saves->n_folders = 0;
    if (saves->n_folders > saves->folders_cap) saves->n_folders = saves->folders_cap;
}

const char *om_ps_folder(const om_ps *saves, uint16_t i) { return i < saves->n_folders ? saves->folders[i] : 0; }

static int database_title(const om_gamesdb *db, const char *code, char out[OM_PS_TITLE])
{   /* code: "MK-81035", or with its areas, "MK-81035[UT]" */
    const char *bracket = strchr(code, '[');
    uint32_t len = bracket ? (uint32_t)(bracket - code) : (uint32_t)strlen(code), area_len = 0;
    char area[12];
    om_keysrc keys;
    om_match_result match;
    om_game game;
    if (bracket)
        while (*++bracket && *bracket != ']' && area_len + 1 < sizeof area) area[area_len++] = *bracket;
    area[area_len] = 0;
    om_keysrc_gamesdb(&keys, db);
    if (!om_match(&keys, code, len, area, &match) || !match.key[0]) return 0;
    if (om_gamesdb_find(db, match.key, &game) != 1 || !game.title_en || !game.title_en[0]) return 0;
    strncat(out, game.title_en, TITLE_MAX);
    return 1;
}

int om_ps_title(const om_ps *saves, const char *code, char out[OM_PS_TITLE])
{
    if (!strcmp(code, "_GENERAL")) {
        strcpy(out, "General saves");
        return 1;
    }
    out[0] = 0;
    if (saves->db && database_title(saves->db, code, out)) return 1;
    strncat(out, code, TITLE_MAX);
    return 0;
}

void ps_name_folders(om_ps *saves)
{   /* GAMES.DB's names at once; a folder it cannot name reads by its code until om_ps_idle reads it */
    uint32_t i;
    for (i = 0; i < saves->n_folders; i++) {
        char *name = saves->folder_names[i];
        name[UNREAD_AT] = (char)!om_ps_title(saves, saves->folders[i], name);
    }
    saves->next_unnamed = 0;
}

int om_ps_idle(om_ps *saves)
{   /* one folder a call: a listing can take seconds on a big card */
    char first_save[12], *name;
    const char *code;
    if (!saves->folder_names) return 0;
    while (saves->next_unnamed < saves->n_folders && saves->folder_names[saves->next_unnamed][UNREAD_AT] != 1)
        saves->next_unnamed++;
    if (saves->next_unnamed >= saves->n_folders) return 0;
    name = saves->folder_names[saves->next_unnamed];
    code = saves->folders[saves->next_unnamed++];
    name[UNREAD_AT] = 0;
    if (!om_sv_folder_hint(saves->sv, code, first_save) && strlen(first_save) + strlen(code) + 4 <= OM_PS_TITLE) {
        strcpy(name, first_save);                       /* "DEATHTANK (CD0000001)" */
        strcat(name, " (");
        strcat(name, code);
        strcat(name, ")");
    }
    return 1;
}

void om_ps_names(om_ps *saves, const om_gamesdb *db, char (*folder_names)[OM_PS_TITLE])
{
    saves->db = db;
    saves->folder_names = folder_names;
    ps_name_folders(saves);
}

const char *om_ps_folder_name(const om_ps *saves, uint16_t i)
{
    if (i >= saves->n_folders) return 0;
    return saves->folder_names ? saves->folder_names[i] : saves->folders[i];
}
