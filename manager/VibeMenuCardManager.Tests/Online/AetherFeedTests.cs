// Aether Card Manager, GPL-3.0-or-later.
// R11's game feed (switchboard main aether/games.json, made by mkaether.py; the patch feed agreed on #20): which games
// the Card Manager offers (aether_ready and aether_compat equal to ours), with their hardware status.
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class AetherFeedTests
{
    static string Entry(string disc, string id, bool ready = true, int compat = 1, string hardware = "untested", string? bps = null,
                        string target = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") =>
        $$"""
        {"disc":"{{disc}}","title":"GAME {{disc}}","match_id":"{{id}}","seats":4,"min_players":2,"players_per_saturn":1,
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
        var f = AetherFeed.Parse(Feed(Entry("SBA", "00000001", ready: false), Entry("SBB", "00000002", compat: 2),
                                      Entry("SBC", "XYZ"), Entry("SBD", "00000004", bps: "../evil.bps"), Entry("SBE", "00000005")))!;
        Assert.Equal(["SBE"], f.Offered.Select(g => g.Disc));
        Assert.Contains(f.Notes, n => n.StartsWith("SBA: not ready", StringComparison.Ordinal));
        Assert.Contains(f.Notes, n => n.StartsWith("SBB: needs another Card Manager", StringComparison.Ordinal));
        Assert.Equal(4, f.Notes.Count);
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
        Assert.Equal(AetherFeed.AetherCompat, Py("online/switchboard/helper/sbhelper.py", "AETHER_COMPAT"));
        Assert.Equal(AetherFeed.AetherCompat, Py("online/service/aether_service.py", "AETHER_COMPAT"));
        Assert.Equal("https://raw.githubusercontent.com/R11/switchboard/main/aether/games.json", AetherFeed.Url);
    }
}
