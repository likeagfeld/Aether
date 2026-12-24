// Aether Card Manager, GPL-3.0-or-later.
// A card that starts Aether from another menu (that menu at /autoboot.iso, Aether at /aether/Aether.iso), through the
// work that is not the install: Save changes with online discs on it, the lists verb, ONLINE.MAN. The other menu's
// image is the same file afterwards (bytes and time), there is no backup of it, the card is still read as that mode,
// Aether's own image is not listed as a game, and ONLINE.MAN names Aether's build, not the other menu's.
using System.Text;
using VibeMenuCardManager.Cli;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Online;

namespace VibeMenuCardManager.Tests.Card;

public class OtherMenuCardTests
{
    const uint Date = 20261223, Heat = 0x4B0B0002;
    const string HeatFolder = "Winter Heat (Aether)";
    static readonly DateTime Written = new(2021, 3, 4, 5, 6, 8, DateTimeKind.Utc);

    static string Card(TempCard t)
    {
        OnlineSaveTests.BuildCard(t.Dir);
        MenuImages.Put(t.Dir, "autoboot.iso", MenuImages.Kai());
        MenuImages.Put(t.Dir, "aether/Aether.iso", MenuImages.Aether("Aether 0.3 abc1234 2026-12-23"));
        OnlineDiscFixture.Make(Path.Combine(t.Dir, "AetherOnlineGames", HeatFolder), HeatFolder, Heat, "WINTER HEAT", magic: "FDP5", own: true);
        foreach (var f in new[] { "autoboot.iso", "aether/Aether.iso" }) File.SetLastWriteTimeUtc(Path.Combine(t.Dir, f), Written);
        return t.Dir;
    }

    static void TheOtherMenuIsAsItWas(string card)
    {
        string kai = Path.Combine(card, "autoboot.iso"), aether = Path.Combine(card, "aether", "Aether.iso");
        Assert.Equal(MenuImages.Kai(), File.ReadAllBytes(kai));
        Assert.Equal(Written, File.GetLastWriteTimeUtc(kai));
        Assert.Equal(MenuImages.Aether("Aether 0.3 abc1234 2026-12-23"), File.ReadAllBytes(aether));
        Assert.Equal(Written, File.GetLastWriteTimeUtc(aether));
        Assert.DoesNotContain(Directory.EnumerateFiles(card, "autoboot*"), f => Path.GetFileName(f) != "autoboot.iso");
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(card));
        Assert.Equal("aether/Aether.iso", MenuImage.Active(card));
    }

    [Fact]
    public void Save_changes_lists_the_games_and_the_online_disc_and_leaves_both_menus_as_they_were()
    {
        using var t = new TempCard();
        string card = Card(t);
        var load = CardEditSession.Load(card, Date);
        Assert.DoesNotContain(load.Rows, r => r.Path.StartsWith("aether/", StringComparison.OrdinalIgnoreCase) || r.Path.StartsWith("autoboot", StringComparison.OrdinalIgnoreCase));
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite = true;
        var report = CardEditSession.Apply(new CardFs(card), load, Date, null, CancellationToken.None);
        Assert.Contains("online games list", report.Steps);
        string idx = File.ReadAllText(Path.Combine(card, "aether", OnlineIndex.Name), Encoding.ASCII);
        Assert.Contains($"{Heat:X8} ", idx);
        Assert.Contains($"AetherOnlineGames/{HeatFolder}/", idx);
        var lib = LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX")));
        Assert.Equal(2, lib.Entries.Count);
        Assert.DoesNotContain(lib.Entries, e => e.Path.StartsWith("aether/", StringComparison.OrdinalIgnoreCase) || e.Path.StartsWith("autoboot", StringComparison.OrdinalIgnoreCase));
        foreach (var f in new[] { "GAMES.DB", "LIBRARY.IDX", "ART.PAK" }) Assert.True(File.Exists(Path.Combine(card, "aether", f)), f);
        TheOtherMenuIsAsItWas(card);
    }

    [Fact]
    public void The_lists_verb_writes_the_lists_and_leaves_both_menus_as_they_were()
    {
        using var t = new TempCard();
        string card = Card(t);
        var o = new StringWriter();
        var e = new StringWriter();
        Assert.True(Program.Run(["lists", card, "--date", "20261223", "--allow-fixed"], o, e, []) == 0, e.ToString());
        var lib = LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX")));
        Assert.Equal(2, lib.Entries.Count);
        TheOtherMenuIsAsItWas(card);
    }

    [Fact]
    public void ONLINE_MAN_names_the_build_of_Aethers_own_image_not_the_other_menus()
    {
        using var t = new TempCard();
        string card = Card(t);
        Assert.Equal("0.3-abc1234", OnlineManifest.AetherBuildOf(card));
        string md5 = Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(
            File.ReadAllBytes(Path.Combine(card, "AetherOnlineGames", HeatFolder, HeatFolder + " SWITCHBOARD (Track 01).bin"))));
        byte[] man = OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBWH4", $"{Heat:X8}", md5)))!;
        Assert.Contains("\"aether_build\":\"0.3-abc1234\"", Encoding.ASCII.GetString(man));
        TheOtherMenuIsAsItWas(card);
    }
}
