// Aether Card Manager, GPL-3.0-or-later.
// Cover export and import. Export writes each game's cover as it is on the card -- its own BOX.TGA at full size, else
// its ART.PAK hero (the size the menu shows) -- to PNG files in a folder on the PC, named "<name> [<code>].png", never
// over an existing file. Import matches a folder of images to the card's games by file name: a "[<code>]" in the
// name, else the whole name equal to a game's product code, its database key, its shown name, its file name or its
// folder's name (case and spacing aside). Matched images go through the same pipeline as Change cover (a staged
// BOX.TGA for a game in a folder of its own, written at Save changes); a game sharing its folder is reported, never
// given a shared BOX.TGA.
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Art;

public sealed record ExportResult(List<string> Written, List<string> NoCover);

public sealed record ImportMatch(string File, List<GameRow> Rows, string How);

public sealed record ImportPlan(List<ImportMatch> Matches, List<string> Unmatched, List<(string File, GameRow Row)> SharedFolder);

public static partial class ArtTransfer
{
    public static readonly string[] ImageExts = [".png", ".jpg", ".jpeg", ".tga", ".bmp", ".gif", ".webp"];

    [GeneratedRegex(@"\[([A-Za-z0-9_.\- ]{1,16})\]")] private static partial Regex CodeTag();

    static string Norm(string s) => string.Join(' ', s.ToUpperInvariant().Split([' ', '_', '\t'], StringSplitOptions.RemoveEmptyEntries));

    /// <summary>A file name Windows, macOS and Linux all accept.</summary>
    public static string SafeName(string s)
    {
        var bad = Path.GetInvalidFileNameChars().Concat(['<', '>', ':', '"', '/', '\\', '|', '?', '*']).ToHashSet();
        string o = new string([.. s.Where(c => c >= ' ' && !bad.Contains(c))]).Trim().TrimEnd('.');
        return o == "" ? "cover" : o.Length > 120 ? o[..120] : o;
    }

    /// <summary>The cover the card has for a game: its own folder's BOX.TGA, else its ART.PAK entry; null for none.</summary>
    public static RgbaImage? CardCover(CardLoad load, GameRow row)
    {
        if (row.HasBox)
        {
            string box = Path.Combine(load.Root, (row.Folder == "" ? "" : row.Folder.Replace('/', Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar) + "BOX.TGA");
            try { if (File.Exists(box)) return RgbaImage.Decode(File.ReadAllBytes(box)); }
            catch (Exception e) when (e is IOException or Formats.FormatException or System.FormatException) { }
        }
        return CoverLookup.FromArtPak(load.ArtData, row.Key, row.Disc);
    }

    /// <summary>Every game's cover into outDir as PNG ("&lt;name&gt; [&lt;code&gt;].png"); a name taken gets " (2)", " (3)"...</summary>
    public static ExportResult Export(CardLoad load, string outDir, IReadOnlyDictionary<string, GameRecord> db, ProgressMeter? meter = null,
                                      CancellationToken token = default)
    {
        Directory.CreateDirectory(outDir);
        var rows = load.Rows.Where(r => !r.Removed).ToList();
        var written = new List<string>();
        var none = new List<string>();
        meter?.Step("Exporting covers", rows.Count);
        foreach (var r in rows)
        {
            token.ThrowIfCancellationRequested();
            meter?.Item(r.Path);
            var img = CardCover(load, r);
            if (img == null) { none.Add(r.Path); meter?.Done(r.Path); continue; }
            string code = r.Code;
            string stem = SafeName(r.DisplayTitle(db, load.UserEdits) + (code != "" ? $" [{code}]" : ""));
            string path = Path.Combine(outDir, stem + ".png");
            for (int k = 2; File.Exists(path); k++) path = Path.Combine(outDir, $"{stem} ({k}).png");
            using (var f = new FileStream(path, FileMode.CreateNew, FileAccess.Write))     // never over a file
                f.Write(CoverEncoder.EncodePng(img));
            written.Add(path);
            meter?.Done(Path.GetFileName(path));
        }
        return new ExportResult(written, none);
    }

    /// <summary>Which image of inDir goes to which game.</summary>
    public static ImportPlan Plan(CardLoad load, string inDir, IReadOnlyDictionary<string, GameRecord> db)
    {
        var rows = load.Rows.Where(r => !r.Removed).ToList();
        var matches = new List<ImportMatch>();
        var unmatched = new List<string>();
        var shared = new List<(string, GameRow)>();
        var files = Directory.EnumerateFiles(inDir).Where(f => ImageExts.Contains(Path.GetExtension(f).ToLowerInvariant()))
                             .Order(StringComparer.OrdinalIgnoreCase).ToList();
        var taken = new HashSet<GameRow>();
        foreach (var f in files)
        {
            string stem = Path.GetFileNameWithoutExtension(f);
            List<GameRow> hit = [];
            string how = "";
            if (CodeTag().Match(stem) is { Success: true } m && Norm(m.Groups[1].Value) is { Length: > 0 } code)
            {
                hit = [.. rows.Where(r => r.Code != "" && Norm(r.Code) == code || r.Key != "" && Norm(r.Key) == code)];
                how = "code " + m.Groups[1].Value;
            }
            if (hit.Count == 0)
            {
                string n = Norm(stem);
                if (n == "") { unmatched.Add(f); continue; }             // a name of only spaces or '_' names no game
                hit = [.. rows.Where(r => r.Code != "" && Norm(r.Code) == n || r.Key != "" && Norm(r.Key) == n)];
                how = "code";
                if (hit.Count == 0)
                {
                    hit = [.. rows.Where(r => Norm(r.DisplayTitle(db, load.UserEdits)) == n || Norm(Path.GetFileNameWithoutExtension(r.FileName)) == n
                                              || r.Folder != "" && Norm(r.Folder[(r.Folder.LastIndexOf('/') + 1)..]) == n)];
                    how = "name";
                }
            }
            hit = [.. hit.Where(r => !taken.Contains(r))];
            if (hit.Count == 0) { unmatched.Add(f); continue; }
            foreach (var r in hit.Where(r => !r.OwnFolder)) shared.Add((f, r));
            var own = hit.Where(r => r.OwnFolder).ToList();
            if (own.Count == 0) continue;
            foreach (var r in own) taken.Add(r);
            matches.Add(new ImportMatch(f, own, how));
        }
        return new ImportPlan(matches, unmatched, shared);
    }
}
