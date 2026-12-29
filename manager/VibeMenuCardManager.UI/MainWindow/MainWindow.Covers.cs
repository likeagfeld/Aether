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
    public readonly Image CoverImage = new() { Width = 156, Height = 256, Stretch = Stretch.Uniform, [!Visual.EffectProperty] = AppTheme.Dyn("CoverEffect") };
    /// <summary>The mirrored, fading copy under the cover. It is an image of its own so that the cover itself stays
    /// undistorted.</summary>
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
    /// <summary>The badge on the cover that says where it came from; hidden when there is no cover.</summary>
    public readonly TextBlock CoverSourceTag = new() { FontSize = 10, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text"), LetterSpacing = 0.5 };
    readonly Border _coverSourceTagBadge = new();
    readonly Control _coverPlaceholder = NoCoverThumb(156, 256);
    public readonly Button ChangeCoverButton = new() { Content = "Change cover…" };
    public readonly Button RestoreCoverButton = new() { Content = "Restore cover" };
    public readonly ToggleButton View3DButton = new() { Content = "2D / 3D", IsEnabled = false };

    /// <summary>Shows a cover, its reflection and its badge; null shows the "no cover" placeholder instead.</summary>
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

    /// <summary>The badge's text for a game's cover, by the same rule as the Status column; null when there is no cover.</summary>
    string? CoverSourceTagFor(GameRow row) =>
        NoCoverAnywhere(row) ? null : row.HasBox || row.PendingCover != null ? "YOUR COVER"
        : PackLabel(row) is string l ? $"{l} COVER" : "COVER PACK";

    /// <summary>The region ("US", "JP", "EU") when the pack's cover for this game is another region's; null otherwise.</summary>
    string? PackLabel(GameRow row) => !row.HasBox && row.PendingCover == null && row.Key != "" ? BestPackEntry(row.Key)?.FallbackLabel : null;

    /// <summary>True only when the menu will show no cover: none on the card, none staged and none in the pack that Prepare
    /// could add.</summary>
    bool NoCoverAnywhere(GameRow row) =>
        !row.HasArt && row.PendingCover == null && (row.Key == "" || BestPackEntry(row.Key) == null);

    /// <summary>Decoded covers by row, shared by the list and the details, so that each cover is decoded once.</summary>
    readonly Dictionary<GameRow, Bitmap?> _coverCache = new();

    Bitmap? ThumbFor(GameRow row) => CoverBitmap(row);

    void InvalidateCover(GameRow row) => _coverCache.Remove(row);

    /// <summary>A game's cover as the menu will show it, else null. The art folders set for Build card are only used for
    /// this preview.</summary>
    Bitmap? CoverBitmap(GameRow row)
    {
        if (_coverCache.TryGetValue(row, out var cached)) return cached;
        Bitmap? bmp = null;
        try
        {
            // The order matters: the staged cover, the player's own BOX.TGA (also for an unmatched game), ART.PAK, then the
            // build's own sources.
            if (row.PendingCover is RgbaImage pending) bmp = ToBitmap(ToRgb555Preview(pending));
            else if (BoxTgaImage(row) is RgbaImage box) bmp = ToBitmap(ToRgb555Preview(box));
            else if (Load?.ArtData != null && Core.Art.CoverLookup.FromArtPak(Load.ArtData, row.Key, row.Disc) is RgbaImage art)
                bmp = ToBitmap(art);                              // already in the console's 15-bit colours, at its stored size
            // a matched game with none of those: the cover pack's best one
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

    /// <summary>Looks in the covers zip and the art cache set for Build card, in the order CardBuilder uses. Reads only.</summary>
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

    Core.Art.CoverPackData? _coverPack;
    bool _coverPackAttempted;

    /// <summary>The cover pack (covers/COVERS.PAK next to the exe), opened once; null when it is missing or damaged. Never
    /// throws and never reports: it runs while a cover is drawn.</summary>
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

    /// <summary>Tests: a made pack, or null for "not installed", in place of covers/COVERS.PAK.</summary>
    public void SetCoverPackForTests(Core.Art.CoverPackData? pack) { _coverPack = pack; _coverPackAttempted = true; }

    /// <summary>The order in which the pack's sources are preferred.</summary>
    static readonly string[] PackCoverOrder = ["coverproject", "retrohead2d", "libretro", "retrohead3d"];

    Core.Art.CoverPackEntry? BestPackEntry(string code)
    {
        if (EnsureCoverPack() is not { } pack) return null;
        var forCode = pack.For(code);
        foreach (var src in PackCoverOrder)
            if (forCode.FirstOrDefault(e => e.Source == src) is { } e) return e;
        return null;
    }

    /// <summary>True when the pack has a cover from this source for this code.</summary>
    bool HasPackSource(string code, string source) =>
        EnsureCoverPack() is { } pack && pack.For(code).Any(e => e.Source == source);

    RgbaImage? BestPackCover(string code)
    {
        if (BestPackEntry(code) is not { } e || _coverPack == null) return null;
        try { return RgbaImage.Decode(_coverPack.Blob(e)); }
        catch (Exception ex) when (ex is IOException or Core.Formats.FormatException or System.FormatException) { return null; }
    }

    /// <summary>Writes every game's cover on the card as a PNG file into a folder on the PC.</summary>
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

    /// <summary>Matches a folder's images to the games by file name or product code and stages them as new covers (one
    /// Ctrl+Z).</summary>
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
