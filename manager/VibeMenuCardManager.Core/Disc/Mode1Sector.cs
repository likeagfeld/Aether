// Aether Card Manager, GPL-3.0-or-later.
// A raw CD-ROM Mode 1 sector (2,352 bytes) from its 2,048 bytes of user data: sync, the MSF header (LBA + 150, BCD,
// mode 1), the data, the EDC and the P and Q parity (ECM's tables, the CD-ROM standard's polynomials). A port of
// tools/omsat/mode1.py mode1_sector, so a TOSEC .iso (Track 01's user data) rebuilds the Redump Track 01 the
// Aether Online patches are made against.
namespace VibeMenuCardManager.Core.Disc;

public static class Mode1Sector
{
    public const int Size = 2352, User = 2048;
    static readonly byte[] EccF = new byte[256], EccB = new byte[256];
    static readonly uint[] Edc = new uint[256];

    static Mode1Sector()
    {
        for (int i = 0; i < 256; i++)
        {
            int j = ((i << 1) ^ ((i & 0x80) != 0 ? 0x11D : 0)) & 0xFF;
            EccF[i] = (byte)j;
            EccB[i ^ j] = (byte)i;
            uint e = (uint)i;
            for (int k = 0; k < 8; k++) e = (e >> 1) ^ ((e & 1) != 0 ? 0xD8018001u : 0);
            Edc[i] = e;
        }
    }

    static void Ecc(Span<byte> sec, int majorCount, int minorCount, int majorMult, int minorInc, int dst)
    {
        int size = majorCount * minorCount;
        for (int major = 0; major < majorCount; major++)
        {
            int index = (major >> 1) * majorMult + (major & 1);
            byte a = 0, b = 0;
            for (int m = 0; m < minorCount; m++)
            {
                byte t = sec[12 + index];
                index += minorInc;
                if (index >= size) index -= size;
                a ^= t;
                b ^= t;
                a = EccF[a];
            }
            a = EccB[EccF[a] ^ b];
            sec[dst + major] = a;
            sec[dst + major + majorCount] = (byte)(a ^ b);
        }
    }

    static byte Bcd(int v) => (byte)(((v / 10) << 4) | (v % 10));

    /// <summary>Writes the raw sector for `lba` with `user` (2,048 bytes) into `sec` (2,352 bytes).</summary>
    public static void Build(int lba, ReadOnlySpan<byte> user, Span<byte> sec)
    {
        sec[..Size].Clear();
        sec[0] = 0;
        sec[1..11].Fill(0xFF);
        sec[11] = 0;
        int f = lba + 150;
        sec[12] = Bcd(f / 4500); sec[13] = Bcd(f / 75 % 60); sec[14] = Bcd(f % 75); sec[15] = 1;
        user[..User].CopyTo(sec[16..]);
        uint e = 0;
        foreach (byte b in sec[..2064]) e = (e >> 8) ^ Edc[(e ^ b) & 0xFF];
        System.Buffers.Binary.BinaryPrimitives.WriteUInt32LittleEndian(sec[2064..], e);
        Ecc(sec, 86, 24, 2, 86, 0x81C);
        Ecc(sec, 52, 43, 86, 88, 0x8C8);
    }

    public static byte[] Build(int lba, ReadOnlySpan<byte> user)
    {
        var s = new byte[Size];
        Build(lba, user, s);
        return s;
    }
}
