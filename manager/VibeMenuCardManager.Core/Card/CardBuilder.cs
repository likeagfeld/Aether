// Aether Card Manager, GPL-3.0-or-later.
// Builds a card's LIBRARY.IDX, GAMES.DB and ART.PAK from its discs. Must give the same bytes as tools/omsat/cardbuild.py,
// but for the Japanese titles' bitmaps (TitleRenderer).
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

public sealed record BuildOptions(
    byte[] GamesDb, IReadOnlyDictionary<string, string> JpTitles, string? CoversZip = null, string? FontPath = null,
    RemoteArt? Remote = null, IReadOnlyDictionary<string, string>? FolderArt = null, IReadOnlyDictionary<string, string>? ArtPrefer = null,
    bool Compat = true, string? LoaderCompatJson = null, string? ControllerCompatJson = null, string? SaveToolsJson = null,
    string? FolderArtBase = null,    // where a relative FolderArt path starts; null means the current directory
    IReadOnlyDictionary<string, string>? ForcedKeys = null,
    CoverPackData? CoverPack = null,  // the cover for a matched game that has none on the card
    IReadOnlyList<DiscSetEdit>? DiscSets = null,  // the player's own disc sets, merged into the detected ones
    Online.OnlineGames? OnlineGames = null)        // gives the base discs' Redump names
{
    /// <summary>Tests: the height of a Japanese title's bitmap, 16 on every card.</summary>
    internal int JpHeight { get; init; } = TitleRenderer.Height;
}

public sealed record BuildResult(byte[] LibraryIdx, byte[] GamesDb, byte[] ArtPak, string ManifestCsv, JsonObject Report);

public static class CardBuilder
{
    public static readonly string[] FolderArtNames = ["FOLDER.PNG", "FOLDER.JPG", "FOLDER.TGA"];
    public static readonly string[] ArtPreferSources = ["zip", "boxtga", "retrohead", "libretro"];

    sealed class Entry(string key, int disc, uint row)
    {
        public string Key = key;
        public int Disc = disc;
        public uint Row = row;
        public RgbaImage? Hero;
        public ArtJpTitle? Jp;
    }

    sealed record Hit(RgbaImage Img, int Disc, string Cov, string Source, string Src);

    static RgbaImage? TryImage(string path)
    {
        try { return RgbaImage.Decode(File.ReadAllBytes(path)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.FormatException) { return null; }
    }

    /// <summary>A title for comparing: small letters, single spaces, no other signs, and no leading "the".</summary>
    static string TNorm(string t)
    {
        var w = new string([.. t.ToLowerInvariant().Select(c => char.IsLetterOrDigit(c) ? c : ' ')]).Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return string.Join(' ', w.Length > 0 && w[0] == "the" ? w[1..] : w);
    }

    /// <summary>The order in which the cover pack's sources are tried.</summary>
    public static readonly string[] PackOrder = ["coverproject", "retrohead2d", "libretro", "retrohead3d"];

    internal static (RgbaImage Img, string Src, CoverPackEntry? Fallback)? PackCover(CoverPackData pack, string key)
    {
        var all = pack.For(key);
        foreach (var src in PackOrder)
            if (all.FirstOrDefault(x => x.Source == src) is { } pe)
            {
                try { return (RgbaImage.Decode(pack.Blob(pe)), $"COVERS.PAK:{key}:{pe.Source}", pe.FallbackRegion != "" ? pe : null); }
                catch (Exception ex) when (ex is IOException or Formats.FormatException or System.FormatException) { }
            }
        return null;
    }

    static bool HasRegion(int flags, char letter) => (flags & (1 << "JTUEB".IndexOf(letter))) != 0;

    /// <summary>Reads the card and builds its files; writes nothing.</summary>
    public static BuildResult Build(string card, uint date, BuildOptions o)
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        o = o with { GamesDb = GamesDb.ToV2(o.GamesDb) };   // the menu takes only version 2, so also convert when nothing else changes
        var db = GamesDb.Read(o.GamesDb);
        var byKey = db.Records.ToDictionary(r => r.Key);
        bool fallbacks = o.Remote != null;
        var res = Card.DiscSets.Apply(CardScanner.Scan(new FsSource(card), db.Records.Select(r => r.Key), db.Aliases, date, forcedKeys: o.ForcedKeys),
                                      date, o.DiscSets);   // the sets for changing discs with the lid open
        var (gdb, yearsFilled) = GamesDb.FillDates(o.GamesDb, res.Dates);
        int compatApplied = 0;
        var compatNotes = new List<string>();
        if (o.Compat)
        {
            var rows = Compat.Load(o.LoaderCompatJson ?? throw new ArgumentException("compat needs LoaderCompatJson"),
                                   o.ControllerCompatJson, compatNotes, o.SaveToolsJson);
            // then each disc by its header's checksum, its product and area, or its product alone (Compat.Decide)
            (gdb, compatApplied) = Compat.Fill(gdb, rows, Compat.DiscsOf(res.Entries, res.SystemIds), compatNotes);
        }
        var entries = new Dictionary<(string, int), Entry>();
        var order = new List<(string, int)>();
        var manifest = new List<string[]>();
        uint AddRow(string key, int disc, string source, string src, string transform)
        {
            manifest.Add([(manifest.Count + 1).ToString(System.Globalization.CultureInfo.InvariantCulture), key,
                          disc.ToString(System.Globalization.CultureInfo.InvariantCulture), source, src, transform]);
            return (uint)manifest.Count;
        }
        Entry Put((string, int) k, Func<uint> row)
        {
            if (!entries.TryGetValue(k, out var e)) { e = entries[k] = new Entry(k.Item1, k.Item2, row()); order.Add(k); }
            return e;
        }
        var cov = new JsonObject { ["zip"] = 0, ["box_tga"] = 0, ["none"] = 0, ["box_tga_unreadable"] = 0 };
        if (fallbacks) { cov["zip_title"] = 0; cov["retrohead"] = 0; cov["libretro"] = 0; cov["region_fallback"] = 0; cov["generated"] = 0; }
        if (o.CoverPack != null) cov["cover_pack"] = 0;
        void Count(string k) => cov[k] = cov[k]!.GetValue<int>() + 1;
        var perTitle = new JsonArray();
        var rejected = new List<string>();
        void Per(string path, string key, string source, string file) =>
            perTitle.Add(new JsonObject { ["path"] = path, ["key"] = key, ["source"] = source, ["file"] = file });
        string Fit = "fit+letterbox RGB555";
        using var cz = o.CoversZip != null ? new CoverZip(o.CoversZip) : null;
        // The list's Redump name is tried before the GAMES.DB title, which can be another edition's: T-4511G is titled as
        // Gungriffon II's link-cable box, which has no cover.
        var listNames = new Dictionary<string, List<string>>();
        foreach (var g in (o.OnlineGames ?? Online.OnlineGames.Empty).Games)
            foreach (var b in g.Base)
                if (b.Redump is { } rn && Online.OnlineGameNames.Resolve(g with { Base = [b] }, db).Key is string lk)
                {
                    if (!listNames.TryGetValue(lk, out var l)) listNames[lk] = l = [];
                    if (!l.Contains(rn)) l.Add(rn);
                }
        string? ZipByTitle(LibEntry e)
        {
            if (cz == null || !byKey.TryGetValue(e.Key, out var r) || !fallbacks) return null;
            foreach (var n in listNames.GetValueOrDefault(e.Key) ?? [])
                if (cz.Find(n.Replace('\'', '_')) is string m) return m;
            foreach (var region in RemoteArt.RegionNames(r.RegionFlags))
                if (cz.Find(RemoteArt.ZipTitleStem(r.TitleEn, region)) is string m) return m;
            return null;
        }
        // A game without a cover of its own region takes the same title's from US, then JP, then EU. Only another record of
        // exactly the same title counts.
        var sameTitle = new Dictionary<string, List<GameRecord>>();
        foreach (var r in db.Records) { var k = TNorm(r.TitleEn); if (!sameTitle.TryGetValue(k, out var l)) sameTitle[k] = l = []; l.Add(r); }
        (RgbaImage Img, string Src, char Letter, string From)? RegionFallback(GameRecord r)
        {
            foreach (char letter in "UJE")
            {
                if (HasRegion(r.RegionFlags, letter)) continue;
                var sibs = new List<GameRecord> { r };
                sibs.AddRange(sameTitle.GetValueOrDefault(TNorm(r.TitleEn), []).Where(x => x.Key != r.Key && HasRegion(x.RegionFlags, letter))
                                     .OrderBy(x => x.Key, StringComparer.Ordinal));
                string region = letter switch { 'U' => "USA", 'J' => "Japan", _ => "Europe" };
                foreach (var x in sibs)
                {
                    if (cz?.Find(RemoteArt.ZipTitleStem(x.TitleEn, region)) is string m) return (cz.Image(m), m, letter, x.Key);
                    if (o.Remote == null) continue;
                    if (x != r && o.Remote.RetroheadCover(x.Key) is ({ } ri, { } rs)) return (ri, rs, letter, x.Key);
                    if (o.Remote.LibretroCover(x.TitleEn, 1 << "JTUEB".IndexOf(letter)) is ({ } li, { } ls)) return (li, ls, letter, x.Key);
                }
            }
            return null;
        }
        static (string Name, string Parent) Split(string path)
        {
            int i = path.LastIndexOf('/');
            string parent = i < 0 ? "" : path[..i];
            return (i < 0 ? path : path[(i + 1)..], parent[(parent.LastIndexOf('/') + 1)..]);
        }
        static string ParentPath(string path) => path.LastIndexOf('/') is int i and >= 0 ? path[..i] : "";
        string Box(string path) => Path.Combine(card, (ParentPath(path) == "" ? "" : ParentPath(path) + "/").Replace('/', Path.DirectorySeparatorChar), "BOX.TGA");
        string BoxRel(string path) => (ParentPath(path) == "" ? "." : ParentPath(path)) + "/BOX.TGA";

        Hit? Named(string source, LibEntry e, GameRecord? r)
        {
            var (name, parent) = Split(e.Path);
            switch (source)
            {
                case "zip":
                    if (cz == null) return null;
                    string? member = cz.Find(name) ?? (parent != "" ? cz.Find(parent) : null);
                    bool byTitle = false;
                    if (member == null && !e.HasBox && fallbacks && r != null)
                        foreach (var region in RemoteArt.RegionNames(r.RegionFlags))
                            if (cz.Find(RemoteArt.ZipTitleStem(r.TitleEn, region)) is string m) { member = m; byTitle = true; break; }
                    if (member == null) return null;
                    return new Hit(cz.Image(member), CoverZip.DiscOf(member), byTitle ? "zip_title" : "zip", "coverproject" + (byTitle ? " (by title)" : ""), member);
                case "boxtga":
                    if (!e.HasBox) return null;
                    var img = TryImage(Box(e.Path));
                    return img == null ? null : new Hit(img, 0, "box_tga", "user", BoxRel(e.Path));
                case "retrohead":
                    if (o.Remote == null) return null;
                    var (ri, rs) = o.Remote.RetroheadCover(e.Key);
                    return ri == null ? null : new Hit(ri, 0, "retrohead", "retrohead", rs!);
                case "libretro":
                    if (o.Remote == null || r == null) return null;
                    var (li, ls) = o.Remote.LibretroCover(r.TitleEn, r.RegionFlags);
                    return li == null ? null : new Hit(li, 0, "libretro", "libretro", ls!);
            }
            return null;
        }

        var matched = res.Entries.Where(e => e.Key != "").ToList();
        static string DirOf(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
        bool Loose(LibEntry e) => DirOf(e.Path) == res.Folders[e.FolderId].Path;
        // A folder's BOX.TGA is a game's own cover when its loose images are one game; when several games share the folder
        // it is only the last resort.
        var looseGames = res.Entries.Where(e => e.FolderId != 0 && Loose(e)).GroupBy(e => e.FolderId)
                                    .ToDictionary(g => g.Key, g => g.Select(e => e.Key != "" ? e.Key : e.Path).Distinct().Count());
        foreach (var e in matched)
        {
            byKey.TryGetValue(e.Key, out var rec);
            // The order must be the menu's own: a game's own BOX.TGA first, a shared folder's last. ArtPrefer "boxtga"
            // follows the same rule.
            bool ownBox = (!Loose(e) || looseGames.GetValueOrDefault(e.FolderId) == 1) && e.HasBox;
            string? pref = o.ArtPrefer != null && o.ArtPrefer.TryGetValue(e.Key, out var p) ? p : null;
            if (pref == null && ownBox) pref = "boxtga";
            if (pref != null && Named(pref, pref == "boxtga" ? e with { HasBox = ownBox } : e, rec) is Hit hit)
            {
                var en = Put((e.Key, hit.Disc), () => AddRow(e.Key, hit.Disc, hit.Source, hit.Src, Fit));
                en.Hero ??= hit.Img;
                Count(hit.Cov);
                Per(e.Path, e.Key, hit.Source, hit.Src);
                continue;
            }
            var eRest = e;
            if (pref == "boxtga" && ownBox) { Count("box_tga_unreadable"); eRest = e with { HasBox = false }; }   // counted once as unreadable, then the other sources are tried
            var (name, parent) = Split(eRest.Path);
            string? member = null;
            bool byTitle = false;
            if (cz != null) member = cz.Find(name) ?? (parent != "" ? cz.Find(parent) : null);
            if (member == null && !eRest.HasBox) { member = ZipByTitle(eRest); byTitle = member != null; }
            if (member != null)
            {
                int disc = CoverZip.DiscOf(member);
                var en = Put((e.Key, disc), () => AddRow(e.Key, disc, "coverproject", member, Fit));
                en.Hero ??= cz!.Image(member);
                Count(byTitle ? "zip_title" : "zip");
                Per(e.Path, e.Key, "coverproject" + (byTitle ? " (by title)" : ""), member);
            }
            else if (eRest.HasBox)   // the shared folder's BOX.TGA is the last resort
            {
                var boxImg = TryImage(Box(eRest.Path));
                if (boxImg == null) { Count("box_tga_unreadable"); Count("none"); continue; }
                var en = Put((e.Key, 0), () => AddRow(e.Key, 0, "user", BoxRel(eRest.Path), Fit));
                en.Hero ??= boxImg;
                Count("box_tga");
                Per(e.Path, e.Key, "user", BoxRel(eRest.Path));
            }
            else
            {
                RgbaImage? img = null;
                string? src = null, source = null;
                string fbNote = "";
                if (o.CoverPack != null && PackCover(o.CoverPack, e.Key) is var (pi, ps, pfb))
                {
                    (img, src, source) = (pi, ps, "cover_pack");
                    if (pfb != null) fbNote = $" (fallback_region {pfb.FallbackRegion}, from {pfb.FallbackFrom})";
                }
                if (img == null && o.Remote != null)
                {
                    (img, src) = o.Remote.RetroheadCover(e.Key);
                    if (img == null && src != null) rejected.Add(src);
                    source = "retrohead";
                    if (img == null && rec != null) { (img, src) = o.Remote.LibretroCover(rec.TitleEn, rec.RegionFlags); source = "libretro"; }
                }
                if (img == null && rec != null && fallbacks && RegionFallback(rec) is var (fi, fs, fl, ff))
                {
                    (img, src, source, fbNote) = (fi, fs, "region_fallback", $" (fallback_region {fl}, from {ff})");
                }
                if (img == null) { Count("none"); Per(e.Path, e.Key, "NONE", ""); continue; }
                var en = Put((e.Key, 0), () => AddRow(e.Key, 0, source! + fbNote, src!, Fit));
                en.Hero ??= img;
                Count(source!);
                Per(e.Path, e.Key, source! + fbNote, src!);
            }
        }
        cov["denominator"] = $"{matched.Count} matched images";

        var jpKeys = matched.Select(e => e.Key).Where(o.JpTitles.ContainsKey).Distinct().OrderBy(k => k, StringComparer.Ordinal).ToList();
        JsonObject jp;
        TitleRenderer? tr = null;
        try { tr = new TitleRenderer(o.FontPath); } catch (FontMissingException) { }
        if (tr == null)
            jp = new JsonObject { ["status"] = "SKIPPED", ["reason"] = $"font missing at {o.FontPath ?? TitleRenderer.DefaultFontPath}",
                                  ["denominator"] = $"{jpKeys.Count} matched keys with a JP title" };
        else
            using (tr)
            {
                int rendered = 0, scaled = 0;
                var tooTall = new JsonArray();
                foreach (var key in jpKeys)
                {
                    Formats.ArtJpTitle? t;
                    bool sc;
                    try { (t, _, sc) = tr.RenderJp(o.JpTitles[key], o.JpHeight, TitleRenderer.Baseline); }
                    catch (TitleTooTallException) { tooTall.Add(key); continue; }   // a title too tall for the bitmap is left out and reported, never cut off
                    if (t == null) continue;
                    Put((key, 0), () => AddRow(key, 0, "jp_title", "jp_titles.json", "Noto Sans JP 4bpp")).Jp = t;
                    rendered++;
                    if (sc) scaled++;
                }
                jp = new JsonObject { ["status"] = "OK", ["font"] = "NotoSansJP-Regular.otf", ["rendered"] = rendered, ["scaled"] = scaled,
                                      ["cropped"] = 0, ["too_tall"] = tooTall, ["denominator"] = $"{jpKeys.Count} matched keys with a JP title" };
                if (tooTall.Count > 0)
                    jp["warning"] = global::VibeMenuCardManager.Core.About.AppLog.Say($"{tooTall.Count} Japanese title(s) are too tall to draw: the menu shows them as plain text", $"{tooTall.Count} JP title(s) taller than the 16-row bitmap even at 10 px: no JP bitmap, the menu shows the title as text");
            }

        int found = 0, injected = 0;
        foreach (var f in res.Folders.Skip(1))
        {
            string dir = Path.Combine(card, f.Path.Replace('/', Path.DirectorySeparatorChar));
            RgbaImage? img = null;
            string src = "";
            try
            {
                var names = new DirectoryInfo(dir).EnumerateFileSystemInfos().Select(x => x.Name).ToList();
                names.Sort(StringComparer.Ordinal);
                foreach (var n in names)
                    if (FolderArtNames.Contains(n.ToUpperInvariant())) { img = TryImage(Path.Combine(dir, n)); src = $"{f.Path}/{n}"; break; }
                // A folder's art: FOLDER.PNG, .JPG or .TGA, else its BOX.TGA with exactly that name, also when the folder
                // holds loose images.
                if (img == null && names.FirstOrDefault(n => n == "BOX.TGA") is string box)
                {
                    img = TryImage(Path.Combine(dir, box));
                    src = $"{f.Path}/{box}";
                }
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }
            if (img == null && o.FolderArt != null && o.FolderArt.TryGetValue(f.Path, out var fa))
            {
                img = RgbaImage.Decode(File.ReadAllBytes(Path.IsPathRooted(fa) || o.FolderArtBase == null ? fa : Path.Combine(o.FolderArtBase, fa)));
                src = fa;
                injected++;
            }
            if (img != null)
            {
                string key = ArtPak.FolderArtKey(f.Path);
                var en = Put((key, 0), () => AddRow(key, 0, "user", src, Fit));
                en.Hero = img;
                found++;
            }
        }

        var art = order.Select(k => entries[k]).Select(e =>
        {
            if (e.Hero == null) return new ArtEntry(e.Key, e.Disc, true, null, null, e.Jp, e.Row);
            var (sq, hero, _) = CoverEncoder.Cover(e.Hero);
            return new ArtEntry(e.Key, e.Disc, sq, null, hero, e.Jp, e.Row);
        }).ToList();
        byte[] pak = ArtPak.Write(art, date);

        var errors = new JsonObject();
        void CheckFile(string n, Action a) { try { a(); } catch (Exception ex) { errors[n] = new JsonArray(ex.Message); } }
        CheckFile("LIBRARY.IDX", () => LibraryIndex.Read(res.Data));
        CheckFile("GAMES.DB", () => GamesDb.Read(gdb));
        CheckFile("ART.PAK", () => { var d = ArtPak.Read(pak); if (d.VerifyBlobs() is { Count: > 0 } b) throw new Formats.FormatException(string.Join("; ", b)); });

        var csv = new StringBuilder("id,key,disc,source,source_file,transform\r\n");
        foreach (var m in manifest) csv.Append(string.Join(',', m.Select(CsvField))).Append("\r\n");

        var report = new JsonObject
        {
            ["card"] = card,
            ["scan"] = new JsonObject
            {
                ["entries"] = res.Entries.Count, ["matched"] = res.Matched, ["unmatched"] = res.Entries.Count - res.Matched,
                ["unreadable_sysid"] = res.Unreadable, ["skipped_long_paths"] = res.SkippedLongPaths, ["skipped_folders"] = res.SkippedFolders,
                ["folders"] = res.Folders.Count, ["denominator"] = res.Denominator,
            },
            ["years_from_ipbin"] = yearsFilled, ["compat_applied"] = compatApplied, ["covers"] = cov, ["jp"] = jp,
            ["folder_art"] = new JsonObject { ["found"] = found, ["denominator"] = $"{res.Folders.Count - 1} folders below root" },
            ["art_entries"] = entries.Count, ["check_errors"] = errors, ["seconds"] = Math.Round(sw.Elapsed.TotalSeconds, 1),
        };
        if (compatNotes.Count > 0) report["compat_notes"] = new JsonArray(compatNotes.Select(n => (JsonNode)n!).ToArray());
        if (cz != null) report["cover_zip"] = new JsonObject { ["indexed_masters"] = cz.Indexed, ["ambiguous_lookups"] = cz.Ambiguous, ["resolved_lookups"] = cz.Resolved };
        if (o.FolderArt is { Count: > 0 }) report["folder_art"]!["injected"] = injected;
        if (fallbacks) report["per_title"] = perTitle;
        if (o.Remote != null)
            report["remote"] = new JsonObject
            {
                ["rejected"] = new JsonArray(rejected.Select(x => (JsonNode)x!).ToArray()),
                ["downloads"] = new JsonArray(o.Remote.Log.Select(x => (JsonNode)x!).ToArray()),
            };
        return new BuildResult(res.Data, gdb, pak, csv.ToString(), report);
    }

    /// <summary>Quotes a CSV field exactly as Python's csv module does, so that both builders write the same file.</summary>
    static string CsvField(string s) => s.IndexOfAny([',', '"', '\r', '\n']) >= 0 ? "\"" + s.Replace("\"", "\"\"") + "\"" : s;

    /// <summary>The warning that Japanese titles were left out because the font is missing, else null. Every caller must
    /// show it.</summary>
    public static string? JpWarning(BuildResult r) =>
        r.Report["jp"]?["status"]?.GetValue<string>() == "SKIPPED"
            ? $"Japanese titles were not drawn: {r.Report["jp"]!["reason"]} ({r.Report["jp"]!["denominator"]}). " +
              "Reinstall Aether Card Manager to fix this."
            : r.Report["jp"]?["warning"]?.GetValue<string>() is string w      // titles too tall for the bitmap
                ? $"{w} ({string.Join(", ", r.Report["jp"]!["too_tall"]!.AsArray().Select(k => k!.GetValue<string>()))})"
                : null;

    public static void WriteTo(string outDir, BuildResult r)
    {
        Directory.CreateDirectory(outDir);
        var fs = new Saves.CardFs(outDir);
        fs.WriteReplace("/LIBRARY.IDX", r.LibraryIdx);
        fs.WriteReplace("/GAMES.DB", r.GamesDb);
        fs.WriteReplace("/ART.PAK", r.ArtPak);
        fs.WriteReplace("/manifest.csv", Encoding.UTF8.GetBytes(r.ManifestCsv));
        fs.WriteReplace("/report.json", Encoding.UTF8.GetBytes(r.Report.ToJsonString(new JsonSerializerOptions { WriteIndented = true,
            Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping })));
    }
}
