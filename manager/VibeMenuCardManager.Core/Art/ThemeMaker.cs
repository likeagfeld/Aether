// Aether Card Manager, GPL-3.0-or-later.
// The theme converter: an image becomes a menu theme, /aether/THEMES/<name>/THEME.INI + BG.BIN, in the existing format
// (contract/SPEC.md §5.5 THEME.INI, §5.7 BG.BIN; tools/omsat/theme.py writes the same): the picture fitted into
// 320 x 224 with black bars (never stretched, Lanczos as Pillow's ImageOps.contain), reduced to 255 colours by a
// deterministic median cut with no dithering, palette entries RGB555 with bit 15 clear, pixel indices 1-255 (0 is
// reserved). THEME.INI carries the name, author, the text / highlight / panel / cursor colours, the panel's opacity
// (0-100) and bg=BG.BIN; the colours default to theme.py's and can be taken from the picture.
using System.Text;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Art;

public sealed record ThemeColors(string Text = "E8EEF8", string TextHi = "78C8FF", string Panel = "080C1A", string Cursor = "409CFF", int PanelAlpha = 55);

public static class ThemeMaker
{
    public static readonly byte[] Magic = "OMSATBGI"u8.ToArray();
    /// <summary>The menu lists 16 themes, its two built-ins among them (themes.c OM_THEMES_MAX): 14 folders of THEMES.</summary>
    public const int MaxCardThemes = 14;
    public const int W = 320, H = 224, PalOff = 64, PalSize = 512, PixOff = PalOff + PalSize, PixSize = W * H, FileSize = PixOff + PixSize;

    /// <summary>A theme folder name the menu lists (themes.c: 1-31 characters, not starting '.') and every card file
    /// system accepts; "" when nothing usable is left.</summary>
    public static string CleanName(string name)
    {
        var bad = new HashSet<char>(['<', '>', ':', '"', '/', '\\', '|', '?', '*']);
        string s = new string([.. (name ?? "").Where(c => c >= ' ' && c < 0x7F && !bad.Contains(c))]);
        // trimmed after the cut, until stable: the menu trims theme= (ini.c), and Windows drops a trailing dot
        for (string prev = ""; prev != s;) { prev = s; s = (s.Length > 31 ? s[..31] : s).Trim(' ', '.'); }
        return s;
    }

    static bool Hex(string v) => v.Length == 6 && v.All(Uri.IsHexDigit);

    public static string ThemeIni(string name, string author, ThemeColors c)
    {
        foreach (var v in new[] { c.Text, c.TextHi, c.Panel, c.Cursor })
            if (!Hex(v)) throw new ArgumentException($"colour {v} is not RRGGBB hex");
        if (c.PanelAlpha is < 0 or > 100) throw new ArgumentException("the panel opacity is a percentage, 0-100");
        author = new string([.. (author ?? "").Where(ch => ch is >= ' ' and < (char)0x7F)]).Trim();      // one plain ASCII line
        return $"name={name}\nauthor={author}\ntext={c.Text.ToUpperInvariant()}\ntext_hi={c.TextHi.ToUpperInvariant()}\npanel={c.Panel.ToUpperInvariant()}\n" +
               $"panel_alpha={c.PanelAlpha}\ncursor={c.Cursor.ToUpperInvariant()}\nbg=BG.BIN\n";
    }

    /// <summary>The picture fitted inside 320 x 224 (aspect kept), centred on black.</summary>
    public static RgbaImage Fit(RgbaImage img)
    {
        double k = Math.Min((double)W / img.W, (double)H / img.H);
        int w = Math.Max(1, (int)Math.Round(img.W * k)), h = Math.Max(1, (int)Math.Round(img.H * k));
        var rs = PilResample.ResizeRgba(img.Rgba, img.W, img.H, w, h);
        var o = new byte[W * H * 4];
        for (int i = 3; i < o.Length; i += 4) o[i] = 255;
        int ox = (W - w) / 2, oy = (H - h) / 2;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                int s = (y * w + x) * 4, d = ((oy + y) * W + ox + x) * 4;
                int a = rs[s + 3];                                           // transparent parts go to black, as convert("RGB") over a black canvas
                o[d] = (byte)(rs[s] * a / 255); o[d + 1] = (byte)(rs[s + 1] * a / 255); o[d + 2] = (byte)(rs[s + 2] * a / 255);
            }
        return new RgbaImage(W, H, o);
    }

    /// <summary>Median cut to at most `colors` boxes (split the box with the widest channel range at its median), each
    /// box's mean its colour; pixels map to their box. Deterministic.</summary>
    public static (List<(byte R, byte G, byte B)> Palette, byte[] Index) Quantize(RgbaImage img, int colors = 255)
    {
        int n = img.W * img.H;
        var px = new int[n];
        for (int i = 0; i < n; i++) px[i] = img.Rgba[i * 4] << 16 | img.Rgba[i * 4 + 1] << 8 | img.Rgba[i * 4 + 2];
        var boxes = new List<int[]> { Enumerable.Range(0, n).ToArray() };
        static (int Ch, int Range) Widest(int[] box, int[] px)
        {
            int best = 0, range = -1;
            for (int ch = 0; ch < 3; ch++)
            {
                int sh = 16 - 8 * ch, lo = 255, hi = 0;
                foreach (var i in box) { int v = px[i] >> sh & 255; if (v < lo) lo = v; if (v > hi) hi = v; }
                if (hi - lo > range) (best, range) = (ch, hi - lo);
            }
            return (best, range);
        }
        while (boxes.Count < colors)
        {
            int pick = -1, bestRange = 0;
            for (int b = 0; b < boxes.Count; b++)
                if (boxes[b].Length > 1 && Widest(boxes[b], px).Range is int r && r > bestRange) (pick, bestRange) = (b, r);
            if (pick < 0) break;
            var box = boxes[pick];
            int sh = 16 - 8 * Widest(box, px).Ch;
            var sorted = box.OrderBy(i => px[i] >> sh & 255).ThenBy(i => i).ToArray();
            int mid = sorted.Length / 2;
            boxes[pick] = sorted[..mid];
            boxes.Add(sorted[mid..]);
        }
        var pal = new List<(byte, byte, byte)>();
        var index = new byte[n];
        for (int b = 0; b < boxes.Count; b++)
        {
            long r = 0, g = 0, bl = 0;
            foreach (var i in boxes[b]) { r += px[i] >> 16 & 255; g += px[i] >> 8 & 255; bl += px[i] & 255; }
            int c = boxes[b].Length;
            pal.Add(((byte)(r / c), (byte)(g / c), (byte)(bl / c)));
            foreach (var i in boxes[b]) index[i] = (byte)b;
        }
        return (pal, index);
    }

    public static ushort Rgb555(int r, int g, int b) => (ushort)((b >> 3) << 10 | (g >> 3) << 5 | r >> 3);

    /// <summary>BG.BIN (72,256 B) for the picture.</summary>
    public static byte[] EncodeBg(RgbaImage picture, uint buildDate)
    {
        var (pal, idx) = Quantize(Fit(picture));
        var table = new byte[PalSize + PixSize];
        for (int i = 0; i < pal.Count; i++) Be.Put16(table, 2 * (i + 1), Rgb555(pal[i].R, pal[i].G, pal[i].B));
        for (int i = 0; i < PixSize; i++) table[PalSize + i] = (byte)(idx[i] + 1);    // indices 1-255: 0 is reserved
        var h = new CommonHeader(Magic, 1, PalOff, (uint)table.Length, 0, 0, buildDate, CommonHeader.Crc32(table),
                                 [(PalOff, PalSize), (PixOff, PixSize), (0, 0)]);
        return [.. h.Pack(), .. table];
    }

    /// <summary>BG.BIN back to an RGBA picture (RGB555 expanded), checked as the menu checks it.</summary>
    public static RgbaImage DecodeBg(byte[] data)
    {
        if (data.Length != FileSize) throw new Formats.FormatException($"BG.BIN is {data.Length} B, expected {FileSize}");
        var h = CommonHeader.Unpack(data);
        if (!h.Magic.AsSpan().SequenceEqual(Magic) || h.Count != 1 || h.TableOff != PalOff || h.TableSize != PalSize + PixSize)
            throw new Formats.FormatException("not a BG.BIN");
        if (CommonHeader.Crc32(data.AsSpan(PalOff, PalSize + PixSize)) != h.TableCrc) throw new Formats.FormatException("BG.BIN table CRC");
        var o = new byte[W * H * 4];
        for (int i = 0; i < PixSize; i++)
        {
            ushort c = Be.Get16(data, PalOff + 2 * data[PixOff + i]);
            o[i * 4] = (byte)((c & 31) * 255 / 31); o[i * 4 + 1] = (byte)((c >> 5 & 31) * 255 / 31); o[i * 4 + 2] = (byte)((c >> 10 & 31) * 255 / 31); o[i * 4 + 3] = 255;
        }
        return new RgbaImage(W, H, o);
    }

    /// <summary>Colours taken from the picture: the panel from its darkest large box, the highlight and cursor from its
    /// most saturated one, light text for a dark panel; the user can change any of them.</summary>
    public static ThemeColors FromPicture(RgbaImage picture)
    {
        var (pal, idx) = Quantize(Fit(picture), 16);
        var counts = new int[pal.Count];
        foreach (var i in idx) counts[i]++;
        static double Lum((byte R, byte G, byte B) c) => 0.299 * c.R + 0.587 * c.G + 0.114 * c.B;
        static double Sat((byte R, byte G, byte B) c) { int mx = Math.Max(c.R, Math.Max(c.G, c.B)), mn = Math.Min(c.R, Math.Min(c.G, c.B)); return mx == 0 ? 0 : (mx - mn) / (double)mx; }
        var big = Enumerable.Range(0, pal.Count).Where(i => counts[i] * 40 >= idx.Length).DefaultIfEmpty(0).ToList();
        var dark = pal[big.OrderBy(i => Lum(pal[i])).First()];
        var vivid = pal[Enumerable.Range(0, pal.Count).OrderByDescending(i => Sat(pal[i]) * Math.Min(1.0, counts[i] * 100.0 / idx.Length)).First()];
        static string X((byte R, byte G, byte B) c) => $"{c.R:X2}{c.G:X2}{c.B:X2}";
        static (byte, byte, byte) Mix((byte R, byte G, byte B) c, double t) => ((byte)(c.R + (255 - c.R) * t), (byte)(c.G + (255 - c.G) * t), (byte)(c.B + (255 - c.B) * t));
        var panel = ((byte)(dark.R / 2), (byte)(dark.G / 2), (byte)(dark.B / 2));
        return new ThemeColors(Text: "E8EEF8", TextHi: X(Mix(vivid, 0.45)), Panel: X(panel), Cursor: X(Mix(vivid, 0.15)), PanelAlpha: 55);
    }
}
