// Aether Card Manager, GPL-3.0-or-later.
// The games the player matched by hand, in USEREDIT.INI's [MATCH] as "path=key". By path, as an unmatched disc has no key.
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public static class MatchOverrides
{
    public const string SectionName = "MATCH";

    /// <summary>The section's lines, wherever it is in the text.</summary>
    public static Dictionary<string, string> Parse(string text)
    {
        var o = new Dictionary<string, string>();
        bool inSection = false;
        foreach (var raw in text.Replace("\r\n", "\n").Split('\n'))
        {
            string line = raw.Trim();
            if (line.Length == 0 || line[0] == '#') continue;
            if (line[0] == '[' && line.EndsWith(']')) { inSection = line[1..^1].Trim() == SectionName; continue; }
            if (!inSection) continue;
            int eq = line.LastIndexOf('=');       // the last '=', since a path can have one too
            if (eq < 0) continue;
            string path = line[..eq].Trim(), key = line[(eq + 1)..].Trim();
            if (path != "" && key != "") o[path] = key;
        }
        return o;
    }

    public static string Write(IReadOnlyDictionary<string, string> matches)
    {
        if (matches.Count == 0) return "";
        var sb = new StringBuilder("[" + SectionName + "]\n");
        foreach (var (path, key) in matches.OrderBy(kv => kv.Key, StringComparer.Ordinal))
            sb.Append(path).Append('=').Append(key).Append('\n');
        return sb.ToString();
    }
}
