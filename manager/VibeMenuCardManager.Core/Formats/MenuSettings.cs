// Aether Card Manager, GPL-3.0-or-later.
// Reads and changes SETTINGS.INI exactly as the menu does (menu/src/settings.c); lines it does not know stay.
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public sealed record MenuSettings
{
    public const int MaxBytes = 8192;
    public static readonly string[] SortKeys = ["az", "genre", "region", "year", "multi"];
    public static readonly string[] AnimKeys = ["full", "reduced", "off"];
    public static readonly string[] OverscanKeys = ["off", "8", "16", "24"];
    public static readonly string[] LoaderKeys = ["auto", "cwx", "jhl"];
    public static readonly string[] SavesFirstKeys = ["", "move", "share"];
    public static readonly int[] SaverMinutes = [0, 1, 3, 5];
    public static readonly string[] SaverKeys = ["off", "1", "3", "5"];
    public static readonly string[] PadKeys = ["pad_ok", "pad_back", "pad_info", "pad_fav", "pad_sort", "pad_filter", "pad_pgup", "pad_pgdn"];
    public static readonly string[] PadLabels = ["Play", "Back", "Info", "Favorite", "Sort", "Filter", "Page up", "Page down"];
    public const string Buttons = "ABCXYZLR";
    static readonly string[] Managed = ["theme", "sort", "filter_genre", "filter_region", "music", "music_vol", "sfx", "clock",
                                        "anim", "overscan", "loader", "igr", "saves", "saves_first", "cheats", "reselect", "saver",
                                        "fw_check", .. PadKeys, "saves_other"];

    public string Theme { get; init; } = "saturn";
    public int Sort { get; init; }
    public string FilterGenre { get; init; } = "";
    public int FilterRegion { get; init; }                // region bits as in GAMES.DB: J 0, T 1, U 2, E 3, B 4; 0 means all
    public bool Music { get; init; } = true;
    public int MusicVol { get; init; } = 10;
    public bool Sfx { get; init; } = true;
    public bool Clock24 { get; init; }                    // 12 hours unless set
    public int Anim { get; init; }
    public int Overscan { get; init; } = 1;               // 1 is "8"
    public int Loader { get; init; }
    public bool Igr { get; init; } = true;
    public bool Saves { get; init; } = true;
    /// <summary>Per-game saves while Aether starts from another menu, off unless set; Saves is for Aether as the main menu.
    /// Each keeps its value when the card changes over.</summary>
    public bool SavesOther { get; init; }
    public int SavesFirst { get; init; } = 2;             // 2 is Share
    public bool Cheats { get; init; } = true;
    public bool Reselect { get; init; } = true;
    public int SaverMin { get; init; } = 1;
    public bool FwCheck { get; init; } = true;
    public string Pad { get; init; } = Buttons;           // the button for each action, in the order of PadKeys; each button exactly once

    /// <summary>What the menu would complain about: the first value it does not know, a button used twice, or a line it
    /// cannot read.</summary>
    public string? Note { get; init; }

    static int Cap(string v, int n) => Math.Min(v.Length, n);

    /// <summary>The lines and their line ends; null when a line is over 255 bytes or has a NUL, as the menu then refuses
    /// the file.</summary>
    static List<(string Line, string Eol)>? Lines(string text)
    {
        var o = new List<(string, string)>();
        int p = 0;
        while (p < text.Length)
        {
            int e = text.IndexOf('\n', p);
            string raw = e < 0 ? text[p..] : text[p..e];
            string eol = e < 0 ? "" : "\n";
            if (raw.EndsWith('\r')) { raw = raw[..^1]; eol = e < 0 ? "\r" : "\r\n"; }
            if (raw.Contains('\0') || raw.Length > 255) return null;
            o.Add((raw, eol));
            p = e < 0 ? text.Length : e + 1;
        }
        return o;
    }

    public static int RegionMask(string letters)
    {
        int m = 0;
        foreach (char ch in letters.ToUpperInvariant()) { int i = "JTUEB".IndexOf(ch); if (i >= 0) m |= 1 << i; }
        return m;
    }

    public static string RegionLetters(int mask) => new([.. "JTUEB".Where((c, i) => (mask & (1 << i)) != 0)]);

    /// <summary>The defaults, changed by each line outside a section. A value the menu does not know changes nothing.</summary>
    public static MenuSettings Parse(string text)
    {
        var s = new MenuSettings();
        string? note = null;
        void Bad(string k) => note ??= $"{k}: a value the menu does not recognize (it keeps the previous one)";
        var lines = Lines(text);
        const string Ignored = ": the menu ignores the whole file and uses its defaults (its next save rewrites it)";
        if (lines == null) return s with { Note = "The menu's settings file on the card is damaged" + Ignored };
        var pad = Buttons.ToCharArray();
        bool global = true;
        foreach (var (raw, _) in lines)
        {
            string t = raw.Trim(' ', '\t');
            if (t == "" || t[0] == '#') continue;
            if (t[0] == '[')
            {
                if (!t.Contains(']')) return new MenuSettings { Note = "The menu's settings file on the card is damaged" + Ignored };
                global = t[1..t.IndexOf(']')].Trim(' ', '\t') == "";          // "[]" leads back to the lines outside a section (menu/src/ini.c)
                continue;
            }
            int eq = t.IndexOf('=');
            if (eq < 0) return new MenuSettings { Note = "The menu's settings file on the card is damaged" + Ignored };
            if (!global) continue;
            string k = t[..eq].Trim(' ', '\t'), v = t[(eq + 1)..].Trim(' ', '\t');
            bool OnOff(bool keep, bool named)
            {
                if (v is "on" or "1") return true;
                if (v is "off" or "0") return false;
                if (named) Bad(k);
                return keep;
            }
            int Idx(string[] keys) => Array.IndexOf(keys, v);
            switch (k)
            {
                case "theme": s = s with { Theme = v[..Cap(v, 31)] }; break;
                case "sort": if (Idx(SortKeys) is int si and >= 0) s = s with { Sort = si }; break;
                case "filter_genre": s = s with { FilterGenre = v[..Cap(v, 31)] }; break;
                case "filter_region": s = s with { FilterRegion = RegionMask(v) }; break;
                case "music": s = s with { Music = OnOff(s.Music, false) }; break;
                case "music_vol":
                    if (v.Length is >= 1 and <= 3 && v.All(char.IsAsciiDigit) && int.Parse(v, System.Globalization.CultureInfo.InvariantCulture) is int mv and >= 1 and <= 10)
                        s = s with { MusicVol = mv };
                    break;
                case "sfx": s = s with { Sfx = OnOff(s.Sfx, false) }; break;
                case "clock": s = s with { Clock24 = v != "12" }; break;
                case "anim": if (Idx(AnimKeys) is int ai and >= 0) s = s with { Anim = ai }; else note ??= $"anim: \"{v}\" is not a value the menu knows"; break;
                case "overscan": if (Idx(OverscanKeys) is int oi and >= 0) s = s with { Overscan = oi }; else Bad(k); break;
                case "loader": if (Idx(LoaderKeys) is int li and >= 0) s = s with { Loader = li }; else Bad(k); break;
                case "saves_first": if (Idx(SavesFirstKeys) is int fi and >= 0) s = s with { SavesFirst = fi }; else Bad(k); break;
                case "igr": s = s with { Igr = OnOff(s.Igr, true) }; break;
                case "saves": s = s with { Saves = OnOff(s.Saves, true) }; break;
                case "saves_other": s = s with { SavesOther = OnOff(s.SavesOther, true) }; break;
                case "cheats": s = s with { Cheats = OnOff(s.Cheats, true) }; break;
                case "reselect": s = s with { Reselect = OnOff(s.Reselect, true) }; break;
                case "fw_check": s = s with { FwCheck = OnOff(s.FwCheck, true) }; break;
                case "saver": if (Idx(SaverKeys) is int vi and >= 0) s = s with { SaverMin = SaverMinutes[vi] }; else Bad(k); break;
                default:
                    int a = Array.IndexOf(PadKeys, k);
                    if (a >= 0)
                    {
                        int b = v.Length == 1 ? Buttons.IndexOf(char.ToUpperInvariant(v[0])) : -1;
                        if (b >= 0) pad[a] = Buttons[b]; else Bad(k);
                    }
                    break;
            }
        }
        if (s.SavesFirst == 0) s = s with { Saves = true, SavesFirst = 2 };          // not decided yet: on, with Share
        string p = new(pad);
        if (p.Distinct().Count() != Buttons.Length) { p = Buttons; note ??= "two button settings use the same button: the menu uses the default buttons"; }
        return s with { Pad = p, Note = note };
    }

    /// <summary>Gives action `a` the button `b`; the action that had it gets the old one of `a`.</summary>
    public MenuSettings Assign(int a, char b)
    {
        var p = Pad.ToCharArray();
        int other = Array.IndexOf(p, b);
        if (other >= 0) p[other] = p[a];
        p[a] = b;
        return this with { Pad = new string(p) };
    }

    /// <summary>The menu's own keys with these values, then every other line of the old file byte for byte.</summary>
    public string Merge(string old)
    {
        var sb = new StringBuilder();
        void Put(string k, string v) => sb.Append(k).Append('=').Append(v).Append('\n');
        Put("theme", Theme);
        Put("sort", SortKeys[Sort >= 0 && Sort < SortKeys.Length ? Sort : 0]);
        Put("filter_genre", FilterGenre);
        Put("filter_region", RegionLetters(FilterRegion));
        Put("music", Music ? "on" : "off");
        Put("music_vol", MusicVol is >= 1 and <= 9 ? MusicVol.ToString(System.Globalization.CultureInfo.InvariantCulture) : "10");
        Put("sfx", Sfx ? "on" : "off");
        Put("clock", Clock24 ? "24" : "12");
        Put("anim", AnimKeys[Anim is >= 0 and < 3 ? Anim : 0]);
        Put("overscan", OverscanKeys[Overscan is >= 0 and < 4 ? Overscan : 1]);
        Put("loader", LoaderKeys[Loader is >= 0 and < 3 ? Loader : 0]);
        Put("igr", Igr ? "on" : "off");
        Put("saves", Saves ? "on" : "off");
        Put("saves_first", SavesFirstKeys[SavesFirst is >= 0 and < 3 ? SavesFirst : 0]);
        Put("cheats", Cheats ? "on" : "off");
        Put("reselect", Reselect ? "on" : "off");
        Put("saver", Array.IndexOf(SaverMinutes, SaverMin) is int i and >= 0 ? SaverKeys[i] : "5");
        Put("fw_check", FwCheck ? "on" : "off");
        for (int a = 0; a < PadKeys.Length; a++) Put(PadKeys[a], Pad[a].ToString());
        if (SavesOther) Put("saves_other", "on");                 // only when it is on, as the menu writes it
        bool global = true;
        var lines = Lines(old) ?? throw new FormatException("SETTINGS.INI has a line over 255 bytes or a NUL byte: the menu " +
                                                            "cannot rewrite it either; fix that line by hand first");
        foreach (var (raw, eol) in lines)
        {
            string t = raw.TrimStart(' ', '\t');
            if (t.StartsWith('[')) global = false;
            bool skip = false;
            if (global && t != "" && t[0] != '#')
            {
                int k = 0;
                while (k < t.Length && t[k] != '=' && t[k] != ' ' && t[k] != '\t') k++;
                skip = Managed.Contains(t[..k]);
            }
            if (!skip) sb.Append(raw).Append(eol is "\r\n" ? "\r\n" : "\n");
        }
        if (sb.Length > MaxBytes) throw new FormatException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the settings would not fit the menu's settings file", $"SETTINGS.INI would be over {MaxBytes} B, which the menu refuses"));
        return sb.ToString();
    }

    /// <summary>True when all settings are equal; Note does not count.</summary>
    public bool SameAs(MenuSettings o) => this with { Note = null } == o with { Note = null };
}
