// Aether Card Manager, GPL-3.0-or-later.
// Menu settings and per-game options in the window (headless): the settings window swaps buttons rather than
// doubling one up, Done stages only a change; the inspector's per-game options stage into PERGAME.INI; Save changes
// writes both.
using Avalonia.Controls;
using Avalonia.LogicalTree;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class SettingsUiTests
{
    [Fact]
    public async Task Settings_and_per_game_options_are_staged_from_the_window_and_saved()
    {
        using var card = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([new GameRecord { Key = "T-1", TitleEn = "Alpha" }], ["Racing"], new Dictionary<string, string>(), 20261127));
        Directory.CreateDirectory(Path.Combine(card.Dir, "Alpha"));
        File.WriteAllBytes(Path.Combine(card.Dir, "Alpha", "Alpha.iso"), [.. Core.Disc.SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-1", ["area"] = "U", ["title"] = "ALPHA", ["device"] = "CD-1/1" }), .. new byte[2048]]);
        var status = await HeadlessApp.Run(async () =>
        {
            // a card that launches Aether from another menu: the Per-game saves switch is that mode's own choice,
            // off until turned on; the main-menu choice is not touched. A main-menu card: the switch is saves=, as before
            var so = new SettingsWindow(new MenuSettings(), ["saturn"], [], otherMenu: true);
            Assert.False(so.SavesSwitch!.IsChecked);
            so.SavesSwitch.IsChecked = true;
            so.Done();
            Assert.True(so.Result!.SavesOther);
            Assert.True(so.Result.Saves);
            var sm = new SettingsWindow(new MenuSettings(), ["saturn"], []);
            Assert.True(sm.SavesSwitch!.IsChecked);
            sm.SavesSwitch.IsChecked = false;
            sm.Done();
            Assert.False(sm.Result!.Saves);
            Assert.False(sm.Result.SavesOther);

            var sw = new SettingsWindow(new MenuSettings(), ["saturn", "vibemenu"], ["Racing"]);
            sw.Done();
            Assert.Null(sw.Result);                                            // nothing changed: nothing staged
            sw.Set(sw.Value.Assign(1, 'A'));
            sw.Done();
            Assert.Equal("BACXYZLR", sw.Result!.Pad);

            // a card sorted by discs in the menu showed "Year" here
            var multi = new SettingsWindow(MenuSettings.Parse("sort=multi\n"), ["saturn"], []);
            Assert.Contains("Multi-disc", multi.GetLogicalDescendants().OfType<ComboBox>().Select(c => c.SelectedItem));

            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
            w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
            w.Show();
            w.OpenCard(card.Dir);
            w.SettingsPrompt = (_, s) => Task.FromResult<MenuSettings?>(s with { FilterGenre = "Racing" });
            await w.EditMenuSettings();
            w.GameList.SelectedItem = w.Load!.Rows.Single();
            w.PgSlot.SelectedIndex = 10;                                       // Ask
            Assert.Equal(["T-1@U"], CardEdits.ChangedPerGame(w.Load));
            await w.SaveChanges();
            return w.Status.Text ?? "";
        });
        Assert.StartsWith("Saved:", status);
        Assert.Contains("filter_genre=Racing\n", File.ReadAllText(Path.Combine(card.Dir, "aether", "SETTINGS.INI")));
        Assert.Equal("ask", PerGameIni.Get(File.ReadAllText(Path.Combine(card.Dir, "aether", "PERGAME.INI")), "T-1@U")!.Slot);
    }
}
