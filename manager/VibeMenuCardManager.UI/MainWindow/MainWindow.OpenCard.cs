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
    public readonly ComboBox DrivePicker = new() { MinWidth = 260 };
    public readonly Button RefreshDrives = new() { Content = "Refresh" };

    /// <summary>Tests: the drives to list in place of the real ones; a drive in the test machine would otherwise be
    /// opened.</summary>
    public Func<List<string>>? RemovableDriveListForTests;
    /// <summary>Tests: lists the drives again after RemovableDriveListForTests was set; the constructor has already listed
    /// them once.</summary>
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
        DrivePicker.SelectedIndex = none ? -1 : 0;      // no drive: never open the folder dialog unasked, it blocks the start
    }

    async void OnDrivePicked()
    {
        if (DrivePicker.SelectedItem is not string s) return;
        if (s == "Browse…")
        {
            DrivePicker.SelectedIndex = -1;             // so that "Browse…" can be chosen again after a cancel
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
        if (root != _collapsedRoot) { _collapsed.Clear(); _collapsedRoot = root; }
        _activeView = LibraryView.All;
        _editingRow = null;
        _selectedFolderPath = null;
        _coverCache.Clear();
        _folderArtCache.Clear();
        History.Clear();
        RefreshUndoRedoMenu();
        if (Load.Problem != null) { Status.Text = Load.Problem; }
        else Status.Text = (Load.PendingRoomUpdate != null && !LobbySkipped ? Core.Online.RoomUpdateText.CutOff : null) ?? HandCopiedOnlineLine(Load) ?? $"Opened {root}.";
        // The record of an unfinished lobby update cannot be read: ask, but only once the window is drawn.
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

    /// <summary>What the next Save changes adds for online discs the player copied in by hand; null when there are none.</summary>
    public static string? HandCopiedOnlineLine(CardLoad load)
    {
        int n = load.UnlistedOnlineDiscs.Count;
        if (n > 0) return $"{n} online disc{(n == 1 ? "" : "s")} copied in by hand will be added to the menu when you save.";
        return load.OnlineArtMissing ? $"The {OnlineBuckets.AetherFolder} folder's logo will be added when you save." : null;
    }

    Task PickCard() => PickFolder(CardPath, "The SD card's root folder", OpenCard);

    /// <summary>Tests answer the "No card open" dialog: true = Open card…, false = Cancel.</summary>
    public Func<MainWindow, string, Task<bool>>? NoCardPrompt;
    /// <summary>Tests answer the folder picker; the argument is the window it is shown over, null = cancelled.</summary>
    public Func<Window, Task<string?>>? CardFolderPrompt;

    /// <summary>Lets the player pick a card's folder and opens it. Returns null when a card is open now, "" when cancelled,
    /// else why it could not be opened.</summary>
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

    /// <summary>Makes sure that a card is open, and offers to open one when none is. False means cancelled.</summary>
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
