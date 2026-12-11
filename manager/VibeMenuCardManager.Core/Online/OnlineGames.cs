// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online games list, online/games/aether_online_games.json, and its patches (online/games/patches/*.bps):
// both bundled with the app (embedded, so they cannot drift from the repo's files and Make disc works offline), and the
// list fetched from the feed (Feed: one constant) at start-up and on "Check for new games", then kept in the app-data
// folder, so a game published there reaches every Card Manager without a new release. A new game's patch is fetched
// from the feed when it is first made and kept too (OnlinePatcher). Offline, a 404, a timeout or a body that does not
// read leaves the kept copy as it was; with no kept copy the bundled one is used. Nothing fetched is trusted unchecked:
// the list must read (format, every entry's fields), and a patch must carry its own CRC32 and the list's patch_crc32,
// source and target (Bps.Header), or it is not used.
//
// The file: { "version": 1, "games": [ { "match_id": "E5C67C32", "title": "...", "title_keys": ["..."], "seats": 10,
// "min_players": 2, "per_saturn": 2, "mode": "lockstep" | "relay", "folder": "Saturn Bomberman (USA)", "base": [ { "product":
// "MK-81070", "region": "U", "version": "V1.003" } ], "name": "Saturn Bomberman" (optional: the name ONLINE.IDX shows), "patches": [ { "url": "patches/x.bps", "patch_crc32":
// "...", "source": { "crc32": "...", "size": n }, "target": { "crc32": "...", "size": n }, "file": "x (Track 01).bin" } ] } ] }
// "revision" (yyyymmddHHMM, UTC, written by tools/omsat/mkpatches.py) orders copies: the newest valid one of the bundled,
// kept and fetched lists is used, and a fetched list older than the one in use is not taken, so an app update never
// shows an older kept list. "switchboard" (a commit) pins R11's games manifest (SwitchboardManifest; the app's own pin is
// the fallback), so moving it needs no release either.
// "version" is the format's: a newer one than Version is not read (the bundled copy is used). A game that does not
// read is left out. A patch's url is relative to the feed ("patches/x.bps"; an absolute one must be under Feed), so
// moving the feed is a one-line change; any other place is left out, so the Card Manager never downloads anything
// else -- never a game image.
using System.Net.Http.Headers;
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Redump">the Redump DAT's name of the retail disc the patches are made from; Tosec: the TOSEC name whose
/// ISO is its Track 01's user data (tools/omsat/mkpatches.py); Track01Size/Track01Crc: Redump's Track 01.</param>
public sealed record OnlineBase(string Product, string Region, string Version, string? Redump = null, string? Tosec = null,
                                long Track01Size = 0, uint? Track01Crc = null);

/// <param name="File">the patched track's file name in the game's folder.</param>
public sealed record OnlinePatch(string Url, uint PatchCrc, uint SourceCrc, long SourceSize, uint TargetCrc, long TargetSize, string File);

/// <summary>A games-list game as the library knows it: its base disc's GAMES.DB key (the scanner's own matcher, so Sega's
/// "MK-81070" is the database's "81070") and the database's title ("Saturn Bomberman", "Keriotosse!").</summary>
public static class OnlineGameNames
{
    public static (string? Key, string? Title) Resolve(OnlineGame g, Formats.GamesDbData? db)
    {
        if (db == null || g.Base.FirstOrDefault() is not { } b) return (null, null);
        var m = new Match.Matcher(db.Records.Select(r => r.Key), db.Aliases).Match(b.Product, b.Region);
        if (m.Key is not string key) return (null, null);
        var rec = db.Records.FirstOrDefault(r => r.Key == key);
        return (key, rec?.TitleEn is { Length: > 0 } t ? t : null);
    }

    /// <summary>The games a user picks from: one a base disc (a disc with two entries, as KERIOTOSSE and KERIOTOSSE 4P,
    /// shows the one with a published patch, else the one with the most seats), in the list's order.</summary>
    public static List<OnlineGame> OnePerDisc(IEnumerable<OnlineGame> games)
    {
        var list = games.ToList();
        var keep = list.GroupBy(g => g.Base.FirstOrDefault()?.Product ?? "\0" + g.Title)
                       .Select(grp => grp.OrderByDescending(g => g.Patches.Count > 0).ThenByDescending(g => g.Seats).First()).ToHashSet();
        return [.. list.Where(keep.Contains)];
    }
}

/// <param name="Name">the list's display name for the disc (optional "name"): the title ONLINE.IDX shows first
/// (Card/OnlineIndex.Lines), so a disc shows "Die Hard Arcade", not its build tag or its base disc's library title.
/// Keep: the fields ("seats", "min_players", "per_saturn") this entry keeps over switchboard's manifest (WithSwitchboard).
/// ComingSoon: a disc only switchboard's manifest lists (no Aether patch yet): shown, never made, never naming ONLINE.IDX.</param>
public sealed record OnlineGame(uint MatchId, string Title, IReadOnlyList<string> TitleKeys, int Seats, int MinPlayers, int PerSaturn,
                                string Mode, string Folder, IReadOnlyList<OnlineBase> Base, IReadOnlyList<OnlinePatch> Patches,
                                string? Name = null, IReadOnlyList<string>? Keep = null, bool ComingSoon = false,
                                string? Hardware = null, string? TargetMd5 = null, IReadOnlyList<AetherFeedTrack>? Tracks = null, string? PatchSha256 = null);   /* R11's feed: proven | untested, the patched Track 01's md5, every retail track's md5 */

public sealed partial class OnlineGames
{
    public const int Version = 1;
    /// <summary>The feed: the folder the games list and its patches are fetched from. The one place to change to move
    /// it (a release tag, another host); for now the repo's main branch (a 404 until branch AO is merged there, when
    /// the bundled list and patches are used).</summary>
    public const string Feed = "https://raw.githubusercontent.com/likeagfeld/Aether/main/online/games/";
    public const string CacheName = "aether_online_games.json";
    /// <summary>The list at the feed.</summary>
    public const string Url = Feed + CacheName;
    /// <summary>Where patches may come from: the feed (a list's relative url is resolved against it).</summary>
    public const string Base = Feed;
    /// <summary>The app-data folder fetched patches are kept in.</summary>
    public const string PatchCacheName = "online-patches";
    public static readonly TimeSpan Timeout = TimeSpan.FromSeconds(6);

    public required IReadOnlyList<OnlineGame> Games { get; init; }
    /// <summary>"bundled", "cache" or "fetched".</summary>
    public required string Origin { get; init; }
    /// <summary>The games and patches in the file that did not read (left out). A fetched list with any is not taken.</summary>
    public int Dropped { get; init; }
    /// <summary>Why a feed entry is not offered (R11's feed: not ready, another compat, a patch that did not check).</summary>
    public IReadOnlyList<string> Notes { get; init; } = [];
    /// <summary>The list's "revision" (0 when it has none): the newest copy wins.</summary>
    public long Revision { get; init; }
    /// <summary>The switchboard commit the list pins R11's games manifest at (null: the app's own, SwitchboardManifest.Commit).</summary>
    public string? Switchboard { get; init; }

    [GeneratedRegex(@"^[0-9A-Fa-f]{8}$")] private static partial Regex Hex8();
    [GeneratedRegex(@"^[0-9a-f]{7,40}$")] internal static partial Regex CommitRe();
    [GeneratedRegex(@"^[A-Za-z0-9][A-Za-z0-9 _.()!',&+\-]{0,63}$")] private static partial Regex SafeName();   // FAT-safe game titles

    /// <summary>(title key, seats, min players, per Saturn) for ONLINE.IDX: this list's games first, then the built-in
    /// table's keys this list does not have (OnlineIndex.Rules), so a list without a game never loses its seats.</summary>
    public (string Key, int Seats, int Min, int Per)[] Rules
    {
        get
        {
            var mine = Games.SelectMany(g => g.TitleKeys.Select(k => (Key: k.ToUpperInvariant(), g.Seats, Min: g.MinPlayers, Per: g.PerSaturn))).ToList();
            return [.. mine, .. Card.OnlineIndex.Rules.Where(r => !mine.Any(m => m.Key == r.Key))];
        }
    }

    static readonly Lazy<OnlineGames> BundledOnce = new(() =>
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(CacheName)
                      ?? throw new InvalidOperationException($"{CacheName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd(), "bundled") ?? throw new InvalidOperationException($"the bundled {CacheName} does not read");
    });

    public static OnlineGames Bundled => BundledOnce.Value;

    public static byte[] BundledBytes()
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(CacheName)!;
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>A bundled patch by its path under the feed ("patches/x.bps"), else null.</summary>
    public static byte[]? BundledPatch(string rel)
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(rel);
        if (s == null) return null;
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>The bundled patches' paths under the feed.</summary>
    public static IEnumerable<string> BundledPatchNames() =>
        Assembly.GetExecutingAssembly().GetManifestResourceNames().Where(n => n.StartsWith("patches/", StringComparison.Ordinal));

    /// <summary>A patch url's path under the feed ("patches/x.bps"), else null.</summary>
    public static string? Rel(string url) =>
        url.StartsWith(Base, StringComparison.Ordinal) && !url.Contains("..", StringComparison.Ordinal) && !url.Contains('?') && !url.Contains('#')
            ? url[Base.Length..] : null;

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
        if (!url.Contains("://", StringComparison.Ordinal) && !url.StartsWith('/') && !url.Contains('\\')) url = Base + url;   // relative to the feed
        if (!url.StartsWith(Base, StringComparison.Ordinal) || url.Contains("..", StringComparison.Ordinal) || url.Contains('?') || url.Contains('#'))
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
        var keep = Arr(g, "keep").Where(k => k.ValueKind == JsonValueKind.String).Select(k => k.GetString()!).ToList();
        return new OnlineGame(id, title, keys, seats, min, per, Str(g, "mode") ?? "relay", folder, bases, patches, name, keep);
    }

    /// <summary>The list, or null when it does not read or is of a newer format than this app reads.</summary>
    public static OnlineGames? Parse(string json, string origin)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object || Int(root, "version", 1, int.MaxValue) is not int v || v > Version) return null;
            if (!root.TryGetProperty("games", out var games) || games.ValueKind != JsonValueKind.Array) return null;
            var read = games.EnumerateArray().Select(ReadGame).OfType<OnlineGame>().ToList();
            int all = games.GetArrayLength(), patches = games.EnumerateArray().Sum(g => g.ValueKind == JsonValueKind.Object ? Arr(g, "patches").Count() : 0);
            long rev = root.TryGetProperty("revision", out var rv) && rv.ValueKind == JsonValueKind.Number && rv.TryGetInt64(out long r) && r >= 0 ? r : 0;
            string? sb = Str(root, "switchboard");
            int badPin = sb != null && !CommitRe().IsMatch(sb) ? 1 : 0;                                 // a pin that is not a commit: not taken
            return new OnlineGames { Games = read, Origin = origin, Revision = rev, Switchboard = badPin == 0 ? sb : null,
                                     Dropped = all - read.Count + patches - read.Sum(g => g.Patches.Count) + badPin };
        }
        catch (JsonException) { return null; }
    }

    /// <summary>This list joined with switchboard's manifest on match id (SwitchboardManifest): an entry the manifest has
    /// takes its seats, min players and players per Saturn (but for the fields in its "keep"); every other manifest disc
    /// (lockstep or relay) is added after ours as coming soon, by its manifest name, with no title keys (ONLINE.IDX's
    /// seats for it stay the built-in table's) and no patch.</summary>
    public OnlineGames WithSwitchboard(SwitchboardManifest? manifest = null)
    {
        var sb = (manifest ?? SwitchboardManifest.Embedded).Playable();
        var games = Games.Select(g =>
        {
            if (!sb.TryGetValue(g.MatchId, out var d)) return g;
            bool Keep(string f) => g.Keep?.Contains(f) == true;
            return g with { Seats = Keep("seats") ? g.Seats : d.Seats, MinPlayers = Keep("min_players") ? g.MinPlayers : d.MinPlayers,
                            PerSaturn = Keep("per_saturn") ? g.PerSaturn : d.PerSaturn };
        }).Where(g => g.MinPlayers <= g.Seats).ToList();
        var ours = Games.Select(g => g.MatchId).ToHashSet();
        foreach (var d in sb.Values.Where(d => !ours.Contains(d.MatchId)))
            games.Add(new OnlineGame(d.MatchId, d.DiscTitle is { Length: > 0 } t ? t : d.Name, [], d.Seats, d.MinPlayers, d.PerSaturn, d.Method,
                                     d.Disc, [], [], d.Name, null, ComingSoon: true));
        return new OnlineGames { Games = games, Origin = Origin, Dropped = Dropped, Revision = Revision, Switchboard = Switchboard };
    }

    /// <summary>The newest of the kept copy in `dir` (when it reads) and the bundled one; the kept one on a tie.</summary>
    public static OnlineGames Load(string dir)
    {
        try
        {
            string p = Path.Combine(dir, CacheName);
            if (File.Exists(p) && Parse(File.ReadAllText(p), "cache") is { } kept && kept.Revision >= Bundled.Revision) return kept;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return Bundled;
    }

    /// <summary>Fetches Url; when it reads in full (every game and patch entry; the patches themselves are checked by
    /// their CRC32s when used), keeps it in `dir` (write then replace) and returns it. Null, and the kept copy untouched,
    /// whenever it cannot be had (offline, timeout, 404, a body that does not read or has an entry that does not) or is
    /// older than the list in use (Load: the bundled or kept copy).</summary>
    public static async Task<OnlineGames?> FetchAsync(HttpClient http, string dir, CancellationToken token = default)
    {
        string body;
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(Timeout);
            using var req = new HttpRequestMessage(HttpMethod.Get, Url);
            req.Headers.UserAgent.Add(new ProductInfoHeaderValue("AetherCardManager", About.Credits.Version));
            using var resp = await http.SendAsync(req, cts.Token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) return null;
            body = await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or OperationCanceledException or InvalidOperationException)
        {
            return null;
        }
        if (Parse(body, "fetched") is not { Dropped: 0 } got || got.Revision < Load(dir).Revision) return null;
        try
        {
            Directory.CreateDirectory(dir);
            string p = Path.Combine(dir, CacheName), tmp = p + ".tmp";
            File.WriteAllText(tmp, body);
            File.Move(tmp, p, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return got;
    }
}
