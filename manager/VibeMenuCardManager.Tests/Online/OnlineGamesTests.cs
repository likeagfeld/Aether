// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online games in use give ONLINE.IDX its seats: the list's games (R11's feed) first, then the built-in table
// (OnlineIndex.Rules) for the rest; with no list, the built-in table alone (it agrees with tools/omsat/online_idx.py).
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineGamesTests
{
    /// <summary>A feed game as AetherFeed.Load builds one (SBGH, one Track 01), with this title.</summary>
    public static OnlineGame Sample(string title) =>
        new(0x00000007, title, [title], 2, 2, 1, "lockstep", "Guardian Heroes (USA)",
            [new OnlineBase("MK-81035", "U", "", "Guardian Heroes (USA)", null, 2352000, 0)], [],
            "Guardian Heroes (USA)", false, "untested", new string('b', 32), [new AetherFeedTrack(1, new string('a', 32), 2352000)],
            new string('e', 64), "SBGH", "v0.1", "Initial Release");

    static string Game(string id, string title, int seats, int min, int per, string folder) =>
        $$"""{"match_id":"{{id}}","title":"{{title}}","title_keys":["{{title}}"],"seats":{{seats}},"min_players":{{min}},"per_saturn":{{per}},"mode":"lockstep","folder":"{{folder}}"}""";

    [Fact]
    public void The_list_gives_ONLINE_IDX_its_seats_and_the_built_in_table_the_rest()
    {
        using var t = new TempCard();
        string card = Path.Combine(t.Dir, "card");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBGH"), "SBGH", 0x1DC88C5E, "GUARDIAN HEROES");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBNEW"), "SBNEW", 0x1234, "NEW GAME");
        var games = ListFixture.Parse("{\"games\":[" + Game("E5C67C32", "BOMBERMAN", 8, 2, 2, "SBBOMB") + "," + Game("00001234", "NEW GAME", 4, 3, 1, "SBNEW") + "]}")!;
        Assert.Equal(["E5C67C32 8 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", "1DC88C5E 6 2 1 AetherOnlineGames/SBGH/\tGUARDIAN HEROES\n",
                      "00001234 4 3 1 AetherOnlineGames/SBNEW/\tNEW GAME\n"], OnlineIndex.Lines(card, games));
        // with no list: the built-in table (Bomberman one a Saturn: the user, 2026-12-11, R11's feed)
        Assert.Equal(["E5C67C32 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", "1DC88C5E 6 2 1 AetherOnlineGames/SBGH/\tGUARDIAN HEROES\n",
                      "00001234 2 2 1 AetherOnlineGames/SBNEW/\tNEW GAME\n"], OnlineIndex.Lines(card));
    }

    // A disc rebuilt after this program was made has another match id in the feed than in the program's own list
    // (all 22 of 0.3 beta 7's had). The window lists the feed's game; the program's own entry for the same disc is
    // not shown beside it as a second, "Coming soon" row.
    [Fact]
    public void A_game_the_feed_has_under_a_new_id_is_not_also_shown_as_coming_soon_under_the_programs_own_one()
    {
        var own = SwitchboardManifest.Embedded.Playable().Values.First(d => d.Disc == "SBGH");
        var same = new OnlineGames { Games = [Sample("GUARDIAN HEROES") with { MatchId = own.MatchId }], Origin = "test" }.WithSwitchboard();
        Assert.False(Assert.Single(same.Games, g => g.MatchId == own.MatchId).ComingSoon);
        var rebuilt = new OnlineGames { Games = [Sample("GUARDIAN HEROES") with { MatchId = 0x0BADF00D }], Origin = "test" }.WithSwitchboard();
        Assert.False(Assert.Single(rebuilt.Games, g => g.MatchId == 0x0BADF00D).ComingSoon);
        Assert.DoesNotContain(rebuilt.Games, g => g.ComingSoon && g.Folder == "SBGH");
        Assert.Contains(rebuilt.Games, g => g.ComingSoon);                                        // the other games' entries stay
    }
}
