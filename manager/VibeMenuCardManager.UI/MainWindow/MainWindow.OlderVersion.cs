// Aether Card Manager, GPL-3.0-or-later.
// The main window: importing the settings of an older version (Core/Backup/OlderVersion.cs).
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Backup;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public const string OlderImportMenuItem = "Import settings from an older version…";

    /// <summary>Tests: the look for an older version's folder that the start made.</summary>
    public Task OlderOfferTask { get; private set; } = Task.CompletedTask;

    /// <summary>Tests: the start's offer, awaited.</summary>
    public Task OfferOlderSettingsForTests() => OfferOlderSettings();
    public MenuItem AutoUpdateItemForTests => _autoUpdateItem;

    string AppDirNow() => (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');

    static TextBlock BannerText(string text) => new() { Text = text, TextWrapping = Avalonia.Media.TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center };

    Button CloseBanner(string label = "Close")
    {
        var b = new Button { Content = label };
        b.Click += (_, _) => UpdateBanner.IsVisible = false;
        return b;
    }

    /// <summary>Offers once, at the start, to import an older version's folder found on this PC. Waits for the next start
    /// when another notice is showing.</summary>
    async Task OfferOlderSettings()
    {
        if (_settings.OlderImportOffered) return;
        string appDir = AppDirNow(), data = AppDataDir.Get();
        var found = await Task.Run(() => OlderVersion.Find(appDir, data));
        if (found.Count == 0 || UpdateBanner.IsVisible) return;
        var import = new Button { Content = "Import" };
        var later = CloseBanner("Not now");
        import.Click += async (_, _) => await ImportOlderSettings(found[0]);
        later.Click += (_, _) => { _settings.OlderImportOffered = true; _settings.Save(); };
        ShowBanner(BannerText($"Settings from an older version of the Card Manager were found in {found[0]}. Import them? " +
                              $"(Later: File > {OlderImportMenuItem.TrimEnd('…')}.)"), import, later);
    }

    /// <summary>Imports from a folder found on this PC, or one the player chooses. With `from` it uses that folder and does
    /// not ask.</summary>
    public async Task ImportOlderSettings(string? from = null)
    {
        string appDir = AppDirNow(), data = AppDataDir.Get();
        if (from == null)
        {
            var found = await Task.Run(() => OlderVersion.Find(appDir, data));
            if (found.Count > 0)
            {
                var import = new Button { Content = "Import" };
                var choose = new Button { Content = "Choose a folder…" };
                import.Click += async (_, _) => await ImportOlderSettings(found[0]);
                choose.Click += async (_, _) => { if (await PickOlderFolder() is string p) await ImportOlderSettings(p); };
                ShowBanner(BannerText($"Settings from an older version were found in {found[0]}."), import, choose, CloseBanner());
                return;
            }
            from = await PickOlderFolder();
            if (from == null) return;
        }
        string source = from, defaults = System.Text.Json.JsonSerializer.Serialize(new UiSettings());
        string settingsFile = UiSettings.ResolvedPath;
        // this window's own settings file, which in a test is another than the one in the app-data folder
        var report = await Task.Run(() => OlderVersion.Import(source, data, defaults, settingsFile));
        if (report.Imported.Contains(OlderVersion.SettingsName)) TakeImportedSettings();
        _settings.OlderImportOffered = true;
        _settings.Save();
        Status.Text = report.Text;
        ShowBanner(BannerText(report.Text), CloseBanner());
    }

    async Task<string?> PickOlderFolder()
    {
        const string title = "The older version's folder (or a copy of its settings folder)";
        if (PickFolderForTests != null) return await PickFolderForTests(title);
        var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = title });
        return picked.Count > 0 ? picked[0].TryGetLocalPath() : null;
    }

    /// <summary>Copies the imported values into the settings this window already holds, or its next Save would undo them.
    /// The pane widths show at the next start.</summary>
    void TakeImportedSettings()
    {
        var loaded = UiSettings.Load();
        foreach (var p in typeof(UiSettings).GetProperties().Where(p => p.CanRead && p.CanWrite && p.GetMethod!.IsStatic == false))
            p.SetValue(_settings, p.GetValue(loaded));
        _autoUpdateItem.IsChecked = _settings.CheckForUpdates;
        if (Enum.TryParse<ThemeKind>(_settings.Theme, out var kind)) { AppTheme.Use(kind); RefreshThemeControls(); }
    }
}
