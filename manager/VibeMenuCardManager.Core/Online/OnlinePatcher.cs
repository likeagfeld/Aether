// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online disc made from the user's own image: for a feed game (AetherFeed), an image in the user's folder whose
// Track 01 has the patch's source size and CRC32 is the source (SourceImage: split or merged .cue/.bin, CloneCD .ccd/.img,
// a TOSEC .iso rebuilt as raw Mode 1 sectors); the patch (the one kept from an earlier download, else the feed's .bps,
// never anything else, never a game image; used only when its sha256 is the feed's and its own CRC32, source and target
// agree) is applied, the source's and the result's checksums checked, and the disc written to the card's
// AetherOnlineGames/<name>/ split as Redump's, <name> the game's (OnlineNames: the feed's display_name, " (2)" when another
// folder on the card has it): "<name> (Track 01).bin" the patched Track 01, every other track its own "<name> (Track NN)"
// file (a split one copied, a merged one's cut out), and <name>.cue naming them. The user's files are only read.
// Nothing is written over: a folder (or the same game under another folder) already on the card is refused; the disc is
// written in a hidden folder and named only once whole. ONLINE.IDX is the caller's to refresh after. A game the folder
// has no match for gets a note: a .chd (convert it first) or the other region's release of the game.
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

/// <summary>Where a feed game's patch is kept (FeedDir, by its sha256; null: not kept, fetched each time).</summary>
public sealed record PatchSources(string? FeedDir)
{
    /// <summary>R11's feed (AetherFeed): the kept patch, else the feed's, sha256-checked and kept.</summary>
    public static PatchSources Feed(string? dir) => new(dir);
}

public static partial class OnlinePatcher
{
    /// <summary>Null when `bps` is the patch the list describes (its own CRC32, patch_crc32, source and target), else why not.</summary>
    public static string? Verify(byte[] bps, OnlinePatch patch)
    {
        BpsHeader h;
        try { h = Bps.Header(bps); } catch (BpsException e) { return e.Message; }
        if (h.PatchCrc != patch.PatchCrc) return global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch is damaged: check for new games, then try again", $"the patch's CRC32 is {h.PatchCrc:X8}, the games list says {patch.PatchCrc:X8}");
        if (h.SourceCrc != patch.SourceCrc || h.SourceSize != patch.SourceSize || h.TargetCrc != patch.TargetCrc || h.TargetSize != patch.TargetSize)
            return "the patch is not the one the games list describes";
        return null;
    }

    /// <summary>The patch for a feed game, verified: the kept one, else the feed's (FeedPatchAsync); a game with no feed
    /// patch is refused.</summary>
    public static async Task<(OnlineGame Game, OnlinePatch Patch, byte[] Bps)> GetPatchAsync(HttpClient http, OnlineGame game, OnlinePatch patch,
                                                                                            PatchSources src, CancellationToken token = default)
    {
        if (game.PatchSha256 is not string sha) throw new OnlinePatchException("this game's patch is not published yet");
        return (game, patch, await FeedPatchAsync(http, game, patch, sha, src.FeedDir, token).ConfigureAwait(false));
    }

    /// <summary>A feed game's patch: the kept one (its sha256 the file name), else the feed's, verified (sha256, then
    /// the CRCs) and kept.</summary>
    static async Task<byte[]> FeedPatchAsync(HttpClient http, OnlineGame game, OnlinePatch patch, string sha, string? dir, CancellationToken token)
    {
        if (dir != null && AetherFeed.KeptPatch(dir, game) is { } k && Verify(k, patch) == null) return k;
        if (!AetherFeed.InFeed(patch.Url))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch could not be downloaded", $"{patch.Url} is not in the feed's folder: not downloaded"));
        byte[] got = await Download(http, patch.Url, token).ConfigureAwait(false);
        if (AetherFeed.Sha(got) != sha) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say("the downloaded patch is damaged: try again", "the downloaded patch's sha256 is not the feed's: it was not used"));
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
            return (null, $"{name} is not a Saturn disc image this can read: choose its .cue, .iso or .ccd, with all its files beside it.");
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
                      (global::VibeMenuCardManager.Core.About.AppLog.Say(".", b?.Track01Crc is uint c ? $" (Track 01: {b.Track01Size:N0} bytes, CRC32 {c:X8}; yours: {size:N0} bytes{(crc is uint mine2 ? $", CRC32 {mine2:X8}" : "")})." : ".")));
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
        if (!AetherFeed.InFeed(url))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch could not be downloaded", $"{url} is not in the games list's folder: not downloaded"));
        try
        {
            using var resp = await http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the patch could not be downloaded: check your internet connection and try again", $"the patch could not be downloaded ({(int)resp.StatusCode})"));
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
    /// card (WriteDisc; Save changes stages it). `sources` null: the app's embedded patches, nothing kept. `discName`: the
    /// disc's name instead of the game's (an update of a disc in a PC folder keeps its folder's name).</summary>
    public static async Task<PendingOnlineDisc> PrepareAsync(HttpClient http, OnlineSourceFound found, string tempDir, CancellationToken token = default,
                                                             PatchSources? sources = null, ISet<string>? taken = null, string? discName = null)
    {
        var (game, patch, bps) = await GetPatchAsync(http, found.Game, found.Patch, sources ?? PatchSources.Feed(null), token).ConfigureAwait(false);
        var img = ImageOf(found);
        byte[] src;
        try { src = await Task.Run(() => img.ReadTrack1Bytes(token), token).ConfigureAwait(false); }
        catch (IOException e) { throw new OnlinePatchException($"{Path.GetFileName(img.Path)}: {e.Message}"); }
        if (src.LongLength != patch.SourceSize || Bps.Crc(src) != patch.SourceCrc)
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} changed since it was found");
        static string Md5(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(b));
        if (game.Tracks is { Count: > 0 } tr && !string.Equals(Md5(src), tr[0].Md5, StringComparison.OrdinalIgnoreCase))   // R11's feed
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} is not the retail disc this game is made from ({game.Folder})");
        byte[] target;
        try { target = Bps.Apply(src, bps); } catch (BpsException e) { throw new OnlinePatchException(e.Message); }
        if (game.TargetMd5 is string want && !string.Equals(Md5(target), want, StringComparison.OrdinalIgnoreCase))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"{game.Title} did not come out right, so nothing was written: check for new games, then try again", $"the patched Track 01 is not the disc the feed lists for {game.Title}: nothing was written"));

        // the card's name for the game (OnlineNames: the feed's display_name), unique among the card's folders (`taken`)
        string cardName = OnlineNames.Unique(discName ?? OnlineNames.For(game), taken ?? new HashSet<string>(StringComparer.OrdinalIgnoreCase));
        string track1Name = OnlineNames.TrackFile(cardName, 1);
        // every other track its own file, "<name> (Track NN)": a split one copied, a merged one's cut out; a whole file
        // that is not BINARY (a TOSEC .wav) keeps its own extension, as its cue type says
        var names = new Dictionary<int, string>();
        var others = new List<(ImageTrack Track, string Name)>();
        foreach (var t in img.Tracks.Skip(1))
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
        await File.WriteAllBytesAsync(temp, target, token).ConfigureAwait(false);
        string label = found.Label;
        return new PendingOnlineDisc(game, Card.OnlineIndex.Folder + "/" + cardName, temp, track1Name, others, img.MadeCue(track1Name, names),
                                     found.Source, label, target.LongLength + others.Sum(o => o.Track.Length), Track1: img.Track1);
    }

    /// <summary>Writes a prepared disc into its new folder on the card (never over an existing one); `written` gets each
    /// file and the folder as they are made, for the caller's undo.</summary>
    public static string? WriteDisc(Saves.CardFs fs, PendingOnlineDisc d, List<string> written, CancellationToken token = default,
                                   Action<string>? note = null)
    {
        string folder = "/" + d.To;
        bool Replaced(string cardFolder) => d.Replaces != null && string.Equals(cardFolder.Trim('/'), d.Replaces.Trim('/'), StringComparison.OrdinalIgnoreCase);
        if (!fs.Absent(folder) && !Replaced(d.To)) throw new OnlinePatchException($"{folder} is already on the card: nothing was written");
        if (SameGameOnCard(fs.Root, d.Game.MatchId) is string other && !Replaced(other))
            throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        fs.Verify();
        // written whole in a hidden folder beside it, then renamed: a card pulled mid-write leaves no half disc (ONLINE.IDX,
        // ONLINE.MAN and the duplicate check skip hidden folders), and the next make of the game clears the leftover
        string final = fs.Host(folder);
        string parent = Path.GetDirectoryName(final)!, making = Path.Combine(parent, MakingPrefix + Path.GetFileName(final));
        // an update's old disc left aside: dropped only when the folder that holds the game instead (its own name back in
        // place, else the new folder its marker names) holds a complete disc of the same game (CompleteDiscOf); its own
        // name taken by anything else: left where it is and reported (never deleted, never moved over); else put back
        // (a power cut between the two moves, or a marked new folder that is not the game's whole disc)
        foreach (var left in Directory.Exists(parent) ? Directory.EnumerateDirectories(parent, ReplacedPrefix + "*").ToList() : [])
            try
            {
                string home = Path.Combine(parent, Path.GetFileName(left)[ReplacedPrefix.Length..]);
                string? product = DiscProduct(left);
                if (Directory.Exists(home))
                {
                    if (CompleteDiscOf(home, product)) Directory.Delete(left, recursive: true);
                    else note?.Invoke($"{Path.GetFileName(left)} kept: {Path.GetFileName(home)} is on the card but is not its complete disc " +
                                      "(remove one of them by hand)");
                }
                else if (MarkedNew(left) is string n && CompleteDiscOf(Path.Combine(parent, n), product))
                    Directory.Delete(left, recursive: true);
                else PutBack(left, home);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        if (Directory.Exists(making)) Directory.Delete(making, recursive: true);
        Directory.CreateDirectory(making);
        var mine = new List<string> { making };
        string? aside = null;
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
            string cue = Path.Combine(making, Path.GetFileName(d.To) + ".cue");
            mine.Add(cue);
            File.WriteAllText(cue, d.Cue, Encoding.Latin1);
            // an update: the old folder's BOX.TGA and any other file that is not its disc come along, copied (the old
            // folder itself is only set aside below, as it was)
            if (d.Replaces != null && Directory.Exists(fs.Host("/" + d.Replaces)))
                foreach (var f in NotDisc(fs.Host("/" + d.Replaces)))
                {
                    token.ThrowIfCancellationRequested();
                    string to = Path.Combine(making, Path.GetFileName(f));
                    if (File.Exists(to)) continue;                  // the new disc's own file of that name stays
                    fs.Verify();
                    mine.Add(to);
                    File.Copy(f, to);
                }
            // verified before anything on the card changes: the written Track 01 is the feed's (its md5), read back
            if (d.Game.TargetMd5 is string want)
            {
                string got;
                using (var f = File.OpenRead(t1)) got = Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(f));
                if (!string.Equals(got, want, StringComparison.OrdinalIgnoreCase))
                    throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new disc did not copy to the card correctly: nothing on the card was replaced", $"the new disc's Track 01 did not verify (md5 {got}, not {want}): nothing on the card was replaced"));
            }
            fs.Verify();
            if (d.Replaces != null && Directory.Exists(fs.Host("/" + d.Replaces)))
            {
                string old = fs.Host("/" + d.Replaces);
                aside = Path.Combine(Path.GetDirectoryName(old)!, ReplacedPrefix + Path.GetFileName(old));
                MoveFolder(old, aside);                 // the old disc kept, hidden, until the whole save succeeds
                try
                {
                    // the new folder's name, in the hidden one: a cut after the new folder takes it drops the old disc
                    // (as the save would), never puts it back beside the new one
                    File.WriteAllText(Path.Combine(aside, ReplacedMarker), Path.GetFileName(final), new UTF8Encoding(false));
                    MoveFolder(making, final);
                }
                catch { PutBack(aside, old); aside = null; throw; }
            }
            else MoveFolder(making, final);
        }
        catch
        {
            written.AddRange(mine);                 // the caller's undo removes the hidden folder when the card is still there
            throw;
        }
        written.AddRange(mine.Select(p => p == making ? final : Path.Combine(final, Path.GetFileName(p))));
        return aside;
    }

    /// <summary>The files in a disc's folder that are not its disc (BOX.TGA, notes, ...): every file but its .cue files
    /// and the files they name.</summary>
    static List<string> NotDisc(string dir)
    {
        var disc = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var files = Directory.GetFiles(dir);
        // a renamed disc's old .cue set aside (.cue.bak) and a new .cue never moved in (.cue.tmp) are its disc too
        disc.UnionWith(files.Select(f => Path.GetFileName(f)).Where(n => n.EndsWith(".cue.bak", StringComparison.OrdinalIgnoreCase) ||
                                                                         n.EndsWith(".cue.tmp", StringComparison.OrdinalIgnoreCase) ||
                                                                         n.Equals(ReplacedMarker, StringComparison.OrdinalIgnoreCase)));
        foreach (var cue in files.Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)))
        {
            disc.Add(Path.GetFileName(cue));
            foreach (var l in File.ReadAllText(cue, Encoding.Latin1).Split('\n'))
                if (FileLine().Match(l.TrimEnd('\r')) is { Success: true } m) disc.Add(Path.GetFileName(m.Groups[2].Value));
        }
        return [.. files.Where(f => !disc.Contains(Path.GetFileName(f)))];
    }

    /// <summary>The hidden folder an update keeps the old disc in until the save is done (".replaced-&lt;folder&gt;").</summary>
    public const string ReplacedPrefix = ".replaced-";

    /// <summary>The file in a ".replaced-" folder naming the new disc's folder (written before that folder takes its name).</summary>
    public const string ReplacedMarker = ".aether-replaced-by";

    /// <summary>The folder name a ".replaced-" folder's marker gives (null: none, or not a plain folder name).</summary>
    static string? MarkedNew(string aside)
    {
        string m = Path.Combine(aside, ReplacedMarker);
        if (!File.Exists(m)) return null;
        string n = File.ReadAllText(m, Encoding.UTF8).Trim();
        return n.Length == 0 || n is "." or ".." || n.IndexOfAny(['/', '\\', ':']) >= 0 ? null : n;
    }

    /// <summary>The single .cue in `dir` (null: none, or more than one).</summary>
    static string? OnlyCue(string dir)
    {
        if (!Directory.Exists(dir)) return null;
        var cues = Directory.GetFiles(dir).Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)).ToList();
        return cues.Count == 1 ? cues[0] : null;
    }

    /// <summary>The product number in the IP of the Track 01 of `dir`'s single .cue (null: unreadable).</summary>
    static string? DiscProduct(string dir)
    {
        try
        {
            return OnlyCue(dir) is string cue && Disc.SystemIdReader.ReadImage(cue)?.Product is { Length: > 0 } p ? p : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>`dir` holds a complete disc of the game whose product number is `product`: exactly one .cue, which reads;
    /// every file it names there and not empty (a BINARY one a whole number of 2352-byte sectors); its Track 01's
    /// product number `product`. False in any doubt (a null product included).</summary>
    static bool CompleteDiscOf(string dir, string? product)
    {
        if (product == null || OnlyCue(dir) is not string cue || SourceImage.Open(cue) is not { } img) return false;
        try
        {
            foreach (var f in Disc.SystemIdReader.CueFiles(File.ReadAllText(cue, Encoding.Latin1)))
                if (!File.Exists(Path.Combine(dir, f)) || new FileInfo(Path.Combine(dir, f)).Length == 0) return false;
            foreach (var t in img.Tracks)
            {
                long size = new FileInfo(t.File).Length;
                if (t.Length <= 0 || size <= 0) return false;
                if (t.FileType.Equals("BINARY", StringComparison.OrdinalIgnoreCase) && !t.Iso && size % 2352 != 0) return false;
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
        return string.Equals(DiscProduct(dir), product, StringComparison.Ordinal);
    }

    /// <summary>One folder rename, tried again for about 6 s: Windows refuses it while any file inside is open, by this
    /// app or another. The last refusal is thrown.</summary>
    internal static void MoveFolder(string from, string to)
    {
        for (int wait = 100; ; wait *= 2)
            try { Directory.Move(from, to); return; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException && wait <= 3200 && Directory.Exists(from) && !Directory.Exists(to)) { Thread.Sleep(wait); }
    }

    /// <summary>An update's old disc moved back from its ".replaced-" folder to `home`, its marker removed.</summary>
    public static void PutBack(string aside, string home)
    {
        MoveFolder(aside, home);
        try { File.Delete(Path.Combine(home, ReplacedMarker)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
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

    /// <summary>The names of the card's AetherOnlineGames folders (hidden ones, ".making-", ".replaced-", backups, left
    /// out), case-insensitive as FAT is: what a new disc's name must not take (OnlineNames.Unique). `except`: an update's
    /// old folder ("AetherOnlineGames/&lt;folder&gt;"), which the new disc may take (it is set aside first).</summary>
    public static ISet<string> CardNames(string root, string? except = null)
    {
        var o = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        string online = Path.Combine(root, Card.OnlineIndex.Folder);
        try
        {
            if (Directory.Exists(online))
                foreach (var d in Directory.EnumerateFileSystemEntries(online))
                    if (Path.GetFileName(d) is { Length: > 0 } n && n[0] != '.') o.Add(n);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        if (except != null) o.Remove(except.TrimEnd('/')[(except.TrimEnd('/').LastIndexOf('/') + 1)..]);
        return o;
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
                                                       PatchSources? sources = null, Action<string>? note = null)
    {
        if (SameGameOnCard(fs.Root, found.Game.MatchId) is string other)
            throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        string temp = Path.Combine(Path.GetTempPath(), "aether-online-" + Guid.NewGuid().ToString("N"));
        var written = new List<string>();
        try
        {
            var d = await PrepareAsync(http, found, temp, token, sources, CardNames(fs.Root)).ConfigureAwait(false);
            await Task.Run(() => WriteDisc(fs, d, written, token, note), token).ConfigureAwait(false);
            string folder = "/" + d.To;
            return new OnlineDiscMade(d.Game, folder, folder + "/" + Path.GetFileName(d.To) + ".cue",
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
                                       IReadOnlyList<(ImageTrack Track, string Name)> Others, string Cue, string Source, string Label, long Bytes,
                                       string? Replaces = null,    /* an update: the card folder of the disc it replaces */
                                       ImageTrack? Track1 = null); /* the user's Track 01 (its cue lines: a single-.bin cue's first track) */
