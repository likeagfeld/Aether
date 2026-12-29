/* GENERATED from contract/settings.json by `cd tools && python -m omsat.gen_settings`; do not edit. */
#include <stddef.h>
#include "settings.h"

static const om_choice k_switch[] = { { "off", "Off", 0 }, { "on", "On", 1 } };
static const om_choice k_theme[] = { { "saturn", NULL, 0 } };
static const om_choice k_sort[] = {
    { "az", "A-Z", OM_SORT_AZ },
    { "genre", "GENRE", OM_SORT_GENRE },
    { "region", "REGION", OM_SORT_REGION },
    { "year", "YEAR", OM_SORT_YEAR },
    { "multi", "MULTI-DISC", OM_SORT_MULTI },
};
static const om_choice k_filter_genre[] = { { "", NULL, 0 } };
static const om_choice k_clock[] = {
    { "12", "12h", 0 },
    { "24", "24h", 1 },
};
static const om_choice k_anim[] = {
    { "full", "Full", OM_ANIM_FULL },
    { "reduced", "Reduced", OM_ANIM_REDUCED },
    { "off", "Off", OM_ANIM_OFF },
};
static const om_choice k_overscan[] = {
    { "off", "Off", OM_OVS_OFF },
    { "8", "8 px", OM_OVS_STD },
    { "16", "16 px", OM_OVS_LARGE },
    { "24", "24 px", OM_OVS_MAX },
};
static const om_choice k_loader[] = {
    { "auto", "Auto", OM_LDR_AUTO },
    { "cwx", "CWX", OM_LDR_CWX },
    { "jhl", "JHL", OM_LDR_JHL },
};
static const om_choice k_saves_first[] = {
    { "", NULL, OM_SVF_NONE },
    { "move", NULL, OM_SVF_MOVE },
    { "share", NULL, OM_SVF_SHARE },
};
static const om_choice k_saver[] = {
    { "off", "Off", 0 },
    { "1", "1 min", 1 },
    { "3", "3 min", 3 },
    { "5", "5 min", 5 },
};

/* key, choices, kind, its field, default, min, max, flags */
const om_setting om_setting_list[OM_SET_COUNT] = {
    [OM_SET_THEME] = { "theme", k_theme, OM_KIND_TEXT, offsetof(om_settings, theme),
        0, 0, 31, 0 },
    [OM_SET_SORT] = { "sort", k_sort, OM_KIND_CHOICE, offsetof(om_settings, sort),
        0, 0, 5, 0 },
    [OM_SET_FILTER_GENRE] = { "filter_genre", k_filter_genre, OM_KIND_TEXT, offsetof(om_settings, filter_genre),
        0, 0, 31, 0 },
    [OM_SET_FILTER_REGION] = { "filter_region", NULL, OM_KIND_REGIONS, offsetof(om_settings, filter_region),
        0, 0, 0, 0 },
    [OM_SET_MUSIC] = { "music", k_switch, OM_KIND_SWITCH, offsetof(om_settings, music),
        1, 0, 2, 0 },
    [OM_SET_MUSIC_VOL] = { "music_vol", NULL, OM_KIND_NUMBER, offsetof(om_settings, music_vol),
        10, 1, 10, 0 },
    [OM_SET_SFX] = { "sfx", k_switch, OM_KIND_SWITCH, offsetof(om_settings, sfx),
        1, 0, 2, 0 },
    [OM_SET_CLOCK] = { "clock", k_clock, OM_KIND_SWITCH, offsetof(om_settings, clock24),
        0, 0, 2, 0 },
    [OM_SET_ANIM] = { "anim", k_anim, OM_KIND_CHOICE, offsetof(om_settings, anim),
        0, 0, 3, 0 },
    [OM_SET_OVERSCAN] = { "overscan", k_overscan, OM_KIND_CHOICE, offsetof(om_settings, overscan),
        1, 0, 4, OM_SETF_REPORT },
    [OM_SET_LOADER] = { "loader", k_loader, OM_KIND_CHOICE, offsetof(om_settings, loader),
        0, 0, 3, OM_SETF_REPORT },
    [OM_SET_IGR] = { "igr", k_switch, OM_KIND_SWITCH, offsetof(om_settings, igr),
        1, 0, 2, OM_SETF_REPORT },
    [OM_SET_SAVES] = { "saves", k_switch, OM_KIND_SWITCH, offsetof(om_settings, saves),
        1, 0, 2, OM_SETF_REPORT },
    [OM_SET_SAVES_FIRST] = { "saves_first", k_saves_first, OM_KIND_CHOICE, offsetof(om_settings, saves_first),
        2, 0, 3, OM_SETF_REPORT },
    [OM_SET_CHEATS] = { "cheats", k_switch, OM_KIND_SWITCH, offsetof(om_settings, cheats),
        1, 0, 2, OM_SETF_REPORT },
    [OM_SET_RESELECT] = { "reselect", k_switch, OM_KIND_SWITCH, offsetof(om_settings, reselect),
        1, 0, 2, OM_SETF_REPORT },
    [OM_SET_SAVER] = { "saver", k_saver, OM_KIND_CHOICE, offsetof(om_settings, saver_min),
        1, 0, 4, OM_SETF_REPORT },
    [OM_SET_FW_CHECK] = { "fw_check", k_switch, OM_KIND_SWITCH, offsetof(om_settings, fw_check),
        1, 0, 2, OM_SETF_REPORT },
    [OM_SET_PAD_OK] = { "pad_ok", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_OK]),
        0, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_BACK] = { "pad_back", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_BACK]),
        1, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_INFO] = { "pad_info", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_INFO]),
        2, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_FAV] = { "pad_fav", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_FAV]),
        3, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_SORT] = { "pad_sort", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_SORT]),
        4, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_FILTER] = { "pad_filter", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_FILTER]),
        5, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_PGUP] = { "pad_pgup", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_PGUP]),
        6, 0, 0, OM_SETF_REPORT },
    [OM_SET_PAD_PGDN] = { "pad_pgdn", NULL, OM_KIND_BUTTON, offsetof(om_settings, pad.btn[OM_ACT_PGDN]),
        7, 0, 0, OM_SETF_REPORT },
    [OM_SET_SAVES_OTHER] = { "saves_other", k_switch, OM_KIND_SWITCH, offsetof(om_settings, saves_other),
        0, 0, 2, OM_SETF_REPORT | OM_SETF_WHEN_ON },
    [OM_SET_IMG_NOTE] = { "img_note", k_switch, OM_KIND_SWITCH, offsetof(om_settings, img_note),
        0, 0, 2, OM_SETF_REPORT | OM_SETF_WHEN_ON },
};

const char *const om_button_label[OM_ACT_COUNT] = {
    "Play",
    "Back",
    "Info",
    "Favorite",
    "Sort",
    "Filter",
    "Page up",
    "Page down",
};
