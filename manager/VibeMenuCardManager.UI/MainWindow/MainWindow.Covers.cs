// Aether Card Manager, GPL-3.0-or-later.
// The main window: where a game's cover comes from, the details' cover, export and import.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // Punch-list round: 156x256 (a Saturn box's own real proportions, not the old 220x220 square), a glow (the
    // accent color, not just a plain drop shadow) and a reflection (CoverReflection, built alongside it below).
    public readonly Image CoverImage = new() { Width = 156, Height = 256, Stretch = Stretch.Uniform, [!Visual.EffectProperty] = AppTheme.Dyn("CoverEffect") };
    /// <summary>A mirrored, fading copy of CoverImage directly beneath it (punch-list round, "glow and reflection")
    /// -- its own Image, not a RenderTransform on CoverImage itself, so the real cover stays undistorted; SetCover
    /// keeps its Source identical to CoverImage's own.</summary>
    public readonly Image CoverReflection = new()
    {
        Width = 156, Height = 64, Stretch = Stretch.UniformToFill,
        RenderTransform = new ScaleTransform(1, -1), [!Visual.OpacityProperty] = AppTheme.Dyn("ReflectionOpacity"),
        OpacityMask = new LinearGradientBrush
        {
            StartPoint = new RelativePoint(0, 0, RelativeUnit.Relative), EndPoint = new RelativePoint(0, 1, RelativeUnit.Relative),
            GradientStops = { new GradientStop(Colors.White, 0), new GradientStop(Colors.Transparent, 1) },
        },
    };
    /// <summary>The cover's own source tag (punch-list round, the mockup's "COVER PACK" corner badge): "Your
    /// cover"/"Cover pack", uppercased, the same priority BuildStatusCell's pill already uses -- never shown when
    /// there is no cover (NoCoverThumb's placeholder has nothing to tag).</summary>
    public readonly TextBlock CoverSourceTag = new() { FontSize = 10, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text"), LetterSpacing = 0.5 };
    readonly Border _coverSourceTagBadge = new();
    readonly Control _coverPlaceholder = NoCoverThumb(156, 256);
    public readonly Button ChangeCoverButton = new() { Content = "Change cover…" };
    public readonly Button RestoreCoverButton = new() { Content = "Restore cover" };
    public readonly ToggleButton View3DButton = new() { Content = "2D / 3D", IsEnabled = false };

    // =========================== Details panel ===========================

    /// <summary>The cover "stage" (punch-list round): one place that sets CoverImage, keeps CoverReflection's own
    /// Source identical to it, and swaps in NoCoverThumb's styled placeholder instead of a blank area when there is
    /// nothing to show -- bmp == null means no cover (sourceTag is then ignored and the badge hides itself).</summary>
    void SetCover(Bitmap? bmp, string? sourceTag)
    {
        CoverImage.Source = bmp;
        CoverReflection.Source = bmp;
        CoverImage.IsVisible = bmp != null;
        CoverReflection.IsVisible = bmp != null;
        _coverPlaceholder.IsVisible = bmp == null;
        CoverSourceTag.Text = sourceTag ?? "";
        _coverSourceTagBadge.IsVisible = bmp != null && sourceTag != null;
    }

    /// <summary>The Inspector's own corner badge text for a game's cover (punch-list round, the mockup's "COVER
    /// PACK" tag) -- the same cover-presence/ownership the Status column's pill already reads (BuildStatusCell),
    /// just the two cover-bearing outcomes of it: null means "no cover" (SetCover hides the badge for that case).</summary>
    string? CoverSourceTagFor(GameRow row) =>
        NoCoverAnywhere(row) ? null : row.HasBox || row.PendingCover != null ? "YOUR COVER"
        : PackLabel(row) is string l ? $"{l} COVER" : "COVER PACK";

    /// <summary>The cover-pack entry the menu gets for this game (Prepare puts the pack's best cover in ART.PAK when the
    /// card has no BOX.TGA): its "US"/"JP"/"EU" when it is the same game's cover from another region, else null.</summary>
    string? PackLabel(GameRow row) => !row.HasBox && row.PendingCover == null && row.Key != "" ? BestPackEntry(row.Key)?.FallbackLabel : null;

    /// <summary>"No cover" only when the menu really shows none: nothing on the card (BOX.TGA, ART.PAK, a staged cover)
    /// and nothing in the bundled pack for Prepare to add (the user's card, 2026-11-24: 136 games flagged here had one).</summary>
    bool NoCoverAnywhere(GameRow row) =>
        !row.HasArt && row.PendingCover == null && (row.Key == "" || BestPackEntry(row.Key) == null);

    /// <summary>Decoded covers, cached per row: the same bitmap backs the list's thumbnail and the side panel's large
    /// preview, so a 700-game card decodes each cover once, lazily, only for the rows actually realized on screen.</summary>
    readonly Dictionary<GameRow, Bitmap?> _coverCache = new();

    Bitmap? ThumbFor(GameRow row) => CoverBitmap(row);

    void InvalidateCover(GameRow row) => _coverCache.Remove(row);

    /// <summary>The cover read order (diagnosed on a real card): a game's staged cover
    /// change first; else ART.PAK's hero/thumb (SPEC §5.6 steps 2-3 -- most games on a built card have this, and it
    /// needs no extra file I/O); else the game folder's BOX.TGA (step 1, the console's own first choice, kept here
    /// for a game ART.PAK has no entry for); else, only when the user has pointed the window at one, the build's own
    /// offline art sources (a covers zip, a retrohead/libretro cache) -- a preview convenience, not written to the
    /// card.</summary>
    Bitmap? CoverBitmap(GameRow row)
    {
        if (_coverCache.TryGetValue(row, out var cached)) return cached;
        Bitmap? bmp = null;
        try
        {
            // Coordinator fix round, item 2: the user's own BOX.TGA first (whether or not the game matched in
            // GAMES.DB -- BoxTgaImage only needs row.HasBox and row.Folder, never row.Key), then ART.PAK, then the
            // build's own offline sources.
            if (row.PendingCover is RgbaImage pending) bmp = ToBitmap(ToRgb555Preview(pending));
            else if (BoxTgaImage(row) is RgbaImage box) bmp = ToBitmap(ToRgb555Preview(box));
            else if (Load?.ArtData != null && Core.Art.CoverLookup.FromArtPak(Load.ArtData, row.Key, row.Disc) is RgbaImage art)
                bmp = ToBitmap(art);                              // already RGB555-decoded, at its own stored size
            // Automatic covers (M-art-pack §5): a matched game with neither -- the bundled cover pack's best source.
            else if (row.Key != "" && BestPackCover(row.Key) is RgbaImage packed) bmp = ToBitmap(ToRgb555Preview(packed));
            else if (FromBuildSources(row) is RgbaImage src) bmp = ToBitmap(ToRgb555Preview(src));
        }
        catch (Exception e) when (e is IOException or Core.Formats.FormatException or System.FormatException or UnauthorizedAccessException) { }
        _coverCache[row] = bmp;
        return bmp;
    }

    static RgbaImage ToRgb555Preview(RgbaImage img)
    {
        var (square, hero, _) = CoverEncoder.Cover(img);
        var (w, h) = square ? CoverEncoder.HeroSquare : CoverEncoder.HeroTall;
        return CoverEncoder.DecodeRgb555(hero, w, h);
    }

    RgbaImage? BoxTgaImage(GameRow row)
    {
        if (!row.HasBox || Load == null) return null;
        string box = Path.Combine(Load.Root, (row.Folder == "" ? "" : row.Folder.Replace('/', Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar) + "BOX.TGA");
        return File.Exists(box) ? RgbaImage.Decode(File.ReadAllBytes(box)) : null;
    }

    Core.Art.CoverZip? _coverZip;
    string? _coverZipPath;
    Core.Art.RemoteArt? _remoteArt;
    string? _remoteArtPath;

    Core.Art.CoverZip? CoverZipFor()
    {
        string? path = Opt(CoversZip);
        if (path == null) return null;
        if (_coverZip == null || _coverZipPath != path)
        {
            _coverZip?.Dispose();
            _coverZip = null; _coverZipPath = null;
            try { _coverZip = new Core.Art.CoverZip(path); _coverZipPath = path; }
            catch (Exception e) when (e is IOException or InvalidDataException or UnauthorizedAccessException) { }
        }
        return _coverZip;
    }

    Core.Art.RemoteArt? RemoteArtFor()
    {
        string? path = Opt(ArtCache);
        if (path == null) return null;
        if (_remoteArt == null || _remoteArtPath != path) { _remoteArt = new Core.Art.RemoteArt(path, download: false); _remoteArtPath = path; }
        return _remoteArt;
    }

    /// <summary>The build's own offline sources, when the user has pointed this session at them (the Tools > Build
    /// card dialog's covers-zip and art-cache fields): the covers zip by file or folder name, then retrohead, then
    /// libretro from the art cache -- the same order CardBuilder tries them in, read-only here.</summary>
    RgbaImage? FromBuildSources(GameRow row)
    {
        if (Load == null) return null;
        var cz = CoverZipFor();
        if (cz != null)
        {
            string parent = row.Folder.LastIndexOf('/') is int i and >= 0 ? row.Folder[(i + 1)..] : row.Folder;
            string? member = cz.Find(row.FileName) ?? (parent != "" ? cz.Find(parent) : null);
            if (member != null)
            {
                try { return cz.Image(member); }
                catch (Exception e) when (e is IOException or Core.Formats.FormatException) { }
            }
        }
        if (row.Key == "") return null;
        var ra = RemoteArtFor();
        if (ra == null) return null;
        var (img, _) = ra.RetroheadCover(row.Key);
        if (img != null) return img;
        if (Load.Db.Records.FirstOrDefault(r => r.Key == row.Key) is { } rec)
        {
            var (img2, _) = ra.LibretroCover(rec.TitleEn, rec.RegionFlags);
            if (img2 != null) return img2;
        }
        return null;
    }

    // =========================== Cover pack / built-in DB / Match to game / Choose cover ===========================

    Core.Art.CoverPackData? _coverPack;
    bool _coverPackAttempted;

    /// <summary>The bundled cover pack (covers/COVERS.PAK next to the exe), opened once and kept for the window's
    /// life; null when it is not installed (dev build with no build/coverpack copy, or packaging has not shipped it
    /// yet). Never throws for a missing file; a corrupt one is treated the same as missing (logged to Status by the
    /// caller that first needed it, not here, since merely showing a cover must stay silent).</summary>
    Core.Art.CoverPackData? EnsureCoverPack()
    {
        if (!_coverPackAttempted)
        {
            _coverPackAttempted = true;
            try { _coverPack = Core.Art.CoverPack.OpenDefault(); }
            catch (Exception e) when (e is IOException or Core.Formats.FormatException) { _coverPack = null; }
        }
        return _coverPack;
    }

    /// <summary>Tests: inject a synthetic pack (or null, for the "pack not installed" state) without touching the
    /// real covers/COVERS.PAK path, which may or may not exist on the machine running the tests.</summary>
    public void SetCoverPackForTests(Core.Art.CoverPackData? pack) { _coverPack = pack; _coverPackAttempted = true; }

    /// <summary>coverpack.py's source order (task spec order): the Cover Project zip first (it is the one most
    /// consistently curated for Satiator), then retrohead's flat front, then libretro, then retrohead's 3D render.</summary>
    static readonly string[] PackCoverOrder = ["coverproject", "retrohead2d", "libretro", "retrohead3d"];

    Core.Art.CoverPackEntry? BestPackEntry(string code)
    {
        if (EnsureCoverPack() is not { } pack) return null;
        var forCode = pack.For(code);
        foreach (var src in PackCoverOrder)
            if (forCode.FirstOrDefault(e => e.Source == src) is { } e) return e;
        return null;
    }

    /// <summary>Whether the pack has a cover from this exact source for this code (View3DButton: shown only when a
    /// 3D render actually exists, per the panel-layout fix round -- cleaner than a disabled, cut-off button).</summary>
    bool HasPackSource(string code, string source) =>
        EnsureCoverPack() is { } pack && pack.For(code).Any(e => e.Source == source);

    RgbaImage? BestPackCover(string code)
    {
        if (BestPackEntry(code) is not { } e || _coverPack == null) return null;
        try { return RgbaImage.Decode(_coverPack.Blob(e)); }
        catch (Exception ex) when (ex is IOException or Core.Formats.FormatException or System.FormatException) { return null; }
    }

    /// <summary>"Export covers…": every game's cover on the card as PNG files in a folder of the PC (Core.Art.ArtTransfer).</summary>
    public async Task ExportCovers(string? dir = null)
    {
        if (!await EnsureCardOpen("export its covers") || Load is null) return;
        dir ??= await PickFolderPath("Export the covers into this folder");
        if (dir == null) return;
        var db = DbByKey();
        var meter = Meter();
        try
        {
            var r = await Task.Run(() => Core.Art.ArtTransfer.Export(Load, dir, db, meter));
            Status.Text = $"Exported {r.Written.Count} cover(s) to {dir}" + (r.NoCover.Count > 0 ? $"; {r.NoCover.Count} game(s) have no cover on the card." : ".");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Status.Text = $"Export stopped: {e.Message}"; }
        finally { EndWork(); }
    }

    /// <summary>"Import covers…": a folder's images matched to the card's games by file name or product code, staged as
    /// each game's new cover (BOX.TGA at Save changes, one Ctrl+Z for all).</summary>
    public async Task ImportCovers(string? dir = null)
    {
        if (!await EnsureCardOpen("import covers into it") || Load is null) return;
        dir ??= await PickFolderPath("Import covers from this folder");
        if (dir == null) return;
        Core.Art.ImportPlan plan;
        try { plan = Core.Art.ArtTransfer.Plan(Load, dir, DbByKey()); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Status.Text = $"Could not read {dir}: {e.Message}"; return; }
        var staged = new List<(GameRow Row, RgbaImage Img)>();
        var unreadable = new List<string>();
        foreach (var m in plan.Matches)
        {
            RgbaImage img;
            try { img = RgbaImage.Decode(await File.ReadAllBytesAsync(m.File)); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or Core.Formats.FormatException or System.FormatException) { unreadable.Add(Path.GetFileName(m.File)); continue; }
            foreach (var r in m.Rows) staged.Add((r, img));
        }
        if (staged.Count > 0)
        {
            Stage();
            foreach (var (r, img) in staged) { r.PendingCover = img; r.RestoreCoverStaged = false; InvalidateCover(r); }
            RefreshGameList();
            ShowDetails(SelectedGame);
            RefreshUndoRedoMenu();
            UpdateStatusCounts();
        }
        var parts = new List<string> { $"Staged {staged.Count} cover(s) from {dir} (written as BOX.TGA on Save changes)" };
        if (plan.Unmatched.Count > 0) parts.Add($"{plan.Unmatched.Count} image(s) matched no game");
        if (plan.SharedFolder.Count > 0) parts.Add($"{plan.SharedFolder.Count} matched a game that shares its folder (give it a folder of its own first)");
        if (unreadable.Count > 0) parts.Add($"{unreadable.Count} could not be read ({string.Join(", ", unreadable.Take(3))})");
        Status.Text = string.Join("; ", parts) + ".";
    }

    // "Fill missing covers" (bulk cover fill, Tools menu) is removed for 0.1 (user: "too broad and dangerous").
    // Per-game Change cover/Restore cover (ChooseCover, below) are untouched; EnsureCoverPack/BestPackEntry/
    // BestPackCover stay -- ChooseCover's own picker still offers the cover pack as one source.

    static Bitmap ToBitmap(RgbaImage img)
    {
        var wb = new WriteableBitmap(new PixelSize(img.W, img.H), new Vector(96, 96), Avalonia.Platform.PixelFormat.Rgba8888, Avalonia.Platform.AlphaFormat.Unpremul);
        using var fb = wb.Lock();
        int stride = img.W * 4;
        for (int y = 0; y < img.H; y++)
            System.Runtime.InteropServices.Marshal.Copy(img.Rgba, y * stride, IntPtr.Add(fb.Address, y * fb.RowBytes), stride);
        return wb;
    }

    void RestoreCover()
    {
        if (SelectedGame is not GameRow row) return;
        Stage();
        row.PendingCover = null;
        row.RestoreCoverStaged = true;
        InvalidateCover(row);
        ShowDetails(row);
        RefreshGameList();
        UpdateStatusCounts();
    }
}
