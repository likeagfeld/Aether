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
    const string PatchFile = "SBBOMB (Track 01).bin";           // the feed's file name: not the card's
    const string Name = "Saturn Bomberman (Aether)";            // the feed's display_name: the card's folder and files
    const string T1 = Name + " (Track 01).bin";
    static readonly string PatchUrl = AetherFeed.Base + "patches/sbbomb.bps";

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
        return new Setup(card, images, src, target, patch, WithSha(ListFixture.Parse(json, "test")!, patch));
    }

    /// <summary>The list's games as the feed gives them: each with its patch's sha256.</summary>
    static OnlineGames WithSha(OnlineGames list, byte[] patch) => new()
    {
        Games = [.. list.Games.Select(g => g with { PatchSha256 = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(patch)),
                                                    DisplayName = g.Folder == "SBBOMB" ? Name : g.DisplayName })],
        Origin = list.Origin,
    };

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
        // the card's folder and files take the game's name (the feed's display_name), never the disc code or the patch's file
        string dir = Path.Combine(s.Card, "AetherOnlineGames", Name);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(dir, T1)));                   // Track 01: the feed's target, unchanged
        Assert.Equal(TempCard.DataBytes(3, 2352 * 4), File.ReadAllBytes(Path.Combine(dir, Name + " (Track 02).bin")));
        Assert.Equal($"FILE \"{T1}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                     $"FILE \"{Name} (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n",
                     File.ReadAllText(Path.Combine(dir, Name + ".cue")));
        Assert.Equal([Name + " (Track 01).bin", Name + " (Track 02).bin", Name + ".cue"], Directory.GetFiles(dir).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
        Assert.Equal($"/AetherOnlineGames/{Name}", made.Folder);
        Assert.Equal($"/AetherOnlineGames/{Name}/{Name}.cue", made.Cue);
        Assert.Equal([$"E5C67C32 10 2 2 AetherOnlineGames/{Name}/\tSATURN BOMBERMAN\n"], OnlineIndex.Lines(s.Card, s.Games));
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
        Assert.Contains("patch is damaged", (await Assert.ThrowsAsync<OnlinePatchException>(() =>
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
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames", Name)));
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
        Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames", Name)));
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
        Assert.False(Directory.Exists(Path.Combine(online, Name)));                   // RED before: a half disc here
        Assert.All(Directory.EnumerateDirectories(online), x => Assert.StartsWith(".", Path.GetFileName(x)));
        Assert.Empty(Core.Card.OnlineIndex.Lines(s.Card));
        Assert.Null(OnlinePatcher.SameGameOnCard(s.Card, found.Game.MatchId));
        // the card back, the image whole: the next make clears the leftover and writes the disc
        File.WriteAllBytes(track2, keep);
        var again = new List<string>();
        OnlinePatcher.WriteDisc(new CardFs(s.Card), d, again);
        Assert.Equal([Name], Directory.EnumerateDirectories(online).Select(Path.GetFileName));
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, Name, T1)));
        Assert.All(again, p => Assert.StartsWith(Path.Combine(online, Name), p));     // the undo list names the final paths
    }

    // The card's name for a game is unique among its folders: another game's (or the user's) folder already called that
    // keeps its name, and the disc goes to "<name> (2)".
    [Fact]
    public async Task A_folder_of_the_name_holding_something_else_gets_the_disc_beside_it_as_name_2()
    {
        using var t = new TempCard();
        var s = Make(t);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        string other = Path.Combine(online, Name);
        Directory.CreateDirectory(other);
        File.WriteAllText(Path.Combine(other, "notes.txt"), "mine");
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var made = await OnlinePatcher.MakeAsync(new HttpClient(Serve(s.Patch)), new CardFs(s.Card), found);
        Assert.Equal($"/AetherOnlineGames/{Name} (2)", made.Folder);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, Name + " (2)", Name + " (2) (Track 01).bin")));
        Assert.Equal(["notes.txt"], Directory.GetFiles(other).Select(f => Path.GetFileName(f)));   // untouched
        Assert.Equal("mine", File.ReadAllText(Path.Combine(other, "notes.txt")));
    }

    // A folder of the disc's name appearing between Make and the write (Save changes): refused, nothing written over.
    [Fact]
    public async Task A_folder_of_the_name_that_appears_before_the_write_is_refused()
    {
        using var t = new TempCard();
        var s = Make(t);
        var found = Assert.Single(OnlinePatcher.Find(s.Games, s.Images));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(Serve(s.Patch)), found, Path.Combine(t.Dir, "work"), default, null,
                                                 OnlinePatcher.CardNames(s.Card));
        Assert.Equal("AetherOnlineGames/" + Name, d.To);
        string there = Path.Combine(s.Card, "AetherOnlineGames", Name);
        Directory.CreateDirectory(there);
        File.WriteAllText(Path.Combine(there, "x.txt"), "x");
        Assert.Contains("already on the card", Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), d, [])).Message);
        Assert.Equal(["x.txt"], Directory.GetFiles(there).Select(f => Path.GetFileName(f)));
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

    // ----- where the patch comes from: kept by its sha256, else the feed (PatchSources) -----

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
        return (WithSha(ListFixture.Parse(json, "fetched")!, patch), patch, target);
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
            // not the feed's sha256: refused, nothing written or kept
            await Assert.ThrowsAsync<OnlinePatchException>(() =>
                OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default, PatchSources.Feed(kept)));
            Assert.False(Directory.Exists(Path.Combine(s.Card, "AetherOnlineGames")));
            Assert.False(Directory.Exists(kept) && Directory.EnumerateFileSystemEntries(kept).Any());
        }
    }

    static byte[] Flip(byte[] b, int at) { var c = (byte[])b.Clone(); c[at] ^= 1; return c; }

    [Fact]
    public async Task A_new_game_from_the_feed_downloads_verifies_and_then_works_offline()
    {
        using var t = new TempCard();
        var s = Make(t);
        // a game with its own folder, its patch only on the feed
        var (newer, patch, target) = Newer(s, "patches/new-game.bps", 0x00C0FFEE, "NEWGAME");
        var found = Assert.Single(OnlinePatcher.Find(newer, s.Images));
        string kept = Path.Combine(t.Dir, "kept");
        var src = PatchSources.Feed(kept);
        var http = new FakeHttp(r => r.RequestUri!.ToString() == AetherFeed.Base + "patches/new-game.bps"
            ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(patch) } : new HttpResponseMessage(HttpStatusCode.NotFound));
        await OnlinePatcher.MakeAsync(new HttpClient(http), new CardFs(s.Card), found, default, src);
        Assert.Equal([AetherFeed.Base + "patches/new-game.bps"], http.Asked);
        Assert.Equal(target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", "SATURN BOMBERMAN (Aether)", "SATURN BOMBERMAN (Aether) (Track 01).bin")));
        Assert.Equal(patch, AetherFeed.KeptPatch(kept, found.Game));                      // kept by its sha256
        // offline afterwards: the kept patch, no request
        Directory.Delete(Path.Combine(s.Card, "AetherOnlineGames"), true);
        var off = Offline();
        await OnlinePatcher.MakeAsync(new HttpClient(off), new CardFs(s.Card), found, default, src);
        Assert.Empty(off.Asked);
        Assert.Equal(target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", "SATURN BOMBERMAN (Aether)", "SATURN BOMBERMAN (Aether) (Track 01).bin")));
        // a kept copy that no longer verifies is passed over, and offline with nothing else that is an error
        File.WriteAllBytes(Path.Combine(kept, AetherFeed.PatchDir, found.Game.PatchSha256 + ".bps"), Flip(patch, 40));
        Directory.Delete(Path.Combine(s.Card, "AetherOnlineGames"), true);
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Offline()), new CardFs(s.Card), found, default, src));
    }

}
