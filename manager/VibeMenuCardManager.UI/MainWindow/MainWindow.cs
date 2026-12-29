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
    // ---- the legacy/test surface (ShellSmokeTests): Build and CardWriteGuard keep working unchanged ----
    public readonly TextBox CardPath = new() { PlaceholderText = "The SD card's root folder" };
    public readonly Button Browse = new() { Content = "Browse..." };
    // Punch-list round: IsVisible, not just IsEnabled -- "the Cancel button should only appear while a long
    // operation runs", not sit there greyed out the rest of the time.
    public readonly Button CancelButton = new() { Content = "Cancel", IsEnabled = false, IsVisible = false };
    public readonly Button AboutButton = new() { Content = "About" };
    public bool IsBusy { get; private set; }
    CancellationTokenSource? _cts;

    public CardLoad? Load { get; private set; }

    /// <param name="removableDriveListForTests">Tests only: replaces the real removable-drive enumeration from the
    /// very first drive detection (the constructor's own RefreshDriveList() call below) -- a constructor parameter,
    /// not a property set by the usual object-initializer syntax, because that runs only after the constructor (and
    /// so after this first detection) has already returned, which is too late to stop a real removable drive from
    /// auto-selecting and opening itself before a test gets a chance to override anything.</param>
    readonly UiSettings _settings;

    /// <param name="autoBackupOnOpen">PC backup/restore: same timing concern as removableDriveListForTests above --
    /// RefreshDriveList() below can call OpenCard synchronously, during construction, for a real or injected drive
    /// at index 0, so this must be set before that call too, not by an object-initializer property afterward (that
    /// bug, already fixed once for the drive list, would otherwise mean the single most common path -- the app
    /// auto-opening whatever card is plugged in -- never backs up at all).</param>
    public MainWindow(Func<List<string>>? removableDriveListForTests = null, bool autoBackupOnOpen = false, bool checkUpdatesOnStart = false)
    {
        RemovableDriveListForTests = removableDriveListForTests;
        AutoBackupOnOpen = autoBackupOnOpen;
        _settings = UiSettings.Load();
        _autoUpdateItem.IsChecked = _settings.CheckForUpdates;
        _autoUpdateItem.Click += (_, _) => { _settings.CheckForUpdates = !_settings.CheckForUpdates; _autoUpdateItem.IsChecked = _settings.CheckForUpdates; _settings.Save(); };
        Closed += (_, _) => { try { _installing?.Cancel(); } catch (ObjectDisposedException) { } };     // an update's download ends with the window
        Closed += (_, _) => StartUpdater();                 // and a prepared update is installed once it has really closed
        if (checkUpdatesOnStart) Opened += (_, _) => ShowUpdateFailure();      // before the check: its banner carries the reason too
        if (checkUpdatesOnStart) Opened += (_, _) => OlderOfferTask = OfferOlderSettings();
        if (checkUpdatesOnStart && _settings.CheckForUpdates) Opened += async (_, _) => await CheckForUpdates(manual: false);
        // the real app cleans the made discs' work folder: leftovers of an earlier run go at start-up
        OnlineSweep = checkUpdatesOnStart;
        if (OnlineSweep) SweepOnlineWork();
        // the Aether Online games: R11's feed as kept from the last start now (no network), fetched once the window is up
        if (checkUpdatesOnStart)
        {
            var kept = Core.Online.AetherFeed.LoadKept(AppDataDir.Get());
            if (kept.Any) OnlineList = kept.WithSwitchboard();
            if (_settings.CheckForUpdates) Opened += async (_, _) => await RefreshOnlineList();   // no fetch when updates are off
        }
        Title = $"{Credits.Product} {Credits.Version}";
        Width = 1180;
        Height = 760;
        MinWidth = 900;     // below this the tree/center/details three-pane layout has nothing left for the center column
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
        if (ViewsList.ItemsSource == null) RefreshViewsList();      // no card yet: the ONLINE section (Set up Aether Online)

        // Packaging: a packaged release ships its own "release" folder next to the exe, so Build card
        // needs no setup -- auto-fill ReleasePath when one is there and looks complete, never overriding a user's
        // own choice on a later OpenCard/refresh.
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

    /// <summary>Tests: answers the folder dialog (the title in, the chosen path or null out) instead of showing it.</summary>
    public Func<string, Task<string?>>? PickFolderForTests;

    async Task PickFolder(TextBox into, string title, Action<string>? then = null)
    {
        string? p;
        if (PickFolderForTests != null) p = await PickFolderForTests(title);
        else
        {
            var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = title });
            p = picked.Count > 0 ? picked[0].TryGetLocalPath() : null;
        }
        if (p != null) { into.Text = p; then?.Invoke(p); }
    }

    // ----- Cover export / import -----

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

/// <summary>A plain ICommand for code-built menus (no CommunityToolkit/ReactiveUI dependency).</summary>
sealed class RelayCommand(Action execute) : System.Windows.Input.ICommand
{
    public event EventHandler? CanExecuteChanged { add { } remove { } }
    public bool CanExecute(object? parameter) => true;
    public void Execute(object? parameter) => execute();
}
