// Aether Card Manager, GPL-3.0-or-later.
// Finds the online discs on a card that are not their game's newest, mostly from sums already kept (ONLINE.MAN, ONLINE.MD5).

namespace VibeMenuCardManager.Core.Online;

/// <summary>A game with a newer disc than the one in this folder of the card.</summary>
public sealed record OnlineUpdate(OnlineGame Game, string Folder, string Text);

public static class OnlineUpdates
{
    /// <summary>The discs in ONLINE.MAN by name; empty when it is missing or unreadable.</summary>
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

    /// <summary>The card's online discs by match id. Reads each disc's payload, never a whole track.</summary>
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

    /// <summary>The md5 ONLINE.MD5 keeps for a track, or null when its size or time has changed.</summary>
    static string? CachedMd5(string root, Card.OnlineManifest.Md5Cache cache, string track1)
    {
        string cardPath = "/" + Path.GetRelativePath(root, track1).Replace(Path.DirectorySeparatorChar, '/');   // as ONLINE.MD5 writes a path
        if (!cache.Old.TryGetValue(cardPath, out var e)) return null;
        var fi = new FileInfo(track1);
        return fi.Length == e.Size && Card.OnlineManifest.Md5Cache.MtimeOf(fi) == e.Mtime ? e.Md5 : null;
    }

    /// <summary>The line that offers an update, on a card and in a folder alike.</summary>
    public static string Text(OnlineGame g) => $"Update available: {g.Version} - {g.Changes}";

    static OnlineUpdate Of(OnlineGame g, string folder) => new(g, folder, Text(g));

    /// <summary>True when the md5 is the list's, or was read earlier as the list's disc with a cover in it.</summary>
    static bool Is(string md5, string want) =>
        string.Equals(md5, want, StringComparison.OrdinalIgnoreCase) || string.Equals(OnlineCoverMemo.Listed(md5), want, StringComparison.OrdinalIgnoreCase);

    /// <summary>True when the disc's own stamp is the game's newest row. A lobby update in place changes the track's md5
    /// but not the game, so such a disc needs no update.</summary>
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

    /// <summary>The games with an update for this card. Reads no whole track, so that it stays quick: a disc whose sums are
    /// not known shows no update until Check reads it.</summary>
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
                // a rebuilt disc has a new id: the one to replace is the newest of its older ones on the card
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

    /// <summary>The same for one game, reading its Track 01 once when needed. (null, false): not on the card. (null, true):
    /// up to date.</summary>
    public static (OnlineUpdate? Update, bool UpToDate) Check(OnlineGame g, string root, IReadOnlyList<RoomGame>? rooms = null)
    {
        var one = new OnlineGames { Games = [g], Origin = "check", RoomGames = rooms ?? [] };
        if (Find(one, root).FirstOrDefault() is { } u)
        {
            // Another md5, and a cover in it: only reading the whole track tells whether the cover is all that differs.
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

    /// <summary>Reads a disc's track whole and remembers its md5 without the cover.</summary>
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

    /// <summary>The line for `n` updates; null for none.</summary>
    public static string? Notice(int n) => n switch { 0 => null, 1 => "1 online game has an update", _ => $"{n} online games have updates" };
}
