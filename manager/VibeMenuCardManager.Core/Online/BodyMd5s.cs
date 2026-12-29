// Aether Card Manager, GPL-3.0-or-later.
// Keeps the md5 of an online disc without its room program (RoomDisc.BodyMd5) on this PC, so that a disc is read whole only once.
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed partial class BodyMd5s(string? file = null)
{
    public const string FileName = "online-body-md5.txt";
    [GeneratedRegex("^([0-9a-f]{32}) ([0-9a-f]{32}|-[0-9]+)$")] private static partial Regex LineRe();

    // "not a disc of ours", with the layouts this version reads: one that reads other layouts must look at the disc again
    static readonly string NotOurs = "-" + AetherFeed.FeedCompat;

    Dictionary<string, string>? _known;
    /// <summary>Tests: the files this instance read whole.</summary>
    public List<string> Reads { get; } = [];

    /// <summary>The one in the app-data folder.</summary>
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

    /// <summary>The sum of the disc whose Track 01 has the md5 `trackMd5`. Null when it is not a whole disc of ours, its
    /// stamp is not its own, or it cannot be read.</summary>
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
