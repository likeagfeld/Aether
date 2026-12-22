// Aether Card Manager, GPL-3.0-or-later.
// A game's older discs by match id. A rebuilt disc gets a new match id, so the id alone does not say that a disc on the
// card is an older version of a game on the list (Burning Rangers v0.4 -> v0.5, 2026-12-22: the new one was written beside
// it as "(2)"). Known here: the ids mkonline.py lists as retired (Table), the id this build's own games.json has, and every
// id this app has seen in the feed for the disc (Seen, kept in the app-data folder: a disc this app made had its id there).
// Never by title: other builds of a game share it, and only the game's own older version may be replaced.
using System.Globalization;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online;

public static class OnlineRetired
{
    /// <summary>disc -> its older match ids, oldest first (online/tools/mkonline.py RETIRED_IDS; FEAB2D56 is Burning
    /// Rangers v0.5's test disc).</summary>
    public static readonly IReadOnlyDictionary<string, uint[]> Table = new Dictionary<string, uint[]>(StringComparer.Ordinal)
    {
        ["SBBATS"] = [0x402C9A54],
        ["SBBLAST"] = [0x3444CE4A],
        ["SBBOMB"] = [0x20EB4DDD, 0x5BF4342C],
        ["SBBR"] = [0xF1B4D0BA, 0x9CD26307, 0xD3F6BC28, 0xFEAB2D56, 0x91E8401E, 0x2269DA27],
        ["SBCHO"] = [0x11659EE9],
        ["SBCOTTON"] = [0x1CD04323],
        ["SBDDP"] = [0xA278D664],
        ["SBDHL"] = [0xFE60B651],
        ["SBFPS"] = [0x427EBFAF],
        ["SBFV"] = [0x0C542E8C],
        ["SBGAREG"] = [0x3E7A892F],
        ["SBGFORCE"] = [0x0630E1E1],
        ["SBGH"] = [0xE7558C56],
        ["SBKER4"] = [0xC1D6678E, 0xCBA4B7E8],
        ["SBMEGA"] = [0x99C1ECA1],
        ["SBOASIS"] = [0xE4225CD8],
        ["SBRSG"] = [0xD9B290D9],
        ["SBSFA"] = [0xE074E35A],
        ["SBTANK"] = [0xF3088D4F],
        ["SBTDD3"] = [0x9CC23CB8, 0xA9F6DEF5],
        ["SBVF2"] = [0x6D6A0788],
        ["SBWC2"] = [0x0B92CDD7, 0x8548D934],
        ["SBWH4"] = [0x5AD43FB7],
    };

    public const string SeenName = "aether_ids.json";

    /// <summary>Every match id the feed has had for each disc, in the order seen; empty when there is no file.</summary>
    public static Dictionary<string, List<uint>> Seen(string dir)
    {
        var o = new Dictionary<string, List<uint>>(StringComparer.Ordinal);
        try
        {
            string p = Path.Combine(dir, SeenName);
            if (!File.Exists(p) || JsonSerializer.Deserialize<Dictionary<string, string[]>>(File.ReadAllText(p)) is not { } d) return o;
            foreach (var (disc, ids) in d)
                o[disc] = [.. (ids ?? []).Select(i => uint.TryParse(i, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out uint v) ? v : 0).Where(v => v != 0)];
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException) { }
        return o;
    }

    /// <summary>`seen` with the feed's ids added; kept in `dir` when it changed.</summary>
    public static void Note(string dir, Dictionary<string, List<uint>> seen, IEnumerable<AetherFeedGame> games)
    {
        bool changed = false;
        foreach (var g in games)
        {
            if (!seen.TryGetValue(g.Disc, out var ids)) seen[g.Disc] = ids = [];
            if (ids.Contains(g.MatchId)) continue;
            ids.Add(g.MatchId);
            changed = true;
        }
        if (changed)
            AetherFeed.Keep(Path.Combine(dir, SeenName), JsonSerializer.SerializeToUtf8Bytes(
                seen.OrderBy(x => x.Key, StringComparer.Ordinal).ToDictionary(x => x.Key, x => x.Value.Select(i => i.ToString("X8", CultureInfo.InvariantCulture)).ToArray())));
    }

    /// <summary>The disc's older match ids, newest first, its present one left out.</summary>
    public static IReadOnlyList<uint> For(string disc, uint now, IReadOnlyDictionary<string, List<uint>> seen)
    {
        var o = new List<uint>();
        if (seen.TryGetValue(disc, out var s)) o.AddRange(s.AsEnumerable().Reverse());
        o.AddRange(SwitchboardManifest.Embedded.Discs.Where(d => d.Disc == disc).Select(d => d.MatchId));
        if (Table.TryGetValue(disc, out var t)) o.AddRange(t.Reverse());
        return [.. o.Where(i => i != now).Distinct()];
    }
}
