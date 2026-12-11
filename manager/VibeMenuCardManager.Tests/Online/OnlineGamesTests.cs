// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online games list: bundled (the repo's online/games/aether_online_games.json), fetched from main at
// start-up and kept, and the seats it gives ONLINE.IDX.
using System.Net;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineGamesTests
{
    static string Game(string id, string title, int seats, int min, int per, string folder, string patches = "[]") =>
        $$"""{"match_id":"{{id}}","title":"{{title}}","title_keys":["{{title}}"],"seats":{{seats}},"min_players":{{min}},"per_saturn":{{per}},"mode":"relay","folder":"{{folder}}","base":[],"patches":{{patches}}}""";

    static string List(params string[] games) => $$"""{"version":1,"games":[{{string.Join(",", games)}}]}""";

    static string Patch(string url) =>
        $$"""[{"url":"{{url}}","patch_crc32":"01020304","source":{"crc32":"0A0B0C0D","size":1000},"target":{"crc32":"11121314","size":1200},"file":"X (Track 01).bin"}]""";

    [Fact]
    public void The_bundled_list_is_the_repos_file()
    {
        Assert.Equal(File.ReadAllBytes(Repo.P("online/games/aether_online_games.json")), OnlineGames.BundledBytes());
        var b = OnlineGames.Bundled;
        Assert.Equal("bundled", b.Origin);
        var bm = b.Games.Single(g => g.Title == "SATURN BOMBERMAN");
        Assert.Equal(("SATURN BOMBERMAN", 10, 2, 2, "Saturn Bomberman (USA)"), (bm.Title, bm.Seats, bm.MinPlayers, bm.PerSaturn, bm.Folder));
        var b0 = bm.Base.Single();
        Assert.Equal(("MK-81070", "U", "V1.003"), (b0.Product, b0.Region, b0.Version));
        Assert.Equal("Saturn Bomberman (USA) (1S)", b0.Redump);
        Assert.Equal((143399088L, 0x5019CBB1u), (b0.Track01Size, b0.Track01Crc!.Value));
        // the four lockstep ports made from XBAND builds are out until re-ported onto retail discs (OnlineIndex.Withdrawn)
        Assert.DoesNotContain(b.Games, g => g.Title.StartsWith("KERIOTOSSE", StringComparison.Ordinal) || OnlineIndex.IsWithdrawn(g.Title));
        // every game's match id is the repo file's own (a rebuilt disc gets a new one: read, not pinned here)
        using (var doc = System.Text.Json.JsonDocument.Parse(File.ReadAllText(Repo.P("online/games/aether_online_games.json"))))
        {
            var ids = doc.RootElement.GetProperty("games").EnumerateArray()
                         .ToDictionary(g => g.GetProperty("title").GetString()!, g => Convert.ToUInt32(g.GetProperty("match_id").GetString(), 16));
            Assert.Equal(ids.Count, b.Games.Count);
            Assert.All(b.Games, g => Assert.Equal(ids[g.Title], g.MatchId));
            Assert.Equal(ids.Count, ids.Values.Distinct().Count());                     // one id a game, none zero (the reader drops 0)
        }
        // every published patch is the list's own folder's, against its game's Redump Track 01 (aae8907: Saturn Bomberman's)
        Assert.All(b.Games.SelectMany(g => g.Patches.Select(p => (g, p))), x =>
        {
            Assert.StartsWith(OnlineGames.Base + "patches/", x.p.Url, StringComparison.Ordinal);
            Assert.Contains(x.g.Base, bb => bb.Track01Crc == x.p.SourceCrc && bb.Track01Size == x.p.SourceSize);
            Assert.True(File.Exists(Repo.P("online/games/" + x.p.Url[OnlineGames.Base.Length..])), x.p.Url);
        });
        Assert.Single(bm.Patches);
        // and every one is bundled, byte for byte the repo's file, and is the patch its entry describes: Make disc needs no network
        Assert.All(b.Games.SelectMany(g => g.Patches), p =>
        {
            string rel = OnlineGames.Rel(p.Url)!;
            var bundled = OnlineGames.BundledPatch(rel);
            Assert.NotNull(bundled);
            Assert.Equal(File.ReadAllBytes(Repo.P("online/games/" + rel)), bundled);
            Assert.Null(OnlinePatcher.Verify(bundled!, p));
        });
        Assert.Equal(Directory.GetFiles(Repo.P("online/games/patches"), "*.bps").Select(f => "patches/" + Path.GetFileName(f)).Order(),
                     OnlineGames.BundledPatchNames().Order());
        Assert.Equal(0, b.Dropped);
        // each game's display name, ONLINE.IDX's title only for a disc with no payload title (OnlineIndex.Lines)
        Assert.Equal(new Dictionary<uint, string?>
        {
            [0x20EB4DDD] = "Saturn Bomberman", [0xFE60B651] = "Die Hard Arcade", [0x5AD43FB7] = "Winter Heat",
        }, b.Games.ToDictionary(g => g.MatchId, g => g.Name));
    }

    [Fact]
    public void A_games_name_is_optional()
    {
        static string Named(string id, string name) => Game(id, "T" + id, 2, 2, 1, "F" + id).TrimEnd('}') + ",\"name\":" + name + "}";
        var g = OnlineGames.Parse(List(Named("00000001", "\"Die Hard Arcade\""), Named("00000002", "\"  \""), Named("00000003", "5"),
                                       Game("00000004", "PLAIN", 2, 2, 1, "P")), "x")!;
        Assert.Equal(["Die Hard Arcade", null, null, null], g.Games.Select(x => x.Name));
    }

    [Fact]
    public void The_list_gives_ONLINE_IDX_its_seats_and_the_built_in_table_the_rest()
    {
        using var t = new TempCard();
        string card = Path.Combine(t.Dir, "card");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBGH"), "SBGH", 0x1DC88C5E, "GUARDIAN HEROES");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBNEW"), "SBNEW", 0x1234, "NEW GAME");
        var games = OnlineGames.Parse(List(Game("E5C67C32", "BOMBERMAN", 8, 2, 2, "SBBOMB"), Game("00001234", "NEW GAME", 4, 3, 1, "SBNEW")), "test")!;
        Assert.Equal(["E5C67C32 8 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", "1DC88C5E 6 2 1 AetherOnlineGames/SBGH/\tGUARDIAN HEROES\n",
                      "00001234 4 3 1 AetherOnlineGames/SBNEW/\tNEW GAME\n"], OnlineIndex.Lines(card, games));
        // with no list given: the bundled one, which agrees with the built-in table (and tools/omsat/online_idx.py)
        Assert.Equal(["E5C67C32 10 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", "1DC88C5E 6 2 1 AetherOnlineGames/SBGH/\tGUARDIAN HEROES\n",
                      "00001234 2 2 1 AetherOnlineGames/SBNEW/\tNEW GAME\n"], OnlineIndex.Lines(card));
    }

    [Fact]
    public void A_newer_format_or_a_body_that_does_not_read_is_not_taken()
    {
        Assert.Null(OnlineGames.Parse("""{"version":2,"games":[]}""", "x"));
        Assert.Null(OnlineGames.Parse("<html>404</html>", "x"));
        Assert.Null(OnlineGames.Parse("""{"games":[]}""", "x"));
        var g = OnlineGames.Parse(List(Game("E5C67C32", "OK", 2, 2, 1, "OK"), Game("XYZ", "BAD ID", 2, 2, 1, "B"),
                                       Game("00000002", "BAD FOLDER", 2, 2, 1, "../x"), Game("00000003", "MIN OVER SEATS", 2, 3, 1, "C")), "x")!;
        Assert.Equal(["OK"], g.Games.Select(x => x.Title));
    }

    [Fact]
    public void A_patch_from_anywhere_but_the_repos_online_games_folder_is_left_out()
    {
        string ok = OnlineGames.Base + "patches/x.bps";
        foreach (var bad in new[] { "https://example.com/x.bps", "https://raw.githubusercontent.com/someone/else/main/online/games/x.bps",
                                    OnlineGames.Base + "../../x.bps", OnlineGames.Base + "x.bps?y" })
            Assert.Empty(OnlineGames.Parse(List(Game("00000001", "G", 2, 2, 1, "G", Patch(bad))), "x")!.Games.Single().Patches);
        var p = OnlineGames.Parse(List(Game("00000001", "G", 2, 2, 1, "G", Patch(ok))), "x")!.Games.Single().Patches.Single();
        Assert.Equal((ok, 0x01020304u, 0x0A0B0C0Du, 1000L, 0x11121314u, 1200L), (p.Url, p.PatchCrc, p.SourceCrc, p.SourceSize, p.TargetCrc, p.TargetSize));
        Assert.Equal("https://raw.githubusercontent.com/likeagfeld/Aether/main/online/games/aether_online_games.json", OnlineGames.Url);
        // a url relative to the feed is resolved against it (moving the feed is one constant); one that climbs out is not
        Assert.Equal(ok, OnlineGames.Parse(List(Game("00000001", "G", 2, 2, 1, "G", Patch("patches/x.bps"))), "x")!.Games.Single().Patches.Single().Url);
        foreach (var bad in new[] { "../x.bps", "/x.bps", "patches/../x.bps", "patches/x.bps?y" })
        {
            var g = OnlineGames.Parse(List(Game("00000001", "G", 2, 2, 1, "G", Patch(bad))), "x")!;
            Assert.Empty(g.Games.Single().Patches);
            Assert.Equal(1, g.Dropped);
        }
    }

    [Fact]
    public async Task A_fetch_keeps_what_reads_and_nothing_else()
    {
        using var t = new TempCard();
        string dir = Path.Combine(t.Dir, "appdata"), kept = Path.Combine(dir, OnlineGames.CacheName);
        Assert.Equal("bundled", OnlineGames.Load(dir).Origin);
        long rev = OnlineGames.Bundled.Revision + 1;
        string body = List(Game("00000077", "FETCHED", 3, 2, 1, "F")).Replace("\"version\":1,", $"\"version\":1,\"revision\":{rev},");
        var fake = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(body) });
        var got = await OnlineGames.FetchAsync(new HttpClient(fake), dir);
        Assert.Equal([OnlineGames.Url], fake.Asked);
        Assert.Equal("FETCHED", got!.Games.Single().Title);
        Assert.Equal(body, File.ReadAllText(kept));
        Assert.Equal(("cache", "FETCHED"), (OnlineGames.Load(dir).Origin, OnlineGames.Load(dir).Games.Single().Title));
        foreach (var answer in new Func<HttpRequestMessage, HttpResponseMessage>[]
                 { _ => new HttpResponseMessage(HttpStatusCode.NotFound), _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("not json") },
                   _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("""{"version":9,"games":[]}""") },
                   // an entry that does not verify (a bad id; a patch from elsewhere): the whole list is not taken
                   _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(List(Game("00000077", "FETCHED", 3, 2, 1, "F"), Game("XYZ", "BAD", 2, 2, 1, "B"))) },
                   _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(List(Game("00000077", "FETCHED", 3, 2, 1, "F", Patch("https://example.com/x.bps")))) },
                   // older than the list in use (no revision; an older one), or a pin that is not a commit
                   _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(List(Game("00000078", "OLD", 3, 2, 1, "F"))) },
                   _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(body.Replace($"{rev}", $"{rev - 1}")) },
                   _ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(body.Replace("\"version\":1,", "\"version\":1,\"switchboard\":\"main\",")) },
                   _ => throw new HttpRequestException("offline") })
        {
            Assert.Null(await OnlineGames.FetchAsync(new HttpClient(new FakeHttp(answer)), dir));
            Assert.Equal(body, File.ReadAllText(kept));
        }
        File.WriteAllText(kept, "damaged");
        Assert.Equal("bundled", OnlineGames.Load(dir).Origin);
    }

    [Fact]
    public void The_newest_list_wins_so_an_app_update_never_shows_an_older_kept_one()
    {
        using var t = new TempCard();
        string dir = Path.Combine(t.Dir, "appdata"), kept = Path.Combine(dir, OnlineGames.CacheName);
        Directory.CreateDirectory(dir);
        var b = OnlineGames.Bundled;
        Assert.True(b.Revision >= 202612030000);                                       // the repo's list carries one (mkpatches stamp)
        Assert.Equal("04dd0d5", b.Switchboard);
        string With(long rev) => List(Game("00000077", "KEPT", 3, 2, 1, "F")).Replace("\"version\":1,", $"\"version\":1,\"revision\":{rev},");
        File.WriteAllText(kept, With(b.Revision - 1));                                 // kept before this app's update
        Assert.Equal("bundled", OnlineGames.Load(dir).Origin);
        File.WriteAllText(kept, List(Game("00000077", "KEPT", 3, 2, 1, "F")));          // an old app's copy, with no revision
        Assert.Equal("bundled", OnlineGames.Load(dir).Origin);
        File.WriteAllText(kept, With(b.Revision));                                     // a tie: the kept copy (it came from the feed)
        Assert.Equal("cache", OnlineGames.Load(dir).Origin);
        File.WriteAllText(kept, With(b.Revision + 5));
        Assert.Equal(("cache", b.Revision + 5), (OnlineGames.Load(dir).Origin, OnlineGames.Load(dir).Revision));
    }
}
