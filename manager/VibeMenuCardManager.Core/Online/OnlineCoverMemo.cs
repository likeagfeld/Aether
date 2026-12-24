// Aether Card Manager, GPL-3.0-or-later.
// A disc made for another drive carries its game's cover (LiteCover), so its Track 01 md5 is not the games list's. What
// that md5 is with the cover's place as the list has it can only be told by reading the track whole, so every such read
// (the disc as it is made, Check for updates in a folder, Make's check of a card) is remembered here: the md5 of the
// track as it is -> its md5 as the list has it. The card's update badge then answers from the md5 the card already
// keeps (ONLINE.MAN, ONLINE.MD5), with no disc read. Kept in the app-data folder (online-covers.json), newest last.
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

    /// <summary>The md5 a Track 01 with this md5 has with its cover's place as the games list has it, or null: never read.</summary>
    public static string? Listed(string written)
    {
        lock (Gate)
            return Pairs().LastOrDefault(x => string.Equals(x[0], written, StringComparison.OrdinalIgnoreCase))?[1];
    }

    /// <summary>Remembers a track read whole; one whose two md5s are the same (no cover) needs no line.</summary>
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
