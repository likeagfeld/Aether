// Aether Card Manager, GPL-3.0-or-later.
// Save changes writes /aether/ONLINE.IDX as a card build does: the card's AetherOnlineGames/ discs, with the seats of
// the games list the app holds, and no file when there are none.
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineSaveTests
{
    static string Idx(string card) => Path.Combine(card, "aether", "ONLINE.IDX");

    internal static void BuildCard(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        var db = new List<GameRecord> { new() { Key = "T-00001", TitleEn = "Alpha Game", DiscCount = 1, Year = 1996 } };
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write(db, [], new Dictionary<string, string>(), 20261202));
        Directory.CreateDirectory(Path.Combine(root, "Games", "Alpha"));
        var sid = SystemIdReader.Make(new Dictionary<string, string> { ["product"] = "T-00001", ["area"] = "U", ["title"] = "ALPHA GAME", ["device"] = "CD-1/1" });
        File.WriteAllBytes(Path.Combine(root, "Games", "Alpha", "Alpha.iso"), [.. sid, .. new byte[2048 - sid.Length]]);
    }

    static ApplyReport Save(string card, OnlineGames? games = null)
    {
        var load = CardEditSession.Load(card, 20261202);
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        row.Favorite = !row.Favorite;
        return CardEditSession.Apply(new CardFs(card), load, 20261202, null, CancellationToken.None, onlineGames: games);
    }

    [Fact]
    public void Save_changes_writes_ONLINE_IDX_and_removes_a_stale_one()
    {
        using var t = new TempCard();
        BuildCard(t.Dir);
        OnlineDiscFixture.Make(Path.Combine(t.Dir, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        var r = Save(t.Dir);
        Assert.Equal("E5C67C32 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", File.ReadAllText(Idx(t.Dir), Encoding.ASCII));
        Assert.Contains("online games list", r.Steps);
        var mine = ListFixture.Parse("""{"version":1,"games":[{"match_id":"E5C67C32","title":"SATURN BOMBERMAN","title_keys":["BOMBERMAN"],"seats":4,"min_players":2,"per_saturn":2,"folder":"SBBOMB"}]}""", "test");
        Save(t.Dir, mine);
        Assert.Equal("E5C67C32 4 2 2 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", File.ReadAllText(Idx(t.Dir), Encoding.ASCII));
        Directory.Delete(Path.Combine(t.Dir, "AetherOnlineGames"), recursive: true);
        Save(t.Dir);
        Assert.False(File.Exists(Idx(t.Dir)));
    }
    // R11 #20 2026-12-11 (item 9, the third site): Save changes refused at the app's pin (a disc its games.json does not
    // list) and deleted an ONLINE.MAN that still describes the card, as OnlineManifest.Write and onlineman.py did before
    // 3254d085. A refusal keeps a manifest that still describes the card, and says why it wrote none.
    [Fact]
    public void A_refused_manifest_at_save_keeps_one_that_still_describes_the_card()
    {
        using var t = new TempCard();
        BuildCard(t.Dir);
        string dir = Path.Combine(t.Dir, "AetherOnlineGames", "SBWH4P");
        OnlineDiscFixture.Make(dir, "SBWH4P", 0x7CF192AF, "WINTER HEAT 4P");   // the pin lists the id, not this md5
        string md5 = Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(File.ReadAllBytes(Path.Combine(dir, "SBWH4P SWITCHBOARD (Track 01).bin"))));
        var old = OnlineManifest.Write(t.Dir, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBWH4", "7CF192AF", md5)))!;
        string man = Path.Combine(t.Dir, "aether", OnlineManifest.Name);
        var r = Save(t.Dir);                                     // the app's own pin does not list this disc: refused
        Assert.DoesNotContain(r.Steps, s => s.Contains("ONLINE.", StringComparison.Ordinal));      // why it wrote none is for the log, not for the player
        Assert.True(File.Exists(man), "Save changes deleted an ONLINE.MAN that still describes the card");
        Assert.Equal(old, File.ReadAllBytes(man));
        // a disc changed since: the old file no longer describes the card, and goes
        File.WriteAllBytes(Path.Combine(dir, "SBWH4P SWITCHBOARD (Track 01).bin"), [.. File.ReadAllBytes(Path.Combine(dir, "SBWH4P SWITCHBOARD (Track 01).bin")), .. new byte[2352]]);
        Save(t.Dir);
        Assert.False(File.Exists(man));
    }

    [Fact]
    public void Save_changes_puts_the_Diagnostics_Tool_on_the_card_before_the_index_lists_it()
    {
        using var t = new TempCard();
        BuildCard(t.Dir);
        string tmp = Path.Combine(t.Dir, ".diag");
        OnlineDiscFixture.Make(tmp, "SBLINK", DiagnosticsDisc.MatchId, "AETHER ONLINE DIAGNOSTICS TOOL");
        byte[] bin = File.ReadAllBytes(Path.Combine(tmp, "SBLINK SWITCHBOARD (Track 01).bin"));
        Directory.Delete(tmp, true);
        var load = CardEditSession.Load(t.Dir, 20261215);
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var r = CardEditSession.Apply(new CardFs(t.Dir), load, 20261215, null, CancellationToken.None, diagnostics: () => bin);
        string name = DiagnosticsDisc.Name;
        Assert.Equal(bin, File.ReadAllBytes(Path.Combine(t.Dir, "AetherOnlineGames", name, name + " (Track 1).bin")));
        Assert.Equal($"4C4E4B54 2 2 1 AetherOnlineGames/{name}/\tAETHER ONLINE DIAGNOSTICS TOOL\n", File.ReadAllText(Idx(t.Dir), Encoding.ASCII));
        Assert.Contains($"{name}: written", r.Steps);
    }
}
