// Aether Card Manager, GPL-3.0-or-later.
// The body md5 of an online disc (RoomDisc.BodyMd5: the md5 of Track 01 but for its room program), always computed
// from the whole Track 01, never taken from the disc's stamp. It is a function of the track's bytes alone, so it is
// kept on this computer by the track's own md5 (which ONLINE.MD5 already keeps per file): a disc is read whole for it
// once, and an entry can never go stale. The file, in the app-data folder: one "<track md5> <body md5>" a line, the
// body "-3" for a Track 01 that is not a whole disc of ours (changed since it was made, or its stamp not its own), as a
// Card Manager says that reads disc layouts up to 3 (AetherFeed.FeedCompat). One that reads others looks at the disc
// again, and so it does for the "-" that Beta 7 wrote.
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed partial class BodyMd5s(string? file = null)
{
    public const string FileName = "online-body-md5.txt";
    [GeneratedRegex("^([0-9a-f]{32}) ([0-9a-f]{32}|-[0-9]+)$")] private static partial Regex LineRe();

    static readonly string NotOurs = "-" + AetherFeed.FeedCompat;

    Dictionary<string, string>? _known;
    /// <summary>The Track 01 files read whole by this instance.</summary>
    public List<string> Reads { get; } = [];

    /// <summary>The one kept in the app-data folder.</summary>
    public static BodyMd5s Kept() => new(Path.Combine(Backup.AppDataDir.Get(), FileName));

    Dictionary<string, string> Known()
    {
        if (_known != null) return _known;
        _known = new(StringComparer.Ordinal);
        try
        {
            if (file != null && File.Exists(file))
                foreach (string line in File.ReadAllLines(file))
                    if (LineRe().Match(line) is { Success: true } m && (m.Groups[2].Value[0] != '-' || m.Groups[2].Value == NotOurs)) _known[m.Groups[1].Value] = m.Groups[2].Value;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return _known;
    }

    /// <summary>The body md5 of the Track 01 file whose md5 is `trackMd5`, lower-case hex; null when it is not a whole
    /// disc of ours whose stamp (if it has one) is its own (RoomDisc.CheckDisc), or cannot be read.</summary>
    public string? Of(string trackMd5, string track01)
    {
        trackMd5 = trackMd5.ToLowerInvariant();
        if (Known().TryGetValue(trackMd5, out var have)) return have == NotOurs ? null : have;
        string body;
        try
        {
            Reads.Add(track01);
            body = RoomDisc.CheckDisc(File.ReadAllBytes(track01)).Body;
        }
        catch (RoomDiscException) { body = NotOurs; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
        Known()[trackMd5] = body;
        try
        {
            if (file != null)
            {
                Directory.CreateDirectory(Path.GetDirectoryName(file)!);
                File.AppendAllText(file, trackMd5 + " " + body + "\n");
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return body == NotOurs ? null : body;
    }
}
