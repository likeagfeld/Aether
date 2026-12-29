// Aether Card Manager, GPL-3.0-or-later.
// Writes a game's cover into the empty COVER.BIN of a disc for another drive, and leaves it out when discs are compared.
using System.Buffers.Binary;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Online;

/// <summary>What a cover is looked up in. The caller disposes the pack.</summary>
public sealed record LiteCovers(Formats.GamesDbData? Db, Art.CoverPackData? Pack)
{
    /// <summary>COVER.BIN's contents for a game; null when the pack has no cover for it.</summary>
    public byte[]? For(OnlineGame g)
    {
        if (Pack == null || OnlineGameNames.Resolve(g, Db).Key is not string key) return null;
        if (Card.CardBuilder.PackCover(Pack, key) is not { } pc) return null;
        var (square, hero, _) = Art.CoverEncoder.Cover(pc.Img);
        return LiteCover.Payload(square, hero);
    }
}

public static class LiteCover
{
    public const int Size = 53248, Sectors = Size / Mode1Sector.User;

    public static byte[] Payload(bool square, byte[] hero)
    {
        var (w, h) = square ? (160, 160) : (128, 200);
        if (hero.Length != w * h * 2) throw new ArgumentException($"a {w}x{h} hero is {w * h * 2} bytes, not {hero.Length}");
        var o = new byte[Size];
        "AECV"u8.CopyTo(o);
        BinaryPrimitives.WriteUInt16BigEndian(o.AsSpan(4), (ushort)w);
        BinaryPrimitives.WriteUInt16BigEndian(o.AsSpan(6), (ushort)h);
        BinaryPrimitives.WriteUInt16BigEndian(o.AsSpan(8), (ushort)(square ? 0 : 1));
        hero.CopyTo(o, 16);
        return o;
    }

    /// <summary>The first sector of COVER.BIN; null when Track 01 has none that lies inside it.</summary>
    public static uint? Slot(string bin, long track1Length)
    {
        if (Card.OnlineIndex.CoverLba(bin) is not uint lba) return null;
        return (lba + Sectors) * (long)Mode1Sector.Size <= track1Length ? lba : null;
    }

    /// <summary>True when the disc has a cover in it. Reads only a few sectors.</summary>
    public static bool Has(string bin)
    {
        try
        {
            if (Slot(bin, new FileInfo(bin).Length) is not uint lba) return false;
            using var f = File.OpenRead(bin);
            var b = new byte[4];
            f.Position = lba * (long)Mode1Sector.Size + 16;
            return f.ReadAtLeast(b, 4, throwOnEndOfStream: false) == 4 && b.AsSpan().SequenceEqual("AECV"u8);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>Writes the cover into Track 01 and renews the sectors' checksums.</summary>
    public static void Write(string bin, uint lba, byte[] cover)
    {
        if (cover.Length != Size) throw new ArgumentException($"COVER.BIN is {Size} bytes, not {cover.Length}");
        using var f = new FileStream(bin, FileMode.Open, FileAccess.Write, FileShare.None);
        f.Position = lba * (long)Mode1Sector.Size;
        for (int k = 0; k < Sectors; k++)
            f.Write(Mode1Sector.Build((int)lba + k, cover.AsSpan(k * Mode1Sector.User, Mode1Sector.User)));
    }

    /// <summary>Reads a disc's Track 01 whole. Written: its md5 as it is. AsListed: its md5 without the cover. Slot: the
    /// cover's bytes, empty when it has none.</summary>
    public static (string Written, string AsListed, byte[] Slot) Md5s(SourceImage img, CancellationToken token = default)
    {
        using var written = System.Security.Cryptography.IncrementalHash.CreateHash(System.Security.Cryptography.HashAlgorithmName.MD5);
        using var listed = System.Security.Cryptography.IncrementalHash.CreateHash(System.Security.Cryptography.HashAlgorithmName.MD5);
        uint? slot = img.Track1.Iso || img.Track1.Offset != 0 ? null : Slot(img.Track1.File, img.Track1.Length);
        var raw = slot != null ? new byte[Sectors * Mode1Sector.Size] : [];
        long at = 0;
        img.ReadTrack1(b =>
        {
            written.AppendData(b);
            if (slot is uint s && Overlaps(at, b.Length, s))
            {
                long a = s * (long)Mode1Sector.Size, from = Math.Max(a, at), to = Math.Min(a + raw.Length, at + b.Length);
                b[(int)(from - at)..(int)(to - at)].CopyTo(raw.AsSpan((int)(from - a)));
                var c = b.ToArray();
                Mask(c, at, s);
                listed.AppendData(c);
            }
            else listed.AppendData(b);
            at += b.Length;
        }, token);
        return (Convert.ToHexStringLower(written.GetHashAndReset()), Convert.ToHexStringLower(listed.GetHashAndReset()), raw);
    }

    /// <summary>The sectors as Write makes them.</summary>
    public static byte[] Raw(uint lba, byte[] cover) =>
        [.. Enumerable.Range(0, Sectors).SelectMany(k => Mode1Sector.Build((int)lba + k, cover.AsSpan(k * Mode1Sector.User, Mode1Sector.User)))];

    /// <summary>True when `n` bytes from `at` touch the cover's place.</summary>
    public static bool Overlaps(long at, int n, uint lba)
    {
        long s = lba * (long)Mode1Sector.Size, e = s + Sectors * (long)Mode1Sector.Size;
        return at < e && at + n > s;
    }

    /// <summary>Makes the cover's place in these bytes empty, as the list's disc has it.</summary>
    public static void Mask(Span<byte> raw, long at, uint lba)
    {
        var zero = new byte[Mode1Sector.User];
        for (int k = 0; k < Sectors; k++)
        {
            long s = (lba + k) * (long)Mode1Sector.Size;
            if (s + Mode1Sector.Size <= at || s >= at + raw.Length) continue;
            var sec = Mode1Sector.Build((int)lba + k, zero);
            long from = Math.Max(s, at), to = Math.Min(s + Mode1Sector.Size, at + raw.Length);
            sec.AsSpan((int)(from - s), (int)(to - from)).CopyTo(raw[(int)(from - at)..]);
        }
    }
}
