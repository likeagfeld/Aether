// Aether Card Manager, GPL-3.0-or-later.
// The switchboard's own list of online discs (online/games.json), built into this program. It gives each game's numbers of players.
using System.Reflection;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online;

// Track01Md5: the made disc's md5; null when the list gives none.
public sealed record SwitchboardDisc(string Disc, uint MatchId, string Name, string DiscTitle, string Method, int Seats, int MinPlayers, int PerSaturn,
                                     string? Track01Md5 = null)
{
    /// <summary>True when a disc with this md5 is the listed one; the same rule as in tools/omsat/sbmanifest.py.</summary>
    public bool AtPin(string md5) => Track01Md5 != null && string.Equals(md5, Track01Md5, StringComparison.OrdinalIgnoreCase);
}

public sealed record SwitchboardManifest
{
    public const string ResourceName = "switchboard_games.json";

    public required IReadOnlyList<SwitchboardDisc> Discs { get; init; }
    /// <summary>The schema it was read as.</summary>
    public int Schema { get; init; } = 1;
    /// <summary>The commit its discs were built from; ONLINE.MAN names it, and lab mode compares it. Null when the list has
    /// none.</summary>
    public string? BuiltFrom { get; init; }

    static readonly Lazy<SwitchboardManifest> EmbeddedOnce = new(() =>
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName)
                      ?? throw new InvalidOperationException($"{ResourceName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd()) ?? throw new InvalidOperationException($"the bundled {ResourceName} does not read");
    });

    /// <summary>The one built into this program.</summary>
    public static SwitchboardManifest Embedded => EmbeddedOnce.Value;

    static string? Str(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    static string? Md5(JsonElement e, string n) => Str(e, n) is { Length: 32 } m && m.All(Uri.IsHexDigit) ? m.ToLowerInvariant() : null;
    static int? Int(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int i) ? i : null;

    public static readonly IReadOnlySet<int> Schemas = new HashSet<int> { 1, 2 };

    /// <summary>Reads schema 1 or 2; a disc that cannot be read is left out. Null for anything else.</summary>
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
                                             Md5(d, "track01_md5")));
            }
            string? built = root.TryGetProperty("switchboard", out var sbk) && sbk.ValueKind == JsonValueKind.Object
                            && Str(sbk, "commit") is { } c && System.Text.RegularExpressions.Regex.IsMatch(c, "^[0-9a-f]{7,40}$") ? c : null;
            return new SwitchboardManifest { Discs = list, Schema = schema, BuiltFrom = built };
        }
        catch (JsonException) { return null; }
    }

    /// <summary>The discs that can be played online, by match id.</summary>
    public Dictionary<uint, SwitchboardDisc> Playable() =>
        Discs.Where(d => d.Method is "lockstep" or "relay" && d.Seats is >= 1 and <= 255 && d.MinPlayers is >= 1 and <= 255
                         && d.MinPlayers <= d.Seats && d.PerSaturn is >= 1 and <= 2)
             .GroupBy(d => d.MatchId).ToDictionary(g => g.Key, g => g.First());

    /// <summary>Our games that this list does not have.</summary>
    public IEnumerable<OnlineGame> Missing(OnlineGames list)
    {
        var ids = Playable();
        return list.Games.Where(g => !ids.ContainsKey(g.MatchId));
    }
}
