// Aether Card Manager, GPL-3.0-or-later.
// R11's game feed: switchboard main's aether/games.json, made by its mkaether.py (the patch feed agreed on #20). Format 1:
// {"format":1,"games":[{disc, title, match_id, seats, min_players, players_per_saturn, aether_ready, aether_compat,
// source {release, tracks [{track, md5, size}]}, target {track01_md5, built_track01_md5, bps, bps_sha256}, hardware,
// notes?}]}. Offered: aether_ready and aether_compat == AetherCompat (the helper and the service carry the same number,
// AetherFeedTests holds them together); every other entry is left out with a note. Patches are the feed's own
// patches/<DISC>.bps next to games.json, sha256-checked when fetched (the loader).
using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed record AetherFeedTrack(int Track, string Md5, long Size);

public sealed record AetherFeedGame(string Disc, string Title, uint MatchId, int Seats, int MinPlayers, int PerSaturn, string Release,
                                    IReadOnlyList<AetherFeedTrack> Tracks, string TargetMd5, string Bps, string BpsSha256,
                                    string Hardware, string? Notes);

public sealed record AetherFeedList(IReadOnlyList<AetherFeedGame> Offered, IReadOnlyList<string> Notes);

public static partial class AetherFeed
{
    public const int Format = 1;
    /// <summary>The helper compatibility this Card Manager is built for (sbhelper.py / aether_service.py AETHER_COMPAT).</summary>
    public const int AetherCompat = 1;
    public const string Url = "https://raw.githubusercontent.com/R11/switchboard/main/aether/games.json";

    [GeneratedRegex("^[A-Z0-9]{2,12}$")] private static partial Regex DiscRe();
    [GeneratedRegex("^[0-9A-F]{8}$")] private static partial Regex IdRe();
    [GeneratedRegex("^[0-9a-f]{32}$")] private static partial Regex Md5Re();
    [GeneratedRegex("^[0-9a-f]{64}$")] private static partial Regex ShaRe();

    /// <summary>The feed's offered games and the notes on the rest; null when it is not format 1 or does not read.</summary>
    public static AetherFeedList? Parse(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("format", out var f) || f.ValueKind != JsonValueKind.Number ||
                f.GetInt32() != Format || !root.TryGetProperty("games", out var games) || games.ValueKind != JsonValueKind.Array)
                return null;
            var offered = new List<AetherFeedGame>();
            var notes = new List<string>();
            foreach (var e in games.EnumerateArray())
            {
                string disc = Str(e, "disc") ?? "?";
                if (Read(e) is not { } g) { notes.Add($"{disc}: does not read, left out"); continue; }
                if (!e.TryGetProperty("aether_ready", out var r) || r.ValueKind != JsonValueKind.True) { notes.Add($"{disc}: not ready yet"); continue; }
                if (!e.TryGetProperty("aether_compat", out var c) || c.ValueKind != JsonValueKind.Number || c.GetInt32() != AetherCompat)
                {
                    notes.Add($"{disc}: needs another Card Manager (helper compatibility {(c.ValueKind == JsonValueKind.Number ? c.GetInt32().ToString(CultureInfo.InvariantCulture) : "?")}, this one {AetherCompat})");
                    continue;
                }
                offered.Add(g);
            }
            return new AetherFeedList(offered, notes);
        }
        catch (Exception x) when (x is JsonException or InvalidOperationException or FormatException) { return null; }
    }

    static string? Str(JsonElement e, string k) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    static int? Int(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int i) ? i : null;

    static AetherFeedGame? Read(JsonElement e)
    {
        if (e.ValueKind != JsonValueKind.Object) return null;
        string? disc = Str(e, "disc"), title = Str(e, "title"), id = Str(e, "match_id"), hw = Str(e, "hardware");
        if (disc is null || !DiscRe().IsMatch(disc) || title is null || id is null || !IdRe().IsMatch(id)) return null;
        if (hw is not ("proven" or "untested")) return null;
        if (Int(e, "seats") is not int seats || Int(e, "min_players") is not int min || Int(e, "players_per_saturn") is not int per ||
            seats < 1 || min < 1 || per < 1) return null;
        if (!e.TryGetProperty("source", out var src) || !e.TryGetProperty("target", out var tgt)) return null;
        string? release = Str(src, "release"), md5 = Str(tgt, "track01_md5"), bps = Str(tgt, "bps"), sha = Str(tgt, "bps_sha256");
        if (release is null || md5 is null || !Md5Re().IsMatch(md5) || sha is null || !ShaRe().IsMatch(sha) || bps != $"patches/{disc}.bps") return null;
        if (!src.TryGetProperty("tracks", out var tr) || tr.ValueKind != JsonValueKind.Array) return null;
        var tracks = new List<AetherFeedTrack>();
        foreach (var t in tr.EnumerateArray())
        {
            if (Int(t, "track") is not int n || Str(t, "md5") is not string m || !Md5Re().IsMatch(m) ||
                !t.TryGetProperty("size", out var sz) || !sz.TryGetInt64(out long size) || size <= 0) return null;
            tracks.Add(new AetherFeedTrack(n, m, size));
        }
        if (tracks.Count == 0 || tracks[0].Track != 1) return null;
        return new AetherFeedGame(disc, title, uint.Parse(id, NumberStyles.HexNumber, CultureInfo.InvariantCulture), seats, min, per, release,
                                  tracks, md5, bps, sha, hw, Str(e, "notes"));
    }
}
