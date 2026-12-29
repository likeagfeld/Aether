// Aether Card Manager, GPL-3.0-or-later.
// Writes a BOX.TGA in the one form that the menu and Satiator Rings both read: uncompressed, 32 bits, from the top left.
namespace VibeMenuCardManager.Core.Art;

public static class TgaEncoder
{
    /// <summary>The header and the rows, as BGRA.</summary>
    public static byte[] Encode(RgbaImage img)
    {
        var o = new byte[18 + img.W * img.H * 4];
        o[2] = 2;                                   // uncompressed true color
        o[12] = (byte)(img.W & 0xFF); o[13] = (byte)(img.W >> 8);
        o[14] = (byte)(img.H & 0xFF); o[15] = (byte)(img.H >> 8);
        o[16] = 32;                                  // bits per pixel
        o[17] = 0x28;                                // 8 bits of alpha, from the top left
        int p = 18;
        for (int i = 0; i < img.W * img.H; i++)
        {
            int s = i * 4;
            o[p++] = img.Rgba[s + 2]; o[p++] = img.Rgba[s + 1]; o[p++] = img.Rgba[s + 0]; o[p++] = img.Rgba[s + 3];
        }
        return o;
    }
}
