// Aether Card Manager, GPL-3.0-or-later.
// The main window: writing the card: Save changes and Build card.
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public readonly TextBox ReleasePath = new() { PlaceholderText = "The Aether release folder" };
    public readonly Button BrowseRelease = new() { Content = "Browse..." };
    public readonly TextBox CoversZip = new() { PlaceholderText = "Optional: a covers zip" };
    public readonly TextBox ArtCache = new() { PlaceholderText = "Optional: an art cache folder" };
    public readonly CheckBox Download = new() { Content = "Download missing covers into the art cache" };
    public readonly Button BuildCard = new() { Content = "Build card" };
    public readonly CheckBox NotSystemDrive = new() { IsVisible = false };
    string? _overrideFor;
    public IReadOnlyList<string> SystemVolumes = VolumeResolver.SystemVolumes();
    public CardWriteGuard.Ask? Ask;
    public string? FontPath;
    public Action<string>? ProgressHook;
    public Action? WorkStarted;
    public readonly Button SaveChangesButton = new() { Content = "Save changes", IsEnabled = false, FontWeight = FontWeight.Bold, Classes = { "primary" } };

    public async Task SaveChanges()
    {
        if (Load == null || Load.Problem != null) return;
        if (!CardEditSession.HasChanges(Load)) { Status.Text = "Nothing to save."; return; }
        if (Target(out string root) is not CardTarget target) return;
        if (target.Refusal != null) { Status.Text = target.Refusal; return; }
        if (target.NeedsFixedOverride) { Status.Text = $"{target.Root} is on a fixed (non-removable) disk; tick \"This is not my system drive\" and try again."; return; }
        if (target.Volume.Identity is not string identity) { Status.Text = $"{root}: this drive could not be identified, nothing was written."; return; }

        Status.Text = "Checking free space and file access...";
        var pack = EnsureCoverPack();   // a game matched just now gets the pack's cover at this save too
        if (!await CheckBeforeSaving(root, pack)) return;

        string? refused = await CardWriteGuard.Check(this, target, "Save changes", CardEditSession.Describe(Load), Ask);
        if (refused != null) { Status.Text = refused; return; }

        // this save also finishes a lobby update that was cut off, which writes into that disc
        if (CardEditSession.Moves(Load) || Load.PendingOnlineDiscs.Any(d => d.Replaces != null) || CardEditSession.LobbyToUpdate(Load) > 0 || Load.PendingRoomUpdate != null) await CardReadsDone();
        if (CardEditSession.Moves(Load) && !await BackUpBeforeMoving(root, target)) return;
        await WriteChanges(root, identity, pack);
    }

    /// <summary>Checks the free space for the whole change, and that every file can be written, before the player is asked
    /// and before the first write. When it returns false, the status line says why.</summary>
    async Task<bool> CheckBeforeSaving(string root, Core.Art.CoverPackData? pack)
    {
        var titles = Load!.Rows.Where(r => !r.Removed).ToDictionary(r => r.Path, r => r.TitleOverride);
        var matches = CardEditSession.MatchOverrides(Load);
        RebuildResult preview;
        try
        {
            var sets = Load.DiscSets.Count > 0 ? Load.DiscSets : null;
            preview = await Task.Run(() => CardRebuilder.Run(root, BuildDate(DateTime.Now), Load.GamesDbBytes, Load.ArtPak, titles, Load.UserEdits, matches, pack, sets));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or Core.Formats.FormatException or ArgumentException)
        {
            Status.Text = $"Could not check the card before saving: {e.Message}";
            return false;
        }
        var problems = Core.Card.PreSaveChecks.Run(root, Load, preview, FreeBytes(root));
        if (problems.Count > 0) Status.Text = "Save changes blocked:\n" + string.Join("\n", problems.Select(p => "  - " + p));
        return problems.Count == 0;
    }

    /// <summary>Games are moved on the card: a fresh backup of saves and settings first, or nothing moves.</summary>
    async Task<bool> BackUpBeforeMoving(string root, CardTarget target)
    {
        Status.Text = "Backing up your saves and settings to this PC before moving anything...";
        var meter = Meter();
        try { await Task.Run(() => Core.Backup.CardBackup.Snapshot(root, target, DateTime.UtcNow, meter)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException)
        {
            EndWork();
            Status.Text = $"The PC backup before organizing failed ({e.Message}): nothing was written.";
            return false;
        }
        return true;
    }

    async Task WriteChanges(string root, string identity, Core.Art.CoverPackData? pack)
    {
        Busy(true);
        CancelButton.IsEnabled = CancelButton.IsVisible = true;
        _cts = new CancellationTokenSource();
        var token = _cts.Token;
        void OnProgress(string line) { ProgressHook?.Invoke(line); Dispatcher.UIThread.Post(() => Progress.Text = line); }
        Status.Text = "Saving...";
        string? lobbyStop = null;       // the message when the card stopped responding in a lobby update; the question comes after the work
        bool saveStopped = false;
        try
        {
            var fs = new CardFs(root, identity);
            var meter = Meter();
            var report = await Task.Run(() => { WorkStarted?.Invoke(); return CardEditSession.Apply(fs, Load!, BuildDate(DateTime.Now), OnProgress, token, pack, meter, OnlineList, roomFile: LobbyFile()); }, CancellationToken.None);
            NoteLobbyRun(root, report.Lobby);
            if (report.Lobby is { Stopped: true } lobbyRun) lobbyStop = Core.Online.RoomUpdateText.StoppedLine(lobbyRun.Updated, lobbyRun.Unfinished);
            string saved = $"Saved: {string.Join("; ", report.Steps).TrimEnd('.')}." + (report.Stranded.Count > 0 ? " WARNING, could not undo: " + string.Join("; ", report.Stranded) : "");
            OpenCard(root);
            Status.Text = saved;
        }
        catch (OperationCanceledException)
        {
            Status.Text = "Cancelled: every staged edit was undone.";
        }
        catch (ApplyStoppedException e)
        {
            Status.Text = e.Message;
            lobbyStop = e.LobbyStop;
            saveStopped = lobbyStop != null;
        }
        finally
        {
            Busy(false);
            EndWork();
            _cts.Dispose();
            _cts = null;
        }
        if (lobbyStop != null) await LobbyStopped(lobbyStop, saveStopped, root, identity);
    }

    public void AllowFixedVolumeForTests(string volumeId) { _overrideFor = volumeId; NotSystemDrive.IsChecked = true; }

    CardTarget? Target(out string root)
    {
        root = CardPath.Text?.Trim() ?? "";
        if (root == "" || !Directory.Exists(root)) { Status.Text = "Choose the card's root folder first."; return null; }
        CardTarget target;
        try { target = CardTarget.Inspect(root, SystemVolumes, NotSystemDrive.IsChecked == true ? _overrideFor : null); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException)
        {
            Status.Text = $"{root} could not be inspected ({e.Message}): nothing was written.";
            return null;
        }
        if (target.NeedsFixedOverride && target.Volume.Id != _overrideFor)
        {
            _overrideFor = target.Volume.Id;
            NotSystemDrive.IsChecked = false;
            NotSystemDrive.Content = global::VibeMenuCardManager.Core.About.AppLog.Say($"This is not my system drive: {target.DriveRoot}", $"This is not my system drive: {target.DriveRoot} ({target.Volume.Id})");
            NotSystemDrive.IsVisible = true;
        }
        return target;
    }

    /// <summary>Tests: the card's free space, in place of the real one's.</summary>
    public long? FreeBytesForTests;

    long FreeSpaceFor(string root) => FreeBytesForTests ?? CardPipeline.FreeSpace(root);

    /// <summary>The card's free space. long.MaxValue when unknown: that must not stop a save.</summary>
    long FreeBytes(string root)
    {
        if (FreeBytesForTests is long f) return f;
        try { return new DriveInfo(Path.GetPathRoot(Path.GetFullPath(root)) is { Length: > 0 } r ? r : root).AvailableFreeSpace; }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { return long.MaxValue; }
    }

    /// <param name="choice">How Aether starts; null keeps the card's own mode and offers no menu.bin.</param>
    /// <param name="menuBin">The checked official menu.bin, written only when the card has none.</param>
    public async Task RunBuild(InstallChoice? choice = null, string? menuBin = null)
    {
        if (Target(out string root) is not CardTarget target) return;
        if (choice != null) target = target with { MenuOnCard = CardTarget.MenuText(root, choice.Mode) };
        if (target.Refusal != null) { Status.Text = target.Refusal; return; }
        string? release = Opt(ReleasePath);
        if (release == null || !Directory.Exists(release)) { Status.Text = "Choose the Aether release folder first."; return; }
        var missing = CardPipeline.CheckRelease(release, compat: true);
        if (missing.Count > 0) { Status.Text = global::VibeMenuCardManager.Core.About.AppLog.Say("The Card Manager's Aether files are incomplete: nothing was written. Download the Card Manager again.", $"The release folder is missing {string.Join(", ", missing)}: nothing was written."); return; }
        if (CardFolderMigration.Detect(root) == CardFolderState.Both) { Status.Text = CardFolderMigration.BothMessage(root); return; }
        string? refused = await CardWriteGuard.Check(this, target, "Build an Aether card", CardFolderMigration.BuildWrites(root, choice?.Mode, choice?.RestoreOtherMenu ?? false,
                                                                                                 menuBin != null && !File.Exists(Path.Combine(root, "menu.bin"))), Ask);
        if (refused != null) { Status.Text = refused; return; }
        Busy(true);
        using var music = await MenuMusicStep(root);   // the menu music first, when the player wants it (MainWindow.Music.cs)
        Status.Text = "Building...";
        var options = new PipelineOptions(release, Opt(CoversZip), Opt(ArtCache), Download.IsChecked == true, FontPath: FontPath, OnlineGames: OnlineList,
                                    Mode: choice?.Mode, RestoreOtherMenu: choice?.RestoreOtherMenu ?? false, MenuBin: menuBin,
                                    MenuBinSha256: OfficialMenuPin.BinSha256);
        if (target.Volume.Identity is not string identity) { Status.Text = $"{root}: this drive could not be identified, nothing was written."; Busy(false); return; }
        // Cancel works while files are read and copied. ShowWork disables it for the renames that put them in place, which
        // must not stop halfway.
        _cts = new CancellationTokenSource();
        var token = _cts.Token;
        CancelButton.IsEnabled = CancelButton.IsVisible = true;
        var meter = Meter();
        try
        {
            var r = await Task.Run(() => { WorkStarted?.Invoke(); return CardPipeline.Run(root, options, BuildDate(DateTime.Now), identity, meter: meter, cancel: token, freeSpace: FreeSpaceFor); });
            var s = r.Build.Report["scan"]!;
            string built = (r.Folder is { Moved: true } mf ? global::VibeMenuCardManager.Core.About.AppLog.Say($"Updated the card's Aether folder (backed up to {mf.BackupDir}). ", $"Moved /vibemenu to /aether ({mf.Files} files, backed up to {mf.BackupDir}). ") : "") +
                          global::VibeMenuCardManager.Core.About.AppLog.Say($"Built and installed: {s["denominator"]}.",
                              $"Built and installed: {s["denominator"]}, {s["matched"]} matched, {r.Build.Report["art_entries"]} art entries, {r.Build.Report["jp"]!["rendered"]} JP titles.") +
                          (r.Install.Backups.Count > 0 ? " Backed up: " + string.Join(", ", r.Install.Backups) + "." : "") +
                          (r.Install.Restored is string back ? $" Your other menu is back at power-on (from {back})." : "") +
                          (r.Install.MenuBinWritten ? " Added the official Satiator menu (menu.bin)." : "") +
                          (r.Install.Warnings.Count > 0 ? " Warnings: " + string.Join("; ", r.Install.Warnings) : "") +
                          (CardBuilder.JpWarning(r.Build) is string jw ? " WARNING: " + jw : "");
            OpenCard(root);
            Status.Text = built;
        }
        catch (Exception e) when (e is VibeMenuCardManager.Core.Install.InstallException or IOException or UnauthorizedAccessException
                                      or VibeMenuCardManager.Core.Formats.FormatException or System.Text.Json.JsonException
                                      or ArgumentException)
        {
            Status.Text = $"Build failed: {e.Message}";
        }
        finally
        {
            Busy(false);
            EndWork();
            _cts?.Dispose();
            _cts = null;
        }
    }

    public static uint BuildDate(DateTime d) => (uint)(d.Year * 10000 + d.Month * 100 + d.Day);
}
