// Aether Card Manager, GPL-3.0-or-later.
// Makes an online disc from the player's own image: finds the image, patches Track 01, checks it, and writes the disc to the card.
using System.IO.Hashing;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed class OnlinePatchException(string message) : Exception(message);

/// <param name="Folder">The disc's folder on the card, such as "/AetherOnlineGames/Saturn Bomberman (Aether)".</param>
public sealed record OnlineDiscMade(OnlineGame Game, string Folder, string Cue, IReadOnlyList<string> Files);

/// <param name="Source">The player's image: its .cue, .ccd or .iso, or Track 01 itself.</param>
public sealed record OnlineSourceFound(OnlineGame Game, OnlinePatch Patch, string Source, SourceImage? Image = null)
{
    /// <summary>The entry of the list's base discs that this image is.</summary>
    public OnlineBase? Base => Game.Base.FirstOrDefault(b => b.Track01Crc == Patch.SourceCrc) ?? Game.Base.FirstOrDefault();

    /// <summary>What the image was matched as: "TOSEC US" or "TOSEC JP", "Redump", or "your image".</summary>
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

/// <summary>The images found, and a note for each game that has none.</summary>
public sealed record OnlineSurvey(List<OnlineSourceFound> Found, Dictionary<OnlineGame, string> Notes);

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

    /// <summary>The images below `dir` that a patch is for. Only a file of the right size gets its CRC32 taken.</summary>
    public static List<OnlineSourceFound> Find(OnlineGames games, string dir, CancellationToken token = default) => Survey(games, dir, token).Found;

    static string Stem(string name) => Brackets().Replace(Path.GetFileNameWithoutExtension(name), "").Trim().ToUpperInvariant();

    static string RegionName(string r) => r.ToUpperInvariant() switch { "J" => "Japanese", "U" => "US", "E" => "European", _ => r };

    /// <summary>The same, with the reason for each game that has none, when the folder shows it: a .chd, another region or
    /// another version.</summary>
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

        // the games with no image: why, when the folder shows it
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

    /// <summary>Checks an image the player chose against one game; the message says in plain words what is wrong.</summary>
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

    /// <summary>The .cue beside a track that names it, or null.</summary>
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
        var img = ImageOf(found);
        byte[] src;
        try { src = await Task.Run(() => img.ReadTrack1Bytes(token), token).ConfigureAwait(false); }
        catch (IOException e) { throw new OnlinePatchException($"{Path.GetFileName(img.Path)}: {e.Message}"); }
        if (src.LongLength != patch.SourceSize || Bps.Crc(src) != patch.SourceCrc)
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} changed since it was found");
        static string Md5(byte[] b) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(b));
        if (game.Tracks is { Count: > 0 } tr && !string.Equals(Md5(src), tr[0].Md5, StringComparison.OrdinalIgnoreCase))   // an image with the right CRC32 but not the listed md5 is refused
            throw new OnlinePatchException($"{Path.GetFileName(found.Source)} is not the retail disc this game is made from ({game.Folder})");
        byte[] target;
        try { target = Bps.Apply(src, bps); } catch (BpsException e) { throw new OnlinePatchException(e.Message); }
        if (game.TargetMd5 is string want && !string.Equals(Md5(target), want, StringComparison.OrdinalIgnoreCase))
            throw new OnlinePatchException(global::VibeMenuCardManager.Core.About.AppLog.Say($"{game.Title} did not come out right, so nothing was written: check for new games, then try again", $"the patched Track 01 is not the disc the feed lists for {game.Title}: nothing was written"));

        string cardName = OnlineNames.Unique(discName ?? OnlineNames.For(game), taken ?? new HashSet<string>(StringComparer.OrdinalIgnoreCase));
        string track1Name = OnlineNames.TrackFile(cardName, 1);
        // Every other track gets a file of its own, cut out of a merged one. A file that is not raw sectors, such as a
        // .wav, keeps its extension.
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

    /// <summary>Writes a prepared disc into a new folder on the card, never over one. `written` collects what was made, for
    /// the caller's undo.</summary>
    public static string? WriteDisc(Saves.CardFs fs, PendingOnlineDisc d, List<string> written, CancellationToken token = default,
                                   Action<string>? note = null)
    {
        string folder = "/" + d.To;
        bool Replaced(string cardFolder) => d.Replaces != null && string.Equals(cardFolder.Trim('/'), d.Replaces.Trim('/'), StringComparison.OrdinalIgnoreCase);
        if (!fs.Absent(folder) && !Replaced(d.To)) throw new OnlinePatchException($"{folder} is already on the card: nothing was written");
        if (SameGameOnCard(fs.Root, d.Game.MatchId) is string other && !Replaced(other))
            throw new OnlinePatchException($"this game is already on the card in /{other}: nothing was written (remove it first to make it again)");
        fs.Verify();
        // Written in a hidden folder and then renamed, so that a card pulled out halfway holds no half disc. The lists skip
        // hidden folders, and the next write clears what is left.
        string final = fs.Host(folder);
        string parent = Path.GetDirectoryName(final)!, making = Path.Combine(parent, MakingPrefix + Path.GetFileName(final));
        // An old disc an update left aside: delete it only when the card holds a whole disc of the same game in its place,
        // else put it back. When something else has its name, leave it and report it.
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
            // An update copies the old folder's other files, such as BOX.TGA; the old folder stays whole until the save is done.
            if (d.Replaces != null && Directory.Exists(fs.Host("/" + d.Replaces)))
                foreach (var f in NotDisc(fs.Host("/" + d.Replaces)))
                {
                    token.ThrowIfCancellationRequested();
                    string to = Path.Combine(making, Path.GetFileName(f));
                    if (File.Exists(to)) continue;                  // the new disc's own file stays
                    fs.Verify();
                    mine.Add(to);
                    File.Copy(f, to);
                }
            // read back and checked before anything else on the card changes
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
                MoveFolder(old, aside);                 // the old disc stays, hidden, until the whole save is done
                try
                {
                    // Written before the new folder gets its name: after a cut the old disc is then deleted, not put back
                    // beside the new one.
                    File.WriteAllText(Path.Combine(aside, ReplacedMarker), Path.GetFileName(final), new UTF8Encoding(false));
                    MoveFolder(making, final);
                }
                catch { PutBack(aside, old); aside = null; throw; }
            }
            else MoveFolder(making, final);
        }
        catch
        {
            written.AddRange(mine);                 // so that the caller's undo removes the hidden folder too
            throw;
        }
        written.AddRange(mine.Select(p => p == making ? final : Path.Combine(final, Path.GetFileName(p))));
        return aside;
    }

    /// <summary>The files in a disc's folder that are not part of the disc, such as BOX.TGA.</summary>
    static List<string> NotDisc(string dir)
    {
        var disc = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var files = Directory.GetFiles(dir);
        // the .cue.bak and .cue.tmp of a rename are part of the disc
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

    /// <summary>The hidden folder that keeps an updated disc's old version until the save is done.</summary>
    public const string ReplacedPrefix = ".replaced-";

    /// <summary>The file in it that names the new disc's folder; written before that folder has its name.</summary>
    public const string ReplacedMarker = ".aether-replaced-by";

    /// <summary>The folder that file names; null when there is none, or when it is no plain name.</summary>
    static string? MarkedNew(string aside)
    {
        string m = Path.Combine(aside, ReplacedMarker);
        if (!File.Exists(m)) return null;
        string n = File.ReadAllText(m, Encoding.UTF8).Trim();
        return n.Length == 0 || n is "." or ".." || n.IndexOfAny(['/', '\\', ':']) >= 0 ? null : n;
    }

    /// <summary>The folder's only .cue; null when it has none or several.</summary>
    static string? OnlyCue(string dir)
    {
        if (!Directory.Exists(dir)) return null;
        var cues = Directory.GetFiles(dir).Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)).ToList();
        return cues.Count == 1 ? cues[0] : null;
    }

    /// <summary>The product number in the header of the folder's disc, or null.</summary>
    static string? DiscProduct(string dir)
    {
        try
        {
            return OnlyCue(dir) is string cue && Disc.SystemIdReader.ReadImage(cue)?.Product is { Length: > 0 } p ? p : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>True only when the folder surely holds a whole disc of this game: one .cue, every file it names, and the
    /// right product number. False in any doubt, as the old disc is deleted on this answer.</summary>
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

    /// <summary>Renames a folder, trying again for about 6 seconds: Windows refuses while any file in it is open.</summary>
    internal static void MoveFolder(string from, string to)
    {
        for (int wait = 100; ; wait *= 2)
            try { Directory.Move(from, to); return; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException && wait <= 3200 && Directory.Exists(from) && !Directory.Exists(to)) { Thread.Sleep(wait); }
    }

    /// <summary>Moves an old disc back to its place and removes the marker file.</summary>
    public static void PutBack(string aside, string home)
    {
        MoveFolder(aside, home);
        try { File.Delete(Path.Combine(home, ReplacedMarker)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The hidden folder a disc is written in before it gets its name.</summary>
    public const string MakingPrefix = ".making-";

    /// <summary>Deletes the files in the work folder that no disc in `keep` needs; returns how many.</summary>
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

    /// <summary>Removes what WriteDisc made; a folder only when it is then empty.</summary>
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

    /// <summary>The names a new disc's folder must not take. `except` is an updated disc's own folder, whose name the new
    /// one may have.</summary>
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

/// <summary>A made disc that waits for Save changes: Track1Temp is the patched track on this PC, the other tracks come from
/// the player's image, Replaces is the folder of the disc it updates.</summary>
public sealed record PendingOnlineDisc(OnlineGame Game, string To, string Track1Temp, string Track1Name,
                                       IReadOnlyList<(ImageTrack Track, string Name)> Others, string Cue, string Source, string Label, long Bytes,
                                       string? Replaces = null,
                                       ImageTrack? Track1 = null);
