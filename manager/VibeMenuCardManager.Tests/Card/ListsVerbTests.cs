// Aether Card Manager, GPL-3.0-or-later.
// vmcm lists: Save changes' rebuild of GAMES.DB, LIBRARY.IDX and ART.PAK for a card whose games a script put on, and
// nothing else written (the card's saves, settings and its other lists byte for byte as they were).
using System.Security.Cryptography;
using VibeMenuCardManager.Cli;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Art;
using VibeMenuCardManager.Tests.Online;

namespace VibeMenuCardManager.Tests.Card;

public class ListsVerbTests
{
    const uint Date = 20261223;
    static readonly string[] Three = ["aether/GAMES.DB", "aether/LIBRARY.IDX", "aether/ART.PAK"];
    const string NewDisc = "AetherOnlineGames/Alpha Game (Aether)/Alpha Game (Aether).iso";

    static (int Rc, string Out, string Err) Run(params string[] a)
    {
        var o = new StringWriter();
        var e = new StringWriter();
        return (Program.Run(a, o, e, []), o.ToString(), e.ToString());
    }

    static Dictionary<string, string> Hashes(string root) =>
        Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories)
                 .ToDictionary(p => Path.GetRelativePath(root, p).Replace('\\', '/'), p => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(p))));

    static byte[] Tga(byte v) => TgaEncoder.Encode(new RgbaImage(8, 12, [.. Enumerable.Repeat(v, 8 * 12 * 4)]));

    /// <summary>A saved card (one game, renamed by the user), the files a save must never change, then one more copy
    /// of the game put into /AetherOnlineGames by a copy; and a cover pack with the game's cover, on the PC.</summary>
    static (string Card, string Pack) Setup(TempCard t)
    {
        string card = Path.Combine(t.Dir, "card"), a = Path.Combine(card, "aether");
        OnlineSaveTests.BuildCard(card);
        var load = CardEditSession.Load(card, 20261202);
        load.Rows.Single().TitleOverride = "My Alpha";
        CardEditSession.Apply(new CardFs(card), load, 20261202, null, CancellationToken.None);
        File.WriteAllText(Path.Combine(a, "SETTINGS.INI"), "[menu]\nview=2\n");
        File.WriteAllText(Path.Combine(a, "ONLINE.INI"), "name=PLAYER\n");
        Directory.CreateDirectory(Path.Combine(a, "SAVES", "T-00001"));
        File.WriteAllBytes(Path.Combine(a, "SAVES", "T-00001", "ALPHA_01.BUP"), TempCard.DataBytes(3, 400));
        Directory.CreateDirectory(Path.Combine(card, "satiator-rings", "saves"));
        File.WriteAllBytes(Path.Combine(card, "satiator-rings", "saves", "X.BUP"), TempCard.DataBytes(4, 300));
        string disc = Path.Combine(card, NewDisc.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(Path.GetDirectoryName(disc)!);
        var sid = SystemIdReader.Make(new Dictionary<string, string> { ["product"] = "T-00001", ["area"] = "U", ["title"] = "ALPHA GAME", ["device"] = "CD-1/1" });
        File.WriteAllBytes(disc, [.. sid, .. new byte[2048 - sid.Length]]);
        string pack = Path.Combine(t.Dir, "COVERS.PAK");
        File.WriteAllBytes(pack, CoverPackFixture.Build([new("T-00001", "coverproject", "tga", Tga(20), 8, 12)]));
        return (card, pack);
    }

    [Fact]
    public void Lists_writes_the_three_files_with_the_new_game_and_its_cover_and_nothing_else()
    {
        using var t = new TempCard();
        var (card, pack) = Setup(t);
        var before = Hashes(card);
        Assert.DoesNotContain(LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX"))).Entries, e => e.Path == NewDisc);

        var (rc, o, e) = Run("lists", card, "--covers", pack, "--date", "20261223", "--allow-fixed");
        Assert.True(rc == 0, e);
        Assert.Contains("2 images: 2 matched, 0 unmatched; 0 matched without a cover", o);
        Assert.Contains($"online: {NewDisc}\tkey T-00001\tcover yes", o);

        var after = Hashes(card);
        Assert.Equal(before.Keys.Order(), after.Keys.Order());                       // no file added, none removed
        var changed = after.Where(kv => before[kv.Key] != kv.Value).Select(kv => kv.Key).ToList();
        Assert.Empty(changed.Except(Three));                                         // GAMES.DB comes out the same bytes here
        Assert.Contains("aether/LIBRARY.IDX", changed);
        Assert.Contains("aether/ART.PAK", changed);
        var lib = LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX")));
        Assert.Equal("T-00001", lib.Entries.Single(x => x.Path == NewDisc).Key);
        Assert.Equal("My Alpha", lib.Entries.Single(x => x.Path == "Games/Alpha/Alpha.iso").TitleOverride);   // the user's rename kept
        Assert.True(CoverLookup.HasCover(ArtPak.Read(File.ReadAllBytes(Path.Combine(card, "aether", "ART.PAK"))), "T-00001", 1));
    }

    /// <summary>The same bytes as the Card Manager's Save changes writes for the card (its CardRebuilder.Run). Save
    /// also gives the online folder its picture when it has none (a file of its own, then in ART.PAK): the card here has
    /// it already, as a card saved with online discs on it has.</summary>
    [Fact]
    public void Lists_writes_what_save_changes_would()
    {
        using var t2 = new TempCard();
        var (card2, pack2) = Setup(t2);
        using (var p = CoverPack.Open(pack2))
            CardEditSession.Apply(new CardFs(card2), CardEditSession.Load(card2, Date), Date, null, CancellationToken.None, coverPack: p);

        using var t = new TempCard();
        var (card, pack) = Setup(t);
        const string folderArt = "AetherOnlineGames/FOLDER.PNG";
        File.Copy(Path.Combine(card2, folderArt), Path.Combine(card, folderArt));
        Assert.Equal(0, Run("lists", card, "--covers", pack, "--date", "20261223", "--allow-fixed").Rc);
        foreach (var f in Three)
            Assert.True(File.ReadAllBytes(Path.Combine(card, f)).AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(card2, f))), f);
    }

    [Fact]
    public void A_dry_run_writes_nothing_and_no_pack_means_no_cover_for_the_new_game()
    {
        using var t = new TempCard();
        var (card, _) = Setup(t);
        File.Delete(Path.Combine(card, "aether", "ART.PAK"));          // no cover from an earlier build either
        var before = Hashes(card);
        var (rc, o, e) = Run("lists", card, "--dry-run", "--allow-fixed");
        Assert.True(rc == 0, e);
        Assert.Contains("would write /aether/LIBRARY.IDX", o);
        Assert.Contains("\tkey T-00001\tcover NO", o);
        Assert.Contains("no bundled COVERS.PAK", e);
        Assert.Equal(before, Hashes(card));
    }

    [Theory]
    [InlineData("--covers")]
    [InlineData("--date 2026-12-23")]
    [InlineData("--nope")]
    public void Bad_arguments_are_usage_errors(string args)
    {
        using var t = new TempCard();
        var (card, _) = Setup(t);
        var before = Hashes(card);
        Assert.Equal(2, Run(["lists", card, "--allow-fixed", .. args.Split(' ')]).Rc);
        Assert.Equal(before, Hashes(card));
        Assert.Contains("vmcm lists <card-root>", Program.Usage);
    }

    [Fact]
    public void A_folder_that_is_not_an_aether_card_is_refused()
    {
        using var t = new TempCard();
        var (rc, _, e) = Run("lists", t.Dir, "--allow-fixed");
        Assert.Equal(1, rc);
        Assert.Contains("is not set up for Aether yet", e);
        Assert.Empty(Directory.EnumerateFileSystemEntries(t.Dir));
    }
}
