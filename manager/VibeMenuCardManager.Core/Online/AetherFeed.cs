// Aether Card Manager, GPL-3.0-or-later.
// The game feed: online/aether/games.json on the channel's branch (Channel: online/channel.json on Aether's main), made
// by online/tools/mkaether.py (the patch feed agreed on #20). Format 1:
// {"format":1,"games":[{disc, title, match_id, seats, min_players, players_per_saturn, aether_ready, aether_compat,
// source {release, product?, region?, tracks [{track, md5, size}]}, target {track01_md5, bps, bps_sha256}, hardware,
// notes?, version, changes, display_name?, lite?}], min_card_manager?}: version and changes are mandatory (an entry without them is left out with a note). Offered: aether_ready and aether_compat 1..FeedCompat
// (the disc layout: mkaether.py FEED_COMPAT); every other entry is left out with a note. A min_card_manager above FeedCompat
// offers nothing: update first. Patches are the feed's own
// patches/<DISC>.bps next to games.json, sha256-checked when fetched (the loader).
using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed record AetherFeedTrack(int Track, string Md5, long Size);

public sealed record AetherFeedGame(string Disc, string Title, uint MatchId, int Seats, int MinPlayers, int PerSaturn, string Release,
                                    IReadOnlyList<AetherFeedTrack> Tracks, string TargetMd5, string Bps, string BpsSha256,
                                    string Hardware, string? Notes, string? Product = null, string? Region = null,
                                    string Version = "", string Changes = "", string? DisplayName = null, bool? Lite = null, string? Played = null,
                                    IReadOnlyList<RoomRow>? Rooms = null);   /* played: the date of a clean game on real Saturns (YYYY-MM-DD), else null */   /* lite: the disc plays from any drive (Aether Online Lite); null when the feed does not say */     /* version and changes: mandatory */   /* display_name: "<plain retail title> (Aether)" (switchboard main 7a0fee9) */   /* source.product/region: the retail IP.BIN's */

public sealed record AetherFeedList(IReadOnlyList<AetherFeedGame> Offered, IReadOnlyList<string> Notes, IReadOnlyList<RoomProgram>? RoomPrograms = null);

public static partial class AetherFeed
{
    public const int Format = 1;
    /// <summary>The helper compatibility this Card Manager is built for (sbhelper.py / aether_service.py AETHER_COMPAT).</summary>
    public const int AetherCompat = 1;
    /// <summary>The newest disc layout this Card Manager reads (mkaether.py FEED_COMPAT, an entry's aether_compat): 1 the old
    /// boot chain's discs, 2 our own boot chain's (AETHER/SB.BIN, AETHER.DSC), 3 the same with blocks in the game's data
    /// (RoomDisc). Beta 5/6 offer only 1 and Beta 7 up to 2, so they leave a newer one
    /// out with "needs another Card Manager"; a feed's min_card_manager above this offers nothing here.</summary>
    public const int FeedCompat = 3;
    public const string UpdateFirst = "This game list needs a newer Aether Card Manager: update it first (Help > Check for updates).";
    /// <summary>The feed at the built-in channel (branch AO); a loaded channel may name another branch.</summary>
    public const string Url = Channel.Raw + Channel.DefaultBranch + "/" + Channel.DefaultFeed;

    [GeneratedRegex("^[A-Z0-9]{2,12}$")] private static partial Regex DiscRe();
    [GeneratedRegex("^[0-9A-F]{8}$")] private static partial Regex IdRe();
    [GeneratedRegex("^[0-9a-f]{32}$")] private static partial Regex Md5Re();
    [GeneratedRegex("^[0-9a-f]{64}$")] private static partial Regex ShaRe();
    [GeneratedRegex("^[0-9]{4}-[0-9]{2}-[0-9]{2}$")] private static partial Regex DateRe();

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
            if (root.TryGetProperty("min_card_manager", out var mcm) && (mcm.ValueKind != JsonValueKind.Number || !mcm.TryGetInt32(out int need) || need > FeedCompat))
                return new AetherFeedList(offered, [UpdateFirst]);
            foreach (var e in games.EnumerateArray())
            {
                string disc = Str(e, "disc") ?? "?";
                if (Str(e, "version") is not { Length: > 0 }) { notes.Add($"{disc}: no version, left out"); continue; }
                if (Str(e, "changes") is not { Length: > 0 }) { notes.Add($"{disc}: no changes, left out"); continue; }
                if (Read(e) is not { } g) { notes.Add($"{disc}: does not read, left out"); continue; }
                if (!e.TryGetProperty("aether_ready", out var r) || r.ValueKind != JsonValueKind.True) { notes.Add($"{disc}: not ready yet"); continue; }
                if (!e.TryGetProperty("aether_compat", out var c) || c.ValueKind != JsonValueKind.Number || !c.TryGetInt32(out int compat) || compat < 1 || compat > FeedCompat)
                {
                    notes.Add($"{disc}: needs another Card Manager (disc layout {(c.ValueKind == JsonValueKind.Number ? c.GetRawText() : "?")}, this one reads 1-{FeedCompat})");
                    continue;
                }
                offered.Add(g with { Rooms = ReadRooms(e, disc, notes) });
            }
            return new AetherFeedList(offered, notes, ReadPrograms(root, notes));
        }
        catch (Exception x) when (x is JsonException or InvalidOperationException or FormatException) { return null; }
    }

    public const string Base = Channel.Raw + Channel.DefaultBranch + "/" + Channel.DefaultFeedFolder;

    /// <summary>A patch URL the patcher may download: a file in Aether's repository on some branch (the channel's), with
    /// no "..", query or fragment. Its sha256 is checked against the feed's as well.</summary>
    public static bool InFeed(string url) =>
        url.StartsWith(Channel.Raw, StringComparison.Ordinal) && url.Length > Channel.Raw.Length
        && !url.Contains("..", StringComparison.Ordinal) && !url.Contains('?') && !url.Contains('#') && !url.Contains('\\');
    public const string CacheName = "aether_feed.json";
    public const string PatchDir = "aether-patches";
    public static readonly TimeSpan Timeout = TimeSpan.FromSeconds(10);

    /// <summary>The kept patch of a feed game (its sha256 as the file name), or null.</summary>
    public static byte[]? KeptPatch(string dir, OnlineGame g)
    {
        string? sha = g.PatchSha256;
        if (sha is null) return null;
        string f = Path.Combine(dir, PatchDir, sha + ".bps");
        try { return File.Exists(f) && Sha(File.ReadAllBytes(f)) == sha ? File.ReadAllBytes(f) : null; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The feed's patch path (relative to the feed) lands in the channel's patches folder.</summary>
    static bool InPatches(Channel c, string bps) => (c.FeedBase + bps).StartsWith(c.PatchBase, StringComparison.Ordinal) && !bps.Contains("..", StringComparison.Ordinal);

    internal static string Sha(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(b));

    internal static async Task<byte[]?> Get(HttpClient http, string url, CancellationToken token)
    {
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(Timeout);
            using var resp = await http.GetAsync(url, cts.Token).ConfigureAwait(false);
            return resp.IsSuccessStatusCode ? await resp.Content.ReadAsByteArrayAsync(cts.Token).ConfigureAwait(false) : null;
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or OperationCanceledException or InvalidOperationException)
        {
            return null;
        }
    }

    internal static void Keep(string path, byte[] data)
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            File.WriteAllBytes(path + ".tmp", data);
            File.Move(path + ".tmp", path, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The channel's feed and each offered game's patch (sha256-checked, kept in `dir`); offline, the kept copies.
    /// Origin "fetched", "cache" or "none" (nothing either way: no games).</summary>
    public static Task<OnlineGames> LoadAsync(HttpClient http, string dir, CancellationToken token = default) => Load(http, dir, token);

    /// <summary>The kept feed and patches only, read at once (start-up: no network): origin "cache", or "none".</summary>
    public static OnlineGames LoadKept(string dir) => Load(null, dir, default).GetAwaiter().GetResult();

    static async Task<OnlineGames> Load(HttpClient? http, string dir, CancellationToken token)
    {
        string kept = Path.Combine(dir, CacheName), origin = "fetched";
        var channel = http is null ? Channel.Kept(dir) ?? Channel.Default : await Channel.LoadAsync(http, dir, token).ConfigureAwait(false);
        byte[]? body = http is null ? null : await Get(http, channel.FeedUrl, token).ConfigureAwait(false);
        AetherFeedList? list = body is null ? null : Parse(System.Text.Encoding.UTF8.GetString(body));
        var seen = OnlineRetired.Seen(dir);
        if (list is null)
        {
            origin = "cache";
            try { list = File.Exists(kept) ? Parse(File.ReadAllText(kept)) : null; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { list = null; }
            if (list is null) return new OnlineGames { Games = [], Origin = "none" };
        }
        else
        {
            // the feed kept until now had the ids of the discs made with it: noted before it is replaced
            try { if (File.Exists(kept) && Parse(File.ReadAllText(kept)) is { } before) OnlineRetired.Note(dir, seen, before.Offered); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            OnlineRetired.Note(dir, seen, list.Offered);
            Keep(kept, body!);
        }
        var games = new List<OnlineGame>();
        var notes = new List<string>(list.Notes);
        var methods = SwitchboardManifest.Embedded.Discs.GroupBy(d => d.Disc).ToDictionary(x => x.Key, x => x.First().Method);
        foreach (var g in list.Offered)
        {
            // a relay disc is never offered, whatever the feed says (defence in depth: Aether's rooms play lockstep;
            // R11's flag decides the rest)
            if (methods.TryGetValue(g.Disc, out var method) && method != "lockstep") { notes.Add($"{g.Disc}: a {method} disc, not offered"); continue; }
            string f = Path.Combine(dir, PatchDir, g.BpsSha256 + ".bps");
            byte[]? bps = null;
            try { if (File.Exists(f)) bps = File.ReadAllBytes(f); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            if (bps is null || Sha(bps) != g.BpsSha256)
            {
                bps = origin == "fetched" && InPatches(channel, g.Bps) ? await Get(http!, channel.FeedBase + g.Bps, token).ConfigureAwait(false) : null;
                if (bps is null) { notes.Add($"{g.Disc}: its patch could not be fetched"); continue; }
                if (Sha(bps) != g.BpsSha256) { notes.Add($"{g.Disc}: the patch's sha256 is not the feed's, left out"); continue; }
                Keep(f, bps);
            }
            BpsHeader h;
            try { h = Bps.Header(bps); }
            catch (BpsException) { notes.Add($"{g.Disc}: the patch does not read"); continue; }
            if (h.SourceSize != g.Tracks[0].Size) { notes.Add($"{g.Disc}: the patch is not for its Track 01"); continue; }
            string file = g.Release + " (Track 01).bin";
            var patch = new OnlinePatch(channel.FeedBase + g.Bps, h.PatchCrc, h.SourceCrc, h.SourceSize, h.TargetCrc, h.TargetSize, file);
            games.Add(new OnlineGame(g.MatchId, g.Title, [g.Title], g.Seats, g.MinPlayers, g.PerSaturn, "lockstep", g.Release,
                                     [new OnlineBase(g.Product ?? g.Disc, g.Region ?? "", "", g.Release, null, g.Tracks[0].Size, h.SourceCrc)], [patch],
                                     g.Release, false, g.Hardware, g.TargetMd5, g.Tracks, g.BpsSha256, g.Disc, g.Version, g.Changes, g.DisplayName, g.Lite, g.Played,
                                     OnlineRetired.For(g.Disc, g.MatchId, seen)));
        }
        var rooms = await LoadRooms(http, channel, dir, list, origin == "fetched", notes, token).ConfigureAwait(false);
        var roomGames = list.Offered.Where(g => g.Rooms != null).Select(g => new RoomGame(g.MatchId, g.DisplayName ?? g.Title, g.Rooms!)).ToList();
        return new OnlineGames { Games = games, Origin = origin, Notes = notes, RoomPrograms = rooms, RoomGames = roomGames };
    }

    /// <summary>The feed's "room_programs" (online/tools/mkrooms.py's list, the helper's too): [{"id" (8 hex capitals:
    /// zlib's CRC-32 of the file zero-filled to a multiple of 4, as a disc's stamp has it), "version" (in words),
    /// "file" (beside the feed), "sha256"}]. An entry that does not read is left out with a note.</summary>
    static List<RoomProgram> ReadPrograms(JsonElement root, List<string> notes)
    {
        var o = new List<RoomProgram>();
        if (!root.TryGetProperty("room_programs", out var list) || list.ValueKind != JsonValueKind.Array) return o;
        foreach (var e in list.EnumerateArray())
        {
            string? id = Str(e, "id"), version = Str(e, "version"), file = Str(e, "file"), sha = Str(e, "sha256");
            if (id is null || !IdRe().IsMatch(id) || version is not { Length: > 0 and <= 12 } || file is not { Length: > 0 } || sha is null || !ShaRe().IsMatch(sha)
                || o.Any(p => p.Id == Convert.ToUInt32(id, 16)))
            {
                notes.Add($"room program {id ?? "?"}: the feed's entry does not read, left out");
                continue;
            }
            o.Add(new RoomProgram(Convert.ToUInt32(id, 16), version, file, sha));
        }
        return o;
    }

    /// <summary>A game's "rooms": its discs, oldest first: [{"id" (the room program's), "game" (its version, "v0.9"),
    /// "data" and "build" (the two checksums that disc sends), "state": newest, fine or retired, and from a newer list
    /// "body" (the md5 of the disc but for its room program)}], exactly one newest
    /// (mkrooms.py feed_problems). Null when the game has none, or they do not read (noted).</summary>
    static List<RoomRow>? ReadRooms(JsonElement e, string disc, List<string> notes)
    {
        if (!e.TryGetProperty("rooms", out var rows)) return null;
        var o = new List<RoomRow>();
        bool ok = rows.ValueKind == JsonValueKind.Array;
        if (ok)
            foreach (var r in rows.EnumerateArray())
            {
                string? id = Str(r, "id"), data = Str(r, "data"), build = Str(r, "build"), game = Str(r, "game"), state = Str(r, "state");
                if (id is null || !IdRe().IsMatch(id) || data is null || !IdRe().IsMatch(data) || build is null || !IdRe().IsMatch(build)
                    || Convert.ToUInt32(id, 16) == 0 || Convert.ToUInt32(data, 16) == 0 || Convert.ToUInt32(build, 16) == 0
                    || game is not { Length: > 0 and <= 12 } || state is not ("newest" or "fine" or "retired")) { ok = false; break; }
                // "body": the md5 of the disc but for its room program (roomdisc.py body_md5); a list from before the
                // key has none, which matches no disc; one that is there and is not an md5 is a row that does not read
                string? body = null;
                if (r.TryGetProperty("body", out var bd))
                {
                    if (bd.ValueKind != JsonValueKind.String || bd.GetString() is not { Length: 32 } b || !b.All(Uri.IsHexDigit)) { ok = false; break; }
                    body = b.ToLowerInvariant();
                }
                o.Add(new RoomRow(Convert.ToUInt32(id, 16), game, Convert.ToUInt32(data, 16), Convert.ToUInt32(build, 16), state, body));
            }
        if (!ok || o.Count == 0 || o.Count(r => r.State == "newest") != 1 || o.Select(r => (r.Data, r.Build)).Distinct().Count() != o.Count)
        {
            notes.Add($"{disc}: its room programs' rows do not read, no room update is offered for it");
            return null;
        }
        return o;
    }

    public const string RoomSuffix = ".room";

    /// <summary>The kept file of a room program (its sha256 checked), or null.</summary>
    public static byte[]? KeptRoom(string dir, RoomProgram room)
    {
        try
        {
            string f = Path.Combine(dir, PatchDir, room.Sha256 + RoomSuffix);
            return File.Exists(f) && File.ReadAllBytes(f) is { } b && Sha(b) == room.Sha256 ? b : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The room programs some game's newest row names, each fetched when it is not kept yet and checked whole
    /// (sha256, its id, and that it is a bare room program). One that cannot be checked is left out with a note: no
    /// update to it is offered.</summary>
    static async Task<List<RoomProgram>> LoadRooms(HttpClient? http, Channel channel, string dir, AetherFeedList list, bool fetched, List<string> notes, CancellationToken token)
    {
        var o = new List<RoomProgram>();
        var wanted = list.Offered.Where(g => g.Rooms != null).Select(g => g.Rooms!.First(r => r.State == "newest").Id).Distinct().ToList();
        foreach (uint id in wanted)
        {
            string name = id.ToString("X8", CultureInfo.InvariantCulture);
            if ((list.RoomPrograms ?? []).FirstOrDefault(p => p.Id == id) is not { } room) { notes.Add($"room program {name}: not in the feed's room_programs, left out"); continue; }
            byte[]? b = KeptRoom(dir, room);
            if (b is null)
            {
                string url = channel.FeedBase + room.File;
                b = fetched && InFeed(url) ? await Get(http!, url, token).ConfigureAwait(false) : null;
                if (b is null) { notes.Add($"room program {name}: it could not be fetched"); continue; }
                if (Sha(b) != room.Sha256) { notes.Add($"room program {name}: the file's sha256 is not the feed's, left out"); continue; }
                Keep(Path.Combine(dir, PatchDir, room.Sha256 + RoomSuffix), b);
            }
            if (RoomDisc.ProgramId(b) != room.Id) { notes.Add($"room program {name}: the file is not the program its id names, left out"); continue; }
            try { RoomDisc.CheckProgram(b); }
            catch (RoomDiscException) { notes.Add($"room program {name}: the file is not a room program, left out"); continue; }
            o.Add(room);
        }
        return o;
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
                                  tracks, md5, bps, sha, hw, Str(e, "notes"), Str(src, "product") is { Length: > 0 } pr ? pr : null, Str(src, "region"),
                                  Str(e, "version")!, Str(e, "changes")!, Str(e, "display_name") is { Length: > 0 } dn ? dn : null,
                                  e.TryGetProperty("lite", out var lite) && lite.ValueKind is JsonValueKind.True or JsonValueKind.False ? (bool?)lite.GetBoolean() : null,
                                  Str(e, "played") is string pd && DateRe().IsMatch(pd) ? pd : null);
    }
}
