// Aether Card Manager, GPL-3.0-or-later.
// A Lite disc's cover: mkdisc.py's COVER.BIN (zeros in the feed) gets the game's hero from COVERS.PAK when the disc is made
// for another drive, once its Track 01 has checked; Check for updates reads the slot as the feed's zeros, so a disc with
// its cover is up to date and any other changed byte is still an update. Synthetic data only (LiteFixture).
using System.Buffers.Binary;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Art;

namespace VibeMenuCardManager.Tests.Online;

public class LiteCoverTests
{
    const string Name = LiteImage.Name;
    static string T(int n) => $"{Name} (Track {n:00}).bin";

    static OnlineSourceFound Found(LiteImage s) => Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Dir)!));

    /// <summary>A GAMES.DB that knows Saturn Bomberman ("MK-81070" is its "81070") and a pack with a tall cover for it, or
    /// none.</summary>
    internal static (LiteCovers Covers, CoverPackData Pack) Covers(bool hasCover = true)
    {
        var db = GamesDb.Read(GamesDb.Write([new GameRecord { Key = "81070", TitleEn = "Saturn Bomberman", DiscCount = 1, Year = 1996 }],
                                            [], new Dictionary<string, string>(), 20261215));
        var img = new RgbaImage(64, 100, [.. Enumerable.Range(0, 64 * 100 * 4).Select(i => (byte)(i % 4 == 3 ? 255 : i * 7))]);
        var pack = CoverPack.Read(CoverPackFixture.Build(hasCover ? [new PackEntryIn("81070", "coverproject", "tga", TgaEncoder.Encode(img), 64, 100)] : []));
        return (new LiteCovers(db, pack), pack);
    }

    static (uint Lba, byte[] Cover) SlotOf(string bin)
    {
        var lba = Core.Card.OnlineIndex.CoverLba(bin) ?? throw new Xunit.Sdk.XunitException("no COVER.BIN");
        var raw = File.ReadAllBytes(bin);
        var c = new byte[LiteCover.Size];
        for (int k = 0; k < LiteCover.Sectors; k++)
            raw.AsSpan((int)(lba + k) * Mode1Sector.Size + 16, Mode1Sector.User).CopyTo(c.AsSpan(k * Mode1Sector.User));
        return (lba, c);
    }

    [Fact]
    public void The_payload_is_the_header_then_the_heros_pixels_then_zeros()
    {
        var hero = Enumerable.Range(0, 128 * 200 * 2).Select(i => (byte)(i * 3 + 1)).ToArray();
        var p = LiteCover.Payload(false, hero);
        Assert.Equal(53248, p.Length);
        Assert.Equal("AECV"u8.ToArray(), p[..4]);
        Assert.Equal((128, 200, 1), (BinaryPrimitives.ReadUInt16BigEndian(p.AsSpan(4)), BinaryPrimitives.ReadUInt16BigEndian(p.AsSpan(6)),
                                     BinaryPrimitives.ReadUInt16BigEndian(p.AsSpan(8))));
        Assert.Equal(new byte[6], p[10..16]);
        Assert.Equal(hero, p[16..(16 + hero.Length)]);
        Assert.All(p[(16 + hero.Length)..], b => Assert.Equal(0, b));
        Assert.Equal(0, BinaryPrimitives.ReadUInt16BigEndian(LiteCover.Payload(true, new byte[160 * 160 * 2]).AsSpan(8)));   // square
        Assert.Throws<ArgumentException>(() => LiteCover.Payload(true, new byte[100]));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_made_lite_disc_carries_its_cover_and_is_up_to_date(bool singleBin)
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), cover: true);
        var (covers, pack) = Covers();
        using (pack)
        {
            var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "out"), singleBin, covers: covers);
            string bin = Path.Combine(made.Folder, singleBin ? Name + ".bin" : T(1));
            var (lba, cover) = SlotOf(bin);
            Assert.Equal(covers.For(s.Game), cover);
            Assert.Equal("AECV"u8.ToArray(), cover[..4]);
            Assert.Equal((128, 200), (BinaryPrimitives.ReadUInt16BigEndian(cover.AsSpan(4)), BinaryPrimitives.ReadUInt16BigEndian(cover.AsSpan(6))));
            // every byte outside the slot is the feed's target; each slot sector a sound Mode 1 sector of its LBA
            var raw = File.ReadAllBytes(bin)[..s.Target.Length];
            long a = lba * (long)Mode1Sector.Size, e = a + LiteCover.Sectors * (long)Mode1Sector.Size;
            Assert.Equal(s.Target[..(int)a], raw[..(int)a]);
            Assert.Equal(s.Target[(int)e..], raw[(int)e..]);
            for (int k = 0; k < LiteCover.Sectors; k++)
                Assert.Equal(Mode1Sector.Build((int)lba + k, cover.AsSpan(k * Mode1Sector.User, Mode1Sector.User)),
                             raw[(int)(a + k * Mode1Sector.Size)..(int)(a + (k + 1) * Mode1Sector.Size)]);
            var d = Assert.Single(OnlineLiteUpdates.Find(s.List, Path.Combine(t.Dir, "out")));
            Assert.Null(d.Update);
            Assert.Equal(s.Game.TargetMd5, d.Md5);
        }
    }

    [Fact]
    public async Task A_changed_byte_outside_the_cover_is_still_an_update()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), cover: true);
        var (covers, pack) = Covers();
        using (pack)
        {
            var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "out"), covers: covers);
            string bin = Path.Combine(made.Folder, T(1));
            var b = File.ReadAllBytes(bin);
            b[b.Length - 100] ^= 1;                                  // the last sector: past the slot
            File.WriteAllBytes(bin, b);
            Assert.NotNull(Assert.Single(OnlineLiteUpdates.Find(s.List, Path.Combine(t.Dir, "out"))).Update);
        }
    }

    [Fact]
    public async Task A_game_with_no_cover_in_the_pack_keeps_the_zero_slot()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), cover: true);
        var (covers, pack) = Covers(hasCover: false);
        using (pack)
        {
            Assert.Null(covers.For(s.Game));
            var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "out"), covers: covers);
            string bin = Path.Combine(made.Folder, T(1));
            Assert.Equal(new byte[LiteCover.Size], SlotOf(bin).Cover);
            Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(bin)));
        }
    }

    [Fact]
    public void Masking_in_pieces_is_masking_the_whole()
    {
        const uint lba = 3;
        var raw = Enumerable.Range(0, Mode1Sector.Size * (int)(lba + LiteCover.Sectors + 2)).Select(i => (byte)(i * 13 + 5)).ToArray();
        var whole = raw.ToArray();
        LiteCover.Mask(whole, 0, lba);
        var pieces = new List<byte>();
        foreach (var (at, n) in new[] { (0, 7000), (7000, 2352 * 10 + 11), (7000 + 2352 * 10 + 11, raw.Length - (7000 + 2352 * 10 + 11)) })
        {
            var c = raw.AsSpan(at, n).ToArray();
            if (LiteCover.Overlaps(at, n, lba)) LiteCover.Mask(c, at, lba);
            pieces.AddRange(c);
        }
        Assert.Equal(whole, pieces.ToArray());
        Assert.Equal(raw[..(int)(lba * Mode1Sector.Size)], whole[..(int)(lba * Mode1Sector.Size)]);
        Assert.Equal(Mode1Sector.Build((int)lba, new byte[Mode1Sector.User]), whole[(int)(lba * Mode1Sector.Size)..(int)((lba + 1) * Mode1Sector.Size)]);
        Assert.False(LiteCover.Overlaps(0, (int)(lba * Mode1Sector.Size), lba));
    }

    [Fact]
    public async Task A_written_disc_read_back_with_a_wrong_byte_is_refused_in_the_cover_and_outside_it()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), cover: true);
        var (covers, pack) = Covers();
        using (pack)
        {
            var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "out"), covers: covers);
            string bin = Path.Combine(made.Folder, T(1));
            var good = File.ReadAllBytes(bin);
            var v = OnlinePatcher.ReadBack(made, covers.For(s.Game));
            Assert.Equal((LiteImage.Md5(good), s.Game.TargetMd5, true), (v.Written, v.AsListed, v.Cover));
            uint lba = SlotOf(bin).Lba;
            foreach (long at in new[] { good.Length - 100L, lba * (long)Mode1Sector.Size + 16 + 500 })
            {
                var b = (byte[])good.Clone();
                b[at] ^= 1;
                File.WriteAllBytes(bin, b);
                Assert.Contains("did not come out right", Assert.Throws<OnlinePatchException>(() => OnlinePatcher.ReadBack(made, covers.For(s.Game))).Message);
            }
        }
    }
}
