// Aether Card Manager, GPL-3.0-or-later.
// The main window: the Saves and Import windows, and importing saves.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    async Task ShowSaves()
    {
        if (!await EnsureCardOpen("see its saves") || Load is null) return;
        await new SavesWindow(this, Load).ShowDialog(this);
    }

    async Task ShowImport()
    {
        if (!await EnsureCardOpen("import your Kai / Rings saves into it") || Load is null) return;
        await new ImportWindow(this, Load).ShowDialog(this);
    }

    /// <summary>One import's outcome: its counts (also when cancelled or stopped part-way), the console's heading, and
    /// why it stopped; FirstSkipped: IMPORT.TXT's first named skip.</summary>
    public sealed record ImportOutcome(Core.Saves.ImportResult? Result, string Heading, string? Note, string? FirstSkipped = null);

    /// <summary>The Kai/Rings import on the open card (ImportWindow's Import): the card-write confirmation, a PC backup
    /// of the saves and settings, then the console's import (Core.Saves.SaveImporter) of the picked games, with progress
    /// and Cancel between files. Writes only into /aether/SAVES, add-only; the staged edits are not touched.</summary>
    public async Task<ImportOutcome> ImportSaves(IReadOnlySet<string>? picked, Action<string>? progress, CancellationToken token)
    {
        if (IsBusy) return new(null, "IMPORT NOT STARTED", "Another card operation is running.");
        if (Target(out string root) is not CardTarget target) return new(null, "IMPORT NOT STARTED", Status.Text);
        if (Load == null || !string.Equals(Path.GetFullPath(root), Path.GetFullPath(Load.Root), StringComparison.OrdinalIgnoreCase))
            return new(null, "IMPORT NOT STARTED", "The card path changed since the saves were scanned: reopen the card first.");
        if (target.Volume.Identity is not string identity) return new(null, "IMPORT NOT STARTED", $"{root}: this drive could not be identified, nothing was written.");
        string? refused = await CardWriteGuard.Check(this, target, "Import saves",
            [$"copy the saves of {(picked == null ? "every game" : $"{picked.Count} game(s)")} from the card's Kai and Rings folders into Aether " +
             "(nothing on the card is written over or deleted; the originals are not touched), and a report of the import",
             "a PC backup of your saves and settings is taken first"], Ask);
        if (refused != null) return new(null, "IMPORT NOT STARTED", refused);
        Busy(true);
        try
        {
            progress?.Invoke("Backing up your saves and settings to this PC...");
            try { await Task.Run(() => Core.Backup.CardBackup.Snapshot(root, target, DateTime.UtcNow)); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException)
            {
                return new(null, "IMPORT NOT STARTED", $"The PC backup failed ({e.Message}): nothing was written.");
            }
            try
            {
                var r = await Task.Run(() => Core.Saves.SaveImporter.Run(new CardFs(root, identity), progress, token, picked), CancellationToken.None);
                string? first = null;
                try
                {
                    first = File.ReadLines(Path.Combine(root, "aether", "SAVES", "IMPORT.TXT")).Skip(1)
                                .FirstOrDefault(l => l.StartsWith("skipped ", StringComparison.Ordinal))?["skipped ".Length..];
                }
                catch (IOException) { }
                Status.Text = "Import done: " + r.ImportTxtLine().Trim();
                return new(r, "IMPORT DONE", null, r.Skipped > 0 ? first : null);
            }
            catch (Core.Saves.ImportCancelledException e)
            {
                return new(e.SoFar, "IMPORT CANCELED", "Copies made are kept: run it again to finish.");
            }
            catch (Core.Saves.ImportStoppedException e)
            {
                return new(e.SoFar, "IMPORT STOPPED", e.Message + " Running it again is safe.");
            }
        }
        finally { Busy(false); }
    }

    // No "Build card" dialog and no release-folder/art-source picker any more ("No Build card setup"):
    // the Card Manager bundles the matching Aether release (next to the exe in a package; build/release or
    // ReleaseAssembler in a dev checkout) and always installs that one -- see "Prepare SD Card for Aether" below.
    // Assemble release is still a developer step (vmcm assemble-release, Cli/Program.cs), not in this window.

    // =========================== Shared with the legacy surface ===========================

    public void CancelImport() => _cts?.Cancel();
}
