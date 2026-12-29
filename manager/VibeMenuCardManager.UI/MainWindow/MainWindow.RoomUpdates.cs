// Aether Card Manager, GPL-3.0-or-later.
// The main window: "Update the lobby on N discs", done after everything else in Save changes (Core/Online/RoomUpdates.cs).
using Avalonia.Controls;
using Avalonia.Layout;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests answer "The card stopped responding": true = Try again, false = Skip lobby updates, null = the window
    /// was closed.</summary>
    public Func<MainWindow, string, Task<bool?>>? LobbyStoppedPrompt;
    /// <summary>Tests answer the question whether to clear an unreadable record: true = clear it.</summary>
    public Func<MainWindow, string, Task<bool>>? LobbyRecordPrompt;
    /// <summary>The question about an unreadable record while it is open; completed when none was asked.</summary>
    public Task RecordOffer { get; private set; } = Task.CompletedTask;
    /// <summary>The player chose "Skip lobby updates". Lasts until the program is closed and is never saved.</summary>
    public bool LobbySkipped { get; private set; }

    public readonly CheckBox LobbyBox = new() { IsChecked = true, IsVisible = false, VerticalAlignment = VerticalAlignment.Center };
    /// <summary>The discs, by card, that refused a lobby update: not counted and not tried again in this run of the app.</summary>
    readonly Dictionary<string, HashSet<string>> _lobbyRefused = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>The number of discs on the open card whose lobby Save changes would update.</summary>
    public int RoomUpdateCount() => Load is { Problem: null } load ? CardEditSession.LobbyToUpdate(load) : 0;

    /// <summary>Looks up which discs can take the update. Reads only each disc's 64-byte stamp and writes nothing.</summary>
    public void RefreshLobbyUpdates()
    {
        if (Load is { Problem: null } load)
        {
            load.LobbyRefused = _lobbyRefused.GetValueOrDefault(load.Root) ?? new(StringComparer.Ordinal);
            load.LobbyUpdates = RoomUpdates.Find(OnlineList, load.Root);
            load.UpdateLobby = LobbyBox.IsChecked == true;
            load.SkipLobby = LobbySkipped;
        }
        UpdateStatusCounts();
    }

    void LobbyTicked()
    {
        if (Load == null) return;
        Load.UpdateLobby = LobbyBox.IsChecked == true;
        UpdateStatusCounts();
    }

    /// <summary>Shows the box with the number of discs; hidden when there are none.</summary>
    void ShowLobbyBox()
    {
        int n = Load is { Problem: null } load && !LobbySkipped ? load.LobbyUpdates.Count(u => !load.LobbyRefused.Contains(u.Folder)) : 0;
        LobbyBox.Content = RoomUpdateText.Tick(n);
        ToolTip.SetTip(LobbyBox, RoomUpdateText.TickTip);
        LobbyBox.IsVisible = n > 0;
    }

    /// <summary>Reads again what is unfinished and which discs can take the update: after a stop, a disc may have been put
    /// back to its old lobby.</summary>
    void SyncLobby(string root)
    {
        if (Load is { Problem: null } load && load.Root == root) load.PendingRoomUpdate = RoomUpdates.Pending(root);
        RefreshLobbyUpdates();
        ShowLobbyBox();
    }

    /// <summary>Offers to clear the record of an unfinished lobby update when it cannot be read; never cleared without the
    /// player's word. True: it was cleared.</summary>
    public async Task<bool> OfferClearRecord(string root, string? identity)
    {
        if (!await Task.Run(() => RoomUpdates.Unreadable(root))) return false;
        if (!await (LobbyRecordPrompt ?? AskClearRecord)(this, RoomUpdateText.RecordUnreadable)) return false;
        Busy(true);
        bool cleared;
        try { cleared = await Task.Run(() => RoomUpdates.ClearUnreadable(new CardFs(root, identity))); }
        finally { Busy(false); }
        if (!cleared) return false;
        SyncLobby(root);
        Status.Text = RoomUpdateText.RecordCleared;
        return true;
    }

    async Task OfferClearRecordLater(string root)
    {
        await Avalonia.Threading.Dispatcher.UIThread.InvokeAsync(() => { }, Avalonia.Threading.DispatcherPriority.Background);
        await OfferClearRecord(root, null);
    }

    static async Task<bool> AskClearRecord(MainWindow owner, string line)
    {
        bool result = false;
        var w = new Window { Title = RoomUpdateText.RecordUnreadableTitle, Width = 480, SizeToContent = SizeToContent.Height, CanResize = false };
        var clear = new Button { Content = RoomUpdateText.ClearRecord };
        var later = new Button { Content = RoomUpdateText.NotNow, IsDefault = true };
        clear.Click += (_, _) => { result = true; w.Close(); };
        later.Click += (_, _) => w.Close();
        w.Content = new StackPanel { Margin = new Avalonia.Thickness(16), Spacing = 12, Children =
        {
            new TextBlock { Text = line, TextWrapping = Avalonia.Media.TextWrapping.Wrap },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { clear, later } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return result;
    }

    /// <summary>Asks how to go on after the card stopped in a lobby update. Skipping first puts back a disc that was half
    /// updated, if the card takes writes again. `saveStopped`: the player's own changes are not saved yet either.</summary>
    async Task LobbyStopped(string line, bool saveStopped, string root, string identity)
    {
        SyncLobby(root);
        // a record that cannot be read has a question of its own
        if (await OfferClearRecord(root, identity))
        {
            if (saveStopped && Load is { Problem: null } changed && CardEditSession.HasChanges(changed)) await SaveChanges();
            return;
        }
        bool? again = await (LobbyStoppedPrompt ?? AskLobbyStopped)(this, line);
        if (again == null) return;
        if (again == true) { await SaveChanges(); return; }
        LobbySkipped = true;
        Busy(true);
        try { await Task.Run(() => RoomUpdates.PutBackPending(new CardFs(root, identity), why => global::VibeMenuCardManager.Core.About.AppLog.Write("lobby update: " + why))); }
        finally { Busy(false); }
        SyncLobby(root);
        if (saveStopped && Load is { Problem: null } load && CardEditSession.HasChanges(load)) await SaveChanges();
        else Status.Text = RoomUpdateText.Skipped;
    }

    static async Task<bool?> AskLobbyStopped(MainWindow owner, string line)
    {
        bool? result = null;
        var w = new Window { Title = RoomUpdateText.CardStoppedTitle, Width = 480, SizeToContent = SizeToContent.Height, CanResize = false };
        var again = new Button { Content = RoomUpdateText.TryAgain, IsDefault = true };
        var skip = new Button { Content = RoomUpdateText.SkipLobby };
        again.Click += (_, _) => { result = true; w.Close(); };
        skip.Click += (_, _) => { result = false; w.Close(); };
        w.Content = new StackPanel { Margin = new Avalonia.Thickness(16), Spacing = 12, Children =
        {
            new TextBlock { Text = line, TextWrapping = Avalonia.Media.TextWrapping.Wrap },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { skip, again } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return result;
    }

    /// <summary>Finds a lobby's file for Save changes; it is kept beside the patches.</summary>
    Func<RoomProgram, byte[]?> LobbyFile()
    {
        string dir = OnlineDataDirForTests ?? AppDataDir.Get();
        return p => AetherFeed.KeptRoom(dir, p);
    }

    /// <summary>Remembers the discs that could not take the update, so that they are reported once and then left alone.</summary>
    void NoteLobbyRun(string root, RoomRun? run)
    {
        if (run == null || run.RefusedFolders.Count == 0) return;
        if (!_lobbyRefused.TryGetValue(root, out var set)) _lobbyRefused[root] = set = new(StringComparer.Ordinal);
        set.UnionWith(run.RefusedFolders);
    }
}
