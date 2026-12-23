// Aether Card Manager, GPL-3.0-or-later.
// An online disc's own ids, as the disc says them: the stamp, 64 bytes at user-data byte 1024 of sector 16 of Track 01
// (byte 38672 of a 2352-byte-sector track file), big-endian. online/tools/roomdisc.py is its spec and parse_stamp the
// reference reader; menu/src/onstamp.c reads it on the Saturn. The three take every case the same way:
//    0  4  "AOID"                       16  4  the second CRC the disc sends (all of SB.BIN)
//    4  2  version, 1                   20  4  the room program's id (CRC-32; may be 0)
//    6  2  60, the bytes byte 60 sums   24 16  the body md5, raw
//    8  4  the match id                 40 20  zeros today, not looked at
//   12  4  the first CRC the disc sends 60  4  zlib's CRC-32 of bytes 0-59
// Anything else (no stamp, another marker, version or length, a wrong sum, a match id or a sent CRC of 0) is a disc
// whose ids are unknown: never ids of 0, never some of the fields. The stamp is the only source of a disc's version.
using System.Buffers.Binary;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Online;

/// <summary>What a good stamp says (BodyMd5 lower-case hex).</summary>
public sealed record DiscIds(uint MatchId, uint DataCrc, uint WholeCrc, uint RoomId, string BodyMd5);

public static class DiscStamp
{
    public const int Lba = 16, At = 1024, Size = 64;
    const int Sector = 2352, Header = 16;
    /// <summary>Where the stamp starts in a Track 01 file of 2352-byte sectors.</summary>
    public const long FileOffset = (long)Lba * Sector + Header + At;

    /// <summary>The ids in a stamp's 64 bytes, or null: the disc's ids are unknown (roomdisc.py parse_stamp).</summary>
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

    /// <summary>The 64 bytes of a stamp that says `ids` (roomdisc.py make_stamp's layout).</summary>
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

    /// <summary>The 64 bytes at the stamp's place in a Track 01 file, or null when they are zeros (no stamp), the file
    /// is too short or it cannot be read (roomdisc.py read_stamp).</summary>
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

    /// <summary>The ids the disc of a .cue says of itself, or null: no stamp, or one that does not read.</summary>
    public static DiscIds? OfCue(string cue) =>
        Card.OnlineIndex.Track1(cue) is string t1 && Read(t1) is { } field ? Parse(field) : null;
}
