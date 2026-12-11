// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online games in use give ONLINE.IDX its seats: the list's games (R11's feed) first, then the built-in table
// (OnlineIndex.Rules) for the rest; with no list, the built-in table alone (it agrees with tools/omsat/online_idx.py).
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineGamesTests
{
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
}
