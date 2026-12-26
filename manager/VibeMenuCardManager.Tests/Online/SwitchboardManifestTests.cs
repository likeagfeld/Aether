// Aether Card Manager, GPL-3.0-or-later.
// The switchboard's games manifest, bundled (online/games.json, Rudger's switchboard in Aether), joined with our games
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
    public void The_bundled_manifest_is_the_repos_online_games_json_with_no_pin()
    {
        var m = SwitchboardManifest.Embedded;
        var file = SwitchboardManifest.Parse(File.ReadAllText(Repo.P("online/games.json")))!;
        Assert.Equal(file.Discs, m.Discs);
        Assert.Equal(32, m.Discs.Count);                                                  // 33 in the file: SBLOBBY has no match id
        Assert.Equal(31, m.Playable().Count);                                             // SBLOBBY and SBLINK are not games
        Assert.Equal(file.BuiltFrom, m.BuiltFrom);
        Assert.Null(typeof(SwitchboardManifest).GetField("Commit"));                        // no pin: the build's own games.json
        Assert.Null(typeof(SwitchboardManifest).GetField("Url"));
        Assert.Null(typeof(SwitchboardManifest).GetMethod("UrlFor"));
        Assert.Null(typeof(SwitchboardManifest).GetProperty("Pin"));
    }

    /// <summary>The three games the feed offers (switchboard main's aether/games.json), as OnlineGames.</summary>
    static OnlineGames Feed3() => ListFixture.Parse("""
        {"games":[{"match_id":"36E71D08","title":"SATURN BOMBERMAN","seats":10,"min_players":2,"per_saturn":1,"folder":"SBBOMB"},
                  {"match_id":"342BC13B","title":"DIE HARD ARCADE 2P","seats":2,"min_players":2,"per_saturn":1,"folder":"SBDHL"},
                  {"match_id":"C8377E6E","title":"WINTER HEAT 4P","seats":4,"min_players":2,"per_saturn":1,"folder":"SBWH4"}]}
        """)!;

    [Fact]
    public void The_join_takes_the_manifests_seats_and_adds_its_other_discs_as_coming_soon()
    {
        var feed = Feed3();
        var joined = feed.WithSwitchboard();
        var bm = joined.Games.Single(g => g.Title == "SATURN BOMBERMAN");
        Assert.Equal((10, 2, 1), (bm.Seats, bm.MinPlayers, bm.PerSaturn));               // one a Saturn (the user, 2026-12-11)
        Assert.Equal(feed.Games.Count + 31 - 3, joined.Games.Count);                    // the 3 are in the manifest
        Assert.Equal(feed.Games.Select(g => g.Title), joined.Games.Take(feed.Games.Count).Select(g => g.Title));   // ours first, in order
        var lb = joined.Games.Single(g => g.MatchId == 0xAE90C495);
        Assert.True(lb.ComingSoon);
        Assert.Empty(lb.Patches);
        Assert.Empty(lb.TitleKeys);
        Assert.Equal(("Virtual-On (Aether)", "lockstep", 2, 2, 1), (lb.Name, lb.Mode, lb.Seats, lb.MinPlayers, lb.PerSaturn));
        Assert.DoesNotContain(joined.Games, g => g.Folder is "SBLOBBY" or "SBLINK");
        Assert.Equal(feed.Rules, joined.Rules);                                         // ONLINE.IDX's seats are as they were

        // a manifest whose seats differ wins; one with min players over seats is not a game
        string json = """
            {"schema":1,"discs":[{"disc":"SBDHL","match_id":"342BC13B","name":"Die Hard","disc_title":"D","method":"lockstep","seats":3,"min_players":3,"players_per_saturn":2},
                                 {"disc":"SBBAD","match_id":"00000009","name":"Bad","disc_title":"BAD","method":"relay","seats":1,"min_players":2,"players_per_saturn":1}]}
            """;
        var j2 = feed.WithSwitchboard(SwitchboardManifest.Parse(json));
        var dh = j2.Games.Single(g => g.MatchId == 0x342BC13B);
        Assert.Equal((3, 3, 2), (dh.Seats, dh.MinPlayers, dh.PerSaturn));
        Assert.DoesNotContain(j2.Games, g => g.MatchId == 9);
        Assert.Equal(feed.Games.Count, j2.Games.Count);
    }

    [Fact]
    public void Each_disc_has_one_track01_md5_and_AtPin_matches_it_alone()
    {
        var d = SwitchboardManifest.Parse("""
            {"schema":2,"discs":[{"disc":"SBDHL","match_id":"AC673CD7","name":"D","disc_title":"D","method":"lockstep","seats":2,"min_players":2,"players_per_saturn":1,
                                  "track01_md5":"2FBDD81A8C502D664B18965B49408984"},
                                 {"disc":"SBWH4","match_id":"AF77040D","name":"W","disc_title":"W","method":"lockstep","seats":4,"min_players":2,"players_per_saturn":1}]}
            """)!.Discs;
        Assert.Equal("2fbdd81a8c502d664b18965b49408984", d[0].Track01Md5);
        Assert.True(d[0].AtPin("2FBDD81A8C502D664B18965B49408984"));
        Assert.False(d[0].AtPin(new string('0', 32)));
        Assert.Null(d[1].Track01Md5);
        Assert.False(d[1].AtPin(new string('0', 32)));
        // the pin's file: one build of every disc, all built at its commit
        var e = SwitchboardManifest.Embedded;
        Assert.Equal(2, e.Schema);
        Assert.Equal("807eea8", e.BuiltFrom);                                              // ONLINE.MAN's switchboard_commit
        Assert.All(e.Discs, x => Assert.Matches("^[0-9a-f]{32}$", x.Track01Md5!));
        Assert.DoesNotContain("track01_md5_aether", File.ReadAllText(Repo.P("online/games.json")));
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
