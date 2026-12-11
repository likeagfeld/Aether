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
    [Fact]
    public void The_bundled_manifest_is_the_repos_copy_at_the_pin()
    {
        Assert.Equal("d742485", SwitchboardManifest.Commit);
        Assert.Equal("https://raw.githubusercontent.com/R11/switchboard/d742485/games.json", SwitchboardManifest.Url);
        var m = SwitchboardManifest.Embedded;
        var file = SwitchboardManifest.Parse(File.ReadAllText(Repo.P("online/switchboard/games.json")))!;
        Assert.Equal(file.Discs, m.Discs);
        Assert.Equal(16, m.Discs.Count);                                                  // 17 in the file: SBLOBBY has no match id
        Assert.Equal(15, m.Playable().Count);                                             // SBLOBBY and SBLINK are not games
        Assert.Contains("\"commit\": \"d742485", File.ReadAllText(Repo.P("online/switchboard.json")));   // the vendored pin
    }

    /// <summary>The three games the feed offers (switchboard main's aether/games.json), as OnlineGames.</summary>
    static OnlineGames Feed3() => ListFixture.Parse("""
        {"games":[{"match_id":"20EB4DDD","title":"SATURN BOMBERMAN","seats":10,"min_players":2,"per_saturn":1,"folder":"SBBOMB"},
                  {"match_id":"FE60B651","title":"DIE HARD ARCADE 2P","seats":2,"min_players":2,"per_saturn":1,"folder":"SBDHL"},
                  {"match_id":"5AD43FB7","title":"WINTER HEAT 4P","seats":4,"min_players":2,"per_saturn":1,"folder":"SBWH4"}]}
        """)!;

    [Fact]
    public void The_join_takes_the_manifests_seats_and_adds_its_other_discs_as_coming_soon()
    {
        var feed = Feed3();
        var joined = feed.WithSwitchboard();
        var bm = joined.Games.Single(g => g.Title == "SATURN BOMBERMAN");
        Assert.Equal((10, 2, 1), (bm.Seats, bm.MinPlayers, bm.PerSaturn));               // one a Saturn (the user, 2026-12-11)
        Assert.Equal(feed.Games.Count + 15 - 3, joined.Games.Count);                    // the 3 are in the manifest
        Assert.Equal(feed.Games.Select(g => g.Title), joined.Games.Take(feed.Games.Count).Select(g => g.Title));   // ours first, in order
        var lb = joined.Games.Single(g => g.MatchId == 0xEFE3800B);
        Assert.True(lb.ComingSoon);
        Assert.Empty(lb.Patches);
        Assert.Empty(lb.TitleKeys);
        Assert.Equal(("Virtual-On for SegaNet (Japan)", "relay", 2, 2, 1), (lb.Name, lb.Mode, lb.Seats, lb.MinPlayers, lb.PerSaturn));
        Assert.DoesNotContain(joined.Games, g => g.Folder is "SBLOBBY" or "SBLINK");
        Assert.Equal(feed.Rules, joined.Rules);                                         // ONLINE.IDX's seats are as they were

        // a manifest whose seats differ wins; one with min players over seats is not a game
        string json = """
            {"schema":1,"discs":[{"disc":"SBDHL","match_id":"FE60B651","name":"Die Hard","disc_title":"D","method":"lockstep","seats":3,"min_players":3,"players_per_saturn":2},
                                 {"disc":"SBBAD","match_id":"00000009","name":"Bad","disc_title":"BAD","method":"relay","seats":1,"min_players":2,"players_per_saturn":1}]}
            """;
        var j2 = feed.WithSwitchboard(SwitchboardManifest.Parse(json));
        var dh = j2.Games.Single(g => g.MatchId == 0xFE60B651);
        Assert.Equal((3, 3, 2), (dh.Seats, dh.MinPlayers, dh.PerSaturn));
        Assert.DoesNotContain(j2.Games, g => g.MatchId == 9);
        Assert.Equal(feed.Games.Count, j2.Games.Count);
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
