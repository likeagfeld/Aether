// GENERATED from contract/settings.json by `cd tools && python -m omsat.gen_settings`; do not edit.
// Aether Card Manager, GPL-3.0-or-later.
namespace VibeMenuCardManager.Core.Formats;

public sealed partial record MenuSettings
{
    /// <summary>The theme's folder name.</summary>
    public string Theme { get; init; } = "saturn";
    /// <summary>The order of the game list.</summary>
    public int Sort { get; init; } = 0;
    /// <summary>A genre's name, empty: every genre.</summary>
    public string FilterGenre { get; init; } = "";
    /// <summary>GAMES.DB's region bits J0 T1 U2 E3 B4, none: every region.</summary>
    public int FilterRegion { get; init; } = 0;
    /// <summary>The menu's music.</summary>
    public bool Music { get; init; } = true;
    /// <summary>10: the packed level (-14 dB mean), each step -3 dB.</summary>
    public int MusicVol { get; init; } = 10;
    /// <summary>The menu's sound effects.</summary>
    public bool Sfx { get; init; } = true;
    /// <summary>A 24 hour clock.</summary>
    public bool Clock24 { get; init; } = false;
    /// <summary>How much the menu moves.</summary>
    public int Anim { get; init; } = 0;
    /// <summary>The margin kept clear at the screen's edge.</summary>
    public int Overscan { get; init; } = 1;
    /// <summary>Auto: the database's hint, else CWX.</summary>
    public int Loader { get; init; } = 0;
    /// <summary>A+B+C+Start in a game returns to Aether.</summary>
    public bool Igr { get; init; } = true;
    /// <summary>Saves per game, with Aether as the main menu.</summary>
    public bool Saves { get; init; } = true;
    /// <summary>What a slot's first use does with the general saves.</summary>
    public int SavesFirst { get; init; } = 2;
    /// <summary>Cheats may run; CHEATS.PAK says which are on.</summary>
    public bool Cheats { get; init; } = true;
    /// <summary>The cursor starts on RECENT.TXT's first game.</summary>
    public bool Reselect { get; init; } = true;
    /// <summary>Minutes until the screensaver, 0: never.</summary>
    public int SaverMin { get; init; } = 1;
    /// <summary>Compare the Satiator's firmware with the tested minimum.</summary>
    public bool FwCheck { get; init; } = true;
    /// <summary>Saves per game while Aether starts from another menu.</summary>
    public bool SavesOther { get; init; } = false;

    /// <summary>The settings window's sections, with the text under a title.</summary>
    public static readonly IReadOnlyList<(string Title, string? Text)> Sections =
    [
        ("Look and sound", null),
        ("Game list", null),
        ("Launching games", null),
        ("Buttons", "Each action has its own button; giving one a button another has swaps the two. Start, the D-pad and A+B+C+Start are fixed."),
    ];

    /// <summary>Every setting, in the order the file is written.</summary>
    public static readonly IReadOnlyList<Setting> All =
    [
        new("theme", SettingKind.Text, s => s.Theme, (s, v) => s with { Theme = v })
            { Max = 31, Section = "Look and sound", Label = "Theme" },
        new("sort", SettingKind.Choice, s => s.Sort, (s, v) => s with { Sort = v })
            { Default = 0, Section = "Game list", Label = "Sort",
              Choices = [new("az", 0, "A-Z"), new("genre", 1, "Genre"), new("region", 2, "Region"), new("year", 3, "Year"), new("multi", 4, "Multi-disc")] },
        new("filter_genre", SettingKind.Text, s => s.FilterGenre, (s, v) => s with { FilterGenre = v })
            { Max = 31, Section = "Game list", Label = "Genre filter" },
        new("filter_region", SettingKind.Regions, s => s.FilterRegion, (s, v) => s with { FilterRegion = v })
            { Default = 0, Section = "Game list", Label = "Region filter", Tip = "None ticked: every region. Several: any of them" },
        new("music", SettingKind.Switch, s => s.Music ? 1 : 0, (s, v) => s with { Music = v != 0 })
            { Default = 1, Section = "Look and sound", Label = "Music" },
        new("music_vol", SettingKind.Number, s => s.MusicVol, (s, v) => s with { MusicVol = v })
            { Default = 10, Min = 1, Max = 10, Section = "Look and sound", Label = "Music volume", Tip = "10 is the full level; each step down is 3 dB quieter" },
        new("sfx", SettingKind.Switch, s => s.Sfx ? 1 : 0, (s, v) => s with { Sfx = v != 0 })
            { Default = 1, Section = "Look and sound", Label = "Sound effects" },
        new("clock", SettingKind.Switch, s => s.Clock24 ? 1 : 0, (s, v) => s with { Clock24 = v != 0 })
            { Default = 0, Section = "Look and sound", Label = "Clock",
              Choices = [new("12", 0, "12 hour"), new("24", 1, "24 hour")] },
        new("anim", SettingKind.Choice, s => s.Anim, (s, v) => s with { Anim = v })
            { Default = 0, Section = "Look and sound", Label = "Animations",
              Choices = [new("full", 0, "Full"), new("reduced", 1, "Reduced"), new("off", 2, "Off")] },
        new("overscan", SettingKind.Choice, s => s.Overscan, (s, v) => s with { Overscan = v })
            { Default = 1, Reported = true, Section = "Look and sound", Label = "Screen margin (overscan)", Tip = "The margin the menu keeps clear of the screen's edge; 8 px is the layout as designed",
              Choices = [new("off", 0, "Off"), new("8", 1, "8 px"), new("16", 2, "16 px"), new("24", 3, "24 px")] },
        new("loader", SettingKind.Choice, s => s.Loader, (s, v) => s with { Loader = v })
            { Default = 0, Reported = true, Section = "Launching games", Label = "Loader", Tip = "Auto uses the game's compatibility hint, else CWX; a game's own choice wins",
              Choices = [new("auto", 0, "Auto"), new("cwx", 1, "CWX"), new("jhl", 2, "JHL")] },
        new("igr", SettingKind.Switch, s => s.Igr ? 1 : 0, (s, v) => s with { Igr = v != 0 })
            { Default = 1, Reported = true, Section = "Launching games", Label = "In-game reset", Tip = "A+B+C+Start inside a game goes back to Aether, where the loader supports it" },
        new("saves", SettingKind.Switch, s => s.Saves ? 1 : 0, (s, v) => s with { Saves = v != 0 })
            { Default = 1, Reported = true, Section = "Launching games", Label = "Per-game saves" },
        new("saves_first", SettingKind.Choice, s => s.SavesFirst, (s, v) => s with { SavesFirst = v })
            { Default = 2, Reported = true, Section = "Launching games", Label = "A slot's first use", Tip = "Share: the slot starts with a copy of the general saves. Move: it takes them",
              Choices = [new("", 0, null), new("move", 1, "Move"), new("share", 2, "Share")] },
        new("cheats", SettingKind.Switch, s => s.Cheats ? 1 : 0, (s, v) => s with { Cheats = v != 0 })
            { Default = 1, Reported = true, Section = "Launching games", Label = "Cheats" },
        new("reselect", SettingKind.Switch, s => s.Reselect ? 1 : 0, (s, v) => s with { Reselect = v != 0 })
            { Default = 1, Reported = true, Section = "Game list", Label = "Start on the last game played" },
        new("saver", SettingKind.Choice, s => s.SaverMin, (s, v) => s with { SaverMin = v })
            { Default = 1, Reported = true, Section = "Look and sound", Label = "Screensaver",
              Choices = [new("off", 0, "Off"), new("1", 1, "1 minute"), new("3", 3, "3 minutes"), new("5", 5, "5 minutes")] },
        new("fw_check", SettingKind.Switch, s => s.FwCheck ? 1 : 0, (s, v) => s with { FwCheck = v != 0 })
            { Default = 1, Reported = true, Section = "Launching games", Label = "Firmware check", Tip = "Warn when the Satiator firmware is older than the oldest one Aether was tested on" },
        new("pad_ok", SettingKind.Button, s => Buttons.IndexOf(s.Pad[0]), (s, v) => s with { Pad = WithButton(s.Pad, 0, v) })
            { Default = 0, Reported = true, Section = "Buttons", Label = "Play" },
        new("pad_back", SettingKind.Button, s => Buttons.IndexOf(s.Pad[1]), (s, v) => s with { Pad = WithButton(s.Pad, 1, v) })
            { Default = 1, Reported = true, Section = "Buttons", Label = "Back" },
        new("pad_info", SettingKind.Button, s => Buttons.IndexOf(s.Pad[2]), (s, v) => s with { Pad = WithButton(s.Pad, 2, v) })
            { Default = 2, Reported = true, Section = "Buttons", Label = "Info" },
        new("pad_fav", SettingKind.Button, s => Buttons.IndexOf(s.Pad[3]), (s, v) => s with { Pad = WithButton(s.Pad, 3, v) })
            { Default = 3, Reported = true, Section = "Buttons", Label = "Favorite" },
        new("pad_sort", SettingKind.Button, s => Buttons.IndexOf(s.Pad[4]), (s, v) => s with { Pad = WithButton(s.Pad, 4, v) })
            { Default = 4, Reported = true, Section = "Buttons", Label = "Sort" },
        new("pad_filter", SettingKind.Button, s => Buttons.IndexOf(s.Pad[5]), (s, v) => s with { Pad = WithButton(s.Pad, 5, v) })
            { Default = 5, Reported = true, Section = "Buttons", Label = "Filter" },
        new("pad_pgup", SettingKind.Button, s => Buttons.IndexOf(s.Pad[6]), (s, v) => s with { Pad = WithButton(s.Pad, 6, v) })
            { Default = 6, Reported = true, Section = "Buttons", Label = "Page up" },
        new("pad_pgdn", SettingKind.Button, s => Buttons.IndexOf(s.Pad[7]), (s, v) => s with { Pad = WithButton(s.Pad, 7, v) })
            { Default = 7, Reported = true, Section = "Buttons", Label = "Page down" },
        new("saves_other", SettingKind.Switch, s => s.SavesOther ? 1 : 0, (s, v) => s with { SavesOther = v != 0 })
            { Default = 0, Reported = true, OnlyWhenOn = true, Label = "Per-game saves", Tip = "Aether is launched from another menu on this card. Off: games use the saves now in the console" },
    ];
}
