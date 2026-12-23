// Aether Card Manager, GPL-3.0-or-later.
// The rebuilt online discs (our own boot files: the payload in AETHER/SB.BIN) on one card, beside an older released
// copy: every one is read, is an Aether Online disc, is listed by Save changes and stays listed, an ONLINE.MAN that
// describes the card stays, a rebuilt game replaces its older copy, and the older copy works until then. The published
// 0.3 betas read only the older layout: their Save un-listed these discs and removed both lists.
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class RebuiltDiscsTests
{
    // ids no list of this build knows (a rebuild's are new); DieHard is a released older copy's
    const uint Bomberman = 0x4B0B0001, WinterHeat = 0x4B0B0002, OldWinterHeat = 0x7CF192AF, DieHard = 0xA18DD9A0;
    const string BombFolder = "Saturn Bomberman (Aether)", HeatFolder = "Winter Heat (Aether)", OldHeatFolder = "SBWH4", DieHardFolder = "SBDH";

    static string Idx(string card) => Path.Combine(card, "aether", OnlineIndex.Name);
    static string Man(string card) => Path.Combine(card, "aether", OnlineManifest.Name);
    static string Cue(string card, string folder) => Path.Combine(card, "AetherOnlineGames", folder, folder + ".cue");
    static string Track1(string card, string folder) => Path.Combine(card, "AetherOnlineGames", folder, folder + " SWITCHBOARD (Track 01).bin");
    static string Md5(string file) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(File.ReadAllBytes(file)));

    /// <summary>A card with one ordinary game and four online discs: Saturn Bomberman rebuilt (its retail disc's own
    /// older front-end folder still on it), Winter Heat rebuilt, an older Winter Heat and an older Die Hard Arcade in
    /// the older layout.</summary>
    static string Card(TempCard t, bool older = true)
    {
        OnlineSaveTests.BuildCard(t.Dir);
        string on = Path.Combine(t.Dir, "AetherOnlineGames");
        OnlineDiscFixture.Make(Path.Combine(on, BombFolder), BombFolder, Bomberman, "SATURN BOMBERMAN", magic: "FDP5", own: true, retailFront: true);
        OnlineDiscFixture.Make(Path.Combine(on, HeatFolder), HeatFolder, WinterHeat, "WINTER HEAT", magic: "FDP5", own: true);
        if (!older) return t.Dir;
        OnlineDiscFixture.Make(Path.Combine(on, OldHeatFolder), OldHeatFolder, OldWinterHeat, "WINTER HEAT 4P");
        OnlineDiscFixture.Make(Path.Combine(on, DieHardFolder), DieHardFolder, DieHard, "DIE HARD ARCADE 2P");
        return t.Dir;
    }

    static ApplyReport Save(string card, OnlineGames? games = null)
    {
        var load = CardEditSession.Load(card, 20261223);
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        row.Favorite = !row.Favorite;
        return CardEditSession.Apply(new CardFs(card), load, 20261223, null, CancellationToken.None, onlineGames: games);
    }

    /// <summary>ONLINE.IDX's lines as "match id folder", sorted.</summary>
    static string[] Listed(string card) =>
        [.. File.ReadAllText(Idx(card), Encoding.ASCII).Split('\n', StringSplitOptions.RemoveEmptyEntries)
              .Select(l => l.Split('\t')[0].Split(' ', 5)).Select(f => f[0] + " " + f[4]).Order(StringComparer.Ordinal)];

    static OnlineGame Game(uint id, string title, string disc, string? md5, params uint[] older) =>
        new(id, title, [], 4, 2, 1, "patch", disc, [], [], TargetMd5: md5, Disc: disc, Version: "v0.20", Changes: "rebuilt", RetiredIds: older);

    [Fact]
    public void Every_disc_is_read_and_is_an_Aether_Online_disc_whichever_layout_it_has()
    {
        using var t = new TempCard();
        string card = Card(t);
        Assert.Equal((Bomberman, "SATURN BOMBERMAN"), OnlineIndex.ReadDisc(Cue(card, BombFolder)));
        Assert.Equal((WinterHeat, "WINTER HEAT"), OnlineIndex.ReadDisc(Cue(card, HeatFolder)));
        Assert.Equal((OldWinterHeat, "WINTER HEAT 4P"), OnlineIndex.ReadDisc(Cue(card, OldHeatFolder)));
        Assert.Equal((DieHard, "DIE HARD ARCADE 2P"), OnlineIndex.ReadDisc(Cue(card, DieHardFolder)));
        foreach (string f in new[] { BombFolder, HeatFolder, OldHeatFolder, DieHardFolder })
            Assert.True(OnlineBuckets.Detect(Cue(card, f)) == OnlineKind.AetherOnline, f + " is not in the Aether Online row: " + OnlineBuckets.Detect(Cue(card, f)));
    }

    [Fact]
    public void Save_lists_every_disc_and_keeps_them_listed()
    {
        using var t = new TempCard();
        string card = Card(t);
        // copied on by a script: no list yet, and Load says which discs Save will list
        Assert.Equal(4, CardEditSession.Load(card, 20261223).UnlistedOnlineDiscs.Count);
        string[] all =
        [
            $"{DieHard:X8} AetherOnlineGames/{DieHardFolder}/",
            $"{OldWinterHeat:X8} AetherOnlineGames/{OldHeatFolder}/",
            $"{Bomberman:X8} AetherOnlineGames/{BombFolder}/",
            $"{WinterHeat:X8} AetherOnlineGames/{HeatFolder}/",
        ];
        var r = Save(card);
        Assert.Contains(OnlineIndex.Name, r.Steps);
        Assert.Equal(all.Order(StringComparer.Ordinal), Listed(card));
        Assert.Empty(CardEditSession.Load(card, 20261223).UnlistedOnlineDiscs);
        // a second and a third save, with and without the app's game list: nothing is un-listed
        Save(card);
        Assert.Equal(all.Order(StringComparer.Ordinal), Listed(card));
        Save(card, new OnlineGames { Games = [Game(Bomberman, "SATURN BOMBERMAN", "SBBOMB", null), Game(WinterHeat, "WINTER HEAT", "SBWH4", null)], Origin = "test" });
        Assert.Equal(all.Order(StringComparer.Ordinal), Listed(card));
        string text = File.ReadAllText(Idx(card), Encoding.ASCII);
        Assert.Contains($"{Bomberman:X8} 4 2 1 AetherOnlineGames/{BombFolder}/\t", text);          // the list's seats for a disc it knows
        Assert.Contains($"{WinterHeat:X8} 4 2 1 AetherOnlineGames/{HeatFolder}/\t", text);
    }

    // This build's own games list may know none of a card's discs (a rebuild's ids are new): an ONLINE.MAN that says
    // exactly what is on the card stays all the same, as it does when the list knows a disc but not at its pin.
    [Theory]
    [InlineData(true)]       // beside older copies whose ids this build's list has
    [InlineData(false)]      // only rebuilt discs: this build's list knows no disc on the card
    public void Save_keeps_an_ONLINE_MAN_that_describes_the_rebuilt_discs(bool older)
    {
        using var t = new TempCard();
        string card = Card(t, older);
        // as the release's list step writes it: a games list that knows the new ids
        var discs = new List<(string, string, string)> { ("SBBOMB", $"{Bomberman:X8}", Md5(Track1(card, BombFolder))), ("SBWH4", $"{WinterHeat:X8}", Md5(Track1(card, HeatFolder))) };
        if (older) discs.AddRange([("SBWH4OLD", $"{OldWinterHeat:X8}", Md5(Track1(card, OldHeatFolder))), ("SBDH", $"{DieHard:X8}", Md5(Track1(card, DieHardFolder)))]);
        byte[] written = OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games([.. discs]))!;
        Assert.Equal(discs.Count, OnlineManifest.Records(written)!.Count);
        Save(card);
        Assert.Equal(written, File.Exists(Man(card)) ? File.ReadAllBytes(Man(card)) : null);
        Assert.True(File.Exists(Idx(card)), "Save removed ONLINE.IDX");
        Assert.True(File.Exists(Man(card)), "Save removed an ONLINE.MAN that describes the card");
        var after = OnlineManifest.Records(File.ReadAllBytes(Man(card)))!;
        // every rebuilt disc is still in it, with the md5 of the file on the card
        Assert.Contains(after, x => x.MatchId == $"{Bomberman:X8}" && x.Md5 == Md5(Track1(card, BombFolder)));
        Assert.Contains(after, x => x.MatchId == $"{WinterHeat:X8}" && x.Md5 == Md5(Track1(card, HeatFolder)));
    }

    [Fact]
    public void A_rebuilt_game_is_up_to_date_and_its_older_copy_is_the_one_an_update_replaces()
    {
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        // the rebuilt Saturn Bomberman on the card is the feed's: nothing to do
        var bomb = Game(Bomberman, "SATURN BOMBERMAN", "SBBOMB", Md5(Track1(card, BombFolder)), 0x20EB4DDD);
        Assert.Equal((null, true), OnlineUpdates.Check(bomb, card));
        // the feed has a newer Die Hard Arcade under a new id: the older copy on the card is the one to replace,
        // and until then it is listed and read as it was
        var dieHard = Game(0x4B0B0003, "DIE HARD ARCADE", "SBDH", "00112233445566778899aabbccddeeff", DieHard);
        var found = OnlineUpdates.Find(new OnlineGames { Games = [bomb, dieHard], Origin = "test" }, card);
        Assert.Equal("AetherOnlineGames/" + DieHardFolder, Assert.Single(found).Folder);
        Assert.Contains($"{DieHard:X8} AetherOnlineGames/{DieHardFolder}/", Listed(card));
        Assert.Equal((DieHard, "DIE HARD ARCADE 2P"), OnlineIndex.ReadDisc(Cue(card, DieHardFolder)));
    }

    [Fact]
    public void With_the_rebuilt_game_on_the_card_its_older_copy_beside_it_is_not_offered_as_an_update()
    {
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        // Winter Heat rebuilt is on the card with the feed's md5, and an older Winter Heat is beside it
        var heat = Game(WinterHeat, "WINTER HEAT", "SBWH4", Md5(Track1(card, HeatFolder)), OldWinterHeat);
        Assert.Equal((null, true), OnlineUpdates.Check(heat, card));
        Assert.Empty(OnlineUpdates.Find(new OnlineGames { Games = [heat], Origin = "test" }, card));
        Assert.Contains($"{OldWinterHeat:X8} AetherOnlineGames/{OldHeatFolder}/", Listed(card));    // and both stay listed
    }
}
