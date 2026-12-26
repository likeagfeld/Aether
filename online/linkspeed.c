/* linkspeed.c - see linkspeed.h. No UART in here: the menu's host tests link it alone. */
#include <string.h>
#include "linkspeed.h"

static const struct { const char *ati; uint8_t div; } k_modem[] = {
    { "SEGA NetLink Adapter MP1.00", LINK_SEGA_NETLINK },
    { "NetLink (MiSTer)", LINK_MISTER },
};

uint8_t link_of_modem(const char *ati)
{
    size_t n, i;
    while (*ati == ' ') ati++;
    for (n = strlen(ati); n && ati[n - 1] == ' '; n--) {}
    for (i = 0; i < sizeof k_modem / sizeof k_modem[0]; i++)
        if (strlen(k_modem[i].ati) == n && !memcmp(k_modem[i].ati, ati, n)) return k_modem[i].div;
    return 0;
}

uint8_t link_other(uint8_t div) { return div == LINK_28800 ? LINK_14400 : LINK_28800; }

int link_ati_keep(char *dst, const char *line)
{
    uint32_t n = 0;
    while (*line == ' ') line++;
    dst[0] = 0;
    if (!*line || !strcmp(line, "ATI0") || !strcmp(line, "OK") || !strcmp(line, "ERROR")) return 0;
    for (; *line && n < LINK_ATI_MAX; line++)
        dst[n++] = *line == '+' || *line == '}' || *line < 0x20 || *line > 0x7E ? '?' : *line;
    while (n && dst[n - 1u] == ' ') n--;
    dst[n] = 0;
    return 1;
}

static char *put_u(char *o, unsigned v)
{
    char b[6];
    int n = 0;
    do b[n++] = (char)('0' + v % 10u); while ((v /= 10u) && n < 5);
    while (n) *o++ = b[--n];
    return o;
}

static int end(char *out, char *o)
{
    static const char hx[] = "0123456789ABCDEF";
    unsigned sum = 0;
    const char *q;
    for (q = out; q < o; q++) sum += (uint8_t)*q;
    *o++ = ' '; *o++ = hx[(sum >> 4) & 15u]; *o++ = hx[sum & 15u];
    *o++ = '\r'; *o++ = '\n';
    return (int)(o - out);
}

int link_line(char *out, uint8_t div, char src, uint8_t tries, uint16_t pre)
{
    char *o = out;
    memcpy(o, "SBDTE ", 6); o += 6;
    o = put_u(o, div);
    *o++ = ' '; *o++ = src; *o++ = ' ';
    o = put_u(o, tries);
    *o++ = ' ';
    o = put_u(o, pre);
    return end(out, o);
}

int link_ati_line(char *out, const char *ati)
{
    size_t n = strlen(ati);
    memcpy(out, "SBATI ", 6);
    memcpy(out + 6, ati, n);
    return end(out, out + 6 + n);
}
