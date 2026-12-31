// Aether Card Manager, GPL-3.0-or-later.
// The small first program for the adapter and, behind it, the player's WiFi. BlueRetro checks the program itself (its length and
// SHA-256 are in it) and does not look at what follows. The adapter moves the WiFi into its settings and erases that part.
using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;

namespace VibeMenuCardManager.Core.Adapter;

public sealed record HomeWifi(string Name, string Password)
{
    /// <summary>Null when it can be used, else what is wrong with it.</summary>
    public static string? Problem(string name, string password)
    {
        int n = Encoding.UTF8.GetByteCount(name), p = Encoding.UTF8.GetByteCount(password);
        if (n == 0) return "Enter the name of your WiFi.";
        if (n > 32) return "That WiFi name is too long.";
        if (p is > 0 and < 8) return "A WiFi password has at least 8 characters.";
        if (p > 63) return "That WiFi password is too long.";
        return null;
    }
    public override string ToString() => "WiFi";      // never the password, whoever logs it
}

public sealed class DoorFile
{
    public const int Most = 0xC0000, Sector = 0x1000;
    static readonly byte[] Mark = Encoding.ASCII.GetBytes("AETHWIFI");
    readonly byte[] _image;
    public string Version { get; }

    DoorFile(byte[] image, string version) { _image = image; Version = version; }

    /// <summary>The program shipped inside this Card Manager, or null when this build has none.</summary>
    public static DoorFile? Shipped()
    {
        var a = typeof(DoorFile).Assembly;
        using var b = a.GetManifestResourceStream("adapter/door.bin");
        using var h = a.GetManifestResourceStream("adapter/door.sha256");
        if (b == null || h == null) return null;
        var m = new MemoryStream();
        b.CopyTo(m);
        return Open(m.ToArray(), new StreamReader(h).ReadToEnd().Trim());
    }

    /// <summary>Whose adapter a test build is for; empty in a release.</summary>
    public static string ShippedFor()
    {
        using var s = typeof(DoorFile).Assembly.GetManifestResourceStream("adapter/for.txt");
        return s == null ? "" : new StreamReader(s).ReadToEnd().Trim();
    }

    /// <summary>Null when the program is not whole, not ours or not the one the hash names.</summary>
    public static DoorFile? Open(byte[] image, string sha256)
    {
        if (image.Length is < 0x1000 or > Most - Sector || image[0] != 0xE9 || BinaryPrimitives.ReadUInt32LittleEndian(image.AsSpan(32)) != 0xABCD5432) return null;
        if (!string.Equals(Convert.ToHexStringLower(SHA256.HashData(image)), sha256, StringComparison.OrdinalIgnoreCase)) return null;
        if (!image.AsSpan(image.Length - 32).SequenceEqual(SHA256.HashData(image.AsSpan(0, image.Length - 32)))) return null;
        return BlueRetroRules.Text(image[80..112]) == "aether-wifi-adapter-door" ? new DoorFile(image, BlueRetroRules.Text(image[48..80])) : null;
    }

    /// <summary>What goes over Bluetooth: the program, filled up to a whole 4 KB, then 4 KB with the WiFi.</summary>
    public byte[] With(HomeWifi wifi)
    {
        if (HomeWifi.Problem(wifi.Name, wifi.Password) != null) throw new ArgumentException("wifi");
        int at = (_image.Length + Sector - 1) / Sector * Sector;
        var b = new byte[at + Sector];
        b.AsSpan().Fill(0xFF);
        _image.CopyTo(b, 0);
        var w = b.AsSpan(at, 8 + 2 + 32 + 64 + 4);
        w.Clear();
        Mark.CopyTo(w);
        w[8] = (byte)Encoding.UTF8.GetBytes(wifi.Name, w[10..42]);
        w[9] = (byte)Encoding.UTF8.GetBytes(wifi.Password, w[42..106]);
        BinaryPrimitives.WriteUInt32LittleEndian(w[106..], System.IO.Hashing.Crc32.HashToUInt32(w[..106]));
        return b;
    }
}
