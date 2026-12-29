// Aether Card Manager, GPL-3.0-or-later.
// The main window: the card's backups on this PC, and restoring one.
using Avalonia.Threading;
using VibeMenuCardManager.Core.Card;
using System.Diagnostics;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // ---- PC backup ----
    /// <summary>Off by default, so an existing test's OpenCard never reaches the real per-user AppData folder by
    /// accident -- App.cs turns this on for the real app. A backup-specific test turns it on AND sets
    /// Core.Backup.CardBackup.RootOverrideForTests to a scratch folder.</summary>
    public bool AutoBackupOnOpen;
    /// <summary>Test hook: the Task from OpenCard's most recent background PC backup, so a test can await it
    /// deterministically instead of racing the status line. The real app awaits it only in PrepareCard, before the
    /// update's own backup.</summary>
    public Task? LastBackupTaskForTests;

    /// <summary>Backs up everything a rebuild can't recreate (Core.Backup.CardBackup) to the per-user app-data
    /// folder, off the UI thread (a 689-game card's /aether/SAVES tree is real bytes to hash) -- reads the card
    /// only, never writes to it. The Views pane's own footer (RefreshViewsList) is the only place this shows up now
    /// (punch-list round: no separate "Backed up to PC" status line any more, to avoid saying it twice); silent on
    /// any read error, since a backup failure must never block or interrupt opening the card.</summary>
    void TriggerPcBackup(string root)
    {
        LastBackupTaskForTests = Task.Run(() =>
        {
            try
            {
                var target = Core.Card.CardTarget.Inspect(root, SystemVolumes);
                var result = Core.Backup.CardBackup.Snapshot(root, target, DateTime.UtcNow);
                Dispatcher.UIThread.Post(() =>
                {
                    if (CardPath.Text != root) return;   // a different card was opened while this ran
                    _lastBackup = result;
                    // Punch-list round: no separate Status line for this any more -- the Views pane's own footer
                    // (RefreshViewsList, below) already says "Backed up to PC", and a second copy of the same
                    // sentence sitting above the (now single) status bar was the "stray line" called out there.
                    RefreshViewsList();
                });
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
        });
    }

    /// <summary>The current card's own backup folder (Backups/&lt;label&gt;-&lt;serial&gt;), regardless of whether
    /// anything has been backed up into it yet.</summary>
    string CardBackupFolder(string root) =>
        Path.Combine(Core.Backup.CardBackup.Root(), Core.Backup.CardBackup.CardFolderName(Core.Card.CardTarget.Inspect(root, SystemVolumes)));

    /// <summary>File > "Open backups folder": the current card's own backup folder when one is open and has at
    /// least one snapshot, else the backups root -- created first so "open" never fails just because nothing has
    /// been backed up yet.</summary>
    void OpenBackupsFolder()
    {
        string path = Load is { Root: not "" } ? CardBackupFolder(Load.Root) : Core.Backup.CardBackup.Root();
        try
        {
            Directory.CreateDirectory(path);
            Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        {
            Status.Text = $"Could not open the backups folder: {e.Message}";
        }
    }

    /// <summary>File > "Restore from backup…": nothing to pick without a card open and at least one snapshot for
    /// it. RestoreWindow itself only stages a restore into Load (CardRestore.Stage) -- nothing reaches the card
    /// until Save changes, through the same CardWriteGuard path as every other edit.</summary>
    async Task ShowRestoreWindow()
    {
        if (!await EnsureCardOpen("restore it from a PC backup", anyCard: true) || Load is not { Root: not "" } load) return;
        var snapshots = Core.Backup.CardBackup.ListSnapshots(CardBackupFolder(load.Root));
        if (snapshots.Count == 0)
        {
            Status.Text = "No PC backups yet for this card.";
            await ShowInfo("No backups yet", $"There are no PC backups of {load.Root} yet, so there is nothing to restore from. " +
                                             "The Card Manager backs a card up to this PC when it opens it.");
            return;
        }
        var w = new RestoreWindow(this, load, snapshots);
        await w.ShowDialog(this);
    }

    /// <summary>RestoreWindow calls this after CardRestore.Stage: the same refreshes OpenCard itself runs, so the
    /// tree/list/status/Save-changes-button all pick up the newly staged restore immediately, without re-reading
    /// the card (a restore only ever mutates the already-loaded Load in memory).</summary>
    public void RefreshAfterRestore()
    {
        RefreshGameList();
        if (SelectedGame is GameRow row) ShowDetails(row);
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
    }
}
