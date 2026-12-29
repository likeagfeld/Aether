/* GENERATED from contract/settings.json by `cd tools && python -m omsat.gen_settings`; do not edit. */
#ifndef OM_SETTINGS_LIST_H
#define OM_SETTINGS_LIST_H
/* a setting's place in om_setting_list */
enum { OM_SET_THEME, OM_SET_SORT, OM_SET_FILTER_GENRE, OM_SET_FILTER_REGION, OM_SET_MUSIC, OM_SET_MUSIC_VOL, OM_SET_SFX,
       OM_SET_CLOCK, OM_SET_ANIM, OM_SET_OVERSCAN, OM_SET_LOADER, OM_SET_IGR, OM_SET_SAVES, OM_SET_SAVES_FIRST,
       OM_SET_CHEATS, OM_SET_RESELECT, OM_SET_SAVER, OM_SET_FW_CHECK, OM_SET_PAD_OK, OM_SET_PAD_BACK, OM_SET_PAD_INFO,
       OM_SET_PAD_FAV, OM_SET_PAD_SORT, OM_SET_PAD_FILTER, OM_SET_PAD_PGUP, OM_SET_PAD_PGDN, OM_SET_SAVES_OTHER,
       OM_SET_IMG_NOTE, OM_SET_COUNT };

enum { OM_SORT_AZ, OM_SORT_GENRE, OM_SORT_REGION, OM_SORT_YEAR, OM_SORT_MULTI, OM_SORT_COUNT };
enum { OM_ANIM_FULL, OM_ANIM_REDUCED, OM_ANIM_OFF, OM_ANIM_COUNT };
enum { OM_OVS_OFF, OM_OVS_STD, OM_OVS_LARGE, OM_OVS_MAX, OM_OVS_COUNT };
enum { OM_LDR_AUTO, OM_LDR_CWX, OM_LDR_JHL, OM_LDR_COUNT };
enum { OM_SVF_NONE, OM_SVF_MOVE, OM_SVF_SHARE, OM_SVF_COUNT };

/* om_settings' fields for these settings; the buttons are its pad */
#define OM_SETTINGS_FIELDS                                                                  \
    char theme[32];         /* the theme's folder name */                                   \
    uint8_t sort;           /* the order of the game list */                                \
    char filter_genre[32];  /* a genre's name, empty: every genre */                        \
    uint8_t filter_region;  /* GAMES.DB's region bits J0 T1 U2 E3 B4, none: every region */ \
    uint8_t music;          /* the menu's music */                                          \
    uint8_t music_vol;      /* 10: the packed level (-14 dB mean), each step -3 dB */       \
    uint8_t sfx;            /* the menu's sound effects */                                  \
    uint8_t clock24;        /* a 24 hour clock */                                           \
    uint8_t anim;           /* how much the menu moves */                                   \
    uint8_t overscan;       /* the margin kept clear at the screen's edge */                \
    uint8_t loader;         /* auto: the database's hint, else CWX */                       \
    uint8_t igr;            /* A+B+C+Start in a game returns to Aether */                   \
    uint8_t saves;          /* saves per game, with Aether as the main menu */              \
    uint8_t saves_first;    /* what a slot's first use does with the general saves */       \
    uint8_t cheats;         /* cheats may run; CHEATS.PAK says which are on */              \
    uint8_t reselect;       /* the cursor starts on RECENT.TXT's first game */              \
    uint8_t saver_min;      /* minutes until the screensaver, 0: never */                   \
    uint8_t fw_check;       /* compare the Satiator's firmware with the tested minimum */   \
    uint8_t saves_other;    /* saves per game while Aether starts from another menu */      \
    uint8_t img_note;       /* the note about being launched from another menu was shown */
#endif
