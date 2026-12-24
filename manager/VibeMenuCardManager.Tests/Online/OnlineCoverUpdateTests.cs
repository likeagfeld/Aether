// Aether Card Manager, GPL-3.0-or-later.
// A disc made for another drive carries its game's cover (LiteCover), so its Track 01 md5 is not the games list's. Copied
// to a card it is still the newest version: no "Update available", by the card's ONLINE.MAN, by its ONLINE.MD5 and when
// Make reads it. An older version with a cover still shows its update. The badge reads no Track 01. Synthetic data only.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineCoverUpdateTests
{
    const string Name = LiteImage.Name;
    const string Folder = "AetherOnlineGames/" + Name;

    /// <summary>A card with the disc as it was made for another drive, its cover in it, copied into AetherOnlineGames.
    /// known: "man" (the card's ONLINE.MAN has its md5), "md5" (only ONLINE.MD5 has it) or "none".</summary>
    static async Task<(LiteImage S, string Track1)> Card(TempCard card, TempCard pc, string known, byte[]? ownCover = null)
    {
        var s = LiteImage.Make(Path.Combine(pc.Dir, "images"), cover: true);
        var (covers, pack) = LiteCoverTests.Covers();
        OnlineFolderDisc made;
        using (pack)
            made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Dir)!)),
                                                         Path.Combine(pc.Dir, "out"), covers: covers);
        string dir = Path.Combine(card.Dir, "AetherOnlineGames", Name);
        Directory.CreateDirectory(dir);
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        foreach (var f in Directory.GetFiles(made.Folder)) File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        string t1 = Path.Combine(dir, Name + " (Track 01).bin");
        if (ownCover != null) LiteCover.Write(t1, OnlineIndex.CoverLba(t1)!.Value, ownCover);
        Know(card.Dir, t1, known);
        return (s, t1);
    }

    static void Know(string card, string t1, string known)
    {
        string md5 = LiteImage.Md5(File.ReadAllBytes(t1)), path = $"/{Folder}/{Path.GetFileName(t1)}";
        var fi = new FileInfo(t1);
        if (known == "man")
            File.WriteAllText(Path.Combine(card, "aether", OnlineManifest.Name),
                """{"format":2,"discs":1}""".PadRight(OnlineManifest.Head - 1) + "\n" +
                $$"""{"disc":"SBBOMB","match_id":"20EB4DDD","track01":"{{path}}","track01_md5":"{{md5}}"}""".PadRight(OnlineManifest.Rec - 1) + "\n");
        if (known == "md5")
            File.WriteAllText(Path.Combine(card, "aether", OnlineManifest.CacheName),
                OnlineManifest.Md5Cache.Head + "\n" + $"{md5} {fi.Length} {OnlineManifest.Md5Cache.MtimeOf(fi)} {path}" + "\n");
    }

    /// <summary>A cover no other disc has: one this PC has never read.</summary>
    static byte[] CoverOfAnotherPc()
    {
        var hero = new byte[128 * 200 * 2];
        Guid.NewGuid().ToByteArray().CopyTo(hero, 0);
        return LiteCover.Payload(false, hero);
    }

    [Theory]
    [InlineData("man")]
    [InlineData("md5")]
    public async Task A_disc_with_its_cover_copied_to_a_card_shows_no_update_and_the_badge_reads_no_disc(string known)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var (s, t1) = await Card(card, pc, known);
        Assert.NotEqual(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(t1)));          // its cover is in it
        Assert.Empty(OnlineUpdates.Find(s.List, card.Dir));
        // the badge's answer comes from what the card already knows: a byte changed behind its back changes nothing
        var when = File.GetLastWriteTimeUtc(t1);
        var b = File.ReadAllBytes(t1);
        b[^100] ^= 1;
        File.WriteAllBytes(t1, b);
        File.SetLastWriteTimeUtc(t1, when);
        Assert.Empty(OnlineUpdates.Find(s.List, card.Dir));
    }

    [Theory]
    [InlineData("man")]
    [InlineData("md5")]
    [InlineData("none")]
    public async Task Make_says_a_disc_with_its_cover_is_up_to_date(string known)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var (s, _) = await Card(card, pc, known);
        Assert.Equal((null, true), OnlineUpdates.Check(s.Game, card.Dir));
    }

    [Theory]
    [InlineData("man")]
    [InlineData("md5")]
    public async Task An_older_version_with_a_cover_still_shows_its_update(string known)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var (s, _) = await Card(card, pc, known);
        var newer = s.Game with { TargetMd5 = new string('b', 32), Version = "v0.12", Changes = "Faster start" };
        var u = Assert.Single(OnlineUpdates.Find(new OnlineGames { Games = [newer], Origin = "test" }, card.Dir));
        Assert.Equal(("/" + Folder, "Update available: v0.12 - Faster start"), ("/" + u.Folder.TrimStart('/'), u.Text));
        Assert.Equal(u.Folder, OnlineUpdates.Check(newer, card.Dir).Update?.Folder);
    }

    [Theory]
    [InlineData("man")]
    [InlineData("md5")]
    public async Task A_disc_with_a_cover_this_PC_never_read_is_read_once_by_Make_and_then_shows_no_update(string known)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var (s, t1) = await Card(card, pc, known, CoverOfAnotherPc());
        Assert.Single(OnlineUpdates.Find(s.List, card.Dir));                   // not read yet: the badge reads no disc to find out
        Assert.Equal((null, true), OnlineUpdates.Check(s.Game, card.Dir));
        Assert.Empty(OnlineUpdates.Find(s.List, card.Dir));
        // a byte outside the cover's place is another disc: its update is shown
        var b = File.ReadAllBytes(t1);
        b[^100] ^= 1;
        File.WriteAllBytes(t1, b);
        Know(card.Dir, t1, known);
        Assert.Single(OnlineUpdates.Find(s.List, card.Dir));
        Assert.False(OnlineUpdates.Check(s.Game, card.Dir).UpToDate);
    }
}
