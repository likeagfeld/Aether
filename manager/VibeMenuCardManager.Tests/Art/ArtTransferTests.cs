// Aether Card Manager, GPL-3.0-or-later.
// Cover export (BOX.TGA, else ART.PAK, to PNG, never over a file) and import (matched by [code], code, key or name;
// staged as Change cover does; a game sharing its folder reported, never given a shared BOX.TGA). Temp folders only.
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.Art;

public class ArtTransferTests
{
    static RgbaImage Img(byte v, int w = 40, int h = 60) => new(w, h, [.. Enumerable.Repeat(v, w * h * 4)]);

    static void Iso(string root, string rel, string product)
    {
        string p = Path.Combine(root, rel.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(Path.GetDirectoryName(p)!);
        File.WriteAllBytes(p, [.. Core.Disc.SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = product, ["area"] = "U", ["title"] = "X", ["device"] = "CD-1/1" }), .. new byte[2048]]);
    }

    static TempCard Card()
    {
        var c = new TempCard();
        Directory.CreateDirectory(Path.Combine(c.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(c.Dir, "aether", "GAMES.DB"), GamesDb.Write(
            [new GameRecord { Key = "T-1", TitleEn = "Alpha" }, new GameRecord { Key = "T-2", TitleEn = "Beta" }, new GameRecord { Key = "T-3", TitleEn = "Gamma" }],
            [], new Dictionary<string, string>(), 20261127));
        Iso(c.Dir, "Alpha/Alpha.iso", "T-1");
        File.WriteAllBytes(Path.Combine(c.Dir, "Alpha", "BOX.TGA"), TgaEncoder.Encode(Img(200)));
        Iso(c.Dir, "Beta/Beta.iso", "T-2");
        Iso(c.Dir, "Loose/g1.iso", "T-3");
        Iso(c.Dir, "Loose/g2.iso", "T-9");
        return c;
    }

    [Fact]
    public void Export_writes_each_cover_as_png_and_never_over_a_file()
    {
        using var card = Card();
        using var outd = new TempCard();
        var load = CardEditSession.Load(card.Dir, 20261127);
        var db = load.Db.Records.ToDictionary(r => r.Key);
        File.WriteAllBytes(Path.Combine(outd.Dir, "Alpha [T-1].png"), [9]);
        var r = ArtTransfer.Export(load, outd.Dir, db);
        Assert.Equal(["Alpha [T-1] (2).png"], r.Written.Select(Path.GetFileName));
        Assert.Equal([9], File.ReadAllBytes(Path.Combine(outd.Dir, "Alpha [T-1].png")));      // untouched
        Assert.Equal(40, RgbaImage.Decode(File.ReadAllBytes(r.Written[0])).W);                 // BOX.TGA at its own size
        Assert.Equal(3, r.NoCover.Count);
    }

    [Fact]
    public void Import_matches_by_code_tag_code_and_name_and_reports_the_rest()
    {
        using var card = Card();
        using var ind = new TempCard();
        var load = CardEditSession.Load(card.Dir, 20261127);
        var db = load.Db.Records.ToDictionary(r => r.Key);
        File.WriteAllBytes(Path.Combine(ind.Dir, "Anything [T-2].png"), CoverEncoder.EncodePng(Img(10)));
        File.WriteAllBytes(Path.Combine(ind.Dir, "alpha.png"), CoverEncoder.EncodePng(Img(20)));
        File.WriteAllBytes(Path.Combine(ind.Dir, "t-3.jpg"), [1]);                     // a loose game: shares its folder
        File.WriteAllBytes(Path.Combine(ind.Dir, "Nobody.png"), CoverEncoder.EncodePng(Img(30)));
        File.WriteAllText(Path.Combine(ind.Dir, "notes.txt"), "x");
        File.WriteAllBytes(Path.Combine(ind.Dir, "_.png"), [1]);                          // names nothing, never "every game"
        File.WriteAllBytes(Path.Combine(ind.Dir, "x [ ].png"), [1]);
        var plan = ArtTransfer.Plan(load, ind.Dir, db);
        Assert.Equal([("Anything [T-2].png", "Beta.iso", "code T-2"), ("alpha.png", "Alpha.iso", "name")],
                     plan.Matches.Select(m => (Path.GetFileName(m.File), m.Rows.Single().FileName, m.How)).OrderBy(x => x.Item1, StringComparer.Ordinal));
        Assert.Equal(["Nobody.png", "_.png", "x [ ].png"], plan.Unmatched.Select(Path.GetFileName).Order(StringComparer.Ordinal));
        Assert.Equal("t-3.jpg", Path.GetFileName(Assert.Single(plan.SharedFolder).File));
    }

    [Fact]
    public async Task The_window_stages_imported_covers_with_one_undo_and_save_writes_them()
    {
        using var card = Card();
        using var ind = new TempCard();
        File.WriteAllBytes(Path.Combine(ind.Dir, "Beta [T-2].png"), CoverEncoder.EncodePng(Img(77)));
        var status = await VibeMenuCardManager.Tests.UI.HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
            w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
            w.Show();
            w.OpenCard(card.Dir);
            await w.ImportCovers(ind.Dir);
            Assert.NotNull(w.Load!.Rows.Single(r => r.Key == "T-2").PendingCover);
            w.UndoLast();
            Assert.Null(w.Load.Rows.Single(r => r.Key == "T-2").PendingCover);
            w.RedoLast();
            await w.SaveChanges();
            return w.Status.Text ?? "";
        });
        Assert.StartsWith("Saved:", status);
        Assert.True(File.Exists(Path.Combine(card.Dir, "Beta", "BOX.TGA")));
    }
}
