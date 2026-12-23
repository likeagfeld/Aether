/* verline.h - the versions an online disc shows on its own screens: "Game 1A2B3C  Lobby 261222". Game is the first
 * 6 hex digits of the body id the payload carries in direct[3] (mkdisc.py); a disc without one shows the Lobby alone. */
#ifndef SB_VERLINE_H
#define SB_VERLINE_H
#include <stdint.h>
#include <string.h>

#define SB_VER_FULL 32          /* "Game 1A2B3C  Lobby 261222" is 25 characters */
#define SB_VER_MID  24

/* pl: the payload from its FDPn magic. Writes the 6 digits and returns 1 only when the BODY tag is there and the
 * payload has fewer than 4 direct entries (else direct[3] is a game's own); otherwise out is "". */
static inline int sb_body_id(const uint8_t* pl, char out[7])
{
    static const char hex[] = "0123456789ABCDEF";
    out[0] = '\0';
    if (memcmp(pl, "FDP", 3) != 0 || pl[3] < '2' || pl[3] > '5') return 0;
    if (pl[15] >= 4 || memcmp(pl + 168, "BODY", 4) != 0) return 0;
    for (int i = 0; i < 3; i++) {
        out[2 * i] = hex[pl[172 + i] >> 4];
        out[2 * i + 1] = hex[pl[172 + i] & 15];
    }
    out[6] = '\0';
    return 1;
}

static inline char* sb_ver_put(char* o, const char* s)
{
    while (*s) *o++ = *s++;
    return o;
}

/* id: "" or 6 digits. full: "Game 1A2B3C  Lobby 261222"; mid: "G1A2B3C L261222"; without an id "Lobby 261222" and
 * "v261222". Both whole forms: a screen with too little room takes the next or none, never a cut one. */
static inline void sb_version_lines(const char* id, const char* lobby, char full[SB_VER_FULL], char mid[SB_VER_MID])
{
    char* o = full;
    if (id[0]) { o = sb_ver_put(o, "Game "); o = sb_ver_put(o, id); o = sb_ver_put(o, "  "); }
    o = sb_ver_put(o, "Lobby ");
    o = sb_ver_put(o, lobby);
    *o = '\0';
    o = mid;
    if (id[0]) { o = sb_ver_put(o, "G"); o = sb_ver_put(o, id); o = sb_ver_put(o, " L"); }
    else o = sb_ver_put(o, "v");
    o = sb_ver_put(o, lobby);
    *o = '\0';
}

/* The line for a row with avail px: the longest whole form that fits (avail < 0: none). width: the screen's text width. */
static inline const char* sb_ver_pick(const char* full, const char* mid, int avail, int (*width)(const char*))
{
    if (avail < 0) return 0;
    if (full && width(full) <= avail) return full;
    if (mid && width(mid) <= avail) return mid;
    return 0;
}

/* The Lite lobby's crumb row: the line is anchored 10 px right of the crumb, so it stays put while the status (right-aligned
 * to 308, at most 170 px; 0: none) changes; it may end 10 px before the status's left edge. Returns its width limit. */
static inline int sb_ver_lobby_avail(int crumb_end, int status_w)
{
    int edge = status_w ? 309 - (status_w > 170 ? 170 : status_w) : 319;
    return edge - 10 - (crumb_end + 10);
}

#endif
