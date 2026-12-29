// Aether Card Manager, GPL-3.0-or-later.
// The player's own disc sets in USEREDIT.INI: "path=2 Name" is disc 2, "path=2a Name" an alternate, "path=0" in no set.
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public sealed record DiscSetMember(string Path, int Disc, bool Alt);

/// <summary>One of the player's sets or, with Split, images that are in none. Organize, Folder and Cover are only for the
/// next save and never written to the file.</summary>
public sealed class DiscSetEdit
{
    public string Name = "";
    public bool Split;
    public List<DiscSetMember> Members = [];
    /// <summary>Move the images into one folder at the next save.</summary>
    public bool Organize;
    /// <summary>That folder's name; "" uses Name.</summary>
    public string Folder = "";
    /// <summary>The cover for the set's folder and all its discs.</summary>
    public Art.RgbaImage? Cover;

    public string FolderName => Folder != "" ? Folder : Name;
    public bool HasStagedWork => Organize || Cover != null;

    public DiscSetEdit Clone() => new() { Name = Name, Split = Split, Members = [.. Members], Organize = Organize, Folder = Folder, Cover = Cover };

    /// <summary>True when the part that is kept in the file is the same.</summary>
    public bool SamePersisted(DiscSetEdit o) => Name == o.Name && Split == o.Split && Members.SequenceEqual(o.Members);
}

public static class DiscSetOverrides
{
    public const string SectionName = "DISCSETS";

    /// <summary>A name without '=' and control characters, which the file cannot hold.</summary>
    public static string CleanName(string name) =>
        new string([.. (name ?? "").Where(c => c >= ' ' && c != '=' && c != '\x7f')]).Trim();

    public static List<DiscSetEdit> Parse(string text)
    {
        var sets = new List<DiscSetEdit>();
        var byName = new Dictionary<string, DiscSetEdit>(StringComparer.OrdinalIgnoreCase);
        DiscSetEdit? split = null;
        var seen = new HashSet<string>(StringComparer.Ordinal);
        bool inSection = false;
        foreach (var raw in text.Replace("\r\n", "\n").Split('\n'))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            if (line[0] == '[' && line.EndsWith(']')) { inSection = line[1..^1].Trim() == SectionName; continue; }
            if (!inSection) continue;
            int eq = line.LastIndexOf('=');
            if (eq <= 0) continue;
            string path = line[..eq].Trim(), v = line[(eq + 1)..].Trim();
            if (path == "" || !seen.Add(path)) continue;          // an image is in one set only: the first line counts
            if (v == "0")
            {
                if (split == null) sets.Add(split = new DiscSetEdit { Split = true });
                split.Members.Add(new DiscSetMember(path, 0, false));
                continue;
            }
            int sp = v.IndexOf(' ');
            if (sp < 0) { seen.Remove(path); continue; }
            string num = v[..sp], name = CleanName(v[(sp + 1)..]);
            bool alt = num.EndsWith('a');
            if (alt) num = num[..^1];
            if (name == "" || !int.TryParse(num, NumberStyles.None, CultureInfo.InvariantCulture, out int disc) || disc is < 1 or > 9)
            {
                seen.Remove(path);
                continue;
            }
            if (!byName.TryGetValue(name, out var set)) { sets.Add(set = byName[name] = new DiscSetEdit { Name = name }); }
            set.Members.Add(new DiscSetMember(path, disc, alt));
        }
        return sets;
    }

    public static string Write(IEnumerable<DiscSetEdit> sets)
    {
        var lines = new List<string>();
        foreach (var s in sets)
        {
            if (s.Split) { lines.AddRange(s.Members.Select(m => m.Path + "=0")); continue; }
            string name = CleanName(s.Name);
            if (name == "") continue;
            lines.AddRange(s.Members.Where(m => m.Disc is >= 1 and <= 9)
                                    .Select(m => $"{m.Path}={m.Disc.ToString(CultureInfo.InvariantCulture)}{(m.Alt ? "a" : "")} {name}"));
        }
        if (lines.Count == 0) return "";
        var sb = new StringBuilder("[" + SectionName + "]\n");
        foreach (var l in lines) sb.Append(l).Append('\n');
        return sb.ToString();
    }

    /// <summary>The sets with their paths changed by `map`, after images moved.</summary>
    public static List<DiscSetEdit> Remap(IEnumerable<DiscSetEdit> sets, Func<string, string> map) =>
        [.. sets.Select(s => { var c = s.Clone(); c.Members = [.. s.Members.Select(m => m with { Path = map(m.Path) })]; return c; })];
}
