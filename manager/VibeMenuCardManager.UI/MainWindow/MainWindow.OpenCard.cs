// Aether Card Manager, GPL-3.0-or-later.
// The main window: picking a drive or folder and opening it as the card.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // ---- the mockup's own controls ----
    public readonly ComboBox DrivePicker = new() { MinWidth = 260 };
    public readonly Button RefreshDrives = new() { Content = "Refresh" };

    // =========================== Card open / scan ===========================

    /// <summary>Tests: replaces the real removable-drive enumeration below, so a test run never depends on (or
    /// reads) whatever is actually plugged into the machine running it -- a real removable drive showing up here
    /// auto-selects and opens it (OnDrivePicked), which a test that never calls OpenCard itself has no way to
    /// expect or guard against otherwise.</summary>
    public Func<List<string>>? RemovableDriveListForTests;
    /// <summary>Re-runs drive detection after RemovableDriveListForTests is set (object-initializer syntax sets it
    /// only after the constructor -- which already called RefreshDriveList once -- has returned).</summary>
    public void RefreshDriveListForTests() => RefreshDriveList();

    static List<string> RealRemovableDrives()
    {
        var items = new List<string>();
        try
        {
            foreach (var d in DriveInfo.GetDrives())
            {
                if (d.DriveType != DriveType.Removable) continue;
                try { if (d.IsReady) items.Add($"{d.Name}  {(string.IsNullOrEmpty(d.VolumeLabel) ? "no label" : d.VolumeLabel)} ({d.TotalFreeSpace / (1024 * 1024 * 1024)} GB free)"); }
                catch (IOException) { }
            }
        }
        catch (IOException) { }
        return items;
    }

    void RefreshDriveList()
    {
        var items = RemovableDriveListForTests?.Invoke() ?? RealRemovableDrives();
        bool none = items.Count == 0;
        if (none) items.Add("Browse…");
        DrivePicker.ItemsSource = items;
        DrivePicker.SelectedIndex = none ? -1 : 0;      // no card: never open the folder dialog for the user (it hung at start-up)
    }

    async void OnDrivePicked()
    {
        if (DrivePicker.SelectedItem is not string s) return;
        if (s == "Browse…")
        {
            DrivePicker.SelectedIndex = -1;             // so "Browse…" can be chosen again after a cancel
            await PickCard();
            return;
        }
        string drive = s.Split(' ')[0];
        OpenCard(drive);
    }

    public void OpenCard(string root)
    {
        if (root == "" || !Directory.Exists(root)) return;
        CardPath.Text = root;
        Load = CardEditSession.Load(root, BuildDate(DateTime.Now));
        if (root != _collapsedRoot) { _collapsed.Clear(); _collapsedRoot = root; }   // a different card: start fresh
        _activeView = LibraryView.All;
        _editingRow = null;
        _selectedFolderPath = null;
        _coverCache.Clear();
        _folderArtCache.Clear();
        History.Clear();
        RefreshUndoRedoMenu();
        if (Load.Problem != null) { Status.Text = Load.Problem; }
        else Status.Text = (Load.PendingRoomUpdate != null && !LobbySkipped ? Core.Online.RoomUpdateText.CutOff : null) ?? HandCopiedOnlineLine(Load) ?? $"Opened {root}.";
        // what is kept of an unfinished lobby update cannot be read: asked once the window is drawn (tests set the answer first)
        if (Load.Problem == null && File.Exists(Path.Combine(root, "aether", "ROOM.UPD")))
            RecordOffer = OfferClearRecordLater(root);
        NoteOnlineUpdates();
        RefreshLobbyUpdates();
        RefreshGameList();
        RefreshViewsList();
        ShowDetails(null);
        UpdateStatusCounts();
        RefreshPrepareCardState();
        StartOnlineScan();
        SweepOnlineWork();
        if (AutoBackupOnOpen && Load.Problem == null) TriggerPcBackup(root);
    }

    /// <summary>The line shown on opening a card with online discs copied in by hand (ONLINE.IDX does not list them, or
    /// their folder has no logo yet): what the next Save changes adds. Null when there are none.</summary>
    public static string? HandCopiedOnlineLine(CardLoad load)
    {
        int n = load.UnlistedOnlineDiscs.Count;
        if (n > 0) return $"{n} online disc{(n == 1 ? "" : "s")} copied in by hand will be added to the menu when you save.";
        return load.OnlineArtMissing ? $"The {OnlineBuckets.AetherFolder} folder's logo will be added when you save." : null;
    }

    Task PickCard() => PickFolder(CardPath, "The SD card's root folder", OpenCard);

    // ----- No card open -----

    /// <summary>Tests answer the "No card open" dialog: true = Open card…, false = Cancel.</summary>
    public Func<MainWindow, string, Task<bool>>? NoCardPrompt;
    /// <summary>Tests answer Open card's folder picker (null: cancelled); the argument is the window it is shown over.</summary>
    public Func<Window, Task<string?>>? CardFolderPrompt;

    /// <summary>The open flow from any window: the card folder picked (over `owner`) and opened as File > Open card…
    /// does. Null: an Aether card is open now; "" the picker was cancelled; else why the folder did not open as one.</summary>
    public async Task<string?> OpenCardFrom(Window owner)
    {
        string? dir;
        if (CardFolderPrompt != null) dir = await CardFolderPrompt(owner);
        else
        {
            var picked = await owner.StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = "The SD card's root folder" });
            dir = picked.Count > 0 ? picked[0].TryGetLocalPath() : null;
        }
        if (dir == null) return Load is { Problem: null } ? null : "";
        CardPath.Text = dir;
        OpenCard(dir);
        return Load is { Problem: null } ? null : Load?.Problem ?? $"{dir} could not be opened.";
    }

    /// <summary>For a File menu item that works on the open card: with none open (or a folder that is not an Aether
    /// card), a "No card open" dialog with Open card… that runs the open flow, and the item carries on once a card is
    /// open. False: cancelled, nothing done.</summary>
    public async Task<bool> EnsureCardOpen(string toDo, bool anyCard = false, string? ask = null)
    {
        bool Ok() => anyCard ? Load is { Root: not "" } : Load is { Problem: null };
        string? why = Load?.Problem;
        while (!Ok())
        {
            string text = (why is { Length: > 0 } ? why + "\n\n" : "No card open. ") + (ask ?? $"Open your Aether card to {toDo}.");
            if (!await (NoCardPrompt ?? DefaultNoCardDialog)(this, text)) return false;
            why = await OpenCardFrom(this);
            if (why == "") return false;
        }
        return true;
    }

    static async Task<bool> DefaultNoCardDialog(MainWindow owner, string text)
    {
        bool open = false;
        var w = new Window { Title = "No card open", Width = 500, SizeToContent = SizeToContent.Height, CanResize = false };
        var go = new Button { Content = "Open card…", Classes = { "primary" }, IsDefault = true };
        var cancel = new Button { Content = "Cancel", IsCancel = true };
        go.Click += (_, _) => { open = true; w.Close(); };
        cancel.Click += (_, _) => w.Close();
        w.Content = new StackPanel { Margin = new Thickness(20, 18), Spacing = 16, Children =
        {
            new DockPanel { Children =
            {
                new TextBlock { Text = "!", FontSize = 20, FontWeight = FontWeight.Bold, Width = 26, VerticalAlignment = VerticalAlignment.Top,
                                [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") }.Also(i => DockPanel.SetDock(i, Dock.Left)),
                new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap },
            } },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { cancel, go } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return open;
    }
}
