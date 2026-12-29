// Aether Card Manager, GPL-3.0-or-later.
// Reads and changes SETTINGS.INI exactly as the menu does (menu/src/settings.c); lines it does not know stay. The settings
// themselves are in MenuSettings.List.cs, made from contract/settings.json.
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public sealed partial record MenuSettings
{
    public const int MaxBytes = 8192;
    public const string Buttons = "ABCXYZLR";
    public static int[] SaverMinutes => [.. All.Single(d => d.Key == "saver").Choices.Select(c => c.Number)];
    public static string[] PadKeys => [.. All.Where(d => d.Kind == SettingKind.Button).Select(d => d.Key)];
    public static string[] PadLabels => [.. All.Where(d => d.Kind == SettingKind.Button).Select(d => d.Label)];

    /// <summary>The button for each action, in the order of the pad_ settings; each button exactly once.</summary>
    public string Pad { get; init; } = Buttons;

    /// <summary>What the menu would complain about: the first value it does not know, a button used twice, or a line it
    /// cannot read.</summary>
    public string? Note { get; init; }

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

    /// <summary>The number a value stands for; null for one the menu does not know.</summary>
    static int? NumberOf(Setting d, string v)
    {
        if (d.Key == "clock") return v == "12" ? 0 : 1;                               // anything but 12 is 24
        switch (d.Kind)
        {
            case SettingKind.Regions: return RegionMask(v);
            case SettingKind.Button:
                int b = v.Length == 1 ? Buttons.IndexOf(char.ToUpperInvariant(v[0])) : -1;
                return b >= 0 ? b : null;
            case SettingKind.Number:
                int n = v.Length is >= 1 and <= 3 && v.All(char.IsAsciiDigit) ? int.Parse(v, CultureInfo.InvariantCulture) : -1;
                return n >= d.Min && n <= d.Max ? n : null;
            default:
                if (d.Kind == SettingKind.Switch && v is "0" or "1") return v[0] - '0';
                return d.Choices.FirstOrDefault(c => c.Value == v)?.Number;
        }
    }

    /// <summary>The defaults, changed by each line outside a section. A value the menu does not know changes nothing.</summary>
    public static MenuSettings Parse(string text)
    {
        var s = new MenuSettings();
        string? note = null;
        const string Damaged = "The menu's settings file on the card is damaged: the menu ignores the whole file and uses its defaults (its next save rewrites it)";
        var lines = Lines(text);
        if (lines == null) return s with { Note = Damaged };
        bool global = true;
        foreach (var (raw, _) in lines)
        {
            string t = raw.Trim(' ', '\t');
            if (t == "" || t[0] == '#') continue;
            if (t[0] == '[')
            {
                if (!t.Contains(']')) return new MenuSettings { Note = Damaged };
                global = t[1..t.IndexOf(']')].Trim(' ', '\t') == "";          // "[]" leads back to the lines outside a section (menu/src/ini.c)
                continue;
            }
            int eq = t.IndexOf('=');
            if (eq < 0) return new MenuSettings { Note = Damaged };
            string k = t[..eq].Trim(' ', '\t'), v = t[(eq + 1)..].Trim(' ', '\t');
            if (!global || All.FirstOrDefault(d => d.Key == k) is not { } setting) continue;
            if (setting.Kind == SettingKind.Text) s = setting.SetText(s, v[..Math.Min(v.Length, setting.Max)]);
            else if (NumberOf(setting, v) is int n) s = setting.Set(s, n);
            else if (k == "anim") note ??= $"anim: \"{v}\" is not a value the menu knows";
            else if (setting.Reported) note ??= $"{k}: a value the menu does not recognize (it keeps the previous one)";
        }
        if (s.SavesFirst == 0) s = s with { Saves = true, SavesFirst = 2 };          // not decided yet: on, with Share
        if (s.Pad.Distinct().Count() != Buttons.Length)
        {
            s = s with { Pad = Buttons };
            note ??= "two button settings use the same button: the menu uses the default buttons";
        }
        return s with { Note = note };
    }

    static string WithButton(string pad, int action, int button) => pad[..action] + Buttons[button] + pad[(action + 1)..];

    /// <summary>Gives action `a` the button `b`; the action that had it gets the old one of `a`.</summary>
    public MenuSettings Assign(int a, char b)
    {
        var p = Pad.ToCharArray();
        int other = Array.IndexOf(p, b);
        if (other >= 0) p[other] = p[a];
        p[a] = b;
        return this with { Pad = new string(p) };
    }

    /// <summary>The setting's value as the file has it.</summary>
    string ValueText(Setting d) => d.Kind switch
    {
        SettingKind.Text => d.GetText(this),
        SettingKind.Regions => RegionLetters(d.Get(this)),
        SettingKind.Button => Buttons[d.Get(this)].ToString(),
        SettingKind.Number => (d.Get(this) is int n && n >= d.Min && n <= d.Max ? n : d.Default).ToString(CultureInfo.InvariantCulture),
        _ => d.ChoiceOf(d.Get(this)).Value,
    };

    /// <summary>The menu's own keys with these values, then every other line of the old file byte for byte.</summary>
    public string Merge(string old)
    {
        var sb = new StringBuilder();
        foreach (var d in All)
            if (!d.OnlyWhenOn || d.Get(this) != 0) sb.Append(d.Key).Append('=').Append(ValueText(d)).Append('\n');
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
                skip = All.Any(d => d.Key == t[..k]);
            }
            if (!skip) sb.Append(raw).Append(eol is "\r\n" ? "\r\n" : "\n");
        }
        if (sb.Length > MaxBytes) throw new FormatException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the settings would not fit the menu's settings file", $"SETTINGS.INI would be over {MaxBytes} B, which the menu refuses"));
        return sb.ToString();
    }

    /// <summary>True when all settings are equal; Note does not count.</summary>
    public bool SameAs(MenuSettings o) => this with { Note = null } == o with { Note = null };
}
