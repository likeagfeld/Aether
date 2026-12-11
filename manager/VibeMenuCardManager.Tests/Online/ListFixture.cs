// Aether Card Manager, GPL-3.0-or-later.
// Tests' games lists, written in the old Aether list format ({"games":[{match_id, title, title_keys, seats, min_players,
// per_saturn, mode, folder, base, name, patches}]}) and read into OnlineGames. The app reads only R11's feed now
// (AetherFeed); this is a compact way to state a fixture. A patch url is resolved against the feed (AetherFeed.Base).
using System.Text.Json;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public static partial class ListFixture
{
    [GeneratedRegex(@"^[0-9A-Fa-f]{8}$")] private static partial Regex Hex8();
    [GeneratedRegex(@"^[A-Za-z0-9][A-Za-z0-9 _.()!',&+\-]{0,63}$")] private static partial Regex SafeName();

    static uint? Crc(JsonElement e, string name) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String && Hex8().IsMatch(v.GetString()!)
            ? Convert.ToUInt32(v.GetString(), 16) : null;

    static int? Int(JsonElement e, string name, int min, int max) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int i) && i >= min && i <= max ? i : null;

    static string? Str(JsonElement e, string name) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    static IEnumerable<JsonElement> Arr(JsonElement e, string name) =>
        e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray() : [];

    static OnlinePatch? ReadPatch(JsonElement p)
    {
        if (p.ValueKind != JsonValueKind.Object) return null;
        string? url = Str(p, "url"), file = Str(p, "file");
        if (url == null || file == null || !SafeName().IsMatch(file)) return null;
        if (!url.Contains("://", StringComparison.Ordinal) && !url.StartsWith('/') && !url.Contains('\\')) url = AetherFeed.Base + url;   // relative to the feed
        if (!url.StartsWith(AetherFeed.Base, StringComparison.Ordinal) || url.Contains("..", StringComparison.Ordinal) || url.Contains('?') || url.Contains('#'))
            return null;
        if (!p.TryGetProperty("source", out var s) || !p.TryGetProperty("target", out var t) || s.ValueKind != JsonValueKind.Object || t.ValueKind != JsonValueKind.Object)
            return null;
        if (Crc(p, "patch_crc32") is not uint pc || Crc(s, "crc32") is not uint sc || Crc(t, "crc32") is not uint tc) return null;
        if (!s.TryGetProperty("size", out var ss) || !ss.TryGetInt64(out long sz) || sz <= 0) return null;
        if (!t.TryGetProperty("size", out var ts) || !ts.TryGetInt64(out long tz) || tz <= 0 || tz > Array.MaxLength) return null;
        return new OnlinePatch(url, pc, sc, sz, tc, tz, file);
    }

    static OnlineBase ReadBase(JsonElement b)
    {
        long size = 0;
        uint? crc = null;
        if (b.TryGetProperty("track01", out var t) && t.ValueKind == JsonValueKind.Object)
        {
            if (t.TryGetProperty("size", out var z) && z.TryGetInt64(out long n) && n > 0) size = n;
            crc = Crc(t, "crc32");
        }
        return new OnlineBase(Str(b, "product")!, Str(b, "region") ?? "", Str(b, "version") ?? "", Str(b, "redump"), Str(b, "tosec"), size, crc);
    }

    static OnlineGame? ReadGame(JsonElement g)
    {
        if (g.ValueKind != JsonValueKind.Object) return null;
        if (Crc(g, "match_id") is not uint id || id == 0) return null;
        string? title = Str(g, "title"), folder = Str(g, "folder");
        if (string.IsNullOrWhiteSpace(title) || folder == null || !SafeName().IsMatch(folder)) return null;
        if (Int(g, "seats", 1, 255) is not int seats || Int(g, "min_players", 1, 255) is not int min || Int(g, "per_saturn", 1, 2) is not int per || min > seats)
            return null;
        var keys = Arr(g, "title_keys").Where(k => k.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(k.GetString()))
                                         .Select(k => k.GetString()!.ToUpperInvariant()).ToList();
        if (keys.Count == 0) keys.Add(title.ToUpperInvariant());
        var bases = Arr(g, "base").Where(b => b.ValueKind == JsonValueKind.Object && Str(b, "product") != null)
                                    .Select(ReadBase).ToList();
        var patches = Arr(g, "patches").Select(ReadPatch).OfType<OnlinePatch>().ToList();
        string? name = Str(g, "name") is { } n && !string.IsNullOrWhiteSpace(n) ? n : null;
        return new OnlineGame(id, title, keys, seats, min, per, Str(g, "mode") ?? "relay", folder, bases, patches, name);
    }

    /// <summary>The list in the old Aether list format (tests' fixtures only), or null when it does not read.</summary>
    public static OnlineGames? Parse(string json, string origin = "test")
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("games", out var games) || games.ValueKind != JsonValueKind.Array) return null;
            return new OnlineGames { Games = games.EnumerateArray().Select(ReadGame).OfType<OnlineGame>().ToList(), Origin = origin };
        }
        catch (JsonException) { return null; }
    }

    /// <summary>Saturn Bomberman as a games list once named it (its USA disc, MK-81070), with this patch from the feed (its
    /// sha256 set) and its Track 01 the patch's source: the UI tests' makeable game.</summary>
    public static OnlineGame Bomberman(OnlinePatch patch, byte[] patchBytes) =>
        new(0x20EB4DDD, "SATURN BOMBERMAN", ["BOMBERMAN"], 10, 2, 1, "lockstep", "Saturn Bomberman (USA)",
            [new OnlineBase("MK-81070", "U", "V1.003", "Saturn Bomberman (USA) (1S)", null, patch.SourceSize, patch.SourceCrc)], [patch],
            "Saturn Bomberman", PatchSha256: Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(patchBytes)));
}
