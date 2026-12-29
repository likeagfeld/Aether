// Aether Card Manager, GPL-3.0-or-later. The font is Noto Sans JP (Google, SIL OFL 1.1).
// Draws Japanese titles as bitmaps, like tools/omsat/jpfont.py; not byte for byte, but within the difference the tests allow.
using SkiaSharp;

namespace VibeMenuCardManager.Core.Art;

public sealed class FontMissingException(string path)
    : Exception($"Noto Sans JP is not at {path}: build the Card Manager online once (Directory.Build.targets fetches it), or pass the font's path");

/// <summary>The title is taller than the bitmap even at 10 px, so it gets none.</summary>
public sealed class TitleTooTallException(int height) : Exception($"JP title ink is over {height} rows even at 10 px");

public sealed class TitleRenderer : IDisposable
{
    public const int MaxW = 160;          // OM_JP_CANVAS_W in menu/src/omlayout.h and jpfont.py
    public const int Height = 16;
    static readonly int[] Sizes = [14, 13, 12, 11, 10];
    /// <summary>The row of the baseline for each size, in a bitmap of 16 rows; the same table as in jpfont.py.</summary>
    public static readonly IReadOnlyDictionary<int, int> Baseline = new Dictionary<int, int> { [14] = 13, [13] = 13, [12] = 13, [11] = 12, [10] = 12 };
    const int Pad = 32;                   // empty rows above and below while drawing, so that no ink is lost

    readonly SKTypeface _tf;

    public static string DefaultFontPath => Path.Combine(AppContext.BaseDirectory, "fonts", "NotoSansJP-Regular.otf");

    public TitleRenderer(string? fontPath = null)
    {
        string p = fontPath ?? DefaultFontPath;
        if (!File.Exists(p)) throw new FontMissingException(p);
        _tf = SKTypeface.FromFile(p) ?? throw new FontMissingException(p);
    }

    public void Dispose() => _tf.Dispose();

    SKFont Font(int px) => new(_tf, px) { Edging = SKFontEdging.Antialias, Hinting = SKFontHinting.Normal, Subpixel = false };

    /// <summary>The font's height above the baseline, rounded up.</summary>
    public int Ascent(int px)
    {
        using var f = Font(px);
        f.GetFontMetrics(out var m);
        return (int)MathF.Ceiling(-m.Ascent);
    }

    /// <summary>The text's outline. Each glyph starts at a whole pixel, as in Pillow; drawn as an outline because DrawText
    /// comes out much bolder.</summary>
    SKPath TextPath(SKFont f, string text, int px, float? baseline = null)
    {
        var glyphs = f.GetGlyphs(text);
        var widths = f.GetGlyphWidths(glyphs);
        var path = new SKPath();
        float x = 0, y = baseline ?? Ascent(px);
        for (int i = 0; i < glyphs.Length; i++)
        {
            using var g = f.GetGlyphPath(glyphs[i]);
            if (g != null)
            {
                g.Transform(SKMatrix.CreateTranslation(x, y));
                path.AddPath(g);
            }
            x += MathF.Round(widths[i], MidpointRounding.AwayFromZero);
        }
        return path;
    }

    /// <summary>The right edge of the ink, rounded up.</summary>
    public int InkRight(string text, int px)
    {
        using var f = Font(px);
        using var path = TextPath(f, text, px);
        return path.IsEmpty ? 0 : (int)MathF.Ceiling(path.TightBounds.Right);
    }

    /// <summary>The text as one byte a pixel, with its baseline at the given row.</summary>
    internal byte[] Raster(string text, int px, int w, int rows, float baseline)
    {
        var info = new SKImageInfo(w, rows, SKColorType.Gray8, SKAlphaType.Opaque);
        using var bmp = new SKBitmap(info);
        using (var c = new SKCanvas(bmp))
        {
            c.Clear(SKColors.Black);
            using var f = Font(px);
            using var path = TextPath(f, text, px, baseline);
            using var paint = new SKPaint { Color = SKColors.White, IsAntialias = true, Style = SKPaintStyle.Fill };
            c.DrawPath(path, paint);
        }
        var o = new byte[w * rows];
        for (int y = 0; y < rows; y++) System.Runtime.InteropServices.Marshal.Copy(bmp.GetPixels() + y * bmp.RowBytes, o, y * w, w);
        return o;
    }

    /// <summary>The edges of the ink, or null when there is none.</summary>
    static (int L, int T, int R, int B)? Bbox(byte[] g, int w, int rows)
    {
        int l = w, t = rows, r = 0, b = 0;
        for (int y = 0; y < rows; y++)
            for (int x = 0; x < w; x++)
                if (g[y * w + x] != 0) { l = Math.Min(l, x); t = Math.Min(t, y); r = Math.Max(r, x + 1); b = Math.Max(b, y + 1); }
        return r == 0 ? null : (l, t, r, b);
    }

    enum PlaceKind { Placed, NoInk, TooTall }

    /// <summary>Draws the text at one size. Ink over the top or bottom edge is moved in by as few rows as possible, never
    /// cut; taller ink than the bitmap gives TooTall.</summary>
    (PlaceKind Kind, byte[] Img, int Right) Place(string text, int px, int width, int height, IReadOnlyDictionary<int, int> baselines)
    {
        int rows = height + 2 * Pad;
        var tall = Raster(text, px, width, rows, Pad + baselines[px] + (int)Math.Floor((height - 16) / 2.0));   // rounded down, as Python's //
        if (Bbox(tall, width, rows) is not var (_, bt, br, bb)) return (PlaceKind.NoInk, [], 0);
        int top = bt - Pad, bot = bb - Pad;
        if (bot - top > height) return (PlaceKind.TooTall, [], 0);
        int dy = top < 0 ? -top : bot > height ? height - bot : 0;
        var o = new byte[width * height];
        Array.Copy(tall, (Pad - dy) * width, o, 0, width * height);
        return (PlaceKind.Placed, o, br);
    }

    static byte[] Crop(byte[] g, int w, int newW, int rows)
    {
        var o = new byte[newW * rows];
        for (int y = 0; y < rows; y++) Array.Copy(g, y * w, o, y * newW, Math.Min(w, newW));
        return o;
    }

    /// <summary>Packs to 4 bits a pixel, the left one in the high half.</summary>
    public static byte[] Pack4(byte[] g) => Pack4(g, nibbleSwap: false);

    internal static byte[] Pack4(byte[] g, bool nibbleSwap)
    {
        var o = new byte[g.Length / 2];
        for (int i = 0; i < o.Length; i++)
            o[i] = nibbleSwap ? (byte)((g[2 * i + 1] >> 4 << 4) | (g[2 * i] >> 4)) : (byte)((g[2 * i] >> 4 << 4) | (g[2 * i + 1] >> 4));
        return o;
    }

    /// <summary>Unpacks again, for tests and previews.</summary>
    public static byte[] Unpack4(byte[] d) => d.SelectMany(b => new[] { (byte)((b >> 4) * 17), (byte)((b & 15) * 17) }).ToArray();

    /// <summary>The title at one size, or null when it has no ink or does not fit.</summary>
    public Formats.ArtJpTitle? Render(string text, int px, int maxW = MaxW, int height = Height)
    {
        var (kind, img, right) = Place(text, px, 1024, height, Baseline);
        if (kind != PlaceKind.Placed) return null;
        int w = Math.Min(maxW, (right + 7) / 8 * 8);
        return new Formats.ArtJpTitle(w, height, Pack4(Crop(img, 1024, w, height)));
    }

    /// <summary>The title at the largest size that fits, else squeezed to MaxW. Null without ink; throws
    /// TitleTooTallException when it is too tall.</summary>
    public (Formats.ArtJpTitle? Title, int? Px, bool Scaled) RenderJp(string text) => RenderJp(text, Height, Baseline);

    /// <param name="height">The bitmap's rows, 16 on a card.</param>
    /// <param name="baselines">Tests: another table of baselines.</param>
    internal (Formats.ArtJpTitle? Title, int? Px, bool Scaled) RenderJp(string text, int height, IReadOnlyDictionary<int, int> baselines)
    {
        foreach (int px in Sizes)
        {
            if (InkRight(text, px) > MaxW) continue;
            var (kind, img, right) = Place(text, px, 1024, height, baselines);
            if (kind == PlaceKind.NoInk) return (null, null, false);
            if (kind == PlaceKind.TooTall) continue;
            int w = Math.Min(MaxW, (right + 7) / 8 * 8);
            return (new Formats.ArtJpTitle(w, height, Pack4(Crop(img, 1024, w, height))), px, false);
        }
        int bw = Math.Max(1, InkRight(text, 10));
        var (k2, img2, right2) = Place(text, 10, bw, height, baselines);
        if (k2 == PlaceKind.NoInk) return (null, null, false);
        if (k2 == PlaceKind.TooTall) throw new TitleTooTallException(height);
        var ink = Crop(img2, bw, right2, height);                 // only empty columns are cut off
        var scaled = PilResample.Resize(ink, right2, height, 1, MaxW, height);
        return (new Formats.ArtJpTitle(MaxW, height, Pack4(scaled)), null, true);
    }
}
