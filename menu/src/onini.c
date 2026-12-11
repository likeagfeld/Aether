/* menu/src/onini.c -- see onini.h. BSD-3-Clause. */
#include <string.h>
#include "onini.h"

void om_onini_defaults(om_onini *i)
{
    memset(i, 0, sizeof *i);
    i->pop_all = 1;
    i->dte = 8;
}

static int hexv(char c)
{
    return c >= '0' && c <= '9' ? c - '0' : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

void om_onini_parse(om_onini *i, const char *t, uint32_t n)
{
    uint32_t p = 0;
    while (p < n) {
        uint32_t e = p, k, vl;
        const char *v;
        while (e < n && t[e] != '\n') e++;
        for (k = p; k < e && t[k] != '='; k++) ;
        if (k < e) {
            v = t + k + 1;
            vl = e - k - 1;
            if (k - p == 8 && !memcmp(t + p, "at_start", 8) && vl == 1 && (v[0] == '0' || v[0] == '1')) i->at_start = (uint8_t)(v[0] - '0');
            else if (k - p == 7 && !memcmp(t + p, "pop_all", 7) && vl == 1 && (v[0] == '0' || v[0] == '1')) i->pop_all = (uint8_t)(v[0] - '0');
            else if (k - p == 3 && !memcmp(t + p, "ret", 3) && vl == 1 && (v[0] == '0' || v[0] == '1')) i->ret = (uint8_t)(v[0] - '0');
            else if (k - p == 3 && !memcmp(t + p, "dte", 3) && vl == 1 && (v[0] == '4' || v[0] == '8')) i->dte = (uint8_t)(v[0] - '0');
            else if (k - p == 5 && !memcmp(t + p, "modem", 5) && vl == 1 && (v[0] == '0' || v[0] == '4' || v[0] == '8'))
                i->modem = (uint8_t)(v[0] - '0');
            else if (k - p == 3 && !memcmp(t + p, "ati", 3) && vl == 8) {
                uint32_t a = 0, j;
                for (j = 0; j < 8 && hexv(v[j]) >= 0; j++) a = a << 4 | (uint32_t)hexv(v[j]);
                if (j == 8) i->ati = a;
            }
        }
        p = e + 1;
    }
}

uint32_t om_onini_compose(const om_onini *i, char *out)
{
    static const char hx[] = "0123456789ABCDEF";
    static const char k[] = "at_start=0\npop_all=0\nret=0\ndte=8\nmodem=0\nati=00000000\n";
    int j;
    memcpy(out, k, sizeof k - 1);
    out[9] = (char)('0' + (i->at_start ? 1 : 0));
    out[19] = (char)('0' + (i->pop_all ? 1 : 0));
    out[25] = (char)('0' + (i->ret ? 1 : 0));
    out[31] = (char)('0' + (i->dte == 4 ? 4 : 8));
    out[39] = (char)('0' + (i->modem == 4 || i->modem == 8 ? i->modem : 0));
    for (j = 0; j < 8; j++) out[45 + j] = hx[(i->ati >> (28 - 4 * j)) & 15u];
    return (uint32_t)(sizeof k - 1);
}
