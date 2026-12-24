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

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests answer "The card stopped responding" without showing it: true = Try again, false = Skip lobby
    /// updates, null = the window was closed. The window and the line it would show.</summary>
    public Func<MainWindow, string, Task<bool?>>? LobbyStoppedPrompt;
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
        int n = Load is { Problem: null } load ? load.LobbyUpdates.Count(u => !load.LobbyRefused.Contains(u.Folder)) : 0;
        LobbyBox.Content = RoomUpdateText.Tick(n);
        ToolTip.SetTip(LobbyBox, RoomUpdateText.TickTip);
        LobbyBox.IsVisible = n > 0;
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
