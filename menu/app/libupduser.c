/* menu/app/libupduser.c -- the player's edits in USEREDIT.INI: disc sets [DISCSETS] and game matches [MATCH]. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "msort.h"
#include "satiator.h"
#include "sd.h"

#define OM_PATH_USEREDIT "/aether/USEREDIT.INI"   /* the Card Manager's edits (read here: [DISCSETS], [MATCH]) */
#define USER_MAX 512u
#define MATCH_MAX 256u
#define s_strings ((char *)(STAGE + STRINGS_OFF))
#define STRINGS_CAP (OM_LW_STAGE_MAX - STRINGS_OFF)

uint32_t g_n_user;
static uint32_t s_strings_used, s_n_sets, s_n_matches, s_split_set;
om_ds_user g_user[USER_MAX];
static const char *s_set_names[USER_MAX + 1];
static uint16_t s_user_order[USER_MAX], s_sort_tmp[USER_MAX];
static struct { const char *path, *key; } s_match[MATCH_MAX];
static char s_line[1024];
static uint8_t s_read_buf[2048] __attribute__((aligned(4)));

static char *trim(char *s)
{   /* .NET Trim, for the ASCII white space */
    char *e;
    while (*s == ' ' || (*s >= '\t' && *s <= '\r')) s++;
    for (e = s + strlen(s); e > s && (e[-1] == ' ' || (e[-1] >= '\t' && e[-1] <= '\r')); e--) ;
    *e = 0;
    return s;
}

static const char *keep_string(const char *s)
{
    uint32_t n = (uint32_t)strlen(s) + 1;
    char *d;
    if (s_strings_used + n > STRINGS_CAP) { om_lu_last.user_full = 1; return NULL; }
    d = s_strings + s_strings_used;
    memcpy(d, s, n);
    s_strings_used += n;
    return d;
}

static int already_listed(const char *path)
{
    uint32_t i;
    for (i = 0; i < g_n_user; i++) if (!strcmp(g_user[i].path, path)) return 1;
    return 0;
}

static void user_line(char *line, int section)
{   /* sec 1: [DISCSETS], 2: [MATCH] */
    char *eq = strrchr(line, '='), *path, *value;
    if (!eq || (section == 1 && eq == line)) return;
    *eq = 0;
    path = trim(line);
    value = trim(eq + 1);
    if (section == 2) {                                          /* path=key, the last line for a path wins */
        uint32_t i;
        if (!*path || !*value) return;
        for (i = 0; i < s_n_matches && strcmp(s_match[i].path, path); i++) ;
        if (i == s_n_matches) {
            if (i == MATCH_MAX || !(s_match[i].path = keep_string(path))) { om_lu_last.user_full = 1; return; }
            s_n_matches++;
        }
        s_match[i].key = keep_string(value);
        return;
    }
    if (!*path || already_listed(path)) return; /* an image is in one set only: the first line wins */
    if (g_n_user == USER_MAX) { om_lu_last.user_full = 1; return; }
    if (!strcmp(value, "0")) {                                   /* "Split up": in no set */
        if (!s_split_set) { s_split_set = ++s_n_sets; s_set_names[s_split_set] = ""; }
        g_user[g_n_user].set = (uint16_t)s_split_set;
        g_user[g_n_user].disc = 0;
        g_user[g_n_user].alt = 0;
    } else {
        char *space = strchr(value, ' '), *name, *out, *in;
        size_t number_len;
        uint32_t set, disc = 0;
        int alt;
        if (!space) return;
        *space = 0;
        for (out = in = space + 1; *in; in++)                        /* CleanName: no control characters, '=' or DEL */
            if ((unsigned char)*in >= ' ' && *in != '=' && *in != 0x7f) *out++ = *in;
        *out = 0;
        name = trim(space + 1);
        number_len = strlen(value);
        alt = number_len && value[number_len - 1] == 'a';
        if (alt) value[--number_len] = 0;
        if (!*name || !number_len) return;
        for (in = value; *in; in++) {
            if (*in < '0' || *in > '9') return;
            if (disc < 100) disc = disc * 10 + (uint32_t)(*in - '0');
        }
        if (disc < 1 || disc > 9) return;
        for (set = 1; set <= s_n_sets && (set == s_split_set || !same_ignoring_case(s_set_names[set], name)); set++) ;
        if (set > s_n_sets) {
            if (!(s_set_names[set] = keep_string(name))) return;
            s_n_sets = set;
        }
        g_user[g_n_user].set = (uint16_t)set;
        g_user[g_n_user].disc = (uint8_t)disc;
        g_user[g_n_user].alt = (uint8_t)alt;
    }
    if (!(g_user[g_n_user].path = keep_string(path))) return;
    g_n_user++;
}

static int by_user_path(const void *ctx, uint16_t a, uint16_t b) { (void)ctx;
                                                                   return strcmp(g_user[a].path, g_user[b].path); }

int g_user_read, g_user_unread; /* bad: it is on the card and did not read: the user's sets are not known */

void lu_read_useredit(void)
{
    uint32_t size, at = 0, line_len = 0, i;
    int fd, section = 0;
    if (g_user_read) return;
    g_user_read = 1;
    g_user_unread = 0;
    s_strings_used = g_n_user = s_n_sets = s_n_matches = s_split_set = 0;
    if ((fd = om_sd_size(OM_PATH_USEREDIT, &size)) < 0 || (fd = om_sd_open(OM_PATH_USEREDIT)) < 0) {
        g_user_unread = fd != OM_SD_NOFILE && fd != om_sd_err(-5);   /* FR_NO_PATH: no /aether */
        return;
    }
    while (at < size) {
        uint32_t n = size - at > sizeof s_read_buf - 4 ? (uint32_t)sizeof s_read_buf - 4 : size - at;
        if (om_sd_read_at(fd, at, s_read_buf, n)) { g_user_unread = 1; break; }
        for (i = 0; i <= n; i++) {
            int end = i == n ? at + n >= size : s_read_buf[i] == '\n';
            if (i < n && !end) { if (line_len < sizeof s_line - 1) s_line[line_len++] = (char)s_read_buf[i]; continue; }
            if (!end) break;
            s_line[line_len] = 0;
            line_len = 0;
            {
                char *text = trim(s_line);
                size_t text_len = strlen(text);
                if (!text_len || text[0] == '#') continue;
                if (text[0] == '[' && text[text_len - 1] == ']') {
                    text[text_len - 1] = 0;
                    text = trim(text + 1);
                    section = !strcmp(text, "DISCSETS") ? 1 : !strcmp(text, "MATCH") ? 2 : 0;
                    continue;
                }
                if (section) user_line(text, section);
            }
        }
        at += n;
    }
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

void lu_apply_matches(const om_libidx *index)
{
    uint32_t i, j;
    for (i = 0; s_n_matches && i < index->count; i++) {
        uint8_t *row = (uint8_t *)(uintptr_t)(index->table + 32 * i);
        const char *path = index->pool + om_be32(row + 0x14);
        for (j = 0; j < s_n_matches; j++)
            if (s_match[j].key && !strcmp(s_match[j].path, path)) {
                size_t key_len = strlen(s_match[j].key);
                memset(row, 0, 16);
                memcpy(row, s_match[j].key, key_len > 16 ? 16 : key_len);
                break;
            }
    }
}
