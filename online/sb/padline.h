/* padline.h - the games whose own pad read takes no 3D pad switched to analog (ID 0x16), online too, and when a player of
 * one is told to switch it. By the disc's title (mkonline.py TITLES): a match id changes with every hook. */
#ifndef SB_PADLINE_H
#define SB_PADLINE_H
#include <stdint.h>
#include <string.h>

/* which device the game's hook reads as this player's pad */
enum { PAD_RULE_NONE, PAD_RULE_SOCKET1,     /* port 1's first socket */
       PAD_RULE_FIRST,                      /* the first device in either port */
       PAD_RULE_USABLE };                   /* the first one it takes: another pad beside the 3D pad plays */

static inline int sb_pad_rule(const char* title)
{
    static const struct { const char* title; int rule; } k[] = {
        { "CHO ANIKI", PAD_RULE_SOCKET1 },            /* cho_logic.h cho_local */
        { "DIE HARD ARCADE", PAD_RULE_SOCKET1 },      /* die-hard/hook.c digital */
        { "RADIANT SILVERGUN", PAD_RULE_SOCKET1 },    /* radiant-silvergun/hook.c digital */
        { "THE LEGEND OF OASIS", PAD_RULE_FIRST },    /* oasis_logic.h os_local */
        { "STREET FIGHTER ALPHA", PAD_RULE_USABLE },  /* sfa_logic.h sfa_is_pad, hook.c local_pad */
        { "THREE DIRTY DWARVES", PAD_RULE_USABLE },   /* the game's parser, tdd3_logic.h t3_local */
    };
    for (unsigned i = 0; i < sizeof(k) / sizeof(k[0]); i++)
        if (!strcmp(title, k[i].title)) return k[i].rule;
    return PAD_RULE_NONE;
}

/* id[0..n): every socket's peripheral ID, port 1's first; 0xFF an empty one. 1: this player's pad does nothing. */
static inline int sb_pad_line(int rule, const uint8_t* id, int n)
{
    int analog = 0, usable = 0;
    if (rule == PAD_RULE_NONE || !n) return 0;
    if (rule == PAD_RULE_SOCKET1) return id[0] == 0x16;
    for (int i = 0; i < n; i++) {
        if (id[i] == 0xFF) continue;
        if (rule == PAD_RULE_FIRST) return id[i] == 0x16;
        analog |= id[i] == 0x16;
        usable |= id[i] == 0x02 || id[i] == 0x15;      /* the digital pad, the Mission Stick */
    }
    return analog && !usable;
}

#endif
