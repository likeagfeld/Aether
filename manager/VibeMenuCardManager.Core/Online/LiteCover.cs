// Aether Card Manager, GPL-3.0-or-later.
// COVER.BIN (online/tools/mkdisc.py): 53,248 bytes in a switchboard disc's root, all zeros in the feed. A Lite disc made
// here carries its game's cover there for the disc's own lobby and room: "AECV", width and height (u16 BE), flags (u16,
// bit 0 tall), 6 zero bytes, then the ART.PAK hero's RGB555 pixels. A compare with the feed's target reads the slot as
// the feed has it (Mask): zero user data, re-encoded.
using System.Buffers.Binary;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Online;

/// <summary>Where a Lite disc's cover comes from: the bundled GAMES.DB (the game's key) and COVERS.PAK (the caller
/// disposes the pack).</summary>
public sealed record LiteCovers(Formats.GamesDbData? Db, Art.CoverPackData? Pack)
{
    /// <summary>COVER.BIN's bytes for the game, or null when the pack has no cover for it.</summary>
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

    /// <summary>The slot's first sector when Track 01 (raw sectors from the file's start) names one inside itself.</summary>
    public static uint? Slot(string bin, long track1Length)
    {
        if (Card.OnlineIndex.CoverLba(bin) is not uint lba) return null;
        return (lba + Sectors) * (long)Mode1Sector.Size <= track1Length ? lba : null;
    }

    /// <summary>Whether the Track 01 file at `bin` has a cover in its slot (a few sectors read, never the track).</summary>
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

    /// <summary>Writes the cover into the slot of Track 01 at the start of `bin` (each sector re-encoded).</summary>
    public static void Write(string bin, uint lba, byte[] cover)
    {
        if (cover.Length != Size) throw new ArgumentException($"COVER.BIN is {Size} bytes, not {cover.Length}");
        using var f = new FileStream(bin, FileMode.Open, FileAccess.Write, FileShare.None);
        f.Position = lba * (long)Mode1Sector.Size;
        for (int k = 0; k < Sectors; k++)
            f.Write(Mode1Sector.Build((int)lba + k, cover.AsSpan(k * Mode1Sector.User, Mode1Sector.User)));
    }

    /// <summary>A disc's Track 01 read whole through its cue: Written its md5 as it is; AsListed with the cover's slot as
    /// the feed has it; Slot the slot's bytes (empty: the disc has none).</summary>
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

    /// <summary>The slot's raw sectors as Write makes them for `cover`.</summary>
    public static byte[] Raw(uint lba, byte[] cover) =>
        [.. Enumerable.Range(0, Sectors).SelectMany(k => Mode1Sector.Build((int)lba + k, cover.AsSpan(k * Mode1Sector.User, Mode1Sector.User)))];

    /// <summary>Whether bytes [at, at + n) of Track 01 touch the slot at `lba`.</summary>
    public static bool Overlaps(long at, int n, uint lba)
    {
        long s = lba * (long)Mode1Sector.Size, e = s + Sectors * (long)Mode1Sector.Size;
        return at < e && at + n > s;
    }

    /// <summary>Track 01's bytes [at, at + raw.Length) with the slot's sectors as the feed has them (zero user data).</summary>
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
