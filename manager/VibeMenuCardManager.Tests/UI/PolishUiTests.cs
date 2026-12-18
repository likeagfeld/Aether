// Aether Card Manager, GPL-3.0-or-later.
// The window side of the safety and polish round (headless): Save changes shows its steps in the status bar and hides
// the bar when done, a full card blocks it with what to do, and "Disc info…" reads the selected image.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class PolishUiTests
{
    [Fact]
    public async Task Save_changes_reports_its_steps_a_full_card_is_blocked_and_disc_info_reads_the_image()
    {
        using var card = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"),
            GamesDb.Write([new GameRecord { Key = "T-1", TitleEn = "Alpha", LoaderHint = 2 }], [], new Dictionary<string, string>(), 20261127));
        Directory.CreateDirectory(Path.Combine(card.Dir, "Alpha"));
        File.WriteAllBytes(Path.Combine(card.Dir, "Alpha", "Alpha.iso"), [.. Core.Disc.SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-1", ["area"] = "U", ["title"] = "ALPHA", ["device"] = "CD-1/1" }), .. new byte[2048]]);
        var (blocked, steps, barHidden, info) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
            w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
            w.Show();
            w.OpenCard(card.Dir);
            var row = w.Load!.Rows.Single();
            w.GameList.SelectedItem = row;
            Core.Disc.DiscInfoData? got = null;
            w.DiscInfoPrompt = (_, d) => { got = d; return Task.CompletedTask; };
            await w.ShowDiscInfo();
            row.Favorite = true;
            w.FreeBytesForTests = 1000;
            await w.SaveChanges();
            string blocked = w.Status.Text ?? "";
            w.FreeBytesForTests = null;
            await w.SaveChanges();
            Avalonia.Threading.Dispatcher.UIThread.RunJobs();
            return (blocked, w.WorkLog.Select(p => p.Step).Distinct().ToList(), !w.WorkBar.IsVisible, got);
        });
        Assert.Contains("not enough free space", blocked);
        Assert.Contains("Make room on the card", blocked);
        Assert.Contains("Writing covers and settings", steps);
        Assert.Contains(steps, s => s.StartsWith("Rebuilding", StringComparison.Ordinal));
        Assert.True(barHidden);
        Assert.NotNull(info);
        Assert.Equal(("T-1", "Needs CWX"), (info!.Key, info.LoaderHint));
    }
}
