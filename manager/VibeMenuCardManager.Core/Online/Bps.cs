// Aether Card Manager, GPL-3.0-or-later.
// BPS ("beat") patches, applied: "BPS1", then varints source size, target size, metadata size (and the metadata), the
// actions to the last 12 bytes, then CRC32s (IEEE, little-endian) of the source, the target and the patch before its own
// CRC. A varint is 7 bits a byte, low first, the high bit on the last byte, and 1 << shift added after every byte but
// the last. An action is a varint: its low 2 bits the command, (n >> 2) + 1 its length. SourceRead copies the source at
// the output offset; TargetRead takes bytes from the patch; SourceCopy and TargetCopy each move their own relative
// offset by a signed varint (low bit the sign, n >> 1 the size) and copy from there, TargetCopy a byte at a time (it may
// read what it has just written: that is how a run is made).
using System.Buffers.Binary;
using System.IO.Hashing;

namespace VibeMenuCardManager.Core.Online;

public sealed class BpsException(string message) : Exception(message);

public sealed record BpsHeader(long SourceSize, long TargetSize, string Metadata, uint SourceCrc, uint TargetCrc, uint PatchCrc);

public static class Bps
{
    static readonly byte[] Magic = "BPS1"u8.ToArray();

    public static uint Crc(ReadOnlySpan<byte> b) => BinaryPrimitives.ReadUInt32LittleEndian(Crc32.Hash(b));

    static long Number(ReadOnlySpan<byte> p, ref int at, int end)
    {
        long data = 0, shift = 1;
        while (true)
        {
            if (at >= end) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "the patch ends inside a number"));
            byte x = p[at++];
            data += (x & 0x7F) * shift;
            if ((x & 0x80) != 0) return data;
            if (shift > 1L << 49) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "a number in the patch is too large"));
            shift <<= 7;
            data += shift;
        }
    }

    /// <summary>The patch's sizes, metadata and CRCs; refuses a patch whose own CRC does not match.</summary>
    public static BpsHeader Header(ReadOnlySpan<byte> patch)
    {
        if (patch.Length < 4 + 3 + 12 || !patch[..4].SequenceEqual(Magic)) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "not a BPS patch"));
        int end = patch.Length - 12, at = 4;
        uint patchCrc = BinaryPrimitives.ReadUInt32LittleEndian(patch[^4..]);
        if (Crc(patch[..^4]) != patchCrc) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch is damaged: check for new games, then try again", $"the patch's CRC32 is not {patchCrc:X8}: it is damaged or incomplete"));
        long src = Number(patch, ref at, end), dst = Number(patch, ref at, end), meta = Number(patch, ref at, end);
        if (meta > end - at) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "the patch's metadata runs past its end"));
        string text = System.Text.Encoding.UTF8.GetString(patch.Slice(at, (int)meta));
        return new BpsHeader(src, dst, text, BinaryPrimitives.ReadUInt32LittleEndian(patch[^12..]),
                             BinaryPrimitives.ReadUInt32LittleEndian(patch[^8..]), patchCrc);
    }

    /// <summary>The target: refuses a damaged patch, a source of another size or CRC32, any action out of range and a
    /// result whose CRC32 is not the patch's.</summary>
    public static byte[] Apply(ReadOnlySpan<byte> source, ReadOnlySpan<byte> patch)
    {
        var h = Header(patch);
        if (source.Length != h.SourceSize) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say($"your image is not the disc this game is made from", $"the source is {source.Length} B, the patch is for {h.SourceSize} B"));
        uint sc = Crc(source);
        if (sc != h.SourceCrc) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say($"your image is not the disc this game is made from", $"the source's CRC32 is {sc:X8}, the patch is for {h.SourceCrc:X8}"));
        if (h.TargetSize > Array.MaxLength) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "the target is too large"));
        int end = patch.Length - 12, at = 4;
        Number(patch, ref at, end); Number(patch, ref at, end);
        int meta = (int)Number(patch, ref at, end);
        at += meta;
        var target = new byte[h.TargetSize];
        long o = 0, srcRel = 0, dstRel = 0;
        while (at < end)
        {
            long n = Number(patch, ref at, end);
            long len = (n >> 2) + 1;
            if (len > target.Length - o) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "an action writes past the target's end"));
            switch (n & 3)
            {
                case 0:     // SourceRead
                    if (o + len > source.Length) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "a SourceRead reads past the source's end"));
                    source.Slice((int)o, (int)len).CopyTo(target.AsSpan((int)o));
                    break;
                case 1:     // TargetRead
                    if (len > end - at) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "a TargetRead runs past the patch's end"));
                    patch.Slice(at, (int)len).CopyTo(target.AsSpan((int)o));
                    at += (int)len;
                    break;
                case 2:     // SourceCopy
                {
                    long d = Number(patch, ref at, end);
                    srcRel += (d & 1) != 0 ? -(d >> 1) : d >> 1;
                    if (srcRel < 0 || srcRel + len > source.Length) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "a SourceCopy reads outside the source"));
                    source.Slice((int)srcRel, (int)len).CopyTo(target.AsSpan((int)o));
                    srcRel += len;
                    break;
                }
                default:    // TargetCopy: a byte at a time, it may read what it writes
                {
                    long d = Number(patch, ref at, end);
                    dstRel += (d & 1) != 0 ? -(d >> 1) : d >> 1;
                    if (dstRel < 0 || dstRel >= o) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say("this game's patch is damaged: check for new games, then try again", "a TargetCopy reads outside what is written"));
                    for (long i = 0; i < len; i++) target[o + i] = target[dstRel++];
                    break;
                }
            }
            o += len;
        }
        if (o != target.Length) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch is damaged: check for new games, then try again", $"the patch writes {o} B of a {target.Length} B target"));
        uint tc = Crc(target);
        if (tc != h.TargetCrc) throw new BpsException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this game's patch is damaged: check for new games, then try again", $"the result's CRC32 is {tc:X8}, the patch makes {h.TargetCrc:X8}"));
        return target;
    }
}
