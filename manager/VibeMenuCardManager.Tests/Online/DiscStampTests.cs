// Aether Card Manager, GPL-3.0-or-later.
// The disc's own stamp as the Card Manager reads it: the same good stamp and the same table of unreadable ones as
// online/tools/test_roomdisc.py (test_an_unreadable_stamp_is_unknown) and menu/host-tests/test_onstamp.c, so the three
// readers take every case the same way.
using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class DiscStampTests
{
    // struct.pack(">4sHHIIII16s20x", b"AOID", 1, 60, 0xA0070002, 0x1A2B3C4D, 0x5E6F7081, 0x0BADF00D, md5(b"body"))
    // + struct.pack(">I", zlib.crc32(of those 60)): test_onstamp.c's k_good, byte for byte
    static readonly byte[] Good =
    [
        0x41, 0x4F, 0x49, 0x44, 0x00, 0x01, 0x00, 0x3C, 0xA0, 0x07, 0x00, 0x02, 0x1A, 0x2B, 0x3C, 0x4D,
        0x5E, 0x6F, 0x70, 0x81, 0x0B, 0xAD, 0xF0, 0x0D, 0x84, 0x1A, 0x2D, 0x68, 0x9A, 0xD8, 0x6B, 0xD1,
        0x61, 0x14, 0x47, 0x45, 0x3C, 0x22, 0xC6, 0xFC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x71, 0x49, 0x0C, 0x2C,
    ];

    /// <summary>The good stamp with bytes at `at` replaced and its last field summed anew (test_roomdisc.py's summed).</summary>
    static byte[] Summed(int at, byte[] with)
    {
        var s = (byte[])Good.Clone();
        with.CopyTo(s, at);
        BinaryPrimitives.WriteUInt32BigEndian(s.AsSpan(60), CommonHeader.Crc32(s.AsSpan(0, 60)));
        return s;
    }

    [Fact]
    public void A_good_stamp_gives_the_discs_ids()
    {
        Assert.Equal(0xCBF43926u, CommonHeader.Crc32("123456789"u8));                  // zlib's, as the stamp's last field is
        Assert.Equal(Good, Summed(0, "AOID"u8.ToArray()));                             // the vector sums as written
        var ids = DiscStamp.Parse(Good);
        Assert.Equal(new DiscIds(0xA0070002, 0x1A2B3C4D, 0x5E6F7081, 0x0BADF00D, Convert.ToHexStringLower(MD5.HashData("body"u8))), ids);
        Assert.Equal("841a2d689ad86bd1611447453c22c6fc", ids!.BodyMd5);
        Assert.Equal(Good, DiscStamp.Make(ids));                                       // and written back it is the same 64 bytes
    }

    [Fact]
    public void An_unreadable_stamp_is_unknown_never_ids_of_zero_or_some_of_the_fields()
    {
        var bad = new (string Why, byte[] Field)[]
        {
            ("no stamp", new byte[64]), ("another marker", Summed(0, "AOIE"u8.ToArray())),
            ("version 0", Summed(4, [0, 0])), ("version 2", Summed(4, [0, 2])),
            ("a shorter length", Summed(6, [0, 0x38])), ("a longer length", Summed(6, [0, 0x40])),
            ("a bad CRC", [.. Good.AsSpan(0, 60), 0, 0, 0, 0]), ("a match id of 0", Summed(8, new byte[4])),
            ("a first CRC of 0", Summed(12, new byte[4])), ("a second CRC of 0", Summed(16, new byte[4])),
            ("cut short", Good[..63]), ("nothing", []), ("all ones", [.. Enumerable.Repeat((byte)0xFF, 64)]), ("too long", [.. Good, 0]),
        };
        foreach (var (why, field) in bad) Assert.True(DiscStamp.Parse(field) == null, why);
        int unknown = 0;
        for (int at = 0; at < 64; at++)
            for (int bit = 0; bit < 8; bit++)                                          // any one bit
            {
                var s = (byte[])Good.Clone();
                s[at] ^= (byte)(1 << bit);
                if (DiscStamp.Parse(s) == null) unknown++;
            }
        Assert.Equal(512, unknown);
        // not looked at, or with no such rule: still the disc's ids
        Assert.Equal(DiscStamp.Parse(Good), DiscStamp.Parse(Summed(40, "later"u8.ToArray())));
        Assert.Equal(0u, DiscStamp.Parse(Summed(20, new byte[4]))!.RoomId);            // the room program's id may be 0
    }

    [Fact]
    public void The_stamp_is_read_from_sector_16_of_the_track_file_and_64_zeros_are_no_stamp()
    {
        using var t = new TempCard();
        string cue = OnlineDiscFixture.Make(Path.Combine(t.Dir, "d"), "Disc", 0xA0070002, "A GAME", own: true);
        string track = Path.Combine(t.Dir, "d", "Disc SWITCHBOARD (Track 01).bin");
        Assert.Null(DiscStamp.Read(track));                                            // a disc made before the stamp
        Assert.Null(DiscStamp.OfCue(cue));
        using (var f = new FileStream(track, FileMode.Open, FileAccess.ReadWrite))
        {
            f.Position = 38672;                                                        // roomdisc.py: byte 38672 of Track 01's file
            f.Write(Good);
        }
        Assert.Equal(Good, DiscStamp.Read(track));
        Assert.Equal(0xA0070002u, DiscStamp.OfCue(cue)!.MatchId);
        using (var f = new FileStream(track, FileMode.Open, FileAccess.ReadWrite))
        {
            f.Position = 38672 + 9;
            f.WriteByte(0xFF);                                                         // one byte off: unknown, not a part of it
        }
        Assert.NotNull(DiscStamp.Read(track));
        Assert.Null(DiscStamp.OfCue(cue));
        Assert.Null(DiscStamp.Read(Path.Combine(t.Dir, "none.bin")));                  // no file, a short file: no stamp
        File.WriteAllBytes(Path.Combine(t.Dir, "short.bin"), new byte[38700]);
        Assert.Null(DiscStamp.Read(Path.Combine(t.Dir, "short.bin")));
    }
}
