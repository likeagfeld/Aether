// Aether Card Manager, GPL-3.0-or-later.
// Reads and writes FAVS.TXT and RECENT.TXT, one path a line, as the menu does (menu/src/plist.c).
namespace VibeMenuCardManager.Core.Formats;

public sealed record PathListResult(List<string> Paths, int Dropped);

public static class PathList
{
    public const int FavsMax = 256, RecentMax = 20;

    /// <summary>The paths, without duplicates and at most `cap`. Those not in `known` are left out and counted; null skips
    /// that check.</summary>
    public static PathListResult Parse(string text, int cap, IReadOnlySet<string>? known = null)
    {
        var kept = new List<string>();
        var seen = new HashSet<string>();
        int dropped = 0;
        foreach (var raw in text.Replace("\r\n", "\n").Split('\n'))
        {
            string line = raw.TrimEnd('\r');
            if (line.Length == 0 || line[0] == '#') continue;
            if ((known != null && !known.Contains(line)) || seen.Contains(line) || kept.Count >= cap) { dropped++; continue; }
            seen.Add(line);
            kept.Add(line);
        }
        return new PathListResult(kept, dropped);
    }

    /// <summary>Each path with "\n" after it, at most `cap` of them.</summary>
    public static byte[] Write(IEnumerable<string> paths, int cap) =>
        System.Text.Encoding.UTF8.GetBytes(string.Concat(paths.Take(cap).Select(p => p + "\n")));
}
