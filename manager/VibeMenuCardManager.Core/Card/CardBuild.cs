// Aether Card Manager, GPL-3.0-or-later.
// One build of a card's LIBRARY.IDX, GAMES.DB and ART.PAK, a function a step. The order of the steps is the order of the
// rows in ART.PAK and in the manifest.
using System.Globalization;
using System.Text;
using System.Text.Json.Nodes;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardBuild
{
    /// <summary>What ART.PAK gets under one key and disc number.</summary>
    sealed class ArtItem(string key, int disc, uint manifestRow)
    {
        public readonly string Key = key;
        public readonly int Disc = disc;
        public readonly uint ManifestRow = manifestRow;
        public RgbaImage? Hero;
        public ArtJpTitle? JapaneseTitle;
    }

    const string CoverTransform = "fit+letterbox RGB555";

    readonly System.Diagnostics.Stopwatch _clock = System.Diagnostics.Stopwatch.StartNew();
    readonly string _card;
    readonly uint _date;
    readonly BuildOptions _options;
    readonly GamesDbData _db;
    readonly Dictionary<string, GameRecord> _recordByKey;
    readonly ScanResult _scan;
    readonly List<LibEntry> _matched;

    byte[] _gamesDb = [];
    int _yearsFilled, _compatApplied;
    readonly List<string> _compatNotes = [];

    readonly Dictionary<(string Key, int Disc), ArtItem> _art = [];
    readonly List<(string Key, int Disc)> _artOrder = [];
    readonly List<string[]> _manifest = [];

    JsonObject _japaneseReport = [];
    int _folderArtFound, _folderArtFromOptions;

    public CardBuild(string card, uint date, BuildOptions options)
    {
        _card = card;
        _date = date;
        _options = options with { GamesDb = GamesDb.ToV2(options.GamesDb) };   // the menu takes only version 2, so also convert when nothing else changes
        _db = GamesDb.Read(_options.GamesDb);
        _recordByKey = _db.Records.ToDictionary(r => r.Key);
        var scan = CardScanner.Scan(new FsSource(card), _db.Records.Select(r => r.Key), _db.Aliases, date, forcedKeys: options.ForcedKeys);
        _scan = DiscSets.Apply(scan, date, options.DiscSets);   // the sets for changing discs with the lid open
        _matched = _scan.Entries.Where(e => e.Key != "").ToList();
    }

    public BuildResult Run()
    {
        FillDates();
        FillCompat();
        StartCoverCounts();
        using var coverZip = _options.CoversZip != null ? new CoverZip(_options.CoversZip) : null;
        _coverZip = coverZip;
        ReadListNames();
        IndexTitles();
        AddGameCovers();
        AddJapaneseTitles();
        AddFolderArt();
        byte[] artPak = WriteArtPak();
        var errors = CheckFiles(artPak);
        return new BuildResult(_scan.Data, _gamesDb, artPak, ManifestCsv(), Report(errors));
    }

    void FillDates() => (_gamesDb, _yearsFilled) = GamesDb.FillDates(_options.GamesDb, _scan.Dates);

    void FillCompat()
    {
        if (!_options.Compat) return;
        var rows = Compat.Load(_options.LoaderCompatJson ?? throw new ArgumentException("compat needs LoaderCompatJson"),
                               _options.ControllerCompatJson, _compatNotes, _options.SaveToolsJson);
        // then each disc by its header's checksum, its product and area, or its product alone (Compat.Decide)
        (_gamesDb, _compatApplied) = Compat.Fill(_gamesDb, rows, Compat.DiscsOf(_scan.Entries, _scan.SystemIds), _compatNotes);
    }

    /// <summary>The item for this key and disc. The first call for it also writes its row in the manifest.</summary>
    ArtItem ArtFor(string key, int disc, string source, string file, string transform)
    {
        if (_art.TryGetValue((key, disc), out var item)) return item;
        _manifest.Add([(_manifest.Count + 1).ToString(CultureInfo.InvariantCulture), key, disc.ToString(CultureInfo.InvariantCulture),
                       source, file, transform]);
        item = _art[(key, disc)] = new ArtItem(key, disc, (uint)_manifest.Count);
        _artOrder.Add((key, disc));
        return item;
    }

    void AddJapaneseTitles()
    {
        var keys = _matched.Select(e => e.Key).Where(_options.JpTitles.ContainsKey).Distinct().OrderBy(k => k, StringComparer.Ordinal).ToList();
        TitleRenderer? renderer = null;
        try { renderer = new TitleRenderer(_options.FontPath); } catch (FontMissingException) { }
        if (renderer == null)
        {
            _japaneseReport = new JsonObject
            {
                ["status"] = "SKIPPED", ["reason"] = $"font missing at {_options.FontPath ?? TitleRenderer.DefaultFontPath}",
                ["denominator"] = $"{keys.Count} matched keys with a JP title",
            };
            return;
        }
        using (renderer) DrawJapaneseTitles(renderer, keys);
    }

    void DrawJapaneseTitles(TitleRenderer renderer, List<string> keys)
    {
        int rendered = 0, scaled = 0;
        var tooTall = new JsonArray();
        foreach (var key in keys)
        {
            ArtJpTitle? title;
            bool wasScaled;
            try { (title, _, wasScaled) = renderer.RenderJp(_options.JpTitles[key], _options.JpHeight, TitleRenderer.Baseline); }
            catch (TitleTooTallException) { tooTall.Add(key); continue; }   // a title too tall for the bitmap is left out and reported, never cut off
            if (title == null) continue;
            ArtFor(key, 0, "jp_title", "jp_titles.json", "Noto Sans JP 4bpp").JapaneseTitle = title;
            rendered++;
            if (wasScaled) scaled++;
        }
        _japaneseReport = new JsonObject
        {
            ["status"] = "OK", ["font"] = "NotoSansJP-Regular.otf", ["rendered"] = rendered, ["scaled"] = scaled,
            ["cropped"] = 0, ["too_tall"] = tooTall, ["denominator"] = $"{keys.Count} matched keys with a JP title",
        };
        if (tooTall.Count > 0)
            _japaneseReport["warning"] = global::VibeMenuCardManager.Core.About.AppLog.Say($"{tooTall.Count} Japanese title(s) are too tall to draw: the menu shows them as plain text", $"{tooTall.Count} JP title(s) taller than the 16-row bitmap even at 10 px: no JP bitmap, the menu shows the title as text");
    }

    void AddFolderArt()
    {
        foreach (var folder in _scan.Folders.Skip(1))
        {
            var (image, file) = ArtInFolder(folder.Path);
            if (image == null && _options.FolderArt != null && _options.FolderArt.TryGetValue(folder.Path, out var given))
            {
                image = RgbaImage.Decode(File.ReadAllBytes(Path.IsPathRooted(given) || _options.FolderArtBase == null ? given : Path.Combine(_options.FolderArtBase, given)));
                file = given;
                _folderArtFromOptions++;
            }
            if (image == null) continue;
            ArtFor(ArtPak.FolderArtKey(folder.Path), 0, "user", file, CoverTransform).Hero = image;
            _folderArtFound++;
        }
    }

    /// <summary>A folder's art: FOLDER.PNG, .JPG or .TGA, else its BOX.TGA with exactly that name, also when the folder holds
    /// loose images.</summary>
    (RgbaImage? Image, string File) ArtInFolder(string folderPath)
    {
        string dir = Path.Combine(_card, folderPath.Replace('/', Path.DirectorySeparatorChar));
        RgbaImage? image = null;
        string file = "";
        try
        {
            var names = new DirectoryInfo(dir).EnumerateFileSystemInfos().Select(x => x.Name).ToList();
            names.Sort(StringComparer.Ordinal);
            if (names.FirstOrDefault(n => CardBuilder.FolderArtNames.Contains(n.ToUpperInvariant())) is string art)
            {
                image = CardBuilder.TryImage(Path.Combine(dir, art));
                file = $"{folderPath}/{art}";
            }
            if (image == null && names.FirstOrDefault(n => n == "BOX.TGA") is string box)
            {
                image = CardBuilder.TryImage(Path.Combine(dir, box));
                file = $"{folderPath}/{box}";
            }
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }
        return (image, file);
    }

    byte[] WriteArtPak()
    {
        var entries = _artOrder.Select(k => _art[k]).Select(item =>
        {
            if (item.Hero == null) return new ArtEntry(item.Key, item.Disc, true, null, null, item.JapaneseTitle, item.ManifestRow);
            var (square, hero, _) = CoverEncoder.Cover(item.Hero);
            return new ArtEntry(item.Key, item.Disc, square, null, hero, item.JapaneseTitle, item.ManifestRow);
        }).ToList();
        return ArtPak.Write(entries, _date);
    }

    JsonObject CheckFiles(byte[] artPak)
    {
        var errors = new JsonObject();
        void Check(string name, Action read) { try { read(); } catch (Exception ex) { errors[name] = new JsonArray(ex.Message); } }
        Check("LIBRARY.IDX", () => LibraryIndex.Read(_scan.Data));
        Check("GAMES.DB", () => GamesDb.Read(_gamesDb));
        Check("ART.PAK", () => { if (ArtPak.Read(artPak).VerifyBlobs() is { Count: > 0 } bad) throw new Formats.FormatException(string.Join("; ", bad)); });
        return errors;
    }

    string ManifestCsv()
    {
        var csv = new StringBuilder("id,key,disc,source,source_file,transform\r\n");
        foreach (var row in _manifest) csv.Append(string.Join(',', row.Select(CsvField))).Append("\r\n");
        return csv.ToString();
    }

    /// <summary>Quotes a CSV field exactly as Python's csv module does, so that both builders write the same file.</summary>
    static string CsvField(string s) => s.IndexOfAny([',', '"', '\r', '\n']) >= 0 ? "\"" + s.Replace("\"", "\"\"") + "\"" : s;

    JsonObject Report(JsonObject errors)
    {
        var report = new JsonObject
        {
            ["card"] = _card,
            ["scan"] = new JsonObject
            {
                ["entries"] = _scan.Entries.Count, ["matched"] = _scan.Matched, ["unmatched"] = _scan.Entries.Count - _scan.Matched,
                ["unreadable_sysid"] = _scan.Unreadable, ["skipped_long_paths"] = _scan.SkippedLongPaths, ["skipped_folders"] = _scan.SkippedFolders,
                ["folders"] = _scan.Folders.Count, ["denominator"] = _scan.Denominator,
            },
            ["years_from_ipbin"] = _yearsFilled, ["compat_applied"] = _compatApplied, ["covers"] = _coverCounts, ["jp"] = _japaneseReport,
            ["folder_art"] = new JsonObject { ["found"] = _folderArtFound, ["denominator"] = $"{_scan.Folders.Count - 1} folders below root" },
            ["art_entries"] = _art.Count, ["check_errors"] = errors, ["seconds"] = Math.Round(_clock.Elapsed.TotalSeconds, 1),
        };
        if (_compatNotes.Count > 0) report["compat_notes"] = new JsonArray(_compatNotes.Select(n => (JsonNode)n!).ToArray());
        if (_coverZip != null)
            report["cover_zip"] = new JsonObject { ["indexed_masters"] = _coverZip.Indexed, ["ambiguous_lookups"] = _coverZip.Ambiguous, ["resolved_lookups"] = _coverZip.Resolved };
        if (_options.FolderArt is { Count: > 0 }) report["folder_art"]!["injected"] = _folderArtFromOptions;
        if (HasRemote) report["per_title"] = _coverPerTitle;
        if (_options.Remote != null)
            report["remote"] = new JsonObject
            {
                ["rejected"] = new JsonArray(_rejectedCovers.Select(x => (JsonNode)x!).ToArray()),
                ["downloads"] = new JsonArray(_options.Remote.Log.Select(x => (JsonNode)x!).ToArray()),
            };
        return report;
    }
}
