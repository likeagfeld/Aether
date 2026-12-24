// Aether Card Manager, GPL-3.0-or-later.
// File > Import settings from an older version, and its offer at the start (headless; every folder is a temp one).
using System.Text.Json;
using Avalonia.Controls;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class OlderVersionUiTests
{
    static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));
    static Button Choice(MainWindow w, string label) =>
        Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(w.UpdateBanner.Child!).OfType<Button>().Single(b => (string?)b.Content == label);
    static void Click(Button b) => b.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));

    static string OldSettingsFolder(string dir)
    {
        Directory.CreateDirectory(dir);
        File.WriteAllText(Path.Combine(dir, "ui-settings.json"), """{"TreePaneWidth":310,"CheckForUpdates":false,"Theme":"Light","ChdmanPath":"D:\\tools\\chdman.exe"}""");
        return dir;
    }

    [Fact]
    public async Task The_menu_item_imports_from_the_chosen_folder_says_what_and_later_saves_keep_it()
    {
        using var t = new TempCard();
        string src = OldSettingsFolder(Path.Combine(t.Dir, "copy from the old PC")), file = Path.Combine(t.Dir, "now", "ui-settings.json");
        var (menu, said, status, check) = await HeadlessApp.Run(async () =>
        {
            UiSettings.PathOverrideForTests = file;
            var w = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = Path.Combine(t.Dir, "programs", "app"), PickFolderForTests = _ => Task.FromResult<string?>(src) };
            w.Show();
            bool menu = Avalonia.LogicalTree.LogicalExtensions.GetLogicalDescendants(w).OfType<MenuItem>().Any(m => (string?)m.Header == MainWindow.OlderImportMenuItem);
            await w.ImportOlderSettings();
            string said = Text(w.UpdateBanner.Child!), status = w.Status.Text ?? "";
            bool check = w.AutoUpdateItemForTests.IsChecked;
            w.SetTheme(ThemeKind.Dark);                                        // a later save writes the imported values too
            w.Close();
            return (menu, said, status, check);
        });
        Assert.True(menu);
        Assert.Contains("Imported from " + src + ": your settings.", said);
        Assert.Equal(said, status);
        Assert.False(check);                                                   // shown at once
        var s = JsonSerializer.Deserialize<UiSettings>(File.ReadAllText(file))!;
        Assert.Equal((310d, false, "Dark", @"D:\tools\chdman.exe", true), (s.TreePaneWidth, s.CheckForUpdates, s.Theme, s.ChdmanPath, s.OlderImportOffered));
    }

    [Fact]
    public async Task A_folder_with_older_settings_beside_the_program_is_offered_at_the_start_once()
    {
        using var t = new TempCard();
        string app = Path.Combine(t.Dir, "apps", "AetherCardManager"), file = Path.Combine(t.Dir, "now", "ui-settings.json");
        Directory.CreateDirectory(app);
        string old = OldSettingsFolder(Path.Combine(t.Dir, "apps", "settings kept from before"));
        var (offer, after, again, menuOffer) = await HeadlessApp.Run(async () =>
        {
            UiSettings.PathOverrideForTests = file;
            var w = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app };
            w.Show();
            await w.OfferOlderSettingsForTests();
            string offer = w.UpdateBanner.IsVisible ? Text(w.UpdateBanner.Child!) : "";
            Click(Choice(w, "Not now"));
            bool after = w.UpdateBanner.IsVisible;
            w.Close();
            var next = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app };
            next.Show();
            await next.OfferOlderSettingsForTests();
            bool again = next.UpdateBanner.IsVisible;
            await next.ImportOlderSettings();                                  // the menu item still finds it
            string menuOffer = Text(next.UpdateBanner.Child!);
            next.Close();
            return (offer, after, again, menuOffer);
        });
        Assert.Contains("Settings from an older version of the Card Manager were found in " + old, offer);
        Assert.False(after);
        Assert.False(again);
        Assert.Contains("were found in " + old, menuOffer);
        Assert.False(File.Exists(file) && File.ReadAllText(file).Contains("chdman"));   // offered, nothing imported unasked
    }

    [Fact]
    public async Task Nothing_is_offered_when_no_older_settings_are_found()
    {
        using var t = new TempCard();
        string app = Path.Combine(t.Dir, "apps", "AetherCardManager");
        Directory.CreateDirectory(Path.Combine(t.Dir, "apps", "AetherCardManager-0.2", "release"));
        File.WriteAllText(Path.Combine(t.Dir, "apps", "AetherCardManager-0.2", "AetherCardManager.dll"), "x");
        Directory.CreateDirectory(app);
        var (shown, said) = await HeadlessApp.Run(async () =>
        {
            UiSettings.PathOverrideForTests = Path.Combine(t.Dir, "now", "ui-settings.json");
            var w = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app, PickFolderForTests = _ => Task.FromResult<string?>(Path.Combine(t.Dir, "apps", "AetherCardManager-0.2")) };
            w.Show();
            await w.OfferOlderSettingsForTests();
            bool shown = w.UpdateBanner.IsVisible;
            await w.ImportOlderSettings();                                     // the old program folder, chosen by hand
            string said = Text(w.UpdateBanner.Child!);
            w.Close();
            return (shown, said);
        });
        Assert.False(shown);
        Assert.Contains("this version already has your settings and PC backups", said);
    }
}
