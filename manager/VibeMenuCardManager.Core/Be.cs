// Aether Card Manager, GPL-3.0-or-later.
// Reads and writes numbers with the high byte first, as all of Aether's and Kai's files have them.
using System.Buffers.Binary;

namespace VibeMenuCardManager.Core;

public static class Be
{
    public static uint Get32(ReadOnlySpan<byte> b, int off) => BinaryPrimitives.ReadUInt32BigEndian(b[off..]);
    public static ushort Get16(ReadOnlySpan<byte> b, int off) => BinaryPrimitives.ReadUInt16BigEndian(b[off..]);
    public static void Put32(Span<byte> b, int off, uint v) => BinaryPrimitives.WriteUInt32BigEndian(b[off..], v);
    public static void Put16(Span<byte> b, int off, ushort v) => BinaryPrimitives.WriteUInt16BigEndian(b[off..], v);

    /// <summary>Compares two texts by their UTF-8 bytes, as the console does.</summary>
    public static int CompareBytes(string a, string b) =>
        System.Text.Encoding.UTF8.GetBytes(a).AsSpan().SequenceCompareTo(System.Text.Encoding.UTF8.GetBytes(b));

    public static readonly IComparer<string> ByteOrder = Comparer<string>.Create(CompareBytes);

    /// <summary>True when they are equal with only a-z and A-Z taken as the same.</summary>
    public static bool AsciiIEq(string a, string b)
    {
        if (a.Length != b.Length) return false;
        for (int i = 0; i < a.Length; i++)
        {
            char x = a[i] is >= 'a' and <= 'z' ? (char)(a[i] - 32) : a[i];
            char y = b[i] is >= 'a' and <= 'z' ? (char)(b[i] - 32) : b[i];
            if (x != y) return false;
        }
        return true;
    }
}
