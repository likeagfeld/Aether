// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online disc made from the user's own image with a BPS patch from the games list. Synthetic data only:
// the "retail" track is the online fixture disc's Track 01 with its payload's bytes changed, the patch this test
// writer's, served by a fake HTTP handler.
using System.Net;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class OnlinePatcherTests
{
    const string PatchFile = "SBBOMB (Track 01).bin";
    static readonly string PatchUrl = OnlineGames.Base + "patches/sbbomb.bps";

    sealed record Setup(string Card, string Images, string Source, byte[] Target, byte[] Patch, OnlineGames Games);

    static Setup Make(TempCard t, string? url = null)
    {
        string card = Path.Combine(t.Dir, "card"), images = Path.Combine(t.Dir, "images");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        string made = OnlineDiscFixture.Make(Path.Combine(t.Dir, "made"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        byte[] target = File.ReadAllBytes(Path.Combine(t.Dir, "made", "SBBOMB SWITCHBOARD (Track 01).bin"));
        byte[] source = (byte[])target.Clone();
        for (int i = 20 * 2352 + 16; i < 20 * 2352 + 600; i++) source[i] ^= 0x5A;      // the payload is not on a retail disc
        string dir = Path.Combine(images, "Saturn Bomberman (USA)");
        Directory.CreateDirectory(dir);
        string src = Path.Combine(dir, "Saturn Bomberman (USA) (Track 01).bin");
        File.WriteAllBytes(src, source);
        File.WriteAllBytes(Path.Combine(dir, "Saturn Bomberman (USA) (Track 02).bin"), TempCard.DataBytes(3, 2352 * 4));
        File.WriteAllText(Path.Combine(dir, "Saturn Bomberman (USA).cue"),
            "FILE \"Saturn Bomberman (USA) (Track 01).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
            "FILE \"Saturn Bomberman (USA) (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n");
        File.WriteAllBytes(Path.Combine(images, "unrelated.bin"), new byte[source.Length]);      // same size, another CRC
        byte[] patch = BpsWriter.Simple(source, target);
        string json = $$"""{"version":1,"games":[{"match_id":"E5C67C32","title":"SATURN BOMBERMAN","title_keys":["BOMBERMAN"],"seats":10,"min_players":2,"per_saturn":2,"folder":"SBBOMB","patches":[{"url":"{{url ?? PatchUrl}}","patch_crc32":"{{Bps.Crc(patch.AsSpan(0, patch.Length - 4)):X8}}","source":{"crc32":"{{Bps.Crc(source):X8}}","size":{{source.Length}}},"target":{"crc32":"{{Bps.Crc(target):X8}}","size":{{target.Length}}},"file":"{{PatchFile}}"}]}]}""";
        return new Setup(card, images, src, target, patch, OnlineGames.Parse(json, "test")!);
    }

    static FakeHttp Serve(byte[] patch) =>
        new(r => r.RequestUri!.ToString() == PatchUrl ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(patch) }
                                                     : new HttpResponseMessage(HttpStatusCode.NotFound));

    [Fact]
    public async Task The_users_image_becomes_an_online_disc_on_the_card()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        Assert.Equal(Path.Combine(Path.GetDirectoryName(s.Source)!, "Saturn Bomberman (USA).cue"), found.Source);   // the user's image: its cue
        Assert.Equal(s.Source, found.Image!.Track1.File);
        var http = Serve(s.Patch);
        var made = await OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found);
        Assert.Equal([PatchUrl], http.Asked);
        string dir = Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB");
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(dir, PatchFile)));
        Assert.Equal(TempCard.DataBytes(3, 2352 * 4), File.ReadAllBytes(Path.Combine(dir, "Saturn Bomberman (USA) (Track 02).bin")));
        Assert.Equal($"FILE \"{PatchFile}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                     "FILE \"Saturn Bomberman (USA) (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n",
                     File.ReadAllText(Path.Combine(dir, "SBBOMB.cue")));
        Assert.Equal("/AetherOnlineGames/SBBOMB/SBBOMB.cue", made.Cue);
        Assert.Equal(["E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n"], OnlineIndex.Lines(s.Card, s.Games));
        // the user's image is untouched, and a second run never writes over the disc
        Assert.Equal(found.Patch.SourceCrc, Bps.Crc(File.ReadAllBytes(s.Source)));
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Serve(s.Patch)), new CardFs(s.Card), found));
    }

    [Fact]
    public async Task A_damaged_patch_writes_nothing()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var bad = (byte[])s.Patch.Clone();
        bad[30] ^= 1;
        Assert.Contains("CRC32", (await Assert.ThrowsAsync<OnlinePatchException>(() =>
            OnlinePatcher.MakeAsync(new HttpClient(Serve(bad)), new CardFs(s.Card), found))).Message);
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames")));
    }

    [Fact]
    public async Task A_source_that_changed_since_it_was_found_writes_nothing()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var b = File.ReadAllBytes(s.Source);
        b[100] ^= 1;
        File.WriteAllBytes(s.Source, b);
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Serve(s.Patch)), new CardFs(s.Card), found));
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB")));
    }

    [Fact]
    public async Task A_disc_with_the_same_match_id_in_another_folder_is_refused_naming_its_folder()
    {
        using var t = new TempCard();
        var s = Make(t);
        // the same game already on the card under its old folder name (as the bundled list named it)
        OnlineDiscFixture.Make(Path.Combine(s.Card, "AetherOnlineGames", "Saturn Bomberman (USA)"), "Saturn Bomberman (USA)", 0xE5C67C32, "SATURN BOMBERMAN");
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        Assert.Equal("AetherOnlineGames/Saturn Bomberman (USA)", OnlinePatcher.SameGameOnCard(s.Card, found.Game.MatchId));
        Assert.Null(OnlinePatcher.SameGameOnCard(s.Card, 0x0BADF00D));
        var http = Serve(s.Patch);
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found));
        Assert.Contains("/AetherOnlineGames/Saturn Bomberman (USA)", e.Message);
        Assert.Empty(http.Asked);
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB")));
        // a hidden backup folder (a card swap's) does not count
        Directory.Move(Path.Combine(s.Card, "AetherOnlineGames", "Saturn Bomberman (USA)"), Path.Combine(s.Card, "AetherOnlineGames", ".Saturn Bomberman (USA).bak"));
        Assert.Null(OnlinePatcher.SameGameOnCard(s.Card, found.Game.MatchId));
    }

    // The user (2026-12-11): a card removed mid-make stops cleanly and leaves nothing half-written. A disc is written in a
    // hidden folder on the card and becomes its game folder only once whole, so even when nothing can be cleaned up (the
    // card gone) the card shows no half disc: ONLINE.IDX and the duplicate check skip hidden folders, and the next make of
    // the game clears the leftover.
    [Fact]
    public async Task A_make_that_stops_mid_write_leaves_no_half_disc_even_with_no_cleanup()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(Serve(s.Patch)), found, Path.Combine(t.Dir, "work"));
        string track2 = Path.Combine(Path.GetDirectoryName(s.Source)!, "Saturn Bomberman (USA) (Track 02).bin");
        byte[] keep = File.ReadAllBytes(track2);
        File.Delete(track2);                                     // the write stops after Track 01 (as a pulled card would)
        var written = new List<string>();
        Assert.ThrowsAny<IOException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), d, written));
        // no Unwrite: the card is gone, nothing could be cleaned
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        Assert.False(Directory.Exists(Path.Combine(online, "SBBOMB")));               // RED before: a half disc here
        Assert.All(Directory.EnumerateDirectories(online), x => Assert.StartsWith(".", Path.GetFileName(x)));
        Assert.Empty(Core.Card.OnlineIndex.Lines(s.Card));
        Assert.Null(OnlinePatcher.SameGameOnCard(s.Card, found.Game.MatchId));
        // the card back, the image whole: the next make clears the leftover and writes the disc
        File.WriteAllBytes(track2, keep);
        var again = new List<string>();
        OnlinePatcher.WriteDisc(new CardFs(s.Card), d, again);
        Assert.Equal(["SBBOMB"], Directory.EnumerateDirectories(online).Select(Path.GetFileName));
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, "SBBOMB", PatchFile)));
        Assert.All(again, p => Assert.StartsWith(Path.Combine(online, "SBBOMB"), p));     // the undo list names the final paths
    }

    [Fact]
    public async Task Nothing_is_downloaded_from_outside_the_games_lists_folder()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        // a list that names another place does not read as a patch at all; one forged past the reader is refused unasked
        using (var t2 = new TempCard()) Assert.Empty(Make(t2, "https://example.com/sbbomb.bps").Games.Games.Single().Patches);
        var forged = found with { Patch = found.Patch with { Url = "https://example.com/game.bin" } };
        var http = Serve(s.Patch);
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), forged));
        Assert.Empty(http.Asked);
    }

    // ----- where the patch comes from: bundled, kept, the feed (PatchSources) -----

    static readonly OnlineGames NoList = new() { Games = [], Origin = "test" };

    /// <summary>The feed answering nothing (offline): every request a 404, each one noted.</summary>
    static FakeHttp Offline() => new(_ => new HttpResponseMessage(HttpStatusCode.NotFound));

    /// <summary>A games list with the same game (folder SBBOMB, the same source) and a newer patch, as the feed would
    /// publish it: the target a little different, the patch at `rel`.</summary>
    static (OnlineGames List, byte[] Patch, byte[] Target) Newer(Setup s, string rel, uint matchId = 0xE5C67C32, string folder = "SBBOMB")
    {
        byte[] source = File.ReadAllBytes(s.Source), target = (byte[])s.Target.Clone();
        for (int i = 21 * 2352 + 16; i < 21 * 2352 + 200; i++) target[i] ^= 0x21;
        byte[] patch = BpsWriter.Simple(source, target);
        string json = $$"""{"version":1,"games":[{"match_id":"{{matchId:X8}}","title":"SATURN BOMBERMAN","seats":10,"min_players":2,"per_saturn":2,"folder":"{{folder}}","patches":[{"url":"{{rel}}","patch_crc32":"{{Bps.Crc(patch.AsSpan(0, patch.Length - 4)):X8}}","source":{"crc32":"{{Bps.Crc(source):X8}}","size":{{source.Length}}},"target":{"crc32":"{{Bps.Crc(target):X8}}","size":{{target.Length}}},"file":"{{PatchFile}}"}]}]}""";
        var list = OnlineGames.Parse(json, "fetched")!;
        Assert.Equal(0, list.Dropped);
        return (list, patch, target);
    }

    [Fact]
    public async Task A_bundled_patch_is_used_with_no_network_at_all()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var http = Offline();
        var src = new PatchSources(rel => rel == "patches/sbbomb.bps" ? s.Patch : null, NoList, Path.Combine(t.Dir, "kept"));
        await OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default, src);
        Assert.Empty(http.Asked);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB", PatchFile)));
        Assert.False(Directory.Exists(Path.Combine(t.Dir, "kept")));                      // a bundled patch is not copied
    }

    [Fact]
    public async Task A_404_for_a_republished_game_makes_no_disc_and_says_to_go_online_once()
    {
        using var t = new TempCard();
        var s = Make(t);
        var (newer, _, _) = Newer(s, "patches/sbbomb-v2.bps", 0x0BADF00D);           // a new match id, patch CRC32 and target
        var found = Assert.Single(OnlinePatcher.Find(newer, s.Images));
        var http = Offline();
        var src = new PatchSources(rel => rel == "patches/sbbomb.bps" ? s.Patch : null, s.Games, null);
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default, src));
        Assert.Equal("This game was updated; connect to the internet once to get its new patch.", e.Message);
        Assert.Equal([OnlineGames.Base + "patches/sbbomb-v2.bps"], http.Asked);
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames")));   // never the older disc
    }

    [Fact]
    public async Task A_404_falls_back_silently_to_the_bundled_patch_when_it_is_the_same_one()
    {
        using var t = new TempCard();
        var s = Make(t);
        // the list in use names the bundled patch (same match id, patch CRC32, target) at another path the feed lacks
        var entry = s.Games.Games.Single();
        var moved = new OnlineGames { Games = [entry with { Patches = [entry.Patches[0] with { Url = OnlineGames.Base + "patches/sbbomb-moved.bps" }] }], Origin = "fetched" };
        var found = Assert.Single(OnlinePatcher.Find(moved, s.Images));
        var http = Offline();
        var made = await OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default,
                                                 new PatchSources(rel => rel == "patches/sbbomb.bps" ? s.Patch : null, s.Games, null));
        Assert.Equal([OnlineGames.Base + "patches/sbbomb-moved.bps"], http.Asked);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", "SBBOMB", PatchFile)));
        Assert.Equal(0xE5C67C32u, made.Game.MatchId);
    }

    /// <summary>Saturn Bomberman before and after switchboard PR #6 (a new hook: a new match id and a new patch), against
    /// the app's real bundled list and patch, the feed offline.</summary>
    [Fact]
    public async Task Bomberman_pre_6_is_made_offline_but_post_6_waits_for_its_new_patch()
    {
        var bm = OnlineGames.Bundled.Games.Single(g => g.Title == "SATURN BOMBERMAN");
        var pre = bm.Patches.Single();
        var http = Offline();
        var (g1, p1, b1) = await OnlinePatcher.GetPatchAsync(new HttpClient(http), bm, pre, PatchSources.Embedded());
        Assert.Empty(http.Asked);
        Assert.Equal((bm, pre), (g1, p1));
        Assert.Equal(pre.PatchCrc, Bps.Header(b1).PatchCrc);
        // post-#6: the feed's list names the new disc; its patch cannot be had and the bundled one is the old disc
        var post = bm with { MatchId = 0x6E6E6E6E, Patches = [pre with { PatchCrc = 0x12345678, TargetCrc = 0x9ABCDEF0 }] };
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.GetPatchAsync(new HttpClient(Offline()), post, post.Patches[0], PatchSources.Embedded()));
        Assert.Equal(OnlinePatcher.UpdatedMessage, e.Message);
        // only the id moved (a list that renumbers the same patch): still not the bundled entry, so not made from it either
        var renumbered = bm with { MatchId = 0x6E6E6E6E, Patches = [pre with { Url = OnlineGames.Base + "patches/saturn-bomberman-6.bps" }] };
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.GetPatchAsync(new HttpClient(Offline()), renumbered, renumbered.Patches[0], PatchSources.Embedded()));
    }

    [Fact]
    public async Task A_fetched_patch_with_a_bad_checksum_is_rejected_and_never_kept()
    {
        using var t = new TempCard();
        var s = Make(t);
        var (newer, patch, _) = Newer(s, "patches/sbbomb-v2.bps");
        var found = Assert.Single(OnlinePatcher.Find(newer, s.Images));
        string kept = Path.Combine(t.Dir, "kept");
        foreach (var bad in new[] { Flip(patch, 40), Flip(patch, patch.Length - 1), s.Patch })    // damaged, its own CRC changed, another patch
        {
            var http = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(bad) });
            // nothing bundled for this game: refused, nothing written or kept
            await Assert.ThrowsAsync<OnlinePatchException>(() =>
                OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default, new PatchSources(_ => null, NoList, kept)));
            Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames")));
            Assert.False(Directory.Exists(kept) && Directory.EnumerateFileSystemEntries(kept).Any());
        }
        // the app's older bundled patch for the game is not a stand-in for the newer one either
        var http2 = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(Flip(patch, 40)) });
        Assert.Contains("CRC32", (await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(http2), new CardFs(s.Card), found, default,
                                      new PatchSources(rel => rel == "patches/sbbomb.bps" ? s.Patch : null, s.Games, kept)))).Message);
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames")));
        Assert.False(Directory.Exists(kept) && Directory.EnumerateFileSystemEntries(kept).Any());
    }

    static byte[] Flip(byte[] b, int at) { var c = (byte[])b.Clone(); c[at] ^= 1; return c; }

    [Fact]
    public async Task A_new_game_from_the_feed_downloads_verifies_and_then_works_offline()
    {
        using var t = new TempCard();
        var s = Make(t);
        // a game the bundled list does not have: its own folder, its patch only on the feed
        var (newer, patch, target) = Newer(s, "patches/new-game.bps", 0x00C0FFEE, "NEWGAME");
        var found = Assert.Single(OnlinePatcher.Find(newer, s.Images));
        string kept = Path.Combine(t.Dir, "kept");
        var src = new PatchSources(_ => null, s.Games, kept);
        var http = new FakeHttp(r => r.RequestUri!.ToString() == OnlineGames.Base + "patches/new-game.bps"
            ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(patch) } : new HttpResponseMessage(HttpStatusCode.NotFound));
        await OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default, src);
        Assert.Equal([OnlineGames.Base + "patches/new-game.bps"], http.Asked);
        Assert.Equal(target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", "NEWGAME", PatchFile)));
        Assert.Equal(patch, File.ReadAllBytes(Path.Combine(kept, "new-game.bps")));
        // offline afterwards: the kept patch, no request
        Directory.Delete(Path.Combine(s.Card, "AetherOnlineGames"), true);
        var off = Offline();
        await OnlinePatcher.MakeAsync(new HttpClient(off), new CardFs(s.Card), found, default, src);
        Assert.Empty(off.Asked);
        Assert.Equal(target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", "NEWGAME", PatchFile)));
        // a kept copy that no longer verifies is passed over, and offline with nothing else that is an error
        File.WriteAllBytes(Path.Combine(kept, "new-game.bps"), Flip(patch, 40));
        Directory.Delete(Path.Combine(s.Card, "AetherOnlineGames"), true);
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Offline()), new CardFs(s.Card), found, default, src));
    }

    const string BackupBomberman = @"G:\SATIATOR BACKUP\Saturn Bomberman (USA) (1S)";

    /// <summary>The real thing, offline: the user's own Saturn Bomberman (read only) patched with the committed patch
    /// bundled in the app, the feed never asked. Skipped when the user's backup card is not attached.</summary>
    [SkippableFact]
    public async Task The_bundled_patch_makes_the_real_disc_offline()
    {
        Skip.IfNot(Directory.Exists(BackupBomberman), "the user's backup card is not attached (no retail image to patch)");
        var list = OnlineGames.Bundled;
        var found = Assert.Single(OnlinePatcher.Survey(list, BackupBomberman).Found, f => f.Game.Title == "SATURN BOMBERMAN");
        using var t = new TempCard();
        var http = Offline();
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(http), found, Path.Combine(t.Dir, "work"));
        Assert.Empty(http.Asked);
        Assert.Equal((found.Patch.TargetSize, found.Patch.TargetCrc), (new FileInfo(d.Track1Temp).Length, Bps.Crc(File.ReadAllBytes(d.Track1Temp))));
    }
}
