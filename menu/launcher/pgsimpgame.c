/* menu/launcher/pgsimpgame.c -- one game's folders in the sources, and which of Aether's they go to, see pgsimp.h.
 * BSD-3-Clause. */
#include "pgsimp.h"

/* A game's folder is "<product>[<areas>]" or "<product>" alone; Aether may have several of the first and one of the
 * second, and each takes the saves of the sources' folders without areas. */
#define DESTINATIONS 64u
#define KAI_FOLDERS  8u
/* kai: the folders of Kai's that go here alone */
typedef struct { const char *folder; uint32_t kai[KAI_FOLDERS], n; } destination;
typedef struct {
    const char *product;
    destination to[DESTINATIONS];
    uint32_t n;
    int own_product, kai_product, rings_product;        /* the folders without areas: 1, or the index; else 0, -1, -1 */
    uint32_t rings_slots;                               /* bit n: Rings has [SLOTnn] of this game */
} game_folders;

static int is_folder_of(const char *folder, const char *product)
{
    char its[OM_GID_MAX + 1];
    product_of(folder, its);
    return !strcmp(its, product);
}
static int slot_of(uint32_t i) { return g_rings_slots.name[i][0] - '0'; }

static destination *find_destination(game_folders *g, const char *folder)
{
    uint32_t k;
    for (k = 0; k < g->n; k++) if (!strcmp(g->to[k].folder, folder)) return &g->to[k];
    return 0;
}
static destination *add_destination(game_folders *g, const char *folder)
{
    if (g->n == DESTINATIONS) return 0;
    g->to[g->n].folder = folder;
    g->to[g->n].n = 0;
    return &g->to[g->n++];
}

static void find_own(game_folders *g)
{
    char clean[OM_GID_MAX + 1];
    uint32_t i;
    g->own_product = 0;
    for (i = 0; i < g_own.n; i++) {
        const char *folder = g_own.name[i];
        if (!strcmp(folder, g->product)) g->own_product = 1;
        else if (is_folder_of(folder, g->product) && strchr(folder, '[') && !om_pgs_imp_folder(folder, clean)
                 && !strcmp(clean, folder))
            add_destination(g, folder);
    }
    if (g->own_product) add_destination(g, g->product);
}

/* a folder with areas: into Aether's of that name, else its product folder, else a new one */
static void find_kai(game_folders *g)
{
    char clean[OM_GID_MAX + 1];
    uint32_t i;
    g->kai_product = -1;
    for (i = 0; i < g_kai.n; i++) {
        const char *folder = g_kai.name[i];
        destination *to;
        if (om_pgs_imp_folder(folder, clean)) continue;
        if (!strcmp(clean, g->product)) { g->kai_product = (int)i; continue; }
        if (!is_folder_of(clean, g->product)) continue;
        to = find_destination(g, folder);
        if (!to && g->own_product) to = find_destination(g, g->product);
        if (!to) to = add_destination(g, folder);
        if (to && to->n < KAI_FOLDERS) to->kai[to->n++] = i;
    }
}

static void find_rings(game_folders *g)
{
    uint32_t i;
    g->rings_product = -1;
    g->rings_slots = 0;
    for (i = 0; i < g_rings.n; i++)
        if (is_folder_of(g_rings.name[i], g->product) && !strchr(g_rings.name[i], '[')) g->rings_product = (int)i;
    for (i = 0; i < g_rings_slots.n; i++)
        if (is_folder_of(g_rings_slots.name[i] + 1, g->product)) g->rings_slots |= 1u << slot_of(i);
}

static int has_shared_sources(const game_folders *g)
{
    return g->kai_product >= 0 || g->rings_product >= 0 || g->rings_slots;
}

/* --- slots 0 to 9 ------------------------------------------------------------------------------------------------- */
static void kai_path(char *out, uint32_t folder, uint32_t slot)
{
    put_path(out, OM_PGS_KAI_ROOT, g_kai.name[folder]);
    if (slot) put_num(put_text(out + strlen(out), "/"), slot, 2);
}
static void rings_slot_path(char *out, uint32_t i)
{
    char *o = put_num(put_text(out, OM_PGS_RINGS_ROOT "/[SLOT"), (uint32_t)slot_of(i), 2);
    put_text(put_text(o, "]/"), g_rings_slots.name[i] + 1);
}

static uint32_t find_sources(const game_folders *g, const destination *to, uint32_t slot, import_source *from)
{
    uint32_t n = 0, i;
    for (i = 0; i < to->n && n < IMP_SOURCES; i++) {
        kai_path(from[n].path, to->kai[i], slot);
        from[n++].kai = 1;
    }
    if (g->kai_product >= 0 && n < IMP_SOURCES) {
        kai_path(from[n].path, (uint32_t)g->kai_product, slot);
        from[n++].kai = 1;
    }
    if (!slot && g->rings_product >= 0 && n < IMP_SOURCES) {
        put_path(from[n].path, OM_PGS_RINGS_ROOT, g_rings.name[g->rings_product]);
        from[n++].kai = 0;
    }
    for (i = 0; slot && i < g_rings_slots.n && n < IMP_SOURCES; i++) {
        if (slot_of(i) != (int)slot || !is_folder_of(g_rings_slots.name[i] + 1, g->product)) continue;
        rings_slot_path(from[n].path, i);
        from[n++].kai = 0;
    }
    return n;
}

static int import_slots(const game_folders *g, const destination *to, const char *dest)
{
    import_source from[IMP_SOURCES];
    uint16_t kai_slots = 0;
    uint32_t slot, n;
    int rc;
    for (slot = 0; slot <= 9; slot++) {
        if (slot && !((kai_slots | g->rings_slots) & (1u << slot))) continue;
        if (!(n = find_sources(g, to, slot, from))) continue;
        if ((rc = import_slot(dest, slot, from, n, slot ? 0 : &kai_slots, CONFLICT_COUNTS)) != 0) return rc;
    }
    return 0;
}

/* --- Rings' [SLOT10] to [SLOT19]: into the slot that is theirs already, else an empty one ------------------------- */
static int add_slot_file(void *ctx, uint32_t len)
{
    slot_files *s = (slot_files *)ctx;
    if (ENTRY_IS_DIR || !ends_with(ENTRY->name, ".bup")) return 0;
    if (len < OM_PGS_FNAME && s->n < SLOT_FILES) memcpy(s->file[s->n], ENTRY->name, len + 1);
    else s->file[s->n < SLOT_FILES ? s->n : SLOT_FILES - 1u][0] = 0;     /* "": matches nothing */
    if (s->n < SLOT_FILES) s->n++;
    return 0;
}

static int has_version(const slot_files *s, const char *dir, const char *path, const uint8_t *hdr)
{
    char other[PATHMAX];
    uint32_t other_hdr[OM_BUP_HDR / 4u], i;
    int rc = 0;
    for (i = 0; i < s->n && !rc; i++) {
        if (!s->file[i][0]) continue;
        put_path(other, dir, s->file[i]);
        if (card_read_head(other, other_hdr, OM_BUP_HDR)) continue;
        if (memcmp(hdr + 0x10, (const uint8_t *)other_hdr + 0x10, 11)) continue;
        rc = same_save(path, hdr, other, (const uint8_t *)other_hdr);
    }
    return rc;
}

/* every save of a is in b in the same version */
static int is_within(const slot_files *a, const char *a_dir, const slot_files *b, const char *b_dir)
{
    char path[PATHMAX];
    uint32_t hdr[OM_BUP_HDR / 4u], i;
    int rc;
    for (i = 0; i < a->n; i++) {
        if (!a->file[i][0]) return 0;
        put_path(path, a_dir, a->file[i]);
        if (card_read_head(path, hdr, OM_BUP_HDR)) return 0;
        if ((rc = has_version(b, b_dir, path, (const uint8_t *)hdr)) <= 0) return rc;
    }
    return 1;
}

/* One save both have (an options save) does not make a slot this source's: one of the two must hold all of the other */
typedef struct { int source_within, slot_within; uint32_t files; } match;
static int compare_slot(const char *slot_dir, const char *source, match *m)
{
    slot_files *a = &g_imp->source_slot, *b = &g_imp->own_slot;
    int rc;
    memset(m, 0, sizeof *m);
    a->n = b->n = 0;
    if ((rc = card_each(source, add_slot_file, a)) != 0) return rc;
    if ((rc = card_each(slot_dir, add_slot_file, b)) != 0) return rc;
    m->files = b->n;
    if (a->n && (m->source_within = is_within(a, source, b, slot_dir)) < 0) return m->source_within;
    if (b->n && (m->slot_within = is_within(b, slot_dir, a, source)) < 0) return m->slot_within;
    return 0;
}

static int own_slot_path(const char *dest, uint32_t slot, char current[PATHMAX])
{
    char dir[PATHMAX], *o = put_text(put_text(dir, OM_CARD_ROOT), dest);
    uint32_t generation;
    if (slot) put_num(put_text(o, "/"), slot, 2);
    return om_gen_cur(dir, current, &generation, &g_imp->gen_scratch);
}

static int import_high_slot(const char *dest, const import_source *from)
{
    static const uint8_t order[10] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 0 };
    char current[PATHMAX];
    match m;
    uint32_t k;
    int rc, empty = -1, used = 0;
    for (k = 0; k < 10; k++) {
        if ((rc = own_slot_path(dest, order[k], current)) != 0) return rc;
        if ((rc = compare_slot(current, from->path, &m)) != 0) return rc;
        if (m.source_within || m.slot_within) return import_slot(dest, order[k], from, 1, 0, CONFLICT_TO_ALT);
        if (m.files) used = 1;
        else if (empty < 0) empty = order[k];
    }
    if (!used) empty = 0;                               /* no saves in any slot: the launch's default one */
    if ((rc = own_slot_path(dest, 0, current)) != 0) return rc;
    strcat(current, "/ALT");
    if ((rc = compare_slot(current, from->path, &m)) != 0) return rc;
    if (!m.source_within && empty >= 0) return import_slot(dest, (uint32_t)empty, from, 1, 0, CONFLICT_TO_ALT);
    return import_slot(dest, 0, from, 1, 0, ALL_TO_ALT);        /* every slot full, or placed there before */
}

static int import_high_slots(const game_folders *g, const char *dest)
{
    import_source from;
    uint32_t i;
    int slot, rc;
    from.kai = 0;
    for (slot = 10; slot <= 19; slot++)
        for (i = 0; i < g_rings_slots.n; i++) {
            if (slot_of(i) != slot || !is_folder_of(g_rings_slots.name[i] + 1, g->product)) continue;
            rings_slot_path(from.path, i);
            if ((rc = import_high_slot(dest, &from)) != 0) return rc;
        }
    return 0;
}

int import_game(const char *product)
{
    game_folders g;
    char dest[OM_PGS_DIR];
    uint32_t k;
    int rc;
    g.product = product;
    g.n = 0;
    find_own(&g);
    find_kai(&g);
    find_rings(&g);
    if (!g.n && !has_shared_sources(&g)) return 0;
    if (!g.n) add_destination(&g, product);
    for (k = 0; k < g.n; k++) {
        if (!g.to[k].n && !has_shared_sources(&g)) continue;
        put_text(put_text(dest, "SAVES/"), g.to[k].folder);
        progress_game(g.to[k].folder);
        if ((rc = import_slots(&g, &g.to[k], dest)) != 0) return rc;
        if ((rc = import_high_slots(&g, dest)) != 0) return rc;
    }
    return 0;
}
