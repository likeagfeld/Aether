// Aether Card Manager, GPL-3.0-or-later.
// The Aether Online Diagnostics Tool (the switchboard's link test disc, SBLINK) is on every card: Prepare, Update card
// and Save put the bundled disc in AetherOnlineGames under its name, leave a copy that is already the bundled one,
// replace a stale one, and remove an older copy under another folder name (found by its match id) once the new one is
// written. A build without the bundled disc writes nothing. Synthetic data only.
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

public class DiagnosticsDiscTests
{
    const string Name = "Aether Online Diagnostics Tool";
    static string Dir(string card) => Path.Combine(card, "AetherOnlineGames", Name);
    static string Bin(string card) => Path.Combine(Dir(card), Name + " (Track 1).bin");
    static string Cue(string card) => Path.Combine(Dir(card), Name + ".cue");

    /// <summary>A link test disc as build.sh makes it: one MODE1/2352 track, its payload's match id 4C4E4B54.</summary>
    static byte[] Disc(string scratch, string title = "AETHER ONLINE DIAGNOSTICS TOOL")
    {
        string cue = OnlineDiscFixture.Make(Path.Combine(scratch, ".diag"), "SBLINK", DiagnosticsDisc.MatchId, title);
        var b = File.ReadAllBytes(Path.Combine(Path.GetDirectoryName(cue)!, "SBLINK SWITCHBOARD (Track 01).bin"));
        Directory.Delete(Path.GetDirectoryName(cue)!, true);
        return b;
    }

    [Fact]
    public void Its_name_is_the_manifests()
    {
        Assert.Equal(Name, DiagnosticsDisc.Name);
        Assert.Equal(0x4C4E4B54u, DiagnosticsDisc.MatchId);
    }

    [Fact]
    public void A_card_without_it_gets_it_under_its_name()
    {
        using var t = new TempCard();
        var bin = Disc(t.Dir);
        var steps = DiagnosticsDisc.Ensure(new CardFs(t.Dir), bin);
        Assert.Equal(bin, File.ReadAllBytes(Bin(t.Dir)));
        Assert.Equal($"FILE \"{Name} (Track 1).bin\" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n", File.ReadAllText(Cue(t.Dir)));
        Assert.Equal([Name + ".cue", Name + " (Track 1).bin"], Directory.GetFiles(Dir(t.Dir)).Select(Path.GetFileName).Order(StringComparer.Ordinal).Reverse());
        Assert.Single(steps);
        Assert.Equal(DiagnosticsDisc.MatchId, Core.Card.OnlineIndex.ReadDisc(Cue(t.Dir))!.Value.MatchId);     // the menu lists it
    }

    [Fact]
    public void A_copy_that_is_already_the_bundled_one_is_left_alone()
    {
        using var t = new TempCard();
        var bin = Disc(t.Dir);
        DiagnosticsDisc.Ensure(new CardFs(t.Dir), bin);
        var when = File.GetLastWriteTimeUtc(Bin(t.Dir));
        var writes = new List<string>();
        var steps = DiagnosticsDisc.Ensure(new CardFs(t.Dir), bin, (p, d) => writes.Add(p));
        Assert.Empty(writes);
        Assert.Empty(steps);
        Assert.Equal(when, File.GetLastWriteTimeUtc(Bin(t.Dir)));
    }

    [Fact]
    public void A_stale_copy_is_replaced()
    {
        using var t = new TempCard();
        var old = Disc(t.Dir, "LINK TEST");
        DiagnosticsDisc.Ensure(new CardFs(t.Dir), old);
        var bin = Disc(t.Dir);
        Assert.NotEqual(MD5.HashData(old), MD5.HashData(bin));
        Assert.Single(DiagnosticsDisc.Ensure(new CardFs(t.Dir), bin));
        Assert.Equal(bin, File.ReadAllBytes(Bin(t.Dir)));
    }

    [Theory]
    [InlineData("SBLINK")]
    [InlineData("Link Test (Aether)")]
    public void An_older_copy_under_another_name_is_removed_after_the_new_one_is_written(string oldName)
    {
        using var t = new TempCard();
        string online = Path.Combine(t.Dir, "AetherOnlineGames");
        OnlineDiscFixture.Make(Path.Combine(online, oldName), "SBLINK", DiagnosticsDisc.MatchId, "LINK TEST");
        OnlineDiscFixture.Make(Path.Combine(online, "Saturn Bomberman (Aether)"), "SBBOMB", 0x20EB4DDD, "SATURN BOMBERMAN");
        var bin = Disc(t.Dir);
        var steps = DiagnosticsDisc.Ensure(new CardFs(t.Dir), bin);
        Assert.False(Directory.Exists(Path.Combine(online, oldName)));
        Assert.True(Directory.Exists(Path.Combine(online, "Saturn Bomberman (Aether)")));          // a game is never touched
        Assert.Equal(bin, File.ReadAllBytes(Bin(t.Dir)));
        Assert.Equal(2, steps.Count);
    }

    [Fact]
    public void A_build_without_the_bundled_disc_writes_nothing()
    {
        using var t = new TempCard();
        var steps = DiagnosticsDisc.Ensure(new CardFs(t.Dir), null);
        Assert.False(Directory.Exists(Path.Combine(t.Dir, "AetherOnlineGames")));
        Assert.Empty(steps);
    }

    [Fact]
    public void Writes_go_through_the_callers_writer_so_a_save_can_undo_them()
    {
        using var t = new TempCard();
        var bin = Disc(t.Dir);
        var fs = new CardFs(t.Dir);
        var writes = new List<string>();
        DiagnosticsDisc.Ensure(fs, bin, (p, d) => { writes.Add(p); fs.WriteReplace(p, d); });
        Assert.Equal([$"/AetherOnlineGames/{Name}/{Name} (Track 1).bin", $"/AetherOnlineGames/{Name}/{Name}.cue"], writes);
    }
}

[CollectionDefinition("DiagnosticsDisc.Source (static)", DisableParallelization = true)]
public class DiagnosticsDiscSourceCollection { }

/// <summary>Not held (its disc fits linktest's RAM budget again): Save changes with no disc of its own passed puts the
/// bundled one (DiagnosticsDisc.Current) on the card. Sets the static Source, so it runs alone.</summary>
[Collection("DiagnosticsDisc.Source (static)")]
public class DiagnosticsDiscAtSaveTests
{
    [Fact]
    public void A_card_gets_the_bundled_Diagnostics_Tool_at_Save()
    {
        using var t = new TempCard();
        OnlineSaveTests.BuildCard(t.Dir);
        string tmp = Path.Combine(t.Dir, ".diag");
        OnlineDiscFixture.Make(tmp, "SBLINK", DiagnosticsDisc.MatchId, "AETHER ONLINE DIAGNOSTICS TOOL");
        byte[] bin = File.ReadAllBytes(Path.Combine(tmp, "SBLINK SWITCHBOARD (Track 01).bin"));
        Directory.Delete(tmp, true);
        var was = DiagnosticsDisc.Source;
        try
        {
            DiagnosticsDisc.Source = () => bin;
            var load = CardEditSession.Load(t.Dir, 20261218);
            load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            var r = CardEditSession.Apply(new CardFs(t.Dir), load, 20261218, null, CancellationToken.None);
            string name = DiagnosticsDisc.Name;
            Assert.Equal(bin, File.ReadAllBytes(Path.Combine(t.Dir, "AetherOnlineGames", name, name + " (Track 1).bin")));
            Assert.Contains($"{name}: written", r.Steps);
        }
        finally { DiagnosticsDisc.Source = was; }
    }
}
