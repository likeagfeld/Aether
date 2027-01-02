// Aether Card Manager, GPL-3.0-or-later.
// The feed (online/aether/games.json) as the Card Manager reads it: the repository's copy (imported from
// R11/switchboard at 74e937f, 2026-12-15) and its real patches. Since
// 1b52444 every disc is built once (one front, in AetherOnlineGames/<display_name>); the feed's own fields did not change.
// Checks: every entry reads, the ready ones are offered with their real patches, the card folder is the display name,
// update detection and the rename offer key on the single Track 01 md5, and ONLINE.MAN records it.
// AETHER_RETAIL_IMAGES=<folder of retail images>: also makes each offered game found there with its real patch and checks
// the made Track 01 against the feed's target md5 (no game data in the repo; skipped otherwise).
using System.Net;
using System.Security.Cryptography;
using System.Text.Json;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class LiveFeedTests
{
    static readonly string FeedFile = Repo.P("online/aether/games.json");
    static readonly string[] Ready = ["SBASTAL", "SBBATS", "SBBLAST", "SBBOMB", "SBBR", "SBCHO", "SBCOTTON", "SBDDP", "SBDEC", "SBDHL", "SBDUKE", "SBELEV",
                                             "SBFPS", "SBFV", "SBGAREG", "SBGFORCE", "SBGH", "SBKER4", "SBMANX", "SBMEGA", "SBNIGHT", "SBOASIS", "SBPARO", "SBPUZZ",
                                             "SBRALJ", "SBRSG", "SBSALA", "SBSFA", "SBSONR", "SBSTREET", "SBTANK", "SBTDD3", "SBVF2", "SBVON", "SBVRACE", "SBWC2",
                                             "SBWH4"];

    static FakeHttp Web() => new(r =>
    {
        string u = r.RequestUri!.ToString();
        if (u == AetherFeed.Url) return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(File.ReadAllBytes(FeedFile)) };
        if (u.StartsWith(AetherFeed.Base + "patches/", StringComparison.Ordinal) || u.StartsWith(AetherFeed.Base + "rooms/", StringComparison.Ordinal))
        {
            string f = Repo.P("online/aether/" + u[AetherFeed.Base.Length..]);
            if (File.Exists(f)) return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(File.ReadAllBytes(f)) };
        }
        return new HttpResponseMessage(HttpStatusCode.NotFound);
    });

    static JsonElement[] Entries()
    {
        using var doc = JsonDocument.Parse(File.ReadAllBytes(FeedFile));
        return [.. doc.RootElement.GetProperty("games").EnumerateArray().Select(e => e.Clone())];
    }

    [Fact]
    public void Every_entry_of_the_feed_reads_and_the_ready_ones_are_offered()
    {
        var list = AetherFeed.Parse(File.ReadAllText(FeedFile))!;
        Assert.NotNull(list);
        var all = Entries();
        Assert.Equal(37, all.Length);
        Assert.Equal(Ready, list.Offered.Select(g => g.Disc).Order(StringComparer.Ordinal));
        // the rest are left out only for not being ready: none fails to read
        Assert.Equal(all.Length - Ready.Length, list.Notes.Count);
        Assert.All(list.Notes, n => Assert.EndsWith(": not ready yet", n));
        foreach (var g in list.Offered)
        {
            var e = all.Single(x => x.GetProperty("disc").GetString() == g.Disc);
            Assert.Equal(e.GetProperty("display_name").GetString(), g.DisplayName);
            Assert.EndsWith(" (Aether)", g.DisplayName);
            Assert.Equal(e.GetProperty("target").GetProperty("track01_md5").GetString(), g.TargetMd5);
        }
    }

    [Fact]
    public async Task The_feed_loads_with_its_real_patches_and_names_each_card_folder_by_its_display_name()
    {
        using var t = new TempCard();
        var got = await AetherFeed.LoadAsync(new HttpClient(Web()), t.Dir);
        Assert.Equal("fetched", got.Origin);
        Assert.Equal(Ready, got.Games.Select(g => g.Disc!).Order(StringComparer.Ordinal));
        Assert.All(got.Notes, n => Assert.EndsWith(": not ready yet", n));                 // every patch fetched, sha256 and source size right
        var names = got.Games.ToDictionary(g => g.Disc!, OnlineNames.For);
        Assert.Equal("Saturn Bomberman (Aether)", names["SBBOMB"]);
        Assert.Equal("Die Hard Arcade (Aether)", names["SBDHL"]);
        Assert.Equal("Guardian Heroes (Aether)", names["SBGH"]);
        Assert.Equal("Winter Heat (Aether)", names["SBWH4"]);
        // joined with the pinned games.json: every offered game is a lockstep disc there with the feed's seats
        var joined = got.WithSwitchboard();
        foreach (var g in got.Games)
        {
            var sb = SwitchboardManifest.Embedded.Playable()[g.MatchId];
            Assert.Equal(("lockstep", sb.Disc), (sb.Method, g.Disc));
            Assert.Equal(g.TargetMd5, sb.Track01Md5);                                       // the feed's target is the one build's md5
        }
        Assert.Equal(got.Games.Select(g => g.MatchId), joined.Games.Take(got.Games.Count).Select(g => g.MatchId));
    }

    [Fact]
    public async Task Updates_and_the_rename_offer_key_on_the_single_md5_and_the_display_name()
    {
        using var t = new TempCard();
        var feed = await AetherFeed.LoadAsync(new HttpClient(Web()), t.Dir);
        var gh = feed.Games.Single(g => g.Disc == "SBGH");
        using var c = new TempCard();
        string root = OnlineRenameTests.NewCard(c);
        // Guardian Heroes under an old code folder: renamed to its display name
        string cue = OnlineRenameTests.Disc(root, "SBGH", "SBGH SWITCHBOARD", gh.MatchId, "GUARDIAN HEROES");
        var item = Assert.Single(OnlineRename.Plan(root, feed));
        Assert.Equal(("AetherOnlineGames/SBGH", "AetherOnlineGames/Guardian Heroes (Aether)", (string?)null), (item.OldFolder, item.NewFolder, item.Skip));
        // ONLINE.MAN says its Track 01 is another build: an update; the feed's md5: none
        string t1 = Path.Combine(Path.GetDirectoryName(cue)!, "SBGH SWITCHBOARD (Track 01).bin");
        void Man(string md5) => File.WriteAllText(Path.Combine(root, "aether", OnlineManifest.Name),
            """{"format":2,"discs":1}""".PadRight(OnlineManifest.Head - 1) + "\n"
            + $$"""{"disc":"SBGH","match_id":"{{gh.MatchId:X8}}","track01":"/AetherOnlineGames/SBGH/SBGH SWITCHBOARD (Track 01).bin","track01_md5":"{{md5}}"}""".PadRight(OnlineManifest.Rec - 1) + "\n");
        Man(Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(t1))));
        var u = Assert.Single(OnlineUpdates.Find(feed, root));
        Assert.Equal(("SBGH", "/AetherOnlineGames/SBGH"), (u.Game.Disc, u.Folder));
        Assert.Equal("Update available: " + gh.Version + " - " + gh.Changes, u.Text);
        Man(gh.TargetMd5!);
        Assert.Empty(OnlineUpdates.Find(feed, root));
        // already under its display name: nothing to rename
        using var c2 = new TempCard();
        string root2 = OnlineRenameTests.NewCard(c2);
        OnlineRenameTests.Disc(root2, "Guardian Heroes (Aether)", "Guardian Heroes (Aether)", gh.MatchId, "GUARDIAN HEROES");
        Assert.Empty(OnlineRename.Plan(root2, feed));
    }

    [Fact]
    public void ONLINE_MAN_records_a_disc_at_the_pins_single_md5_with_the_pins_build_commit()
    {
        using var c = new TempCard();
        string root = OnlineRenameTests.NewCard(c);
        string cue = OnlineRenameTests.Disc(root, "Guardian Heroes (Aether)", "Guardian Heroes (Aether)", 0xA154E673, "GUARDIAN HEROES");
        string t1 = Path.Combine(Path.GetDirectoryName(cue)!, "Guardian Heroes (Aether) (Track 01).bin");
        string md5 = Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(t1)));
        // the pinned games.json, with this disc's Track 01 as SBGH's one md5 (as a disc made from the feed's patch is)
        string pinned = File.ReadAllText(Repo.P("online/games.json"));
        Assert.DoesNotContain("track01_md5_aether", pinned);
        var e = SwitchboardManifest.Embedded;
        var m = e with { Discs = [.. e.Discs.Select(d => d.Disc == "SBGH" ? d with { Track01Md5 = md5 } : d)] };
        var data = OnlineManifest.Build(root, new DateTime(2026, 12, 14, 12, 0, 0, DateTimeKind.Utc), m, "0.3-beta1-abc1234")!;
        using var head = JsonDocument.Parse(data.AsMemory(0, OnlineManifest.Head));
        Assert.Equal("807eea8", head.RootElement.GetProperty("switchboard_commit").GetString());
        var d = Assert.Single(OnlineManifest.Records(data)!);
        Assert.Equal(new OnlineManifest.Record("SBGH", "A154E673", "/AetherOnlineGames/Guardian Heroes (Aether)/Guardian Heroes (Aether) (Track 01).bin", md5), d);
    }

    // The real thing, when retail images are named: each offered game found among them is made with its real patch, and
    // the made Track 01 is the feed's target md5.
    [Fact]
    public async Task Real_retail_images_make_the_feeds_target_track_01()
    {
        string? dir = Environment.GetEnvironmentVariable("AETHER_RETAIL_IMAGES");
        if (dir == null || !Directory.Exists(dir)) return;
        using var t = new TempCard();
        var feed = await AetherFeed.LoadAsync(new HttpClient(Web()), Path.Combine(t.Dir, "app"));
        var found = OnlinePatcher.Find(feed, dir);
        Assert.NotEmpty(found);
        string card = Path.Combine(t.Dir, "card");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        foreach (var f in found)
        {
            var made = await OnlinePatcher.MakeAsync(new HttpClient(Web()), new CardFs(card), f);
            string name = OnlineNames.For(f.Game);
            Assert.Equal($"/AetherOnlineGames/{name}", made.Folder);
            string t1 = Path.Combine(card, "AetherOnlineGames", name, name + " (Track 01).bin");
            using var s = File.OpenRead(t1);
            Assert.Equal(f.Game.TargetMd5, Convert.ToHexStringLower(MD5.HashData(s)));
        }
    }

    // The real thing, when a folder of discs made from an earlier feed is named: on a card each takes the newest room
    // program in place, is then the feed's disc byte for byte, and has no update left.
    [Fact]
    public async Task Real_older_discs_take_the_newest_room_program_in_place()
    {
        string? dir = Environment.GetEnvironmentVariable("AETHER_OLDER_DISCS");
        if (dir == null || !Directory.Exists(dir)) return;
        using var t = new TempCard();
        var feed = await AetherFeed.LoadAsync(new HttpClient(Web()), Path.Combine(t.Dir, "app"));
        var discs = Directory.GetDirectories(dir).Where(d => feed.Games.Any(g => OnlineNames.For(g) == Path.GetFileName(d))).ToList();
        Assert.NotEmpty(discs);
        foreach (var disc in discs)
        {
            using var c = new TempCard();
            string name = Path.GetFileName(disc), root = OnlineRenameTests.NewCard(c), to = Path.Combine(root, "AetherOnlineGames", name);
            Directory.CreateDirectory(to);
            foreach (var f in Directory.GetFiles(disc)) File.Copy(f, Path.Combine(to, Path.GetFileName(f)));
            // the card's list as it was written while that room program still played
            OnlineManifest.Write(root, rooms: feed.RoomGames.Select(g => g with { Rows = g.Rows.Select(r => r.State == "retired" ? r with { State = "fine" } : r).ToArray() }).ToList());
            var u = Assert.Single(RoomUpdates.Find(feed, root));
            Assert.True(RoomUpdates.Update(new CardFs(root), u, File.ReadAllBytes(Repo.P("online/aether/" + u.Program.File))));
            string t1 = Directory.GetFiles(to, "*(Track *1).bin").Order().First();
            using (var s = File.OpenRead(t1))
                Assert.Equal(feed.Games.Single(g => OnlineNames.For(g) == name).TargetMd5, Convert.ToHexStringLower(MD5.HashData(s)));
            Assert.Empty(RoomUpdates.Find(feed, root));
            OnlineManifest.Write(root, rooms: feed.RoomGames);
            Assert.Empty(OnlineUpdates.Find(feed, root));
        }
    }
}
