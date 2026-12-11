// Aether Card Manager, GPL-3.0-or-later.
// Per-game updates: a feed game whose disc on the card (by its switchboard disc name, from /aether/ONLINE.MAN: the Track 01
// md5 of the file on the card) is not the feed's target md5 has an update. The Make window remakes it from the user's
// retail image; the staged write replaces the old disc's folder only after the new one verifies (OnlinePatcher.WriteDisc).
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online;

/// <param name="Folder">the card folder of the disc on the card ("AetherOnlineGames/&lt;game&gt;").</param>
public sealed record OnlineUpdate(OnlineGame Game, string Folder, string Text);

public static class OnlineUpdates
{
    /// <summary>ONLINE.MAN's discs: disc name -> (its card folder, its Track 01 md5); empty when there is none or it does not read.</summary>
    public static Dictionary<string, (string Folder, string Md5)> CardMd5s(string root)
    {
        var o = new Dictionary<string, (string, string)>(StringComparer.Ordinal);
        try
        {
            string p = Path.Combine(root, "aether", Card.OnlineManifest.Name);
            if (!File.Exists(p)) return o;
            using var doc = JsonDocument.Parse(File.ReadAllBytes(p));
            if (!doc.RootElement.TryGetProperty("discs", out var discs) || discs.ValueKind != JsonValueKind.Array) return o;
            foreach (var d in discs.EnumerateArray())
            {
                if (d.ValueKind != JsonValueKind.Object) continue;
                string? disc = S(d, "disc"), t1 = S(d, "track01"), md5 = S(d, "track01_md5");
                if (disc is null || t1 is null || md5 is null || !t1.Contains('/')) continue;
                o.TryAdd(disc, (t1[..t1.LastIndexOf('/')], md5.ToLowerInvariant()));
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException) { }
        return o;
    }

    static string? S(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    /// <summary>The list's games with an update for the card at `root`: on the card (ONLINE.MAN), with another md5 than the feed's.</summary>
    public static List<OnlineUpdate> Find(OnlineGames list, string root)
    {
        var card = CardMd5s(root);
        var o = new List<OnlineUpdate>();
        foreach (var g in list.Games)
            if (g.Disc is string disc && g.TargetMd5 is string want && card.TryGetValue(disc, out var have) &&
                !string.Equals(have.Md5, want, StringComparison.OrdinalIgnoreCase))
                o.Add(new OnlineUpdate(g, have.Folder, $"Update available: {g.Version} - {g.Changes}"));
        return o;
    }

    /// <summary>"1 online game has an update" / "N online games have updates", or null for none.</summary>
    public static string? Notice(int n) => n switch { 0 => null, 1 => "1 online game has an update", _ => $"{n} online games have updates" };
}
