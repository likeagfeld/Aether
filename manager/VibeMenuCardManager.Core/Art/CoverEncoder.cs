// Aether Card Manager, GPL-3.0-or-later.
// Turns images into ART.PAK's covers; must give the same bytes as tools/omsat/artpak.py, which uses Pillow.
using SkiaSharp;

namespace VibeMenuCardManager.Core.Art;

/// <summary>An image as RGBA pixels, row by row from the top left; the colors are not multiplied by alpha.</summary>
public sealed record RgbaImage(int W, int H, byte[] Rgba)
{
    /// <summary>Reads an image file.</summary>
    public static RgbaImage Decode(byte[] file)
    {
        // A TGA has no mark of its own, so it is tried last, when the header makes sense and SkiaSharp does not know the file.
        ReadOnlySpan<byte> f = file;
        bool known = f.StartsWith(new byte[] { 0x89, 0x50, 0x4E, 0x47 }) || f.StartsWith(new byte[] { 0xFF, 0xD8 }) || f.StartsWith("GIF8"u8) || f.StartsWith("BM"u8)
                     || f.StartsWith("RIFF"u8);
        if (!known && TgaDecoder.LooksLikeTga(f)) return TgaDecoder.Decode(file);
        return DecodeSkia(file);
    }

    /// <summary>Decode straight to colors not multiplied by alpha: converting afterwards rounds partly transparent pixels
    /// away from Pillow's.</summary>
    static RgbaImage DecodeSkia(byte[] file)
    {
        using var codec = SKCodec.Create(new SKMemoryStream(file)) ?? throw new FormatException("not an image SkiaSharp can decode");
        var info = new SKImageInfo(codec.Info.Width, codec.Info.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
        var px = new byte[info.Width * info.Height * 4];
        var h = System.Runtime.InteropServices.GCHandle.Alloc(px, System.Runtime.InteropServices.GCHandleType.Pinned);
        try
        {
            var r = codec.GetPixels(info, h.AddrOfPinnedObject());
            if (r is not (SKCodecResult.Success or SKCodecResult.IncompleteInput))
                throw new FormatException($"the image could not be decoded ({r})");
        }
        finally { h.Free(); }
        return new RgbaImage(info.Width, info.Height, px);
    }
}

public static class CoverEncoder
{
    public static readonly (int W, int H) ThumbSquare = (80, 80), ThumbTall = (64, 100), HeroSquare = (160, 160), HeroTall = (128, 200);

    /// <summary>True for a cover that gets the square layout.</summary>
    public static bool IsSquare(int w, int h) => (double)w / h >= 0.85;

    /// <summary>A pixel in the console's format: bit 15 set, then blue, green and red with 5 bits each.</summary>
    public static ushort Rgb555(int r, int g, int b) => (ushort)(0x8000 | ((b >> 3) << 10) | ((g >> 3) << 5) | (r >> 3));

    /// <summary>Fits the image into the size, centered on a transparent background. Pixels with alpha below 128 become
    /// 0x0000. Big-endian.</summary>
    public static byte[] Encode(RgbaImage img, (int W, int H) size) => Encode(img, size, alphaThreshold: 128);

    internal static byte[] Encode(RgbaImage img, (int W, int H) size, int alphaThreshold)
    {
        var (tw, th) = size;
        double scale = Math.Min((double)tw / img.W, (double)th / img.H);
        int nw = Math.Max(1, (int)Math.Round(img.W * scale, MidpointRounding.ToEven));
        int nh = Math.Max(1, (int)Math.Round(img.H * scale, MidpointRounding.ToEven));
        var fitted = PilResample.ResizeRgba(img.Rgba, img.W, img.H, nw, nh);
        int ox = (tw - nw) / 2, oy = (th - nh) / 2;                     // never negative: the image fits
        var o = new byte[tw * th * 2];
        for (int y = 0; y < nh; y++)
            for (int x = 0; x < nw; x++)
            {
                int i = (y * nw + x) * 4;
                if (fitted[i + 3] < alphaThreshold) continue;
                ushort v = Rgb555(fitted[i], fitted[i + 1], fitted[i + 2]);
                int p = ((y + oy) * tw + x + ox) * 2;
                o[p] = (byte)(v >> 8);
                o[p + 1] = (byte)v;
            }
        return o;
    }

    /// <summary>An image's large cover and, when wanted, the small one, in the layout its shape gives.</summary>
    public static (bool Square, byte[] Hero, byte[]? Thumb) Cover(RgbaImage img, bool thumb = false)
    {
        bool sq = IsSquare(img.W, img.H);
        return (sq, Encode(img, sq ? HeroSquare : HeroTall), thumb ? Encode(img, sq ? ThumbSquare : ThumbTall) : null);
    }

    static byte C5(int v) => (byte)(v * 255 / 31);

    /// <summary>The way back, to show what the console will show; 0x0000 is transparent.</summary>
    public static RgbaImage DecodeRgb555(byte[] data, int w, int h)
    {
        var o = new byte[w * h * 4];
        for (int i = 0; i < w * h; i++)
        {
            int v = (data[i * 2] << 8) | data[i * 2 + 1];
            if ((v & 0x8000) == 0) continue;                 // transparent
            o[i * 4] = C5(v & 31); o[i * 4 + 1] = C5((v >> 5) & 31); o[i * 4 + 2] = C5((v >> 10) & 31); o[i * 4 + 3] = 255;
        }
        return new RgbaImage(w, h, o);
    }

    /// <summary>The image as a PNG, not fitted: for BOX.TGA's source or a FOLDER.PNG.</summary>
    public static byte[] EncodePng(RgbaImage img)
    {
        using var bmp = new SKBitmap(new SKImageInfo(img.W, img.H, SKColorType.Rgba8888, SKAlphaType.Unpremul));
        System.Runtime.InteropServices.Marshal.Copy(img.Rgba, 0, bmp.GetPixels(), img.Rgba.Length);
        using var image = SKImage.FromBitmap(bmp);
        using var data = image.Encode(SKEncodedImageFormat.Png, 100);
        return data.ToArray();
    }
}
