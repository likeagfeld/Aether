// Aether Card Manager, GPL-3.0-or-later.
// Makes an online disc from the player's own image: gets the game's patch, patches Track 01 and checks it.
namespace VibeMenuCardManager.Core.Online;

public sealed class OnlinePatchException(string message) : Exception(message);

/// <param name="Folder">The disc's folder on the card, such as "/AetherOnlineGames/Saturn Bomberman (Aether)".</param>
public sealed record OnlineDiscMade(OnlineGame Game, string Folder, string Cue, IReadOnlyList<string> Files);

/// <summary>Where patches are kept; null fetches them every time.</summary>
public sealed record PatchSources(string? FeedDir)
{
    public static PatchSources Feed(string? dir) => new(dir);
}

public static partial class OnlinePatcher
{
    /// <summary>Null when `bps` is the patch the list describes, else why not.</summary>
    public static string? Verify(byte[] bps, OnlinePatch patch)
    {
        BpsHeader h;
        try { h = Bps.Header(bps); } catch (BpsException e) { return e.Message; }
        if (h.PatchCrc != patch.PatchCrc) return global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch is damaged: check for new games, then try again", $"the patch's CRC32 is {h.PatchCrc:X8}, the games list says {patch.PatchCrc:X8}");
        if (h.SourceCrc != patch.SourceCrc || h.SourceSize != patch.SourceSize || h.TargetCrc != patch.TargetCrc || h.TargetSize != patch.TargetSize)
            return "the patch is not the one the games list describes";
        return null;
    }

    /// <summary>A game's patch, checked; refuses a game that has none.</summary>
    public static async Task<(OnlineGame Game, OnlinePatch Patch, byte[] Bps)> GetPatchAsync(HttpClient http, OnlineGame game, OnlinePatch patch,
                                                                                            PatchSources src, CancellationToken token = default)
    {
        if (game.PatchSha256 is not string sha) throw new OnlinePatchException("this game's patch is not published yet");
        return (game, patch, await FeedPatchAsync(http, game, patch, sha, src.FeedDir, token).ConfigureAwait(false));
    }

    /// <summary>The kept patch, else a fetched one, which is checked and then kept.</summary>
    static async Task<byte[]> FeedPatchAsync(HttpClient http, OnlineGame game, OnlinePatch patch, string sha, string? dir, CancellationToken token)
    {
        if (dir != null && AetherFeed.KeptPatch(dir, game) is { } kept && Verify(kept, patch) == null) return kept;
        if (!AetherFeed.InFeed(patch.Url))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch could not be downloaded", $"{patch.Url} is not in the feed's folder: not downloaded"));
        byte[] got = await Download(http, patch.Url, token).ConfigureAwait(false);
        if (AetherFeed.Sha(got) != sha) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say("the downloaded patch is damaged: try again", "the downloaded patch's sha256 is not the feed's: it was not used"));
        if (Verify(got, patch) is string why) throw new OnlinePatchException(why);
        if (dir != null) AetherFeed.Keep(Path.Combine(dir, AetherFeed.PatchDir, sha + ".bps"), got);
        return got;
    }

    public const long MaxPatch = 64L << 20;

    static async Task<byte[]> Download(HttpClient http, string url, CancellationToken token)
    {
        if (!AetherFeed.InFeed(url))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch could not be downloaded", $"{url} is not in the games list's folder: not downloaded"));
        try
        {
            using var resp = await http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the patch could not be downloaded: check your internet connection and try again", $"the patch could not be downloaded ({(int)resp.StatusCode})"));
            if (resp.Content.Headers.ContentLength > MaxPatch) throw new OnlinePatchException("the patch is too large");
            using var body = await resp.Content.ReadAsStreamAsync(token).ConfigureAwait(false);
            using var got = new MemoryStream();
            var buffer = new byte[81920];
            int n;
            while ((n = await body.ReadAsync(buffer, token).ConfigureAwait(false)) > 0)
            {
                got.Write(buffer, 0, n);
                if (got.Length > MaxPatch) throw new OnlinePatchException("the patch is too large");
            }
            return got.ToArray();
        }
        catch (HttpRequestException e) { throw new OnlinePatchException($"the patch could not be downloaded ({e.Message})"); }
    }

    /// <summary>The image that was found, or the one the .cue beside its track describes.</summary>
    static SourceImage ImageOf(OnlineSourceFound found)
    {
        if (found.Image != null) return found.Image;
        string path = found.Source;
        if (!path.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && !path.EndsWith(".ccd", StringComparison.OrdinalIgnoreCase)
            && !path.EndsWith(".iso", StringComparison.OrdinalIgnoreCase))
            path = CueOf(found.Source) ?? throw new OnlinePatchException($"no cue beside {Path.GetFileName(found.Source)} names it");
        return SourceImage.Open(path) ?? throw new OnlinePatchException($"{Path.GetFileName(path)} does not read as a disc image");
    }

    /// <summary>Gets and applies the patch and keeps the new Track 01 in `tempDir`, never beside the player's image.
    /// `taken` are the names the card has already; `discName` replaces the game's own name.</summary>
    public static async Task<PendingOnlineDisc> PrepareAsync(HttpClient http, OnlineSourceFound found, string tempDir, CancellationToken token = default,
                                                             PatchSources? sources = null, ISet<string>? taken = null, string? discName = null)
    {
        var (game, patch, bps) = await GetPatchAsync(http, found.Game, found.Patch, sources ?? PatchSources.Feed(null), token).ConfigureAwait(false);
        var image = ImageOf(found);
        byte[] original;
        try { original = await Task.Run(() => image.ReadTrack1Bytes(token), token).ConfigureAwait(false); }
        catch (IOException e) { throw new OnlinePatchException($"{Path.GetFileName(image.Path)}: {e.Message}"); }
        if (original.LongLength != patch.SourceSize || Bps.Crc(original) != patch.SourceCrc)
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} changed since it was found");
        static string Md5(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(b));
        if (game.Tracks is { Count: > 0 } tracks && !string.Equals(Md5(original), tracks[0].Md5, StringComparison.OrdinalIgnoreCase))   // an image with the right CRC32 but not the listed md5 is refused
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} is not the retail disc this game is made from ({game.Folder})");
        byte[] patched;
        try { patched = Bps.Apply(original, bps); } catch (BpsException e) { throw new OnlinePatchException(e.Message); }
        if (game.TargetMd5 is string want && !string.Equals(Md5(patched), want, StringComparison.OrdinalIgnoreCase))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"{game.Title} did not come out right, so nothing was written: check for new games, then try again", $"the patched Track 01 is not the disc the feed lists for {game.Title}: nothing was written"));

        string cardName = OnlineNames.Unique(discName ?? OnlineNames.For(game), taken ?? new HashSet<string>(StringComparer.OrdinalIgnoreCase));
        string track1Name = OnlineNames.TrackFile(cardName, 1);
        // Every other track gets a file of its own, cut out of a merged one. A file that is not raw sectors, such as a
        // .wav, keeps its extension.
        var names = new Dictionary<int, string>();
        var others = new List<(ImageTrack Track, string Name)>();
        foreach (var t in image.Tracks.Skip(1))
        {
            bool binary = t.FileType.Equals("BINARY", StringComparison.OrdinalIgnoreCase);
            if (!t.WholeFile && !binary)
                throw new OnlinePatchException($"{Path.GetFileName(t.File)} ({t.FileType}) holds several tracks: convert the image to .cue/.bin first");
            string name = binary ? OnlineNames.TrackFile(cardName, t.No) : $"{cardName} (Track {t.No:00}){Path.GetExtension(t.File)}";
            if (name.Equals(track1Name, StringComparison.OrdinalIgnoreCase) || names.ContainsValue(name))
                throw new OnlinePatchException($"the image has two tracks called {name}");
            names[t.No] = name;
            others.Add((t, name));
        }
        Directory.CreateDirectory(tempDir);
        string temp = Path.Combine(tempDir, $"{Guid.NewGuid():N}.bin");
        await File.WriteAllBytesAsync(temp, patched, token).ConfigureAwait(false);
        string label = found.Label;
        return new PendingOnlineDisc(game, Card.OnlineIndex.Folder + "/" + cardName, temp, track1Name, others, image.MadeCue(track1Name, names),
                                     found.Source, label, patched.LongLength + others.Sum(o => o.Track.Length), Track1: image.Track1);
    }

    /// <summary>Deletes the files in the work folder that no disc in `keep` needs; returns how many.</summary>
    public static int SweepWork(string dir, IEnumerable<string> keep)
    {
        if (!Directory.Exists(dir)) return 0;
        var needed = keep.Select(Path.GetFullPath).ToHashSet(StringComparer.OrdinalIgnoreCase);
        int deleted = 0;
        foreach (var f in Directory.EnumerateFiles(dir))
        {
            if (needed.Contains(Path.GetFullPath(f))) continue;
            try { File.Delete(f); deleted++; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
        return deleted;
    }

    /// <summary>The names a new disc's folder must not take. `except` is an updated disc's own folder, whose name the new
    /// one may have.</summary>
    public static ISet<string> CardNames(string root, string? except = null)
    {
        var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        string online = Path.Combine(root, Card.OnlineIndex.Folder);
        try
        {
            if (Directory.Exists(online))
                foreach (var d in Directory.EnumerateFileSystemEntries(online))
                    if (Path.GetFileName(d) is { Length: > 0 } n && n[0] != '.') names.Add(n);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        if (except != null) names.Remove(except.TrimEnd('/')[(except.TrimEnd('/').LastIndexOf('/') + 1)..]);
        return names;
    }

    /// <summary>The folder of a disc with this match id on the card, or null.</summary>
    public static string? SameGameOnCard(string root, uint matchId)
    {
        string online = Path.Combine(root, Card.OnlineIndex.Folder);
        try
        {
            if (!Directory.Exists(online)) return null;
            foreach (var cue in Card.OnlineIndex.Cues(online))
                if (Card.OnlineIndex.ReadDisc(cue) is { } d && d.MatchId == matchId)
                    return (Card.OnlineIndex.Folder + "/" + Path.GetRelativePath(online, Path.GetDirectoryName(cue)!)).Replace('\\', '/');
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return null;
    }

    /// <summary>Makes a disc and writes it to the card at once.</summary>
    public static async Task<OnlineDiscMade> MakeAsync(HttpClient http, Saves.CardFs fs, OnlineSourceFound found, CancellationToken token = default,
                                                       PatchSources? sources = null, Action<string>? note = null)
    {
        if (SameGameOnCard(fs.Root, found.Game.MatchId) is string other)
            throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        string temp = Path.Combine(Path.GetTempPath(), "aether-online-" + Guid.NewGuid().ToString("N"));
        var written = new List<string>();
        try
        {
            var disc = await PrepareAsync(http, found, temp, token, sources, CardNames(fs.Root)).ConfigureAwait(false);
            await Task.Run(() => WriteDisc(fs, disc, written, token, note), token).ConfigureAwait(false);
            string folder = "/" + disc.To;
            return new OnlineDiscMade(disc.Game, folder, folder + "/" + Path.GetFileName(disc.To) + ".cue",
                                      [.. written.Skip(1).Select(Path.GetFileName).OfType<string>()]);
        }
        catch
        {
            Unwrite(written);
            throw;
        }
        finally { try { Directory.Delete(temp, true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } }
    }
}
