// Aether Card Manager, GPL-3.0-or-later.
// R11's game feed (switchboard main aether/games.json, made by mkaether.py; the patch feed agreed on #20): which games
// the Card Manager offers (aether_ready and aether_compat equal to ours), with their hardware status.
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class AetherFeedTests
{
    static string Entry(string disc, string id, bool ready = true, int compat = 1, string hardware = "untested", string? bps = null,
                        string target = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", string? title = null, string? displayName = null) =>
        $$"""
        {"disc":"{{disc}}","title":"{{title ?? "GAME " + disc}}",{{(displayName is null ? "" : "\"display_name\":\"" + displayName + "\",")}}"match_id":"{{id}}","seats":4,"min_players":2,"players_per_saturn":1,
         "aether_ready":{{(ready ? "true" : "false")}},"aether_compat":{{compat}},
         "source":{"release":"Game {{disc}} (USA)","tracks":[{"track":1,"md5":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":2352000},
                                                          {"track":2,"md5":"cccccccccccccccccccccccccccccccc","size":23520}]},
         "target":{"track01_md5":"{{target}}",
                   "bps":"{{bps ?? "patches/" + disc + ".bps"}}","bps_sha256":"{{new string('e', 64)}}"},
         "hardware":"{{hardware}}","version":"v0.1","changes":"Initial Release"}
        """;

    static string Feed(params string[] entries) => "{\"format\":1,\"games\":[" + string.Join(",", entries) + "]}";

    [Fact]
    public void Ready_games_at_our_compat_are_offered_with_their_hardware_status()
    {
        var f = AetherFeed.Parse(Feed(Entry("SBWH4", "5AD43FB7", hardware: "untested"), Entry("SBBOMB", "20EB4DDD", hardware: "proven")))!;
        Assert.Equal(["SBWH4", "SBBOMB"], f.Offered.Select(g => g.Disc));
        var wh = f.Offered[0];
        Assert.Equal((0x5AD43FB7u, 4, 2, 1, "Game SBWH4 (USA)", "untested"), (wh.MatchId, wh.Seats, wh.MinPlayers, wh.PerSaturn, wh.Release, wh.Hardware));
        Assert.Equal([(1, 2352000L), (2, 23520L)], wh.Tracks.Select(t => (t.Track, t.Size)));
        Assert.Equal("patches/SBWH4.bps", wh.Bps);
        Assert.Empty(f.Notes);
    }

    [Fact]
    public void An_entry_with_exactly_mkaethers_keys_is_offered()
    {
        // switchboard main a3ca61e mkaether.make(): no built/hardware md5s, notes only when given
        const string e = """
            {"disc":"SBDHL","title":"DIE HARD ARCADE 2P","match_id":"FE60B651","seats":2,"min_players":2,"players_per_saturn":1,
             "aether_ready":true,"aether_compat":1,
             "source":{"release":"Die Hard Arcade (USA)","tracks":[{"track":1,"md5":"cf92e7e4283e4b00a74855d5ec98a35f","size":2352000}]},
             "target":{"track01_md5":"4d46276e765f136e57c85c5f640d7b95","bps":"patches/SBDHL.bps","bps_sha256":"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"},
             "hardware":"untested","version":"v0.1","changes":"Initial Release"}
            """;
        var g = Assert.Single(AetherFeed.Parse(Feed(e))!.Offered);
        Assert.Equal(("SBDHL", "4d46276e765f136e57c85c5f640d7b95", "untested", (string?)null), (g.Disc, g.TargetMd5, g.Hardware, g.Notes));
    }

    [Fact]
    public void Not_ready_another_compat_and_a_bad_entry_are_not_offered_and_say_why()
    {
        var f = AetherFeed.Parse(Feed(Entry("SBA", "00000001", ready: false), Entry("SBB", "00000002", compat: 4),
                                      Entry("SBC", "XYZ"), Entry("SBD", "00000004", bps: "../evil.bps"), Entry("SBE", "00000005")))!;
        Assert.Equal(["SBE"], f.Offered.Select(g => g.Disc));
        Assert.Contains(f.Notes, n => n.StartsWith("SBA: not ready", StringComparison.Ordinal));
        Assert.Contains(f.Notes, n => n.StartsWith("SBB: needs another Card Manager", StringComparison.Ordinal));
        Assert.Equal(4, f.Notes.Count);
    }

    [Fact]
    public void Discs_on_either_boot_chain_are_offered_and_a_feed_past_us_says_update_first()
    {   // aether_compat: 1 the old boot chain's discs, 2 our own (AETHER/SB.BIN), 3 with blocks; an older one leaves a newer out
        // with "needs another Card Manager"; min_card_manager above ours offers nothing and says to update first
        var f = AetherFeed.Parse(Feed(Entry("SBA", "00000001", compat: 1), Entry("SBB", "00000002", compat: 2), Entry("SBC", "00000003", compat: 3)))!;
        Assert.Equal(["SBA", "SBB", "SBC"], f.Offered.Select(g => g.Disc));
        Assert.Equal(3, AetherFeed.FeedCompat);
        string ahead = "{\"format\":1,\"min_card_manager\":" + (AetherFeed.FeedCompat + 1) + ",\"games\":[" + Entry("SBB", "00000002", compat: 2) + "]}";
        var late = AetherFeed.Parse(ahead)!;
        Assert.Empty(late.Offered);
        Assert.Equal([AetherFeed.UpdateFirst], late.Notes);
        string ours = "{\"format\":1,\"min_card_manager\":" + AetherFeed.FeedCompat + ",\"games\":[" + Entry("SBB", "00000002", compat: 2) + "]}";
        Assert.Single(AetherFeed.Parse(ours)!.Offered);
    }

    [Fact]
    public void Our_feed_compat_is_mkaethers()
    {
        var m = Regex.Match(File.ReadAllText(Repo.P("online/tools/mkaether.py")), @"(?m)^FEED_COMPAT = (\d+)\b");
        Assert.Equal(AetherFeed.FeedCompat, int.Parse(m.Groups[1].Value));
    }

    [Fact]
    public void Parses_display_name_and_keeps_it_on_the_game()
    {   // switchboard main 7a0fee9: every disc carries display_name, "<plain retail title> (Aether)"
        var json = Feed(Entry("SBGH", "00000007", title: "GUARDIAN HEROES", displayName: "Guardian Heroes (Aether)"));
        var g = AetherFeed.Parse(json)!.Offered.Single();
        Assert.Equal("Guardian Heroes (Aether)", g.DisplayName);
    }

    [Fact]
    public void Missing_display_name_is_null()
    {
        var g = AetherFeed.Parse(Feed(Entry("SBGH", "00000007", title: "GUARDIAN HEROES")))!.Offered.Single();
        Assert.Null(g.DisplayName);
    }

    [Fact]
    public void Another_format_or_a_body_that_does_not_read_is_no_feed()
    {
        Assert.Null(AetherFeed.Parse("{\"format\":2,\"games\":[]}"));
        Assert.Null(AetherFeed.Parse("not json"));
        Assert.Null(AetherFeed.Parse("[]"));
    }

    [Fact]
    public void Our_compat_is_the_one_the_helper_and_the_service_carry()
    {   // sbhelper.py (R11's, vendored) and aether_service.py's gate must say the same number as the feed filter
        int Py(string rel, string name) =>
            int.Parse(Regex.Match(File.ReadAllText(Repo.P(rel)), "(?m)^" + name + @" = (\d+)\b").Groups[1].Value);
        Assert.Equal(AetherFeed.AetherCompat, Py("online/helper/sbhelper.py", "AETHER_COMPAT"));
        Assert.Equal(AetherFeed.AetherCompat, Py("online/service/aether_service.py", "AETHER_COMPAT"));
        Assert.Equal("https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/games.json", AetherFeed.Url);   // the channel's default
    }
}
