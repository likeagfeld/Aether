// Aether Card Manager, GPL-3.0-or-later.
// The names of an online game's folder and files on the card, and .cue files written to match.
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public static partial class OnlineNames
{
    [GeneratedRegex(@"\b\d+P\b", RegexOptions.IgnoreCase)] private static partial Regex Tag();
    [GeneratedRegex(@"\s+")] private static partial Regex Spaces();
    [GeneratedRegex("FILE \"[^\"]*\" BINARY")] private static partial Regex FileLine();
    const string Illegal = ":?*/\\\"<>|";

    public static string For(OnlineGame g) =>
        Clean(!string.IsNullOrWhiteSpace(g.DisplayName) ? g.DisplayName! : Tag().Replace(g.Title, " ").Trim() + " (Aether)");

    static string Clean(string s)
    {
        var chars = s.Select(c => c < ' ' || Illegal.Contains(c) ? ' ' : c).ToArray();
        return Spaces().Replace(new string(chars), " ").Trim().TrimEnd('.', ' ');
    }

    /// <summary>The name, or with " (2)" and so on when `taken` has it.</summary>
    public static string Unique(string name, ISet<string> taken)
    {
        if (!taken.Contains(name)) return name;
        for (int n = 2; ; n++) { var c = $"{name} ({n})"; if (!taken.Contains(c)) return c; }
    }

    public static string TrackFile(string name, int track) => TrackFile(name, track, ".bin");

    /// <summary>A track's file name; the extension stays, since a TOSEC track can be a .wav.</summary>
    public static string TrackFile(string name, int track, string ext) => $"{name} (Track {track:00}){ext}";

    [GeneratedRegex("^(\\s*FILE\\s+\")([^\"]*)(\"\\s+\\S+\\s*)$", RegexOptions.IgnoreCase)] private static partial Regex FileRe();
    [GeneratedRegex("^\\s*TRACK\\s+(\\d+)\\s", RegexOptions.IgnoreCase)] private static partial Regex TrackRe();

    /// <summary>A .cue with its files renamed to `name`, and those files as (old, new). Null unless it has one file for
    /// each track, numbered 1, 2, 3 ..., all in its own folder. Every other byte stays.</summary>
    public static (string Cue, IReadOnlyList<(string From, string To)> Files)? RenameCue(string cue, string name)
    {
        var lines = cue.Split('\n');
        var files = new List<(string From, string To)>();
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        int fileLine = -1, tracks = 0;
        var o = new string[lines.Length];
        bool Close() => fileLine < 0 || tracks == 1;
        for (int i = 0; i < lines.Length; i++)
        {
            string l = lines[i], body = l.TrimEnd('\r');
            o[i] = l;
            if (FileRe().Match(body) is { Success: true } f)
            {
                if (!Close()) return null;
                string old = f.Groups[2].Value;
                if (old == "" || old.IndexOfAny(['/', '\\', ':']) >= 0 || !seen.Add(old)) return null;
                fileLine = i;
                tracks = 0;
                files.Add((old, ""));
            }
            else if (TrackRe().Match(body) is { Success: true } t)
            {
                if (fileLine < 0 || ++tracks > 1 || int.Parse(t.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture) != files.Count) return null;
                var (from, _) = files[^1];
                string to = TrackFile(name, files.Count, Path.GetExtension(from));
                files[^1] = (from, to);
                var m = FileRe().Match(lines[fileLine].TrimEnd('\r'));
                o[fileLine] = m.Groups[1].Value + to + m.Groups[3].Value + (lines[fileLine].EndsWith('\r') ? "\r" : "");
            }
        }
        if (files.Count == 0 || !Close()) return null;
        return (string.Join('\n', o), files);
    }

    /// <summary>The .cue with new file names in the order of its FILE lines.</summary>
    public static string RewriteCue(string cue, string name)
    {
        int track = 0;
        return FileLine().Replace(cue, _ => $"FILE \"{TrackFile(name, ++track)}\" BINARY");
    }
}
