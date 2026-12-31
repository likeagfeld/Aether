// Aether Card Manager, GPL-3.0-or-later.
// The full firmware shipped with this Card Manager: the small first program takes it from this PC over the home network, so an
// install needs nothing from the internet. The adapter checks it against the signed text; nothing here has to be trusted.
using System.Security.Cryptography;
using System.Text;

namespace VibeMenuCardManager.Core.Adapter;

public sealed record FullFirmware(byte[] Signed, byte[] Image)
{
    /// <summary>The firmware's name in its signed text; empty when there is none or the image itself has another one.</summary>
    public string Project { get; } = Named(Signed, Image);

    static string Named(byte[] signed, byte[] image)
    {
        var said = Encoding.ASCII.GetString(signed).Split('\n').Where(l => l.StartsWith("project = ", StringComparison.Ordinal)).Select(l => l[10..].TrimEnd()).ToArray();
        return said.Length == 1 && image.Length >= 112 && said[0] == BlueRetroRules.Text(image[80..112]) ? said[0] : "";
    }

    /// <summary>Null when this build has none (the adapter then loads it itself) or when it is not whole.</summary>
    public static FullFirmware? Shipped()
    {
        var a = typeof(FullFirmware).Assembly;
        return Read(a.GetManifestResourceStream("adapter/full.txt")) is { } s && Read(a.GetManifestResourceStream("adapter/full.bin")) is { } b ? Open(s, b) : null;
    }

    public static FullFirmware? Open(byte[] signed, byte[] image) =>
        signed.Length is > 0 and <= 1536 && image.Length > 0x1000 && image[0] == 0xE9
        && image.AsSpan(image.Length - 32).SequenceEqual(SHA256.HashData(image.AsSpan(0, image.Length - 32))) ? new(signed, image) : null;

    static byte[]? Read(Stream? s)
    {
        if (s == null) return null;
        using (s) { var m = new MemoryStream(); s.CopyTo(m); return m.ToArray(); }
    }
}
