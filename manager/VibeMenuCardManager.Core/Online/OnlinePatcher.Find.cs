// Aether Card Manager, GPL-3.0-or-later.
// OnlinePatcher: finds the player's images that an online disc can be made from, and says why another one cannot.
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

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
            var disc = Base;
            if (Image?.Track1.Iso == true && disc?.Tosec is string tosec)
            {
                string region = tosec.Contains("(JP)", StringComparison.Ordinal) || tosec.Contains("(Japan", StringComparison.Ordinal) ? " JP"
                              : tosec.Contains("(US)", StringComparison.Ordinal) || tosec.Contains("(USA", StringComparison.Ordinal) ? " US"
                              : tosec.Contains("(EU)", StringComparison.Ordinal) || tosec.Contains("(Europe", StringComparison.Ordinal) ? " EU" : "";
                return "TOSEC" + region;
            }
            return disc?.Redump != null ? "Redump" : "your image";
        }
    }
}

/// <summary>The images found, and a note for each game that has none.</summary>
public sealed record OnlineSurvey(List<OnlineSourceFound> Found, Dictionary<OnlineGame, string> Notes);

public static partial class OnlinePatcher
{
    [GeneratedRegex("^(\\s*FILE\\s+)\"([^\"]+)\"(.*)$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex FileLine();

    [GeneratedRegex("\\s*[\\(\\[][^\\)\\]]*[\\)\\]]")]
    private static partial Regex Brackets();

    /// <summary>The images below `dir` that a patch is for. Only a file of the right size gets its CRC32 taken.</summary>
    public static List<OnlineSourceFound> Find(OnlineGames games, string dir, CancellationToken token = default) => Survey(games, dir, token).Found;

    /// <summary>The same, with the reason for each game that has none, when the folder shows it: a .chd, another region or
    /// another version.</summary>
    public static OnlineSurvey Survey(OnlineGames games, string dir, CancellationToken token = default)
    {
        var wanted = games.Games.SelectMany(g => g.Patches.Select(p => (Game: g, Patch: p))).ToList();
        if (wanted.Count == 0 || !Directory.Exists(dir)) return new OnlineSurvey([], []);
        var opts = new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true };
        var files = Directory.EnumerateFiles(dir, "*", opts).ToList();
        var images = OpenImages(files, token);
        var found = MatchImages(wanted, images, token);
        var chds = files.Where(f => HasExtension(f, ".chd")).ToList();
        var headers = images.Select(i => (Img: i, Sid: Sid(i))).ToList();
        var notes = new Dictionary<OnlineGame, string>();
        foreach (var game in wanted.Select(w => w.Game).Distinct().Where(g => !found.Any(f => f.Game == g)))
            if (WhyNotFound(game, headers, chds) is string why) notes[game] = why;
        return new OnlineSurvey(found, notes);
    }

    static bool HasExtension(string file, string extension) => file.EndsWith(extension, StringComparison.OrdinalIgnoreCase);

    /// <summary>The disc images among these files: every .cue and .ccd, and each .iso that none of them names.</summary>
    static List<SourceImage> OpenImages(List<string> files, CancellationToken token)
    {
        var images = new List<SourceImage>();
        var named = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var f in files.Where(f => HasExtension(f, ".cue") || HasExtension(f, ".ccd")))
        {
            token.ThrowIfCancellationRequested();
            if (SourceImage.Open(f) is not { } image) continue;
            images.Add(image);
            foreach (var t in image.Tracks) named.Add(t.File);
        }
        foreach (var f in files.Where(f => HasExtension(f, ".iso") && !named.Contains(f)))
            if (SourceImage.Open(f) is { } image) images.Add(image);
        return images;
    }

    static List<OnlineSourceFound> MatchImages(List<(OnlineGame Game, OnlinePatch Patch)> wanted, List<SourceImage> images, CancellationToken token)
    {
        var found = new List<OnlineSourceFound>();
        var sizes = wanted.Select(w => w.Patch.SourceSize).ToHashSet();
        foreach (var image in images)
        {
            token.ThrowIfCancellationRequested();
            if (!sizes.Contains(image.Track1.RawLength)) continue;
            uint crc;
            try { crc = image.Track1Crc(token); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
            foreach (var w in wanted.Where(w => w.Patch.SourceSize == image.Track1.RawLength && w.Patch.SourceCrc == crc))
                if (!found.Any(x => x.Patch == w.Patch)) found.Add(new OnlineSourceFound(w.Game, w.Patch, image.Path, image));
        }
        return found;
    }

    /// <summary>Why the folder has no image for this game, when it shows it; else null.</summary>
    static string? WhyNotFound(OnlineGame game, List<(SourceImage Img, Disc.SystemId? Sid)> headers, List<string> chds)
    {
        var bases = game.Base.ToList();
        string need = bases.FirstOrDefault()?.Redump is string r ? r : string.Join(" or ", bases.Select(b => $"{b.Product} {b.Region}".Trim()));
        var sameCode = headers.FirstOrDefault(x => x.Sid != null && bases.Any(b => b.Product == x.Sid.Product.Trim()));
        var stems = bases.Select(b => b.Redump ?? "").Where(s => s != "").Select(Stem).ToHashSet();
        var sameName = headers.FirstOrDefault(x => stems.Contains(Stem(x.Img.Path)) && (x.Sid == null || !bases.Any(b => b.Product == x.Sid.Product.Trim())));
        if (sameCode.Img != null)
            return $"Your {Path.GetFileName(sameCode.Img.Path)} is this game ({sameCode.Sid!.Product.Trim()}) but another dump or revision: it needs {need}";
        if (sameName.Img != null)
        {
            string theirs = sameName.Sid != null ? $" ({sameName.Sid.Product.Trim()}{(sameName.Sid.Area.Trim() != "" ? ", area " + sameName.Sid.Area.Trim() : "")})" : "";
            string region = bases.FirstOrDefault()?.Region is string br && br != "" ? RegionName(br) + " " : "";
            return $"Your {Path.GetFileName(sameName.Img.Path)}{theirs} is another region's release: this online disc is made from the {region}one only ({need})";
        }
        if ((chds.FirstOrDefault(c => stems.Contains(Stem(c))) ?? chds.FirstOrDefault()) is string chd)
            return $"CHD images cannot be patched: convert {(stems.Contains(Stem(chd)) ? Path.GetFileName(chd) : "your .chd")} to .cue/.bin first " +
                   $"(File > Convert disc images); it needs {need}";
        return null;
    }

    static string Stem(string name) => Brackets().Replace(Path.GetFileNameWithoutExtension(name), "").Trim().ToUpperInvariant();

    static string RegionName(string r) => r.ToUpperInvariant() switch { "J" => "Japanese", "U" => "US", "E" => "European", _ => r };

    /// <summary>Checks an image the player chose against one game; the message says in plain words what is wrong.</summary>
    public static (OnlineSourceFound? Found, string Message) Check(OnlineGame game, string image, CancellationToken token = default)
    {
        var retail = game.Base.FirstOrDefault();
        string need = retail?.Redump ?? (retail != null ? $"{retail.Product} {retail.Region}".Trim() : "the retail disc");
        string name = Path.GetFileName(image);
        if (game.Patches.Count == 0) return (null, "This game's patch is not published yet (coming soon).");
        if (image.EndsWith(".chd", StringComparison.OrdinalIgnoreCase))
            return (null, $"{name} is a CHD image, which cannot be patched: convert it to .cue/.bin first (File > Convert disc images). Expected: {need}.");
        if (SourceImage.Open(image) is not { } opened)
            return (null, $"{name} is not a Saturn disc image this can read: choose its .cue, .iso or .ccd, with all its files beside it.");
        long size = opened.Track1.RawLength;
        uint? crc = null;
        foreach (var patch in game.Patches.Where(patch => patch.SourceSize == size))
        {
            crc ??= opened.Track1Crc(token);
            if (crc == patch.SourceCrc)
            {
                var found = new OnlineSourceFound(game, patch, image, opened);
                string what = found.Image!.Track1.Iso && found.Base?.Tosec is string ts ? ts : found.Base?.Redump ?? need;
                return (found, $"Matches {what} - {found.Label}");
            }
        }
        var header = Sid(opened);
        string product = header?.Product.Trim() ?? "";
        if (retail != null && header != null && !game.Base.Any(x => x.Product == product))
        {
            var mine = Card.OnlineBuckets.Region(header);
            string want = retail.Region.ToUpperInvariant() == "J" ? "Japanese" : retail.Region.ToUpperInvariant() == "U" ? "USA" : retail.Region;
            string theirs = mine switch { Card.BucketTarget.Japan => "Japanese", Card.BucketTarget.Usa => "USA", _ => "" };
            bool sameGame = Stem(name) == Stem(need) || Stem(Path.GetFileName(Path.GetDirectoryName(image) ?? "")) == Stem(need)
                            || header.Title.Trim().Equals(Stem(need), StringComparison.OrdinalIgnoreCase);
            if (theirs != "" && theirs != want && sameGame)
                return (null, $"This is the {theirs} release ({product}); this online disc needs the {want} one: {need}.");
            return (null, $"This is another disc ({(product != "" ? product : "no product code")}{(header.Title.Trim() != "" ? ", " + header.Title.Trim() : "")}); expected {need}.");
        }
        return (null, $"Not a clean retail dump of this game: expected {need}" +
                      (global::VibeMenuCardManager.Core.About.AppLog.Say(".", retail?.Track01Crc is uint c ? $" (Track 01: {retail.Track01Size:N0} bytes, CRC32 {c:X8}; yours: {size:N0} bytes{(crc is uint mine2 ? $", CRC32 {mine2:X8}" : "")})." : ".")));
    }

    static Disc.SystemId? Sid(SourceImage image)
    {
        try
        {
            var track = image.Track1;
            using var f = File.OpenRead(track.File);
            f.Position = track.Offset;
            var start = new byte[2352];
            int n = f.Read(start, 0, start.Length);
            return Disc.SystemIdReader.FromImageStart(start.AsSpan(0, n));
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
}
