// Aether Card Manager, GPL-3.0-or-later.
// Reads an online disc's stamp: 64 bytes with its ids and checksums. The layout is written out in online/tools/roomdisc.py.
using System.Buffers.Binary;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Online;

/// <summary>What a good stamp says; BodyMd5 in small hex letters.</summary>
public sealed record DiscIds(uint MatchId, uint DataCrc, uint WholeCrc, uint RoomId, string BodyMd5);

public static class DiscStamp
{
    public const int Lba = 16, At = 1024, Size = 64;
    const int Sector = 2352, Header = 16;
    /// <summary>Where the stamp starts in a Track 01 file.</summary>
    public const long FileOffset = (long)Lba * Sector + Header + At;

    /// <summary>The ids in a stamp, or null when anything in it is wrong. Never return part of them, or zeros:
    /// menu/src/onstamp.c reads it the same way.</summary>
    public static DiscIds? Parse(ReadOnlySpan<byte> field)
    {
        if (field.Length != Size || !field[..4].SequenceEqual("AOID"u8)
            || BinaryPrimitives.ReadUInt16BigEndian(field[4..]) != 1 || BinaryPrimitives.ReadUInt16BigEndian(field[6..]) != 60
            || BinaryPrimitives.ReadUInt32BigEndian(field[60..]) != CommonHeader.Crc32(field[..60]))
            return null;
        uint id = BinaryPrimitives.ReadUInt32BigEndian(field[8..]), data = BinaryPrimitives.ReadUInt32BigEndian(field[12..]),
             whole = BinaryPrimitives.ReadUInt32BigEndian(field[16..]);
        if (id == 0 || data == 0 || whole == 0) return null;
        return new DiscIds(id, data, whole, BinaryPrimitives.ReadUInt32BigEndian(field[20..]), Convert.ToHexStringLower(field.Slice(24, 16)));
    }

    /// <summary>The stamp for these ids.</summary>
    public static byte[] Make(DiscIds ids)
    {
        var f = new byte[Size];
        "AOID"u8.CopyTo(f);
        BinaryPrimitives.WriteUInt16BigEndian(f.AsSpan(4), 1);
        BinaryPrimitives.WriteUInt16BigEndian(f.AsSpan(6), 60);
        BinaryPrimitives.WriteUInt32BigEndian(f.AsSpan(8), ids.MatchId);
        BinaryPrimitives.WriteUInt32BigEndian(f.AsSpan(12), ids.DataCrc);
        BinaryPrimitives.WriteUInt32BigEndian(f.AsSpan(16), ids.WholeCrc);
        BinaryPrimitives.WriteUInt32BigEndian(f.AsSpan(20), ids.RoomId);
        Convert.FromHexString(ids.BodyMd5).CopyTo(f, 24);
        BinaryPrimitives.WriteUInt32BigEndian(f.AsSpan(60), CommonHeader.Crc32(f.AsSpan(0, 60)));
        return f;
    }

    /// <summary>The 64 bytes where a stamp belongs; null when they are all zeros or cannot be read.</summary>
    public static byte[]? Read(string track01)
    {
        try
        {
            using var f = new FileStream(track01, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
            if (f.Length < FileOffset + Size) return null;
            var b = new byte[Size];
            f.Position = FileOffset;
            f.ReadExactly(b);
            return b.AsSpan().IndexOfAnyExcept((byte)0) < 0 ? null : b;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException) { return null; }
    }

    /// <summary>The ids of a .cue's disc, or null.</summary>
    public static DiscIds? OfCue(string cue) =>
        Card.OnlineIndex.Track1(cue) is string t1 && Read(t1) is { } field ? Parse(field) : null;
}
