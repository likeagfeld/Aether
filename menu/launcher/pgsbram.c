/* menu/launcher/pgsbram.c -- the console's memory as the save swap uses it, see pgsparts.h. BSD-3-Clause. */
#include "pgsparts.h"

/* Only the swap writes the memory while it runs, and every write forgets the listing; so do the library's Init and the
 * backup, which lists into the same table. */
static uint8_t s_listed;
static uint32_t s_nlisted;
enum { UNREAD, INTACT, DAMAGED };
static uint8_t s_state[OM_PGS_LIST];

void bram_forget(void) { s_listed = 0; }

int bram_list(uint32_t *n)
{
    int rc;
    if (s_listed) { *n = s_nlisted; return 0; }
    om_yield();
    rc = om_bram_list(g_env->list, OM_PGS_LIST, n);
    if (!rc) { s_listed = 1; s_nlisted = *n; memset(s_state, 0, sizeof s_state); }
    return rc;
}

int bram_lists(const char *name, int *listed)
{
    uint32_t i, n;
    int rc;
    *listed = 0;
    if ((rc = bram_list(&n)) != 0) return rc;
    for (i = 0; i < n && !*listed; i++) *listed = !strncmp(g_env->list[i].name, name, 11);
    return 0;
}

int bram_write(const om_bup_dir *d, const uint8_t *data)
{
    int rc;
    om_yield();
    rc = om_bram_write(d, data);
    bram_forget();
    return rc;
}

int bram_delete(const char name[12])
{
    int rc;
    om_yield();
    rc = om_bram_delete(name);
    bram_forget();
    return rc;
}

int bram_write_save(const om_bup_dir *d, const uint8_t *data)
{
    int rc = bram_write(d, data);
    if (!rc || rc == OM_BUP_NOMEM) return rc;
    if ((rc = bram_write(d, data)) != 0) bram_delete(d->name);          /* else it would pass for the player's own */
    return rc;
}

void bram_name(char out[12], const char *name) { memset(out, 0, 12); memcpy(out, name, strlen(name)); }

int bram_fingerprint(uint32_t *fp, uint16_t *records)
{
    uint32_t n, counted;
    int rc = bram_list(&n);
    if (rc) return rc;
    *fp = om_pgs_fp(g_env->list, n, sizeof g_env->list[0], &counted);
    *records = (uint16_t)counted;
    return 0;
}

int bram_read_listed(uint32_t i, char name[12], om_bup_dir *d)
{
    int rc;
    if (!om_bup_name_norm(name, g_env->list[i].name)) return OM_E_FIELD;
    rc = record_read(name, g_env->chk, OM_PGS_REC, d);
    if (s_listed && i < OM_PGS_LIST && (!rc || rc == OM_BUP_BROKEN)) s_state[i] = rc ? DAMAGED : INTACT;
    return rc;
}

int bram_check_listed(uint32_t i, char name[12])
{
    om_bup_dir d;
    if (!om_bup_name_norm(name, g_env->list[i].name)) return OM_E_FIELD;
    if (s_listed && i < OM_PGS_LIST && s_state[i] != UNREAD) return s_state[i] == DAMAGED ? OM_BUP_BROKEN : 0;
    return bram_read_listed(i, name, &d);
}

int bram_find(const uint8_t *hdr, uint32_t n)
{
    char name[12];
    uint32_t i;
    for (i = 0; i < n; i++)
        if (om_bup_name_norm(name, g_env->list[i].name) && !om_pgs_reserved(name) && !memcmp(name, hdr + 0x10, 11)
            && !name[11])
            return (int)i;
    return -1;
}
