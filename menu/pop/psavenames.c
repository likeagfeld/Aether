/* menu/pop/psavenames.c -- Settings > Manage saves: a folder's and a picked game's shown name. BSD-3-Clause. */
#include "psave.h"
#include <string.h>
#include "match.h"
#include "psaveparts.h"

const char *om_ps_folder(const om_ps *p, uint16_t i) { return i < p->n_folders ? p->folders[i] : 0; }

int om_ps_title(const om_ps *p, const char *code, char out[OM_PS_TITLE])
{
    const char *bracket = strchr(code, '[');
    char area[12];
    uint32_t n = bracket ? (uint32_t)(bracket - code) : (uint32_t)strlen(code), area_len = 0;
    om_keysrc keys;
    om_match_result match;
    om_game game;
    if (!strcmp(code, "_GENERAL")) { strcpy(out, "General saves"); return 1; }
    /* "MK-81035[UT]": area "UT" */
    if (bracket)
        for (bracket++; *bracket && *bracket != ']' && area_len + 1 < sizeof area; bracket++)
            area[area_len++] = *bracket;
    area[area_len] = 0;
    out[0] = 0;
    if (p->db) {
        om_keysrc_gamesdb(&keys, p->db);
        if (om_match(&keys, code, n, area, &match) && match.key[0] && om_gamesdb_find(p->db, match.key, &game) == 1 &&
            game.title_en &&
            game.title_en[0]) {
            strncat(out, game.title_en, OM_PS_TITLE - 2);         /* byte OM_PS_TITLE - 1: names()' mark */
            return 1;
        }
    }
    strncat(out, code, OM_PS_TITLE - 2);
    return 0;
}

void ps_name_folders(om_ps *p)
{   /* GAMES.DB's names at once (CPU only); a folder it cannot name reads by its code until om_ps_idle reads it */
    uint32_t i;
    for (i = 0; i < p->n_folders; i++)                               /* the last byte: 1 = its save not read yet */
        p->folder_names[i][OM_PS_TITLE - 1] = (char)!om_ps_title(p, p->folders[i], p->folder_names[i]);
    p->next_unnamed = 0;
}

int om_ps_idle(om_ps *p)
{   /* one unnamed folder's first save a call (each listing can take seconds on a big card: never all at once) */
    char first_save[12], *name;
    if (!p->folder_names) return 0;
    for (; p->next_unnamed < p->n_folders && p->folder_names[p->next_unnamed][OM_PS_TITLE - 1] != 1; p->next_unnamed++)
        ;
    if (p->next_unnamed >= p->n_folders) return 0;
    name = p->folder_names[p->next_unnamed];
    name[OM_PS_TITLE - 1] = 0;
    if (!om_sv_folder_hint(p->sv, p->folders[p->next_unnamed], first_save) &&
        strlen(first_save) + strlen(p->folders[p->next_unnamed]) + 4 <= OM_PS_TITLE) {
        strcpy(name, first_save);                                            /* "DEATHTANK (CD0000001)" */
        strcat(name, " (");
        strcat(name, p->folders[p->next_unnamed]);
        strcat(name, ")");
    }
    p->next_unnamed++;
    return 1;
}

void om_ps_names(om_ps *p, const om_gamesdb *db, char (*folder_names)[OM_PS_TITLE])
{
    p->db = db;
    p->folder_names = folder_names;
    ps_name_folders(p);
}

const char *om_ps_folder_name(const om_ps *p, uint16_t i)
{
    if (i >= p->n_folders) return 0;
    return p->folder_names ? p->folder_names[i] : p->folders[i];
}
