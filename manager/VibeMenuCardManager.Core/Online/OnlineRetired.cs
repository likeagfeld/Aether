// Aether Card Manager, GPL-3.0-or-later.
// A game's older discs by match id. A rebuilt disc gets a new match id, so the id alone does not say that a disc on the
// card is an older version of a game on the list (Burning Rangers v0.4 -> v0.5, 2026-12-22: the new one was written beside
// it as "(2)"). Known here: the ids mkonline.py lists as retired (Table, read from that file), the id this build's own games.json has, and every
// id this app has seen in the feed for the disc (Seen, kept in the app-data folder: a disc this app made had its id there).
// Never by title: other builds of a game share it, and only the game's own older version may be replaced.
using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public static class OnlineRetired
{
    /// <summary>disc -> its older match ids, oldest first: read from online/tools/mkonline.py's RETIRED_IDS itself, which
    /// is built into this program (the .csproj), so a disc the builder retires is known here with no second list to
    /// keep. Until 2026-12-24 a copy of the list stood here and lacked four ids the builder had retired.</summary>
    public static IReadOnlyDictionary<string, uint[]> Table => TableOnce.Value;

    public const string ResourceName = "mkonline.py";

    static readonly Lazy<IReadOnlyDictionary<string, uint[]>> TableOnce = new(() =>
    {
        using var s = System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName)
                      ?? throw new InvalidOperationException($"{ResourceName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd());
    });

    /// <summary>The RETIRED_IDS of mkonline.py's text: "DISC any note": "8 hex digits" pairs, the disc being the key's
    /// first word. Anything else in the list, or no list, is an error: never a list read in part.</summary>
    public static IReadOnlyDictionary<string, uint[]> Parse(string py)
    {
        var block = Regex.Match(py, @"(?ms)^RETIRED_IDS = \{(.*?)\}");
        if (!block.Success) throw new InvalidOperationException("mkonline.py has no RETIRED_IDS list");
        const string entry = "\"(\\w+)[^\"]*\": \"([0-9A-F]{8})\"";
        if (Regex.Replace(block.Groups[1].Value, entry, "").Trim(',', ' ', '\r', '\n', '\t') is { Length: > 0 } rest)
            throw new InvalidOperationException("mkonline.py's RETIRED_IDS has an entry that does not read: " + rest.Trim());
        var o = new Dictionary<string, List<uint>>(StringComparer.Ordinal);
        foreach (System.Text.RegularExpressions.Match m in Regex.Matches(block.Groups[1].Value, entry))
        {
            if (!o.TryGetValue(m.Groups[1].Value, out var ids)) o[m.Groups[1].Value] = ids = [];
            ids.Add(uint.Parse(m.Groups[2].Value, NumberStyles.HexNumber, CultureInfo.InvariantCulture));
        }
        if (o.Count == 0) throw new InvalidOperationException("mkonline.py's RETIRED_IDS is empty");
        return o.ToDictionary(x => x.Key, x => x.Value.ToArray(), StringComparer.Ordinal);
    }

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
