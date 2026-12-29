// Aether Card Manager, GPL-3.0-or-later. The .BUP layout is Pseudo Saturn Kai's (cafe-alpha, GPL-2.0).
// Reads a save file's header, by the same rules as menu/src/bupfile.c and tools/omsat/bupfile.py.
namespace VibeMenuCardManager.Core.Saves;

/// <param name="Name">1 to 11 printable ASCII bytes, without padding.</param>
/// <param name="Comment">The 11 raw bytes; Shift-JIS in real files.</param>
public sealed record BupDir(byte[] Name, byte[] Comment, byte Language, uint Date, uint DataSize, ushort Blocks);

public enum BupError { None, Short, Magic, Field }

public static class BupFile
{
    public const int Hdr = 64;

    /// <summary>The length of a name, up to a NUL or 11 bytes; 0 when it is empty or not printable. Byte 12 is never part
    /// of it: some tools write '.' there.</summary>
    public static int NameLen(ReadOnlySpan<byte> n)
    {
        int i;
        for (i = 0; i < 11 && i < n.Length && n[i] != 0; i++)
            if (n[i] < 0x20 || n[i] > 0x7E)
                return 0;
        return i;
    }

    /// <summary>The name padded with NULs to 12 bytes; false when it is empty or not printable.</summary>
    public static bool NameNorm(ReadOnlySpan<byte> in12, Span<byte> out12)
    {
        int n = NameLen(in12);
        if (n == 0) return false;
        Span<byte> t = stackalloc byte[12];
        in12[..n].CopyTo(t);
        t.CopyTo(out12);
        return true;
    }

    /// <summary>Reads the header. `len` is the whole file's length, of which `file` needs to hold only the first 64
    /// bytes.</summary>
    public static BupError TryDecode(ReadOnlySpan<byte> file, uint len, out BupDir? dir)
    {
        dir = null;
        if (len < Hdr || file.Length < Hdr) return BupError.Short;
        if (!file[..4].SequenceEqual("Vmem"u8)) return BupError.Magic;
        int n = NameLen(file.Slice(0x10, 12));
        if (n == 0) return BupError.Field;
        uint size = Be.Get32(file, 0x2C);
        if (size > len - Hdr) return BupError.Short;          // do not add 64 to size here: the sum could overflow
        dir = new BupDir(file.Slice(0x10, n).ToArray(), file.Slice(0x1C, 11).ToArray(), file[0x27],
                         Be.Get32(file, 0x28), size, Be.Get16(file, 0x30));
        return BupError.None;
    }

    /// <summary>True when file a counts and b does not, of two saves with one name: the later date, then the higher id,
    /// then the file named after its record, then the smaller file name. Both headers must be readable.</summary>
    public static bool Prefer(ReadOnlySpan<byte> a, string fa, ReadOnlySpan<byte> b, string fb)
    {
        uint da = Be.Get32(a, 0x28), db = Be.Get32(b, 0x28), sa = Be.Get32(a, 0x04), sb = Be.Get32(b, 0x04);
        if (da != db) return da > db;
        if (sa != sb) return sa > sb;
        string own = System.Text.Encoding.ASCII.GetString(a.Slice(0x10, NameLen(a.Slice(0x10, 12)))) + ".BUP";
        bool ma = Be.AsciiIEq(fa, own), mb = Be.AsciiIEq(fb, own);
        if (ma != mb) return ma;
        return Be.CompareBytes(fa, fb) < 0;
    }
}
