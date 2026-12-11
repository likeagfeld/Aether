// Aether Card Manager, GPL-3.0-or-later.
// R11's switchboard games manifest, pinned and bundled (the vendored online/switchboard/games.json), joined with our games
// list on match id: its seats, min players and players per Saturn (but an entry's "keep"), its other discs coming
// soon; every Aether entry's match id is in it unless it is one of Aether's own ports (tools/omsat/sbmanifest.py the same).
using System.Net;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class SwitchboardManifestTests
{
    /// <summary>Aether's own ports, which switchboard does not make (tools/omsat/sbmanifest.py OWN_PORTS).</summary>
    // none: the four made from XBAND builds are out until re-ported onto retail discs (OnlineIndex.Withdrawn)
    static readonly Dictionary<uint, string> OwnPorts = new();

    [Fact]
    public void The_bundled_manifest_is_the_repos_copy_at_the_pin()
    {
        Assert.Equal("1297ae9", SwitchboardManifest.Commit);
        Assert.Equal("https://raw.githubusercontent.com/R11/switchboard/1297ae9/games.json", SwitchboardManifest.Url);
        var m = SwitchboardManifest.Embedded;
        var file = SwitchboardManifest.Parse(File.ReadAllText(Repo.P("online/switchboard/games.json")))!;
        Assert.Equal(file.Discs, m.Discs);
        Assert.Equal(16, m.Discs.Count);                                                  // 17 in the file: SBLOBBY has no match id
        Assert.Equal(15, m.Playable().Count);                                             // SBLOBBY and SBLINK are not games
        Assert.Contains("\"commit\": \"1297ae9", File.ReadAllText(Repo.P("online/switchboard.json")));   // the vendored pin
    }

    [Fact]
    public void Every_aether_entry_is_in_the_pinned_manifest_but_aethers_own_ports()
    {
        var missing = SwitchboardManifest.Embedded.Missing(OnlineGames.Bundled).ToDictionary(g => g.MatchId, g => g.Title);
        Assert.Equal(OwnPorts, missing);
    }

    [Fact]
    public void The_join_takes_the_manifests_seats_keeps_what_an_entry_keeps_and_adds_its_other_discs_as_coming_soon()
    {
        var bundled = OnlineGames.Bundled;
        var joined = bundled.WithSwitchboard();
        var bm = joined.Games.Single(g => g.Title == "SATURN BOMBERMAN");
        Assert.Equal((10, 2, 2), (bm.Seats, bm.MinPlayers, bm.PerSaturn));               // the manifest says 1 a Saturn: kept at two pads
        Assert.Equal(bundled.Games.Count + 15 - 3, joined.Games.Count);                 // 3 of ours are in the manifest
        Assert.Equal(bundled.Games.Select(g => g.Title), joined.Games.Take(bundled.Games.Count).Select(g => g.Title));   // ours first, in order
        var lb = joined.Games.Single(g => g.MatchId == 0xEFE3800B);
        Assert.True(lb.ComingSoon);
        Assert.Empty(lb.Patches);
        Assert.Empty(lb.TitleKeys);
        Assert.Equal(("Virtual-On for SegaNet (Japan)", "relay", 2, 2, 1), (lb.Name, lb.Mode, lb.Seats, lb.MinPlayers, lb.PerSaturn));
        Assert.DoesNotContain(joined.Games, g => g.Folder is "SBLOBBY" or "SBLINK");
        Assert.Equal(bundled.Rules, joined.Rules);                                       // ONLINE.IDX's seats are as they were
        Assert.Equal(OnlineGameNames.OnePerDisc(joined.Games).Count, OnlineGameNames.OnePerDisc(bundled.Games).Count + 12);   // all shown

        // a manifest whose seats differ wins for an entry that does not keep them; a field kept stays
        string json = """
            {"schema":1,"discs":[{"disc":"SBDHL","match_id":"FE60B651","name":"Die Hard","disc_title":"D","method":"lockstep","seats":3,"min_players":3,"players_per_saturn":2},
                                 {"disc":"SBBOMB","match_id":"20EB4DDD","name":"B","disc_title":"B","method":"lockstep","seats":8,"min_players":2,"players_per_saturn":1},
                                 {"disc":"SBBAD","match_id":"00000009","name":"Bad","disc_title":"BAD","method":"relay","seats":1,"min_players":2,"players_per_saturn":1}]}
            """;
        var j2 = bundled.WithSwitchboard(SwitchboardManifest.Parse(json));
        var dh = j2.Games.Single(g => g.MatchId == 0xFE60B651);
        Assert.Equal((3, 3, 2), (dh.Seats, dh.MinPlayers, dh.PerSaturn));
        var bm2 = j2.Games.Single(g => g.MatchId == 0x20EB4DDD);
        Assert.Equal((8, 2, 2), (bm2.Seats, bm2.MinPlayers, bm2.PerSaturn));
        Assert.DoesNotContain(j2.Games, g => g.MatchId == 9);                           // min players over seats: not a game
        Assert.Equal(bundled.Games.Count, j2.Games.Count);
    }

    [Fact]
    public async Task The_games_list_pins_the_manifest_so_moving_it_needs_no_release()
    {
        using var t = new TempCard();
        string dir = Path.Combine(t.Dir, "appdata");
        Assert.Equal("1297ae9", OnlineGames.Bundled.Switchboard);
        Assert.Same(SwitchboardManifest.Embedded, SwitchboardManifest.Load(null, dir));          // no pin: the app's own
        Assert.Same(SwitchboardManifest.Embedded, SwitchboardManifest.Load("1297ae9", dir));
        // the feed's list moves the pin: that commit's games.json is fetched once and kept; it names a new disc
        string moved = """{"schema":1,"discs":[{"disc":"SBNEW","match_id":"0BADF00D","name":"New Disc (USA)","disc_title":"NEW","method":"relay","seats":2,"min_players":2,"players_per_saturn":1}]}""";
        var http = new FakeHttp(r => r.RequestUri!.ToString() == SwitchboardManifest.UrlFor("abcdef1")
            ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(moved) } : new HttpResponseMessage(HttpStatusCode.NotFound));
        var got = await SwitchboardManifest.FetchAsync(new HttpClient(http), "abcdef1", dir);
        Assert.Equal(["https://raw.githubusercontent.com/R11/switchboard/abcdef1/games.json"], http.Asked);
        Assert.Equal(("abcdef1", "SBNEW"), (got!.Pin, got.Discs.Single().Disc));
        var list = OnlineGames.Bundled;
        Assert.Contains(list.WithSwitchboard(got).Games, g => g.MatchId == 0x0BADF00D && g.ComingSoon);
        // offline afterwards: the kept copy, no request
        var off = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.NotFound));
        Assert.Equal("abcdef1", (await SwitchboardManifest.FetchAsync(new HttpClient(off), "abcdef1", dir))!.Pin);
        Assert.Empty(off.Asked);
        Assert.Equal("abcdef1", SwitchboardManifest.Load("abcdef1", dir).Pin);
        // a pin never fetched, offline: null from the fetch, and Load falls back to the app's own
        Assert.Null(await SwitchboardManifest.FetchAsync(new HttpClient(off), "1234567", dir));
        Assert.Same(SwitchboardManifest.Embedded, SwitchboardManifest.Load("1234567", dir));
        // a body that does not read is not kept
        var junk = new FakeHttp(_ => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("<html>") });
        Assert.Null(await SwitchboardManifest.FetchAsync(new HttpClient(junk), "7654321", dir));
        Assert.False(File.Exists(Path.Combine(dir, "switchboard_7654321.json")));
    }

    [Fact]
    public void Schema_1_reads_with_no_aether_md5()
    {
        var d = SwitchboardManifest.Parse("""
            {"schema":1,"discs":[{"disc":"SBDHL","match_id":"AC673CD7","name":"D","disc_title":"D","method":"lockstep","seats":2,"min_players":2,"players_per_saturn":1,
                                  "track01_md5":"2FBDD81A8C502D664B18965B49408984","track01_md5_aether":"ab42f98501f67351d09cd8b17352f906"}]}
            """)!.Discs.Single();
        Assert.Equal(("2fbdd81a8c502d664b18965b49408984", null), (d.Track01Md5, d.Track01Md5Aether));   // schema 1 has no aether md5
        Assert.Equal("switchboard", d.FrontOf("2fbdd81a8c502d664b18965b49408984"));
        Assert.Null(d.FrontOf("ab42f98501f67351d09cd8b17352f906"));
        // the pin's file is schema 2: both fronts' md5s for every disc, all built at its commit (SBDAY and SBDEC too)
        var e = SwitchboardManifest.Embedded;
        Assert.Equal(2, e.Schema);
        Assert.Equal("8d6a1c2", e.BuiltFrom);                                              // ONLINE.MAN's switchboard_commit
        Assert.All(e.Discs, x =>
        {
            Assert.Matches("^[0-9a-f]{32}$", x.Track01Md5!);
            Assert.Matches("^[0-9a-f]{32}$", x.Track01Md5Aether!);
        });
    }

    [Fact]
    public void Schema_2_gives_each_disc_its_FRONT_aether_md5_and_an_absent_one_is_never_a_match()
    {
        var m = SwitchboardManifest.Parse("""
            {"schema":2,"switchboard":{"version":"261204","commit":"672e9c0"},"discs":[
              {"disc":"SBDHL","match_id":"AC673CD7","name":"D","disc_title":"D","method":"lockstep","seats":2,"min_players":2,"players_per_saturn":1,
               "track01_md5":"4ba5756164abb5ec76b5134e475f79e9","track01_md5_aether":"ab42f98501f67351d09cd8b17352f906"},
              {"disc":"SBWH4","match_id":"AF77040D","name":"W","disc_title":"W","method":"lockstep","seats":4,"min_players":2,"players_per_saturn":1,
               "track01_md5":"ae80404b37c2f8cb59278c320d390b80","track01_md5_aether":null},
              {"disc":"SBGH","match_id":"E7558C56","name":"G","disc_title":"G","method":"lockstep","seats":4,"min_players":2,"players_per_saturn":1,
               "track01_md5":"0db3fe9b2d4212b7bc7a32af03f19624"}]}
            """)!;
        Assert.Equal(3, m.Playable().Count);
        var dh = m.Discs.Single(d => d.Disc == "SBDHL");
        Assert.Equal(("4ba5756164abb5ec76b5134e475f79e9", "ab42f98501f67351d09cd8b17352f906"), (dh.Track01Md5, dh.Track01Md5Aether));
        Assert.Equal("aether", dh.FrontOf("AB42F98501F67351D09CD8B17352F906"));
        Assert.Equal("switchboard", dh.FrontOf("4ba5756164abb5ec76b5134e475f79e9"));
        Assert.Null(dh.FrontOf("00000000000000000000000000000000"));
        foreach (var d in m.Discs.Where(d => d.Disc != "SBDHL"))                                 // null or left out: not published
        {
            Assert.Null(d.Track01Md5Aether);
            Assert.Null(d.FrontOf("ab42f98501f67351d09cd8b17352f906"));
            Assert.Equal("switchboard", d.FrontOf(d.Track01Md5!));
        }
    }

    [Fact]
    public void A_manifest_of_another_schema_or_that_does_not_read_is_not_taken()
    {
        Assert.Null(SwitchboardManifest.Parse("""{"schema":3,"discs":[]}"""));
        Assert.Null(SwitchboardManifest.Parse("""{"schema":0,"discs":[]}"""));
        Assert.Null(SwitchboardManifest.Parse("""{"discs":[]}"""));
        Assert.Null(SwitchboardManifest.Parse("""{"schema":"2","discs":[]}"""));
        Assert.NotNull(SwitchboardManifest.Parse("""{"schema":2,"discs":[]}"""));
        Assert.Null(SwitchboardManifest.Parse("<html>404</html>"));
        Assert.Empty(SwitchboardManifest.Parse("""{"schema":1,"discs":[{"disc":"X","match_id":"nothex!!"}]}""")!.Discs);
    }
}
