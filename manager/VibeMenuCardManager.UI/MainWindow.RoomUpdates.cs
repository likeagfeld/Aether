// Aether Card Manager, GPL-3.0-or-later.
// "Update the lobby on N discs": the tick box below Save changes (a row of its own), on by default, shown only while the open card has
// online discs that can take their game's newest lobby in place (Core/Online/RoomUpdates.cs). Save changes then
// updates them after everything else is saved (CardEditSession.Apply). Every line the player sees is in
// Core/Online/RoomUpdateText.cs.
using Avalonia.Controls;
using Avalonia.Layout;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests answer "The card stopped responding" without showing it: true = Try again, false = Skip lobby
    /// updates, null = the window was closed. The window and the line it would show.</summary>
    public Func<MainWindow, string, Task<bool?>>? LobbyStoppedPrompt;
    /// <summary>Tests answer "its record cannot be read. Clear the record?" without showing it: true = Clear the
    /// record. The window and the line it would show.</summary>
    public Func<MainWindow, string, Task<bool>>? LobbyRecordPrompt;
    /// <summary>The question asked when the open card's record cannot be read (done at once when none was asked).</summary>
    public Task RecordOffer { get; private set; } = Task.CompletedTask;
    /// <summary>"Skip lobby updates" was chosen: until the Card Manager is closed (never kept: the box is ticked again at
    /// every start).</summary>
    public bool LobbySkipped { get; private set; }

    public readonly CheckBox LobbyBox = new() { IsChecked = true, IsVisible = false, VerticalAlignment = VerticalAlignment.Center };
    /// <summary>Discs a lobby update was refused for, by card: not counted and not tried again while the app runs.</summary>
    readonly Dictionary<string, HashSet<string>> _lobbyRefused = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>How many of the open card's online discs Save changes would update the lobby on.</summary>
    public int RoomUpdateCount() => Load is { Problem: null } load ? CardEditSession.LobbyToUpdate(load) : 0;

    /// <summary>Which discs can take the update: looked up when a card is opened and when the games list arrives
    /// (each disc's own 64-byte stamp is read, nothing else, and nothing is written).</summary>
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

    /// <summary>The box says how many discs, and is there only when there are some (ticked or not).</summary>
    void ShowLobbyBox()
    {
        int n = Load is { Problem: null } load && !LobbySkipped ? load.LobbyUpdates.Count(u => !load.LobbyRefused.Contains(u.Folder)) : 0;
        LobbyBox.Content = RoomUpdateText.Tick(n);
        ToolTip.SetTip(LobbyBox, RoomUpdateText.TickTip);
        LobbyBox.IsVisible = n > 0;
    }

    /// <summary>What waits to be finished and which discs can take the update, as the card is now: after a stop the
    /// disc that was being written may have been put back to the old one (it is then offered its update again).</summary>
    void SyncLobby(string root)
    {
        if (Load is { Problem: null } load && load.Root == root) load.PendingRoomUpdate = RoomUpdates.Pending(root);
        RefreshLobbyUpdates();
        ShowLobbyBox();
    }

    /// <summary>What is kept of an unfinished lobby update on the card cannot be read: one line, and the offer to clear
    /// it (nothing is cleared without the player's word). Asked when the card is opened and when a save or a lobby
    /// update stops at it. True: it was cleared.</summary>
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

    /// <summary>The card stopped responding in a lobby update: the line, and two ways on. "Try again" saves again;
    /// "Skip lobby updates" leaves every lobby as it is until the Card Manager is closed (a save that was stopped is then
    /// made without them), and first puts back the disc of an update that did not finish, if the card takes the writes
    /// by now; closing the question changes nothing. saveStopped: the save itself was stopped (an earlier update could
    /// not be finished), so the player's changes are still unsaved. root, identity: the card the save was for.</summary>
    async Task LobbyStopped(string line, bool saveStopped, string root, string identity)
    {
        SyncLobby(root);
        // it stopped at a record that cannot be read: that is said instead, with the offer to clear it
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

    /// <summary>Where Save changes finds a lobby's file: kept beside the patches when the games list was fetched.</summary>
    Func<RoomProgram, byte[]?> LobbyFile()
    {
        string dir = OnlineDataDirForTests ?? AppDataDir.Get();
        return p => AetherFeed.KeptRoom(dir, p);
    }

    /// <summary>A disc that could not take the update is said once (Save changes' result names it) and then left alone.</summary>
    void NoteLobbyRun(string root, RoomRun? run)
    {
        if (run == null || run.RefusedFolders.Count == 0) return;
        if (!_lobbyRefused.TryGetValue(root, out var set)) _lobbyRefused[root] = set = new(StringComparer.Ordinal);
        set.UnionWith(run.RefusedFolders);
    }
}
