// Aether Card Manager, GPL-3.0-or-later.
// The match ids a game's older discs had, since a rebuilt disc gets a new one. Never matched by title, which other builds share.
using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public static class OnlineRetired
{
    /// <summary>Each disc's older ids, oldest first, read from online/tools/mkonline.py, which is built into this
    /// program.</summary>
    public static IReadOnlyDictionary<string, uint[]> Table => TableOnce.Value;

    public const string ResourceName = "mkonline.py";

    static readonly Lazy<IReadOnlyDictionary<string, uint[]>> TableOnce = new(() =>
    {
        using var s = System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName)
                      ?? throw new InvalidOperationException($"{ResourceName} is not embedded");
        using var r = new StreamReader(s);
        return Parse(r.ReadToEnd());
    });

    /// <summary>Reads RETIRED_IDS from that file's text. Anything unexpected in it is an error, so that a list is never
    /// read in part.</summary>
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

    /// <summary>Every id a disc has had in the fetched lists, in the order seen.</summary>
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

    /// <summary>Adds the list's ids to `seen` and keeps them in `dir`.</summary>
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

    /// <summary>A disc's older ids, newest first, without its present one.</summary>
    public static IReadOnlyList<uint> For(string disc, uint now, IReadOnlyDictionary<string, List<uint>> seen)
    {
        var o = new List<uint>();
        if (seen.TryGetValue(disc, out var s)) o.AddRange(s.AsEnumerable().Reverse());
        o.AddRange(SwitchboardManifest.Embedded.Discs.Where(d => d.Disc == disc).Select(d => d.MatchId));
        if (Table.TryGetValue(disc, out var t)) o.AddRange(t.Reverse());
        return [.. o.Where(i => i != now).Distinct()];
    }
}
