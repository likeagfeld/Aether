// Aether Card Manager, GPL-3.0-or-later.
// File > Import settings from an older version, and its offer at the start (once) when a folder with an older
// version's settings is found on this PC (Core/Backup/OlderVersion.cs says what is taken and what never is).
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

    /// <summary>At the start: a folder with an older version's settings that this version does not use is offered
    /// once (never over another notice; then it is offered at the next start).</summary>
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

    /// <summary>The menu item: a folder found on this PC is offered first, with "Choose a folder" beside it; with none
    /// found the folder is asked for. `from` given: that folder, unasked.</summary>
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
        // the settings file is the one this window reads (in the app-data folder; a test's own file in a test)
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

    /// <summary>The imported file's values into the settings object this window (and what it opened) already holds, so
    /// a later Save writes them too; the theme and the update check show at once, the pane widths at the next start.</summary>
    void TakeImportedSettings()
    {
        var loaded = UiSettings.Load();
        foreach (var p in typeof(UiSettings).GetProperties().Where(p => p.CanRead && p.CanWrite && p.GetMethod!.IsStatic == false))
            p.SetValue(_settings, p.GetValue(loaded));
        _autoUpdateItem.IsChecked = _settings.CheckForUpdates;
        if (Enum.TryParse<ThemeKind>(_settings.Theme, out var kind)) { AppTheme.Use(kind); RefreshThemeControls(); }
    }
}
