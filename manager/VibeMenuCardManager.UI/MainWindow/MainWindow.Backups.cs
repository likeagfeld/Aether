// Aether Card Manager, GPL-3.0-or-later.
// The main window: the card's backups on this PC, and restoring one.
using Avalonia.Threading;
using System.Diagnostics;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Off by default, so that a test never writes to the real app-data folder; App.cs turns it on. A test that
    /// turns it on must also set CardBackup.RootOverrideForTests.</summary>
    public bool AutoBackupOnOpen;
    /// <summary>The latest background backup, so that PrepareCard and the tests can wait for it.</summary>
    public Task? LastBackupTaskForTests;

    /// <summary>Backs up what a rebuild cannot make again to the app-data folder, off the window's thread. Reads the card
    /// only. Says nothing on a read error: a failed backup must never keep a card from opening.</summary>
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
                    if (CardPath.Text != root) return;   // another card was opened while this ran
                    _lastBackup = result;
                    RefreshViewsList();
                });
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
        });
    }

    /// <summary>This card's own backup folder (Backups/&lt;label&gt;-&lt;serial&gt;); it need not exist yet.</summary>
    string CardBackupFolder(string root) =>
        Path.Combine(Core.Backup.CardBackup.Root(), Core.Backup.CardBackup.CardFolderName(Core.Card.CardTarget.Inspect(root, SystemVolumes)));

    /// <summary>Opens this card's backup folder when it has a snapshot, else the folder of all backups.</summary>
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

    /// <summary>Opens the restore window. A restore is only staged there; nothing reaches the card until Save changes.</summary>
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

    /// <summary>Shows a restore just staged into Load; the card is not read again.</summary>
    public void RefreshAfterRestore()
    {
        RefreshGameList();
        if (SelectedGame is GameRow row) ShowDetails(row);
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
    }
}
