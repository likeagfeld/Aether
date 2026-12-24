// Aether Card Manager, GPL-3.0-or-later.
// Per-game updates: a feed game whose disc on the card (by its switchboard disc name, from /aether/ONLINE.MAN: the Track 01
// md5 of the file on the card) is not the feed's target md5 has an update. The Make window remakes it from the user's
// retail image; a disc with one of the game's older match ids (OnlineRetired) is its older version; the staged write replaces the old disc's folder only after the new one verifies (OnlinePatcher.WriteDisc).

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
            if (!File.Exists(p) || Card.OnlineManifest.Records(File.ReadAllBytes(p)) is not { } recs) return o;
            foreach (var r in recs)
            {
                if (r.Disc is not { } disc || r.Track01 is not { } t1 || r.Md5 is not { } md5 || !t1.Contains('/')) continue;
                o.TryAdd(disc, (t1[..t1.LastIndexOf('/')], md5.ToLowerInvariant()));
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return o;
    }

    /// <summary>The card's online discs by match id: (card folder, Track 01 file); one ONLINE.IDX-style scan of the
    /// AetherOnlineGames folder (each disc's payload read, no Track 01 read whole).</summary>
    public static Dictionary<uint, (string Folder, string Track1)> CardDiscs(string root)
    {
        var o = new Dictionary<uint, (string, string)>();
        string online = Path.Combine(root, Card.OnlineIndex.Folder);
        try
        {
            if (!Directory.Exists(online)) return o;
            foreach (var cue in Card.OnlineIndex.Cues(online))
                if (Card.OnlineIndex.ReadDisc(cue) is { } d && Card.OnlineIndex.Track1(cue) is string t1 && File.Exists(t1))
                    o.TryAdd(d.MatchId, ((Card.OnlineIndex.Folder + "/" + Path.GetRelativePath(online, Path.GetDirectoryName(cue)!)).Replace(Path.DirectorySeparatorChar, '/'), t1));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return o;
    }

    /// <summary>The md5 ONLINE.MD5 keeps for a Track 01 whose size and time are still the cached ones, else null (no read).</summary>
    static string? CachedMd5(string root, Card.OnlineManifest.Md5Cache cache, string track1)
    {
        string cardPath = "/" + Path.GetRelativePath(root, track1).Replace(Path.DirectorySeparatorChar, '/');   // ONLINE.MD5's form
        if (!cache.Old.TryGetValue(cardPath, out var e)) return null;
        var fi = new FileInfo(track1);
        return fi.Length == e.Size && Card.OnlineManifest.Md5Cache.MtimeOf(fi) == e.Mtime ? e.Md5 : null;
    }

    /// <summary>"Update available: &lt;version&gt; - &lt;changes&gt;": how an update is worded (the card's and a Lite folder's).</summary>
    public static string Text(OnlineGame g) => $"Update available: {g.Version} - {g.Changes}";

    static OnlineUpdate Of(OnlineGame g, string folder) => new(g, folder, Text(g));

    /// <summary>A Track 01 with this md5 is the feed's target: the same md5, or a disc with its cover in it that was read
    /// whole before and is the target everywhere else (OnlineCoverMemo; no disc is read here).</summary>
    static bool Is(string md5, string want) =>
        string.Equals(md5, want, StringComparison.OrdinalIgnoreCase) || string.Equals(OnlineCoverMemo.Listed(md5), want, StringComparison.OrdinalIgnoreCase);

    /// <summary>The disc in a card folder is its game's newest by its own stamp: the stamp is the newest row of the
    /// game in the list (room program, both checksums, and the body md5 when the row has one). A lobby update in place
    /// changes a disc's Track 01 md5 and nothing of the game, so such a disc has no update whatever its md5 is. Reads
    /// the stamp's 64 bytes, and only for a disc whose md5 is not the feed's.</summary>
    static bool NewestByStamp(OnlineGames list, OnlineGame g, string root, string folder)
    {
        if (list.RoomGames.FirstOrDefault(r => r.MatchId == g.MatchId) is not { } game) return false;
        var newest = game.Rows.First(r => r.State == "newest");
        try
        {
            string dir = Path.Combine(root, folder.Trim('/').Replace('/', Path.DirectorySeparatorChar));
            if (!Directory.Exists(dir)) return false;
            foreach (var cue in Directory.EnumerateFiles(dir, "*.cue").Order(StringComparer.OrdinalIgnoreCase))
                if (DiscStamp.OfCue(cue) is { } ids)
                    return ids.MatchId == g.MatchId && ids.RoomId == newest.Id && ids.DataCrc == newest.Data && ids.WholeCrc == newest.Build
                           && (newest.Body == null || newest.Body == ids.BodyMd5);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return false;
    }

    /// <summary>The list's games with an update for the card at `root`: on the card with another md5 than the feed's
    /// and not the game's newest disc by its own stamp (NewestByStamp). The
    /// md5 is ONLINE.MAN's, else ONLINE.MD5's while its size and time still match; a disc neither knows is not read (the
    /// badge is cheap) and shows no update until Make reads it (Check). A disc with a cover whose track this PC never
    /// read whole shows an update until Make reads it once.</summary>
    public static List<OnlineUpdate> Find(OnlineGames list, string root)
    {
        var card = CardMd5s(root);
        var o = new List<OnlineUpdate>();
        Dictionary<uint, (string Folder, string Track1)>? discs = null;
        Card.OnlineManifest.Md5Cache? cache = null;
        foreach (var g in list.Games)
        {
            if (g.Disc is not string disc || g.TargetMd5 is not string want) continue;
            if (card.TryGetValue(disc, out var have))
            {
                if (!Is(have.Md5, want) && !NewestByStamp(list, g, root, have.Folder)) o.Add(Of(g, have.Folder));
                continue;
            }
            discs ??= CardDiscs(root);
            if (!discs.TryGetValue(g.MatchId, out var d))
            {
                // a rebuild's new match id: the newest of its older discs on the card is the one to replace
                foreach (uint id in g.RetiredIds ?? [])
                    if (discs.TryGetValue(id, out var older)) { o.Add(Of(g, older.Folder)); break; }
                continue;
            }
            cache ??= Card.OnlineManifest.Md5Cache.Load(Path.Combine(root, "aether", Card.OnlineManifest.CacheName));
            if (CachedMd5(root, cache, d.Track1) is string md5 && !Is(md5, want) && !NewestByStamp(list, g, root, d.Folder))
                o.Add(Of(g, d.Folder));
        }
        return o;
    }

    /// <summary>Make's check of a game already on the card under any folder: its Track 01 md5 (ONLINE.MAN's, ONLINE.MD5's,
    /// else read once) against the feed's. (null, false): not on the card; (update, false): another version; (null, true):
    /// the feed's already (or the game's newest disc by its own stamp: rooms, the list's rows of each game's discs).</summary>
    public static (OnlineUpdate? Update, bool UpToDate) Check(OnlineGame g, string root, IReadOnlyList<RoomGame>? rooms = null)
    {
        var one = new OnlineGames { Games = [g], Origin = "check", RoomGames = rooms ?? [] };
        if (Find(one, root).FirstOrDefault() is { } u)
        {
            // another md5 than the feed's, and its cover is in it: only the whole track says whether the cover is all
            // that differs (read once, then remembered)
            if (g.TargetMd5 is string t && CardDiscs(root).TryGetValue(g.MatchId, out var c) && LiteCover.Has(c.Track1)
                && string.Equals(ListedMd5(c.Track1), t, StringComparison.OrdinalIgnoreCase))
                return (null, true);
            return (u, false);
        }
        if (g.TargetMd5 is not string want || !CardDiscs(root).TryGetValue(g.MatchId, out var d)) return (null, false);
        var cache = Card.OnlineManifest.Md5Cache.Load(Path.Combine(root, "aether", Card.OnlineManifest.CacheName));
        if (CachedMd5(root, cache, d.Track1) is string md5) return Is(md5, want) || NewestByStamp(one, g, root, d.Folder) ? (null, true) : (Of(g, d.Folder), false);
        if (NewestByStamp(one, g, root, d.Folder)) return (null, true);
        return string.Equals(ListedMd5(d.Track1), want, StringComparison.OrdinalIgnoreCase) ? (null, true) : (Of(g, d.Folder), false);
    }

    /// <summary>A card disc's Track 01 read whole: its md5 with the cover's place as the feed has it (the file's own md5
    /// for a disc without one), remembered for the badge.</summary>
    static string ListedMd5(string track1)
    {
        var cue = Directory.EnumerateFiles(Path.GetDirectoryName(track1)!, "*.cue").Order(StringComparer.OrdinalIgnoreCase)
                           .FirstOrDefault(c => string.Equals(Card.OnlineIndex.Track1(c), track1, StringComparison.OrdinalIgnoreCase));
        if (cue != null && SourceImage.Open(cue) is { } img)
        {
            var (written, listed, _) = LiteCover.Md5s(img);
            OnlineCoverMemo.Note(written, listed);
            return listed;
        }
        using var f = File.OpenRead(track1);
        return Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(f));
    }

    /// <summary>"1 online game has an update" / "N online games have updates", or null for none.</summary>
    public static string? Notice(int n) => n switch { 0 => null, 1 => "1 online game has an update", _ => $"{n} online games have updates" };
}
