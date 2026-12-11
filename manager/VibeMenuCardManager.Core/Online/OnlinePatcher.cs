// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online disc made from the user's own image: for a games-list game with a patch, an image in the user's
// folder whose Track 01 has the patch's source size and CRC32 is the source (SourceImage: split or merged .cue/.bin,
// CloneCD .ccd/.img, a TOSEC .iso rebuilt as raw Mode 1 sectors); the patch (PatchSources: the one bundled with the
// app, else the one kept from an earlier download, else a .bps from the feed, never anything else, never a game image;
// each used only when its own CRC32 and the list's patch_crc32, source and target agree, a download kept only then; a
// download that cannot be had falls back to a bundled patch only when it is the very patch the list in use names: a game
// the list says was republished is never made from its older bundled patch, the user is told to go online once) is checked, the
// source's CRC32 checked, applied, the result's CRC32 checked, and the disc written to the card's AetherOnlineGames/<folder>/ split as Redump's: the patched
// Track 01 under the patch's file name, every other track its own file (a split one copied, a merged one's cut out),
// and <folder>.cue naming them, right whatever size the patch makes Track 01. The user's files are only read. Nothing is
// written over: a folder already on the card is refused, and a failure removes what this made. ONLINE.IDX is the
// caller's to refresh after. A game the folder has no match for gets a note: a .chd (convert it first) or the other
// region's release of the game (an online disc is made from one release only).
using System.IO.Hashing;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed class OnlinePatchException(string message) : Exception(message);

/// <param name="Folder">the card path of the disc's folder ("/AetherOnlineGames/SBBOMB").</param>
public sealed record OnlineDiscMade(OnlineGame Game, string Folder, string Cue, IReadOnlyList<string> Files);

/// <param name="Source">the user's image (its .cue, .ccd or .iso; for an old caller, a split Track 01 file).</param>
public sealed record OnlineSourceFound(OnlineGame Game, OnlinePatch Patch, string Source, SourceImage? Image = null)
{
    /// <summary>The games list's base entry the match is of (its Track 01 CRC32 the patch's source), else the first.</summary>
    public OnlineBase? Base => Game.Base.FirstOrDefault(b => b.Track01Crc == Patch.SourceCrc) ?? Game.Base.FirstOrDefault();

    /// <summary>What the image matched, from the games list's base: "TOSEC US" / "TOSEC JP" for a TOSEC .iso (the base's
    /// TOSEC name says the region), else "Redump" when the base names its Redump dump, else "your image".</summary>
    public string Label
    {
        get
        {
            var b = Base;
            if (Image?.Track1.Iso == true && b?.Tosec is string t)
            {
                string r = t.Contains("(JP)", StringComparison.Ordinal) || t.Contains("(Japan", StringComparison.Ordinal) ? " JP"
                         : t.Contains("(US)", StringComparison.Ordinal) || t.Contains("(USA", StringComparison.Ordinal) ? " US"
                         : t.Contains("(EU)", StringComparison.Ordinal) || t.Contains("(Europe", StringComparison.Ordinal) ? " EU" : "";
                return "TOSEC" + r;
            }
            return b?.Redump != null ? "Redump" : "your image";
        }
    }
}

/// <summary>What a folder holds for the games list: the matches, and a note for each game it has none for.</summary>
public sealed record OnlineSurvey(List<OnlineSourceFound> Found, Dictionary<OnlineGame, string> Notes);

/// <summary>Where a patch comes from before the feed: the bundled patches (by path under the feed, "patches/x.bps") and
/// the bundled list (the fallback for a game the feed's patch cannot be had or verified for), and the folder downloaded
/// patches are kept in (null: not kept).</summary>
public sealed record PatchSources(Func<string, byte[]?> Bundled, OnlineGames BundledList, string? CacheDir, string? FeedDir = null)
{
    /// <summary>R11's feed (AetherFeed): a game's patch is the one kept under its sha256 in `dir`, else downloaded from
    /// the feed and kept; nothing bundled.</summary>
    public static PatchSources Feed(string? dir) => new(_ => null, new OnlineGames { Games = [], Origin = "none" }, null, dir);

    /// <summary>The app's own: its embedded patches and list.</summary>
    public static PatchSources Embedded(string? cacheDir = null) => new(OnlineGames.BundledPatch, OnlineGames.Bundled, cacheDir);
}

public static partial class OnlinePatcher
{
    [GeneratedRegex("^patches/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\\.bps$")]
    private static partial Regex CacheableRel();

    /// <summary>Null when `bps` is the patch the list describes (its own CRC32, patch_crc32, source and target), else why not.</summary>
    public static string? Verify(byte[] bps, OnlinePatch patch)
    {
        BpsHeader h;
        try { h = Bps.Header(bps); } catch (BpsException e) { return e.Message; }
        if (h.PatchCrc != patch.PatchCrc) return $"the patch's CRC32 is {h.PatchCrc:X8}, the games list says {patch.PatchCrc:X8}";
        if (h.SourceCrc != patch.SourceCrc || h.SourceSize != patch.SourceSize || h.TargetCrc != patch.TargetCrc || h.TargetSize != patch.TargetSize)
            return "the patch is not the one the games list describes";
        return null;
    }

    /// <summary>A game republished since this app's bundled patch, whose new patch could not be had.</summary>
    public const string UpdatedMessage = "This game was updated; connect to the internet once to get its new patch.";

    /// <summary>Where a downloaded patch is kept: CacheDir/x.bps, for a plain "patches/x.bps" only.</summary>
    static string? CachePath(PatchSources src, string? rel) =>
        src.CacheDir != null && rel != null && CacheableRel().IsMatch(rel) ? Path.Combine(src.CacheDir, rel["patches/".Length..]) : null;

    static byte[]? ReadIfThere(string? path)
    {
        try { return path != null && File.Exists(path) ? File.ReadAllBytes(path) : null; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The patch for a match, verified, and the game and patch it is (the bundled ones on a fallback): bundled
    /// first, then kept, then downloaded (and kept); when none of those is the list's patch, the bundled patch for the
    /// same game folder and source; else the download's error.</summary>
    public static async Task<(OnlineGame Game, OnlinePatch Patch, byte[] Bps)> GetPatchAsync(HttpClient http, OnlineGame game, OnlinePatch patch,
                                                                                            PatchSources src, CancellationToken token = default)
    {
        if (game.PatchSha256 is string sha) return (game, patch, await FeedPatchAsync(http, game, patch, sha, src.FeedDir, token).ConfigureAwait(false));
        string? rel = OnlineGames.Rel(patch.Url);
        if (rel != null && src.Bundled(rel) is { } b && Verify(b, patch) == null) return (game, patch, b);
        string? kept = CachePath(src, rel);
        if (ReadIfThere(kept) is { } k && Verify(k, patch) == null) return (game, patch, k);
        string error;
        bool fetched = false;
        try
        {
            byte[] got = await Download(http, patch.Url, token).ConfigureAwait(false);
            fetched = true;
            if (Verify(got, patch) is not string why)
            {
                if (kept != null)
                {
                    try
                    {
                        Directory.CreateDirectory(Path.GetDirectoryName(kept)!);
                        string tmp = kept + ".tmp";
                        await File.WriteAllBytesAsync(tmp, got, token).ConfigureAwait(false);
                        File.Move(tmp, kept, overwrite: true);
                    }
                    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                }
                return (game, patch, got);
            }
            error = why;
        }
        catch (OnlinePatchException e) { error = e.Message; }
        // the bundled patch under another path, only when it is the very one the list in use names: the same match id,
        // patch CRC32, source and target (Verify against the list's own entry)
        foreach (var bg in src.BundledList.Games.Where(g => g.MatchId == game.MatchId))
            foreach (var bp in bg.Patches.Where(p => p.PatchCrc == patch.PatchCrc && p.TargetCrc == patch.TargetCrc && p.TargetSize == patch.TargetSize))
                if (OnlineGames.Rel(bp.Url) is string brel && src.Bundled(brel) is { } bb && Verify(bb, patch) == null) return (game, patch, bb);
        if (fetched) throw new OnlinePatchException(error);                              // it came, but is not the list's patch
        // a game the app has an older patch for (the same disc), which the list in use says was republished
        if (src.BundledList.Games.Any(g => g.Folder == game.Folder || g.Patches.Any(p => p.SourceCrc == patch.SourceCrc && p.SourceSize == patch.SourceSize)))
            throw new OnlinePatchException(UpdatedMessage);
        throw new OnlinePatchException($"Connect to the internet once to get this game's patch ({error}).");
    }

    /// <summary>A feed game's patch: the kept one (its sha256 the file name), else the feed's, verified (sha256, then
    /// the CRCs) and kept.</summary>
    static async Task<byte[]> FeedPatchAsync(HttpClient http, OnlineGame game, OnlinePatch patch, string sha, string? dir, CancellationToken token)
    {
        if (dir != null && AetherFeed.KeptPatch(dir, game) is { } k && Verify(k, patch) == null) return k;
        if (!patch.Url.StartsWith(AetherFeed.Base, StringComparison.Ordinal))
            throw new OnlinePatchException($"{patch.Url} is not in the feed's folder: not downloaded");
        byte[] got = await Download(http, patch.Url, token).ConfigureAwait(false);
        if (AetherFeed.Sha(got) != sha) throw new OnlinePatchException("the downloaded patch's sha256 is not the feed's: it was not used");
        if (Verify(got, patch) is string why) throw new OnlinePatchException(why);
        if (dir != null) AetherFeed.Keep(Path.Combine(dir, AetherFeed.PatchDir, sha + ".bps"), got);
        return got;
    }

    public const long MaxPatch = 64L << 20;

    [GeneratedRegex("^(\\s*FILE\\s+)\"([^\"]+)\"(.*)$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex FileLine();

    [GeneratedRegex("\\s*[\\(\\[][^\\)\\]]*[\\)\\]]")]
    private static partial Regex Brackets();

    /// <summary>The images under `dir` whose Track 01 is a patch's source: size first, CRC32 only for a size that matches.</summary>
    public static List<OnlineSourceFound> Find(OnlineGames games, string dir, CancellationToken token = default) => Survey(games, dir, token).Found;

    static string Stem(string name) => Brackets().Replace(Path.GetFileNameWithoutExtension(name), "").Trim().ToUpperInvariant();

    static string RegionName(string r) => r.ToUpperInvariant() switch { "J" => "Japanese", "U" => "US", "E" => "European", _ => r };

    /// <summary>Find, and for each game with a patch that has no match: why, when the folder says (a .chd, the other
    /// region's release, another dump or revision of the same disc).</summary>
    public static OnlineSurvey Survey(OnlineGames games, string dir, CancellationToken token = default)
    {
        var wanted = games.Games.SelectMany(g => g.Patches.Select(p => (Game: g, Patch: p))).ToList();
        var found = new List<OnlineSourceFound>();
        var notes = new Dictionary<OnlineGame, string>();
        if (wanted.Count == 0 || !Directory.Exists(dir)) return new OnlineSurvey(found, notes);
        var sizes = wanted.Select(w => w.Patch.SourceSize).ToHashSet();
        var opts = new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true };
        var all = Directory.EnumerateFiles(dir, "*", opts).ToList();
        static bool Ext(string f, string e) => f.EndsWith(e, StringComparison.OrdinalIgnoreCase);
        var images = new List<SourceImage>();
        var named = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var f in all.Where(f => Ext(f, ".cue") || Ext(f, ".ccd")))
        {
            token.ThrowIfCancellationRequested();
            if (SourceImage.Open(f) is not { } img) continue;
            images.Add(img);
            foreach (var t in img.Tracks) named.Add(t.File);
        }
        foreach (var f in all.Where(f => Ext(f, ".iso") && !named.Contains(f)))
            if (SourceImage.Open(f) is { } img) images.Add(img);

        foreach (var img in images)
        {
            token.ThrowIfCancellationRequested();
            if (!sizes.Contains(img.Track1.RawLength)) continue;
            uint crc;
            try { crc = img.Track1Crc(token); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
            foreach (var w in wanted.Where(w => w.Patch.SourceSize == img.Track1.RawLength && w.Patch.SourceCrc == crc))
                if (!found.Any(x => x.Patch == w.Patch)) found.Add(new OnlineSourceFound(w.Game, w.Patch, img.Path, img));
        }

        // the games with no match: why, when the folder says
        var chds = all.Where(f => Ext(f, ".chd")).ToList();
        var ids = images.Select(i => (Img: i, Sid: Sid(i))).ToList();
        foreach (var g in wanted.Select(w => w.Game).Distinct().Where(g => !found.Any(f => f.Game == g)))
        {
            var bases = g.Base.ToList();
            string need = bases.FirstOrDefault()?.Redump is string r ? r : string.Join(" or ", bases.Select(b => $"{b.Product} {b.Region}".Trim()));
            var sameCode = ids.FirstOrDefault(x => x.Sid != null && bases.Any(b => b.Product == x.Sid.Product.Trim()));
            var stems = bases.Select(b => b.Redump ?? "").Where(s => s != "").Select(Stem).ToHashSet();
            var sameName = ids.FirstOrDefault(x => stems.Contains(Stem(x.Img.Path)) && (x.Sid == null || !bases.Any(b => b.Product == x.Sid.Product.Trim())));
            if (sameCode.Img != null)
                notes[g] = $"Your {Path.GetFileName(sameCode.Img.Path)} is this game ({sameCode.Sid!.Product.Trim()}) but another dump or revision: it needs {need}";
            else if (sameName.Img != null)
            {
                string theirs = sameName.Sid != null ? $" ({sameName.Sid.Product.Trim()}{(sameName.Sid.Area.Trim() != "" ? ", area " + sameName.Sid.Area.Trim() : "")})" : "";
                string region = bases.FirstOrDefault()?.Region is string br && br != "" ? RegionName(br) + " " : "";
                notes[g] = $"Your {Path.GetFileName(sameName.Img.Path)}{theirs} is another region's release: this online disc is made from the {region}one only ({need})";
            }
            else if ((chds.FirstOrDefault(c => stems.Contains(Stem(c))) ?? chds.FirstOrDefault()) is string chd)
                notes[g] = $"CHD images cannot be patched: convert {(stems.Contains(Stem(chd)) ? Path.GetFileName(chd) : "your .chd")} to .cue/.bin first " +
                           $"(File > Convert disc images); it needs {need}";
        }
        return new OnlineSurvey(found, notes);
    }

    /// <summary>The user's chosen image against one game: a match (the patch it is the source of), or why not, in
    /// plain words: a .chd to convert, the other region's release, not a clean retail dump of it, another disc.</summary>
    public static (OnlineSourceFound? Found, string Message) Check(OnlineGame game, string image, CancellationToken token = default)
    {
        var b = game.Base.FirstOrDefault();
        string need = b?.Redump ?? (b != null ? $"{b.Product} {b.Region}".Trim() : "the retail disc");
        string name = Path.GetFileName(image);
        if (game.Patches.Count == 0) return (null, "This game's patch is not published yet (coming soon).");
        if (image.EndsWith(".chd", StringComparison.OrdinalIgnoreCase))
            return (null, $"{name} is a CHD image, which cannot be patched: convert it to .cue/.bin first (File > Convert disc images). Expected: {need}.");
        if (SourceImage.Open(image) is not { } img)
            return (null, $"{name} does not read as a Saturn disc image (a .cue, .iso or .ccd whose Track 01 is a data track, every file beside it).");
        long size = img.Track1.RawLength;
        uint? crc = null;
        foreach (var p in game.Patches.Where(p => p.SourceSize == size))
        {
            crc ??= img.Track1Crc(token);
            if (crc == p.SourceCrc)
            {
                var f = new OnlineSourceFound(game, p, image, img);
                string what = f.Image!.Track1.Iso && f.Base?.Tosec is string ts ? ts : f.Base?.Redump ?? need;
                return (f, $"Matches {what} - {f.Label}");
            }
        }
        var sid = Sid(img);
        string product = sid?.Product.Trim() ?? "";
        if (b != null && sid != null && !game.Base.Any(x => x.Product == product))
        {
            var mine = Card.OnlineBuckets.Region(sid);
            string want = b.Region.ToUpperInvariant() == "J" ? "Japanese" : b.Region.ToUpperInvariant() == "U" ? "USA" : b.Region;
            string theirs = mine switch { Card.BucketTarget.Japan => "Japanese", Card.BucketTarget.Usa => "USA", _ => "" };
            bool sameGame = Stem(name) == Stem(need) || Stem(Path.GetFileName(Path.GetDirectoryName(image) ?? "")) == Stem(need)
                            || sid.Title.Trim().Equals(Stem(need), StringComparison.OrdinalIgnoreCase);
            if (theirs != "" && theirs != want && sameGame)
                return (null, $"This is the {theirs} release ({product}); this online disc needs the {want} one: {need}.");
            return (null, $"This is another disc ({(product != "" ? product : "no product code")}{(sid.Title.Trim() != "" ? ", " + sid.Title.Trim() : "")}); expected {need}.");
        }
        return (null, $"Not a clean retail dump of this game: expected {need}" +
                      (b?.Track01Crc is uint c ? $" (Track 01: {b.Track01Size:N0} bytes, CRC32 {c:X8}; yours: {size:N0} bytes{(crc is uint mine2 ? $", CRC32 {mine2:X8}" : "")})." : "."));
    }

    static Disc.SystemId? Sid(SourceImage img)
    {
        try
        {
            var t = img.Track1;
            using var f = File.OpenRead(t.File);
            f.Position = t.Offset;
            var b = new byte[2352];
            int n = f.Read(b, 0, b.Length);
            return Disc.SystemIdReader.FromImageStart(b.AsSpan(0, n));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The cue beside `track` that names it as a FILE, else null.</summary>
    public static string? CueOf(string track)
    {
        string dir = Path.GetDirectoryName(track)!, name = Path.GetFileName(track);
        foreach (var cue in Directory.EnumerateFiles(dir).Where(p => p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
        {
            string text;
            try { text = File.ReadAllText(cue, Encoding.Latin1); } catch (IOException) { continue; }
            if (text.Split('\n').Any(l => FileLine().Match(l.TrimEnd('\r')) is { Success: true } m && Path.GetFileName(m.Groups[2].Value).Equals(name, StringComparison.OrdinalIgnoreCase)))
                return cue;
        }
        return null;
    }

    static async Task<byte[]> Download(HttpClient http, string url, CancellationToken token)
    {
        if (!(url.StartsWith(OnlineGames.Base, StringComparison.Ordinal) || url.StartsWith(AetherFeed.Base, StringComparison.Ordinal)) || url.Contains("..", StringComparison.Ordinal))
            throw new OnlinePatchException($"{url} is not in the games list's folder: not downloaded");
        try
        {
            using var resp = await http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) throw new OnlinePatchException($"the patch could not be downloaded ({(int)resp.StatusCode})");
            if (resp.Content.Headers.ContentLength > MaxPatch) throw new OnlinePatchException("the patch is too large");
            using var s = await resp.Content.ReadAsStreamAsync(token).ConfigureAwait(false);
            using var m = new MemoryStream();
            var buf = new byte[81920];
            int n;
            while ((n = await s.ReadAsync(buf, token).ConfigureAwait(false)) > 0)
            {
                m.Write(buf, 0, n);
                if (m.Length > MaxPatch) throw new OnlinePatchException("the patch is too large");
            }
            return m.ToArray();
        }
        catch (HttpRequestException e) { throw new OnlinePatchException($"the patch could not be downloaded ({e.Message})"); }
    }

    /// <summary>The image a match is of: its own, or (an old caller's split track) the cue beside the track.</summary>
    static SourceImage ImageOf(OnlineSourceFound found)
    {
        if (found.Image != null) return found.Image;
        string path = found.Source;
        if (!path.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && !path.EndsWith(".ccd", StringComparison.OrdinalIgnoreCase)
            && !path.EndsWith(".iso", StringComparison.OrdinalIgnoreCase))
            path = CueOf(found.Source) ?? throw new OnlinePatchException($"no cue beside {Path.GetFileName(found.Source)} names it");
        return SourceImage.Open(path) ?? throw new OnlinePatchException($"{Path.GetFileName(path)} does not read as a disc image");
    }

    /// <summary>Gets the patch (GetPatchAsync: bundled, kept, else downloaded), checks it and the source, applies it,
    /// and keeps the patched Track 01 in `tempDir` (never beside the user's image): the disc, ready to be written to the
    /// card (WriteDisc; Save changes stages it). `sources` null: the app's embedded patches, nothing kept.</summary>
    public static async Task<PendingOnlineDisc> PrepareAsync(HttpClient http, OnlineSourceFound found, string tempDir, CancellationToken token = default,
                                                             PatchSources? sources = null)
    {
        var (game, patch, bps) = await GetPatchAsync(http, found.Game, found.Patch, sources ?? PatchSources.Embedded(), token).ConfigureAwait(false);
        var img = ImageOf(found);
        byte[] src;
        try { src = await Task.Run(() => img.ReadTrack1Bytes(token), token).ConfigureAwait(false); }
        catch (IOException e) { throw new OnlinePatchException($"{Path.GetFileName(img.Path)}: {e.Message}"); }
        if (src.LongLength != patch.SourceSize || Bps.Crc(src) != patch.SourceCrc)
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} changed since it was found");
        static string Md5(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(b));
        if (game.Tracks is { Count: > 0 } tr && !string.Equals(Md5(src), tr[0].Md5, StringComparison.OrdinalIgnoreCase))   // R11's feed
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)}: Track 01 is not the retail disc the patch is for ({game.Folder})");
        byte[] target;
        try { target = Bps.Apply(src, bps); } catch (BpsException e) { throw new OnlinePatchException(e.Message); }
        if (game.TargetMd5 is string want && !string.Equals(Md5(target), want, StringComparison.OrdinalIgnoreCase))
            throw new OnlinePatchException($"the patched Track 01 is not the disc the feed lists for {game.Title}: nothing was written");

        // every other track its own file: a split one under its own name, a merged one's cut out under the game's
        var names = new Dictionary<int, string>();
        var others = new List<(ImageTrack Track, string Name)>();
        foreach (var t in img.Tracks.Skip(1))
        {
            if (!t.WholeFile && !t.FileType.Equals("BINARY", StringComparison.OrdinalIgnoreCase))
                throw new OnlinePatchException($"{Path.GetFileName(t.File)} ({t.FileType}) holds several tracks: convert the image to .cue/.bin first");
            string name = t.WholeFile ? Path.GetFileName(t.File) : $"{game.Folder} (Track {t.No:00}).bin";
            if (name.Equals(patch.File, StringComparison.OrdinalIgnoreCase) || names.ContainsValue(name))
                throw new OnlinePatchException($"the image has two tracks called {name}");
            names[t.No] = name;
            others.Add((t, name));
        }
        Directory.CreateDirectory(tempDir);
        string temp = Path.Combine(tempDir, $"{Guid.NewGuid():N}.bin");
        await File.WriteAllBytesAsync(temp, target, token).ConfigureAwait(false);
        string label = found.Label;
        return new PendingOnlineDisc(game, Card.OnlineIndex.Folder + "/" + game.Folder, temp, patch.File, others, img.MadeCue(patch.File, names),
                                     found.Source, label, target.LongLength + others.Sum(o => o.Track.Length));
    }

    /// <summary>Writes a prepared disc into its new folder on the card (never over an existing one); `written` gets each
    /// file and the folder as they are made, for the caller's undo.</summary>
    public static void WriteDisc(Saves.CardFs fs, PendingOnlineDisc d, List<string> written, CancellationToken token = default)
    {
        string folder = "/" + d.To;
        if (!fs.Absent(folder)) throw new OnlinePatchException($"{folder} is already on the card: nothing was written");
        if (SameGameOnCard(fs.Root, d.Game.MatchId) is string other)
            throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        fs.Verify();
        // written whole in a hidden folder beside it, then renamed: a card pulled mid-write leaves no half disc (ONLINE.IDX,
        // ONLINE.MAN and the duplicate check skip hidden folders), and the next make of the game clears the leftover
        string final = fs.Host(folder);
        string parent = Path.GetDirectoryName(final)!, making = Path.Combine(parent, MakingPrefix + Path.GetFileName(final));
        if (Directory.Exists(making)) Directory.Delete(making, recursive: true);
        Directory.CreateDirectory(making);
        var mine = new List<string> { making };
        try
        {
            string t1 = Path.Combine(making, d.Track1Name);
            mine.Add(t1);
            File.Copy(d.Track1Temp, t1);
            foreach (var (t, name) in d.Others)
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                mine.Add(Path.Combine(making, name));
                SourceImage.CopyTrack(t, Path.Combine(making, name), token);
            }
            string cue = Path.Combine(making, d.Game.Folder + ".cue");
            mine.Add(cue);
            File.WriteAllText(cue, d.Cue, Encoding.Latin1);
            fs.Verify();
            Directory.Move(making, final);
        }
        catch
        {
            written.AddRange(mine);                 // the caller's undo removes the hidden folder when the card is still there
            throw;
        }
        written.AddRange(mine.Select(p => p == making ? final : Path.Combine(final, Path.GetFileName(p))));
    }

    /// <summary>The hidden folder a disc is written in before it takes its name (".making-&lt;folder&gt;").</summary>
    public const string MakingPrefix = ".making-";

    /// <summary>The made discs' work folder cleaned: every file in `dir` that no staged disc in `keep` still needs (the
    /// session's, or one an undo or redo can bring back). Returns how many went.</summary>
    public static int SweepWork(string dir, IEnumerable<string> keep)
    {
        if (!Directory.Exists(dir)) return 0;
        var k = keep.Select(Path.GetFullPath).ToHashSet(StringComparer.OrdinalIgnoreCase);
        int n = 0;
        foreach (var f in Directory.EnumerateFiles(dir))
        {
            if (k.Contains(Path.GetFullPath(f))) continue;
            try { File.Delete(f); n++; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
        return n;
    }

    /// <summary>Removes what WriteDisc made (files, then its folder when that leaves it empty).</summary>
    public static void Unwrite(List<string> written)
    {
        foreach (var f in Enumerable.Reverse(written))
            try
            {
                if (File.Exists(f)) File.Delete(f);
                else if (Directory.Exists(f) && !Directory.EnumerateFileSystemEntries(f).Any()) Directory.Delete(f);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The card folder ("AetherOnlineGames/&lt;folder&gt;") of a disc already on the card with this match id, under
    /// any folder name (hidden backup folders left out, as ONLINE.IDX does), or null.</summary>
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

    /// <summary>Gets the patch, checks it and the source, applies it and writes the disc to the card at once.</summary>
    public static async Task<OnlineDiscMade> MakeAsync(HttpClient http, Saves.CardFs fs, OnlineSourceFound found, CancellationToken token = default,
                                                       PatchSources? sources = null)
    {
        string folder = "/" + Card.OnlineIndex.Folder + "/" + found.Game.Folder;
        if (!fs.Absent(folder)) throw new OnlinePatchException($"{folder} is already on the card: nothing was written");
        if (SameGameOnCard(fs.Root, found.Game.MatchId) is string other)
            throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        string temp = Path.Combine(Path.GetTempPath(), "aether-online-" + Guid.NewGuid().ToString("N"));
        var written = new List<string>();
        try
        {
            var d = await PrepareAsync(http, found, temp, token, sources).ConfigureAwait(false);
            await Task.Run(() => WriteDisc(fs, d, written, token), token).ConfigureAwait(false);
            return new OnlineDiscMade(d.Game, folder, folder + "/" + d.Game.Folder + ".cue",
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

/// <summary>A prepared Aether Online disc, staged for Save changes: `To` its card folder (AetherOnlineGames/&lt;game&gt;),
/// the patched Track 01 kept at Track1Temp (the app's own folder), the other tracks read from the user's image.</summary>
public sealed record PendingOnlineDisc(OnlineGame Game, string To, string Track1Temp, string Track1Name,
                                       IReadOnlyList<(ImageTrack Track, string Name)> Others, string Cue, string Source, string Label, long Bytes);
