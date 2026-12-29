/* menu/app/libupduser.c -- the player's edits in USEREDIT.INI: disc sets [DISCSETS] and game matches [MATCH].
 * BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "msort.h"
#include "satiator.h"
#include "sd.h"

#define OM_PATH_USEREDIT "/aether/USEREDIT.INI"   /* the Card Manager's edits */
#define USER_MAX    512u
#define MATCH_MAX   256u
#define DISC_MAX    9u
#define s_strings   ((char *)(STAGE + STRINGS_OFF))
#define STRINGS_CAP (OM_LW_STAGE_MAX - STRINGS_OFF)

enum { SECTION_OTHER, SECTION_DISCSETS, SECTION_MATCH };

om_ds_user g_user[USER_MAX];
uint32_t g_n_user;
int g_user_unread;
static int s_was_read;
static uint32_t s_strings_used, s_n_sets, s_n_matches;
static uint32_t s_split_set;                        /* the set of "Split up" images; 0: none yet */
static const char *s_set_names[USER_MAX + 1];
static uint16_t s_user_order[USER_MAX], s_sort_tmp[USER_MAX];   /* g_user by path */
static struct { const char *path, *key; } s_match[MATCH_MAX];
static char s_line[1024];
static uint32_t s_line_len;
static uint8_t s_read_buf[2048] __attribute__((aligned(4)));

void lu_forget_useredit(void) { s_was_read = g_user_unread = 0; }

static char *trim(char *s)
{   /* .NET Trim, for the ASCII white space */
    char *end;
    while (*s == ' ' || (*s >= '\t' && *s <= '\r')) s++;
    for (end = s + strlen(s); end > s && (end[-1] == ' ' || (end[-1] >= '\t' && end[-1] <= '\r')); end--) ;
    *end = 0;
    return s;
}

static const char *keep_string(const char *s)
{
    uint32_t n = (uint32_t)strlen(s) + 1;
    char *kept = s_strings + s_strings_used;
    if (s_strings_used + n > STRINGS_CAP) { om_lu_last.user_full = 1; return NULL; }
    memcpy(kept, s, n);
    s_strings_used += n;
    return kept;
}

static void match_line(const char *path, const char *key)
{   /* path=key, the last line for a path wins */
    uint32_t i;
    if (!*path || !*key) return;
    for (i = 0; i < s_n_matches && strcmp(s_match[i].path, path); i++) ;
    if (i == s_n_matches) {
        if (i == MATCH_MAX || !(s_match[i].path = keep_string(path))) { om_lu_last.user_full = 1; return; }
        s_n_matches++;
    }
    s_match[i].key = keep_string(key);
}

static int already_listed(const char *path)
{
    uint32_t i;
    for (i = 0; i < g_n_user; i++) if (!strcmp(g_user[i].path, path)) return 1;
    return 0;
}

static char *clean_name(char *name)
{   /* the Card Manager's CleanName: no control characters, '=' or DEL */
    char *out = name, *in;
    for (in = name; *in; in++)
        if ((unsigned char)*in >= ' ' && *in != '=' && *in != 0x7f) *out++ = *in;
    *out = 0;
    return trim(name);
}

static uint32_t disc_number(const char *digits)
{   /* 1..DISC_MAX; 0: none */
    uint32_t disc = 0;
    for (; *digits; digits++) {
        if (*digits < '0' || *digits > '9') return 0;
        if (disc < 100) disc = disc * 10 + (uint32_t)(*digits - '0');
    }
    return disc > DISC_MAX ? 0 : disc;
}

static uint32_t set_named(const char *name)
{   /* 0: no room */
    uint32_t set;
    for (set = 1; set <= s_n_sets; set++)
        if (set != s_split_set && same_ignoring_case(s_set_names[set], name)) return set;
    if (!(s_set_names[set] = keep_string(name))) return 0;
    return s_n_sets = set;
}

static void join_split_set(om_ds_user *user)
{
    if (!s_split_set) { s_split_set = ++s_n_sets; s_set_names[s_split_set] = ""; }
    user->set = (uint16_t)s_split_set;
    user->disc = 0;
    user->alt = 0;
}

static int join_set(om_ds_user *user, char *value)
{   /* value: "<disc>[a] <name>", a: another version of that disc */
    char *space = strchr(value, ' '), *name;
    size_t number_len;
    uint32_t set, disc;
    int alt;
    if (!space) return 0;
    *space = 0;
    name = clean_name(space + 1);
    number_len = strlen(value);
    alt = number_len && value[number_len - 1] == 'a';
    if (alt) value[number_len - 1] = 0;
    disc = disc_number(value);
    if (!*name || !disc || !(set = set_named(name))) return 0;
    user->set = (uint16_t)set;
    user->disc = (uint8_t)disc;
    user->alt = (uint8_t)alt;
    return 1;
}

static void set_line(const char *path, char *value)
{
    om_ds_user *user = &g_user[g_n_user];
    if (!*path || already_listed(path)) return;     /* an image is in one set only: the first line wins */
    if (g_n_user == USER_MAX) { om_lu_last.user_full = 1; return; }
    if (!strcmp(value, "0")) join_split_set(user);
    else if (!join_set(user, value)) return;
    if ((user->path = keep_string(path)) != NULL) g_n_user++;
}

static void end_line(int *section)
{
    char *text, *equals;
    size_t len;
    s_line[s_line_len] = 0;
    s_line_len = 0;
    text = trim(s_line);
    len = strlen(text);
    if (!len || text[0] == '#') return;
    if (text[0] == '[' && text[len - 1] == ']') {
        text[len - 1] = 0;
        text = trim(text + 1);
        if (!strcmp(text, "DISCSETS")) *section = SECTION_DISCSETS;
        else *section = !strcmp(text, "MATCH") ? SECTION_MATCH : SECTION_OTHER;
        return;
    }
    if (*section == SECTION_OTHER || !(equals = strrchr(text, '='))) return;
    *equals = 0;
    if (*section == SECTION_MATCH) match_line(trim(text), trim(equals + 1));
    else set_line(trim(text), trim(equals + 1));
}

static void read_lines(int fd, uint32_t size)
{
    uint32_t at = 0, i;
    int section = SECTION_OTHER;
    s_line_len = 0;
    while (at < size) {
        uint32_t n = size - at > sizeof s_read_buf - 4 ? (uint32_t)sizeof s_read_buf - 4 : size - at;
        if (om_sd_read_at(fd, at, s_read_buf, n)) { g_user_unread = 1; return; }
        for (i = 0; i < n; i++) {
            if (s_read_buf[i] == '\n') end_line(&section);
            else if (s_line_len < sizeof s_line - 1) s_line[s_line_len++] = (char)s_read_buf[i];
        }
        at += n;
    }
    end_line(&section);
}

static int by_user_path(const void *ctx, uint16_t a, uint16_t b)
{
    (void)ctx;
    return strcmp(g_user[a].path, g_user[b].path);
}

void lu_read_useredit(void)
{
    uint32_t size, i;
    int fd;
    if (s_was_read) return;
    s_was_read = 1;
    g_user_unread = 0;
    s_strings_used = g_n_user = s_n_sets = s_n_matches = s_split_set = 0;
    if ((fd = om_sd_size(OM_PATH_USEREDIT, &size)) < 0 || (fd = om_sd_open(OM_PATH_USEREDIT)) < 0) {
        g_user_unread = fd != OM_SD_NOFILE && fd != om_sd_err(-5);   /* FR_NO_PATH: no /aether */
        return;
    }
    read_lines(fd, size);
    s_close(fd);
    for (i = 0; i < g_n_user; i++) s_user_order[i] = (uint16_t)i;
    om_msort(s_user_order, g_n_user, s_sort_tmp, by_user_path, NULL);
}

int lu_user_placed(const char *path)
{
    uint32_t lo = 0, hi = g_n_user;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        int d = strcmp(g_user[s_user_order[mid]].path, path);
        if (!d) return 1;
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return 0;
}

static const char *matched_key(const char *path)
{
    uint32_t i;
    for (i = 0; i < s_n_matches; i++) if (s_match[i].key && !strcmp(s_match[i].path, path)) return s_match[i].key;
    return NULL;
}

void lu_apply_matches(const om_libidx *index)
{
    uint32_t i;
    for (i = 0; s_n_matches && i < index->count; i++) {
        uint8_t *key_field = (uint8_t *)(uintptr_t)lu_entry(index, i);
        const char *key = matched_key(lu_path(index, i));
        size_t len;
        if (!key) continue;
        len = strlen(key);
        memset(key_field, 0, 16);
        memcpy(key_field, key, len > 16 ? 16 : len);
    }
}
