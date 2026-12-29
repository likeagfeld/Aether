// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's main window: its start. The rest is one file a job beside this one.
using Avalonia.Controls;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow : Window
{
    public readonly TextBox CardPath = new() { PlaceholderText = "The SD card's root folder" };
    public readonly Button Browse = new() { Content = "Browse..." };
    public readonly Button CancelButton = new() { Content = "Cancel", IsEnabled = false, IsVisible = false };
    public readonly Button AboutButton = new() { Content = "About" };
    public bool IsBusy { get; private set; }
    CancellationTokenSource? _cts;

    public CardLoad? Load { get; private set; }

    readonly UiSettings _settings;

    /// <param name="removableDriveListForTests">Tests: the drives to list. A parameter, because the constructor itself
    /// already lists them.</param>
    /// <param name="autoBackupOnOpen">A parameter for the same reason: the constructor can open a card.</param>
    public MainWindow(Func<List<string>>? removableDriveListForTests = null, bool autoBackupOnOpen = false, bool checkUpdatesOnStart = false)
    {
        RemovableDriveListForTests = removableDriveListForTests;
        AutoBackupOnOpen = autoBackupOnOpen;
        _settings = UiSettings.Load();
        _autoUpdateItem.IsChecked = _settings.CheckForUpdates;
        _autoUpdateItem.Click += (_, _) => { _settings.CheckForUpdates = !_settings.CheckForUpdates; _autoUpdateItem.IsChecked = _settings.CheckForUpdates; _settings.Save(); };
        Closed += (_, _) => { try { _installing?.Cancel(); } catch (ObjectDisposedException) { } };     // a running download ends with the window
        Closed += (_, _) => StartUpdater();                 // a prepared update is installed once the window has really closed
        if (checkUpdatesOnStart) Opened += (_, _) => ShowUpdateFailure();      // before the check, whose banner shows the reason too
        if (checkUpdatesOnStart) Opened += (_, _) => OlderOfferTask = OfferOlderSettings();
        if (checkUpdatesOnStart && _settings.CheckForUpdates) Opened += async (_, _) => await CheckForUpdates(manual: false);
        // what an earlier run left in the made discs' work folder is deleted now
        OnlineSweep = checkUpdatesOnStart;
        if (OnlineSweep) SweepOnlineWork();
        // the online games: first the list kept from the last start, then the newest one once the window is up
        if (checkUpdatesOnStart)
        {
            var kept = Core.Online.AetherFeed.LoadKept(AppDataDir.Get());
            if (kept.Any) OnlineList = kept.WithSwitchboard();
            if (_settings.CheckForUpdates) Opened += async (_, _) => await RefreshOnlineList();   // none when updates are switched off
        }
        Title = $"{Credits.Product} {Credits.Version}";
        Width = 1180;
        Height = 760;
        MinWidth = 900;     // narrower than this, the list between the two panes has no room
        MinHeight = 520;
        Icon = AppIcon.Value;
        WireLegacyHandlers();
        ApplyTheme();
        WireThemeControls();

        Closing += OnClosing;
        OnlineBar = MakeOnlineBar();
        OnlineBar.Rendered += () => { RefreshViewsList(); RefreshOnlineWelcome(); };   // the setup badge follows the helper
        Opened += async (_, _) => await OnlineBar.OnOpenedAsync();
        Content = BuildLayout();
        RefreshDriveList();
        if (ViewsList.ItemsSource == null) RefreshViewsList();      // no card yet: only the ONLINE section

        // A packaged release has its own "release" folder next to the exe.
        string bundled = Path.Combine(AppContext.BaseDirectory, "release");
        if (Directory.Exists(bundled) && Core.Card.CardPipeline.CheckRelease(bundled, compat: true).Count == 0)
            ReleasePath.Text = bundled;
    }

    void WireLegacyHandlers()
    {
        Browse.Click += async (_, _) => await PickCard();
        BrowseRelease.Click += async (_, _) => await PickFolder(ReleasePath, "The Aether release folder");
        BuildCard.Click += async (_, _) => await RunBuild();
        CancelButton.Click += (_, _) => CancelImport();
        AboutButton.Click += async (_, _) => await new AboutWindow().ShowDialog(this);
    }

    /// <summary>Tests answer the folder dialog: title in, path or null out.</summary>
    public Func<string, Task<string?>>? PickFolderForTests;

    async Task PickFolder(TextBox into, string title, Action<string>? then = null)
    {
        string? path;
        if (PickFolderForTests != null) path = await PickFolderForTests(title);
        else
        {
            var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = title });
            path = picked.Count > 0 ? picked[0].TryGetLocalPath() : null;
        }
        if (path != null) { into.Text = path; then?.Invoke(path); }
    }

    async Task<string?> PickFolderPath(string title)
    {
        var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = title, AllowMultiple = false });
        return picked.Count > 0 ? picked[0].TryGetLocalPath() : null;
    }

    void Busy(bool busy)
    {
        IsBusy = busy;
        if (!busy && _closeWhenDone) Dispatcher.UIThread.Post(Close);
        BuildCard.IsEnabled = !busy;
        if (busy) PrepareCardButton.IsEnabled = SwitchModeButton.IsEnabled = false; else RefreshPrepareCardState();
        SaveChangesButton.IsEnabled = !busy && Load != null && CardEditSession.HasChanges(Load);
        LobbyBox.IsEnabled = !busy;
    }

    static string? Opt(TextBox t) => string.IsNullOrWhiteSpace(t.Text) ? null : t.Text.Trim();
}

/// <summary>A plain command for menus built in code.</summary>
sealed class RelayCommand(Action execute) : System.Windows.Input.ICommand
{
    public event EventHandler? CanExecuteChanged { add { } remove { } }
    public bool CanExecute(object? parameter) => true;
    public void Execute(object? parameter) => execute();
}
