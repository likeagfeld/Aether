// Aether Card Manager, GPL-3.0-or-later.
// R11's switchboard games manifest (github.com/R11/switchboard games.json, BSD-3-Clause; his docs/patch-your-own.md):
// the online discs a switchboard release makes, each by match id with its name, method (lockstep or relay; "none" for
// SBLOBBY and SBLINK), seats, min players and players per Saturn. The games list names the commit it is pinned at
// ("switchboard", OnlineGames.Switchboard), so the pin moves with the feed and needs no release: that commit's games.json
// is fetched once and kept in the app-data folder. The app's own pin (Commit: the vendored switchboard's, online/
// switchboard.json), whose games.json is the vendored tree's (online/switchboard/games.json) and bundled, is the fallback: a list with no pin,
// offline with nothing kept, or a fetch that does not read. A disc's match id moves when its hook changes (Saturn
// Bomberman's moves when R11's PR #6 merges): the pin and the Aether patch built for it move together.
//
// Join (OnlineGames.WithSwitchboard): our games list stays the source of our patches; an entry whose match id the
// manifest has takes the manifest's seats, min players and players per Saturn (except a field the entry lists in its
// "keep", e.g. Saturn Bomberman's two pads a console, which the manifest gives as one); a manifest disc with no Aether
// entry is added as coming soon (no patch, so never offered for making, and never naming a line of ONLINE.IDX).
using System.Reflection;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online;

// Track01Md5: the made disc's Track 01 md5 with switchboard's default front; Track01Md5Aether (schema 2): with FRONT=aether,
// null when that front was not built or the manifest is schema 1 (not published: never a match).
public sealed record SwitchboardDisc(string Disc, uint MatchId, string Name, string DiscTitle, string Method, int Seats, int MinPlayers, int PerSaturn,
                                     string? Track01Md5 = null, string? Track01Md5Aether = null)
{
    /// <summary>The front a made disc with this Track 01 md5 is ("switchboard" or "aether"); null when it is neither
    /// (an aether md5 the manifest does not give is never a match). tools/omsat/sbmanifest.py front_of the same.</summary>
    public string? FrontOf(string md5)
    {
        if (Track01Md5 != null && string.Equals(md5, Track01Md5, StringComparison.OrdinalIgnoreCase)) return "switchboard";
        if (Track01Md5Aether != null && string.Equals(md5, Track01Md5Aether, StringComparison.OrdinalIgnoreCase)) return "aether";
        return null;
    }
}

public sealed record SwitchboardManifest
{
    /// <summary>The app's own pin (the fallback; the games list's "switchboard" is the live one).</summary>
    public const string Commit = "1297ae9";
    public const string Url = "https://raw.githubusercontent.com/R11/switchboard/" + Commit + "/games.json";
    public static string UrlFor(string commit) => "https://raw.githubusercontent.com/R11/switchboard/" + commit + "/games.json";
    static string KeptName(string commit) => $"switchboard_{commit}.json";
    /// <summary>The commit this manifest is of.</summary>
    public string Pin { get; init; } = Commit;
    public const string ResourceName = "switchboard_games.json";

    public required IReadOnlyList<SwitchboardDisc> Discs { get; init; }
    /// <summary>The games.json schema it was read as (1 or 2): ONLINE.MAN's games_json_schema.</summary>
    public int Schema { get; init; } = 1;
    /// <summary>The commit its discs were built from (games.json's "switchboard" "commit", 7 to 40 hex digits; null: none):
    /// ONLINE.MAN's switchboard_commit, which lab mode's gate compares with it. The file cannot name its own commit.</summary>
    public string? BuiltFrom { get; init; }

    static readonly Lazy<SwitchboardManifest> EmbeddedOnce = new(() =>
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName)
                      ?? throw new InvalidOperationException($"{ResourceName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd()) ?? throw new InvalidOperationException($"the bundled {ResourceName} does not read");
    });

    /// <summary>The manifest at `commit` (null: the app's own) as far as it can be had offline: the bundled one for the
    /// app's own pin, else the copy kept in `dir`, else (the fallback) the bundled one.</summary>
    public static SwitchboardManifest Load(string? commit, string dir)
    {
        if (commit == null || commit == Commit || !OnlineGames.CommitRe().IsMatch(commit)) return Embedded;
        try
        {
            string p = Path.Combine(dir, KeptName(commit));
            if (File.Exists(p) && Parse(File.ReadAllText(p)) is { } kept) return kept with { Pin = commit };
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return Embedded;
    }

    /// <summary>The manifest at `commit`: Load's when it has it, else fetched from switchboard at that commit (a commit's
    /// file never changes) and kept in `dir`. Null when it cannot be had or does not read (the caller falls back to Load).</summary>
    public static async Task<SwitchboardManifest?> FetchAsync(HttpClient http, string? commit, string dir, CancellationToken token = default)
    {
        var have = Load(commit, dir);
        if (commit == null || have.Pin == commit) return have;
        if (!OnlineGames.CommitRe().IsMatch(commit)) return null;
        string body;
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(OnlineGames.Timeout);
            using var resp = await http.GetAsync(UrlFor(commit), cts.Token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) return null;
            body = await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or OperationCanceledException or InvalidOperationException)
        {
            return null;
        }
        if (Parse(body) is not { } got) return null;
        try
        {
            Directory.CreateDirectory(dir);
            string p = Path.Combine(dir, KeptName(commit)), tmp = p + ".tmp";
            File.WriteAllText(tmp, body);
            File.Move(tmp, p, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return got with { Pin = commit };
    }

    /// <summary>The bundled manifest (the pinned commit's games.json).</summary>
    public static SwitchboardManifest Embedded => EmbeddedOnce.Value;

    static string? Str(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    static string? Md5(JsonElement e, string n) => Str(e, n) is { Length: 32 } m && m.All(Uri.IsHexDigit) ? m.ToLowerInvariant() : null;
    static int? Int(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int i) ? i : null;

    /// <summary>The schemas read: 1, and 2 (each disc's track01_md5_aether added, switchboard PR #23).</summary>
    public static readonly IReadOnlySet<int> Schemas = new HashSet<int> { 1, 2 };

    /// <summary>Schema 1 or 2; a disc that does not read is left out. Null for another schema or a body that does not read.</summary>
    public static SwitchboardManifest? Parse(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object || Int(root, "schema") is not { } schema || !Schemas.Contains(schema)) return null;
            if (!root.TryGetProperty("discs", out var discs) || discs.ValueKind != JsonValueKind.Array) return null;
            var list = new List<SwitchboardDisc>();
            foreach (var d in discs.EnumerateArray())
            {
                if (d.ValueKind != JsonValueKind.Object || Str(d, "disc") is not { } disc || Str(d, "match_id") is not { Length: 8 } id
                    || !uint.TryParse(id, System.Globalization.NumberStyles.HexNumber, null, out uint mid)) continue;
                int seats = Int(d, "seats") ?? 0, min = Int(d, "min_players") ?? 0, per = Int(d, "players_per_saturn") ?? 0;
                list.Add(new SwitchboardDisc(disc, mid, Str(d, "name") ?? disc, Str(d, "disc_title") ?? "", Str(d, "method") ?? "none", seats, min, per,
                                             Md5(d, "track01_md5"), schema >= 2 ? Md5(d, "track01_md5_aether") : null));
            }
            string? built = root.TryGetProperty("switchboard", out var sbk) && sbk.ValueKind == JsonValueKind.Object
                            && Str(sbk, "commit") is { } c && System.Text.RegularExpressions.Regex.IsMatch(c, "^[0-9a-f]{7,40}$") ? c : null;
            return new SwitchboardManifest { Discs = list, Schema = schema, BuiltFrom = built };
        }
        catch (JsonException) { return null; }
    }

    /// <summary>The online discs (lockstep or relay, sane seats), by match id.</summary>
    public Dictionary<uint, SwitchboardDisc> Playable() =>
        Discs.Where(d => d.Method is "lockstep" or "relay" && d.Seats is >= 1 and <= 255 && d.MinPlayers is >= 1 and <= 255
                         && d.MinPlayers <= d.Seats && d.PerSaturn is >= 1 and <= 2)
             .GroupBy(d => d.MatchId).ToDictionary(g => g.Key, g => g.First());

    /// <summary>Our games whose match id the manifest does not have (tools/omsat/sbmanifest.py check says the same).</summary>
    public IEnumerable<OnlineGame> Missing(OnlineGames list)
    {
        var ids = Playable();
        return list.Games.Where(g => !ids.ContainsKey(g.MatchId));
    }
}
