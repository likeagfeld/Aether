// Aether Card Manager, GPL-3.0-or-later.
// Remembers which md5 a disc with a cover in it has without that cover, as only reading the whole disc can tell.
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online;

public static class OnlineCoverMemo
{
    public const string FileName = "online-covers.json";
    const int Max = 512;
    static readonly object Gate = new();
    static List<string[]>? _pairs;
    static string? _from;

    static string FilePath() => Path.Combine(Backup.AppDataDir.Get(), FileName);

    static List<string[]> Pairs()
    {
        string p = FilePath();
        if (_pairs != null && _from == p) return _pairs;
        var o = new List<string[]>();
        try
        {
            if (File.Exists(p) && JsonSerializer.Deserialize<string[][]>(File.ReadAllBytes(p)) is { } d)
                o.AddRange(d.Where(x => x is { Length: 2 } && x[0] != null && x[1] != null));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException) { }
        (_pairs, _from) = (o, p);
        return o;
    }

    /// <summary>The md5 without the cover of a disc with this md5; null when that disc was never read.</summary>
    public static string? Listed(string written)
    {
        lock (Gate)
            return Pairs().LastOrDefault(x => string.Equals(x[0], written, StringComparison.OrdinalIgnoreCase))?[1];
    }

    /// <summary>Remembers a disc that was read whole; without a cover there is nothing to remember.</summary>
    public static void Note(string written, string listed)
    {
        if (string.Equals(written, listed, StringComparison.OrdinalIgnoreCase)) return;
        lock (Gate)
        {
            var pairs = Pairs();
            if (pairs.Any(x => string.Equals(x[0], written, StringComparison.OrdinalIgnoreCase) && string.Equals(x[1], listed, StringComparison.OrdinalIgnoreCase))) return;
            pairs.RemoveAll(x => string.Equals(x[0], written, StringComparison.OrdinalIgnoreCase));
            pairs.Add([written.ToLowerInvariant(), listed.ToLowerInvariant()]);
            if (pairs.Count > Max) pairs.RemoveRange(0, pairs.Count - Max);
            AetherFeed.Keep(FilePath(), JsonSerializer.SerializeToUtf8Bytes(pairs));
        }
    }
}
