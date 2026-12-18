// Aether Card Manager, GPL-3.0-or-later.
// The user's own multi-disc sets (the disc-set editor), kept in USEREDIT.INI's reserved [DISCSETS] section beside
// [MATCH] (UserEdits.Parse skips both; tools/omsat/useredit.py drops a section with no metadata fields). One line per
// image, keyed by SD path like [MATCH] (an image the header does not tag as disc n of m has no other key):
//   <sd path>=<n> <set name>     disc n of the set, the image that launches for that number
//   <sd path>=<n>a <set name>    an alternate image of disc n (LIBRARY.IDX flags bit2)
//   <sd path>=0                  in no set, whatever its header says ("Split up")
// The menu never reads this file: the card builders turn it into LIBRARY.IDX's set bits and disc bytes
// (DiscSets.Apply), which is all the lid swap reads (contract/SPEC.md §5.4).
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public sealed record DiscSetMember(string Path, int Disc, bool Alt);

/// <summary>One user disc set, or (Split) a group of images kept out of every set. Name is the game's name and the
/// folder name "Organize on card" uses. Organize, Folder and Cover are staged for the next Save changes only and are
/// never written to the file.</summary>
public sealed class DiscSetEdit
{
    public string Name = "";
    public bool Split;
    public List<DiscSetMember> Members = [];
    /// <summary>Staged: move the set's images into one folder on the card at the next Save changes.</summary>
    public bool Organize;
    /// <summary>Staged: the set folder's name when organizing ("" = Name).</summary>
    public string Folder = "";
    /// <summary>Staged: the set's one cover (BOX.TGA in each disc's folder, FOLDER.PNG on the set folder).</summary>
    public Art.RgbaImage? Cover;

    public string FolderName => Folder != "" ? Folder : Name;
    public bool HasStagedWork => Organize || Cover != null;

    public DiscSetEdit Clone() => new() { Name = Name, Split = Split, Members = [.. Members], Organize = Organize, Folder = Folder, Cover = Cover };

    /// <summary>The persisted part (name, split, members in order) is the same.</summary>
    public bool SamePersisted(DiscSetEdit o) => Name == o.Name && Split == o.Split && Members.SequenceEqual(o.Members);
}

public static class DiscSetOverrides
{
    public const string SectionName = "DISCSETS";

    /// <summary>A set name as the file can hold it: no '=' (lines split at the last one), no control characters, no
    /// line breaks, trimmed.</summary>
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
            if (path == "" || !seen.Add(path)) continue;          // an image is in one set only: the first line wins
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

    /// <summary>The sets with every path passed through `map` (an organize moved the images); unmapped paths stay.</summary>
    public static List<DiscSetEdit> Remap(IEnumerable<DiscSetEdit> sets, Func<string, string> map) =>
        [.. sets.Select(s => { var c = s.Clone(); c.Members = [.. s.Members.Select(m => m with { Path = map(m.Path) })]; return c; })];
}
