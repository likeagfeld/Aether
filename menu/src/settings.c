/* menu/src/settings.c -- see settings.h. BSD-3-Clause. */
#include <string.h>
#include "ini.h"
#include "om_fmt.h"
#include "settings.h"
#include "title.h"

static void cpy(char *d, const char *s, uint32_t cap)
{
    uint32_t i;
    for (i = 0; i + 1 < cap && s[i]; i++)
        d[i] = s[i];
    d[i] = 0;
}

/* --- the list --- */
static uint8_t choice_at(const om_setting *d, uint8_t number)
{
    uint8_t i;
    for (i = 0; i < d->max; i++)
        if (d->choices[i].number == number) return i;
    return choice_at(d, d->def);
}

const char *om_setting_value(uint8_t id, uint8_t number)
{
    const om_setting *d = &om_setting_list[id];
    return d->choices[choice_at(d, number)].value;
}

const char *om_setting_label(uint8_t id, uint8_t number)
{
    const om_setting *d = &om_setting_list[id];
    return d->choices[choice_at(d, number)].label;
}

uint8_t om_setting_next(uint8_t id, uint8_t number, int dir)
{
    const om_setting *d = &om_setting_list[id];
    return d->choices[(choice_at(d, number) + (dir < 0 ? d->max - 1 : 1)) % d->max].number;
}

static const om_setting *find(const char *key, uint32_t len)
{
    const om_setting *d;
    for (d = om_setting_list; d < om_setting_list + OM_SET_COUNT; d++)
        if (strlen(d->key) == len && !strncmp(d->key, key, len)) return d;
    return NULL;
}

void om_settings_default(om_settings *s)
{
    const om_setting *d;
    memset(s, 0, sizeof *s);
    for (d = om_setting_list; d < om_setting_list + OM_SET_COUNT; d++) {
        char *field = (char *)s + d->at;
        if (d->kind == OM_KIND_TEXT) cpy(field, d->choices[0].value, d->max + 1u);
        else *field = (char)d->def;
    }
}

/* --- reading --- */
uint8_t om_region_mask(const char *letters)
{
    static const char L[5] = { 'J', 'T', 'U', 'E', 'B' };
    uint8_t m = 0;
    int i;
    for (; *letters; letters++) {
        char c = (char)(*letters >= 'a' && *letters <= 'z' ? *letters - 32 : *letters);
        for (i = 0; i < 5; i++)
            if (c == L[i])
                m = (uint8_t)(m | (1u << i));
    }
    return m;
}

static int decimal(const char *v)
{   /* 1 to 3 digits, else -1 */
    int n = 0, i;
    for (i = 0; v[i] >= '0' && v[i] <= '9' && i < 3; i++) n = n * 10 + (v[i] - '0');
    return i && !v[i] ? n : -1;
}

/* the number a value stands for, -1: none */
static int number_of(const om_setting *d, const char *v)
{
    int n, i;
    if (d == &om_setting_list[OM_SET_CLOCK]) return strcmp(v, "12") != 0;      /* anything but 12 is 24 */
    switch (d->kind) {
    case OM_KIND_REGIONS: return om_region_mask(v);
    case OM_KIND_BUTTON:  return om_btn_parse(v);
    case OM_KIND_NUMBER:  return (n = decimal(v)) >= d->min && n <= d->max ? n : -1;
    default:
        for (i = 0; i < d->max; i++)
            if (!strcmp(v, d->choices[i].value)) return d->choices[i].number;
        return d->kind == OM_KIND_SWITCH && (v[0] == '0' || v[0] == '1') && !v[1] ? v[0] - '0' : -1;
    }
}

static int on_kv(void *ctx, const char *sec, const char *k, const char *v)
{
    om_settings *s = (om_settings *)ctx;
    const om_setting *d = sec[0] ? NULL : find(k, (uint32_t)strlen(k));
    char *field;
    int n;
    if (!d) return 0;
    field = (char *)s + d->at;
    if (d->kind == OM_KIND_TEXT) { cpy(field, v, d->max + 1u); return 0; }
    n = number_of(d, v);
    if (n >= 0) *field = (char)n;
    else if ((d->flags & OM_SETF_REPORT) && !s->bad_key[0]) cpy(s->bad_key, d->key, sizeof s->bad_key);
    if (d == &om_setting_list[OM_SET_ANIM])                                    /* a message of its own */
        cpy(s->anim_bad, n >= 0 ? "" : v[0] ? v : "(empty)", sizeof s->anim_bad);
    return 0;
}

int om_settings_parse(om_settings *s, const char *text, uint32_t len)
{
    int rc = om_ini_parse(text, len, on_kv, s);
    /* "saves_first=" (none) means never decided, so a "saves=off" beside it (older files) reads as the default: on,
     * Share. */
    if (s->saves_first == OM_SVF_NONE) {
        s->saves = 1;
        s->saves_first = OM_SVF_SHARE;
    }
    if (!om_remap_valid(&s->pad)) {            /* one button named twice -> the defaults, named */
        om_remap_default(&s->pad);
        s->pad_bad = 1;
    }
    return rc;
}

void om_settings_other(om_settings *s)
{
    if (s->other) return;
    s->other = 1;
    s->saves_main = s->saves;
    s->saves = s->saves_other;
}

/* --- writing --- */
static int put(char *out, uint32_t cap, uint32_t *o, const char *s)
{
    uint32_t n = (uint32_t)strlen(s);
    if (*o + n > cap)
        return OM_E_FULL;
    memcpy(out + *o, s, n);
    *o += n;
    return OM_OK;
}

#define PUT(x) do { if ((r = put(out, cap, &o, (x))) != 0) return r; } while (0)

/* a setting's value as the file has it, in text where the list doesn't have it */
static const char *value_text(const om_setting *d, const char *field, char text[6])
{
    uint8_t n = (uint8_t)*field, i = 0;
    switch (d->kind) {
    case OM_KIND_TEXT:    return field;
    case OM_KIND_REGIONS: om_region_letters(n, text); return text;
    case OM_KIND_BUTTON:  text[i++] = om_btn_letter(n); break;
    case OM_KIND_NUMBER:
        if (n < d->min || n > d->max) n = d->def;
        if (n > 9) text[i++] = (char)('0' + n / 10);
        text[i++] = (char)('0' + n % 10);
        break;
    default: return om_setting_value((uint8_t)(d - om_setting_list), n);
    }
    text[i] = 0;
    return text;
}

int om_settings_merge(const om_settings *s, const char *old, uint32_t old_len, char *out, uint32_t cap, uint32_t *out_len)
{
    char line[OM_INI_LINE + 2], text[6];
    uint32_t o = 0, pos = 0, k;
    int r, global = 1;
    const om_setting *d;
    om_settings file = *s;
    if (s->other) { file.saves = s->saves_main; file.saves_other = s->saves; }   /* the file keeps both menus' choices */
    for (d = om_setting_list; d < om_setting_list + OM_SET_COUNT; d++) {
        const char *field = (const char *)&file + d->at;
        if ((d->flags & OM_SETF_WHEN_ON) && !*field) continue;
        PUT(d->key); PUT("="); PUT(value_text(d, field, text)); PUT("\n");
    }
    while ((r = om_text_line(old, old_len, &pos, line)) > 0) {
        const char *p = line;
        /* om_text_line strips the line's own CR, so the original terminator (CRLF vs. LF) has to be
         * recovered from *pos (the byte just consumed) to keep an untouched line byte-for-byte. */
        int crlf = pos >= 2 && pos <= old_len && old[pos - 1] == '\n' && old[pos - 2] == '\r';
        while (*p == ' ' || *p == '\t')
            p++;
        if (*p == '[')
            global = 0;
        for (k = 0; p[k] && p[k] != '=' && p[k] != ' ' && p[k] != '\t'; k++) ;
        if (global && *p != '#' && find(p, k)) continue;                  /* written above */
        PUT(line); PUT(crlf ? "\r\n" : "\n");
    }
    if (r < 0)
        return r;
    *out_len = o;
    return OM_OK;
}
