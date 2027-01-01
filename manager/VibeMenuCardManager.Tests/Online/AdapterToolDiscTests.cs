// Aether Card Manager, GPL-3.0-or-later.
// The Aether WiFi Adapter Tool is on every card, with a cover, and is never a game in a room.
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using Xunit;

namespace VibeMenuCardManager.Tests.Online;

[Collection("DiagnosticsDisc.Source (static)")]
public class AdapterToolDiscTests
{
    const string Name = "Aether WiFi Adapter Tool";
    static string Dir(string card) => Path.Combine(card, "AetherOnlineGames", Name);
    static string Bin(string card) => Path.Combine(Dir(card), Name + " (Track 1).bin");
    static string Box(string card) => Path.Combine(Dir(card), "BOX.TGA");

    /// <summary>A disc as online/sb/lobby/mkdisc.py makes it without --match: its header, and no game's data.</summary>
    static byte[] Disc(byte fill = 0)
    {
        var bin = new byte[2352 * 40];
        Encoding.ASCII.GetBytes("SEGA SEGASATURN ").CopyTo(bin, 16);
        Encoding.ASCII.GetBytes("SB-ADAPT  ").CopyTo(bin, 16 + 0x20);
        Encoding.ASCII.GetBytes("AETHER WIFI ADAPTER TOOL").CopyTo(bin, 16 + 0x60);
        bin[^1] = fill;
        return bin;
    }

    [Fact]
    public void A_card_without_it_gets_it_with_its_cover_and_a_second_save_writes_nothing()
    {
        using var t = new TempCard();
        var bin = Disc();
        Assert.Equal([Name + ": written", Name + ": cover written"], AdapterToolDisc.Ensure(new CardFs(t.Dir), bin));
        Assert.Equal(bin, File.ReadAllBytes(Bin(t.Dir)));
        Assert.Equal($"FILE \"{Name} (Track 1).bin\" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n",
                     File.ReadAllText(Path.Combine(Dir(t.Dir), Name + ".cue")));
        var box = Core.Art.RgbaImage.Decode(File.ReadAllBytes(Box(t.Dir)));
        Assert.True(box is { W: >= 160, H: >= 200 }, $"{box.W} x {box.H}");
        var writes = new List<string>();
        Assert.Empty(AdapterToolDisc.Ensure(new CardFs(t.Dir), bin, (p, _) => writes.Add(p)));
        Assert.Empty(writes);
    }

    [Fact]
    public void An_older_copy_is_replaced_and_the_players_own_cover_stays()
    {
        using var t = new TempCard();
        AdapterToolDisc.Ensure(new CardFs(t.Dir), Disc());
        File.WriteAllBytes(Box(t.Dir), [1, 2, 3]);
        Assert.Equal([Name + ": written"], AdapterToolDisc.Ensure(new CardFs(t.Dir), Disc(1)));
        Assert.Equal(Disc(1), File.ReadAllBytes(Bin(t.Dir)));
        Assert.Equal([1, 2, 3], File.ReadAllBytes(Box(t.Dir)));
    }

    [Fact]
    public void A_build_without_it_writes_nothing()
    {
        using var t = new TempCard();
        Assert.Empty(AdapterToolDisc.Ensure(new CardFs(t.Dir), null));
        Assert.False(Directory.Exists(Path.Combine(t.Dir, "AetherOnlineGames")));
    }

    [Fact]
    public void It_is_no_game_in_the_online_lists()
    {
        using var t = new TempCard();
        Card.OnlineDiscFixture.Make(Path.Combine(t.Dir, "AetherOnlineGames", "Saturn Bomberman (Aether)"), "SBBOMB", 0x20EB4DDD, "SATURN BOMBERMAN");
        string before = Lists(t.Dir);
        AdapterToolDisc.Ensure(new CardFs(t.Dir), Disc());
        Assert.Null(OnlineIndex.ReadDisc(Path.Combine(Dir(t.Dir), Name + ".cue")));
        Assert.Equal(before, Lists(t.Dir));
        Assert.Contains("SATURN BOMBERMAN", before);
        Assert.DoesNotContain(OnlineIndex.Unlisted(t.Dir), f => f.Contains("Adapter"));
    }

    static string Lists(string card)
    {
        string idx = Encoding.ASCII.GetString(OnlineIndex.Build(card, null)!);
        string t1 = Path.Combine(card, "AetherOnlineGames", "Saturn Bomberman (Aether)", "SBBOMB SWITCHBOARD (Track 01).bin");
        string md5 = Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(File.ReadAllBytes(t1)));
        string man = Encoding.ASCII.GetString(OnlineManifest.Build(card, new DateTime(2026, 12, 31, 0, 0, 0, DateTimeKind.Utc),
                                                                   Card.OnlineManifestTests.Games(("SBBOMB", "20EB4DDD", md5)), "x", "6218c4e")!);
        Assert.DoesNotContain("ADAPT", idx + man, StringComparison.OrdinalIgnoreCase);
        return idx + man;
    }

    [Fact]
    public void A_card_gets_the_bundled_tool_at_Save()
    {
        using var t = new TempCard();
        OnlineSaveTests.BuildCard(t.Dir);
        var was = AdapterToolDisc.Source;
        try
        {
            AdapterToolDisc.Source = () => Disc();
            var load = CardEdits.Load(t.Dir, 20261231);
            load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            var r = CardEdits.Apply(new CardFs(t.Dir), load, 20261231, null, CancellationToken.None);
            Assert.Equal(Disc(), File.ReadAllBytes(Bin(t.Dir)));
            Assert.Contains($"{Name}: written", r.Steps);
        }
        finally { AdapterToolDisc.Source = was; }
    }

    [Fact]
    public void A_card_gets_the_bundled_tool_when_it_is_prepared_or_updated()
    {
        var (t, card, release) = Card.CardPipelineTests.Setup();
        using (t)
        {
            var was = AdapterToolDisc.Source;
            try
            {
                AdapterToolDisc.Source = () => Disc();
                CardPipeline.Run(card, Card.CardPipelineTests.Opts(release), 20261231, VolumeResolver.Resolve(card).Identity, "20261231-120000");
            }
            finally { AdapterToolDisc.Source = was; }
            Assert.Equal(Disc(), File.ReadAllBytes(Bin(card)));
        }
    }
}
