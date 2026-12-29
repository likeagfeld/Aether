// Aether Card Manager, GPL-3.0-or-later.
// The main window: Prepare SD Card for Aether: whether it is due, and doing it.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Prepares or updates the open card; RefreshPrepareCardState sets its text from the version on the card.</summary>
    public readonly Button PrepareCardButton = new() { Content = "Prepare SD Card for Aether", FontWeight = FontWeight.Bold, IsVisible = false, Padding = new Thickness(16, 8) };
    /// <summary>Tests answer "How should Aether start?" without a dialog.</summary>
    public Func<Window, InstallContext, Task<InstallChoice?>>? InstallAsk;
    /// <summary>Tests: the size and checksum of a made official menu, in place of the real one's.</summary>
    public Core.Install.OfficialMenu? OfficialMenuForTests;
    Core.Install.OfficialMenu OfficialMenuPin => OfficialMenuForTests ?? Core.Install.OfficialMenu.Pinned;

    /// <summary>Tests: the release folder, in place of the one next to the exe or, in a checkout, one put together from
    /// build/.</summary>
    public string? ReleaseOverrideForTests;

    string? FindBundledOrAssembledRelease()
    {
        if (ReleaseOverrideForTests != null) return ReleaseOverrideForTests;
        string bundled = Path.Combine(AppContext.BaseDirectory, "release");
        if (Directory.Exists(bundled) && CardPipeline.CheckRelease(bundled, compat: true).Count == 0) return bundled;

        try
        {
            for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
            {
                if (!Directory.Exists(Path.Combine(dir.FullName, "build", "db")) || !Directory.Exists(Path.Combine(dir.FullName, "menu"))) continue;
                string cache = Path.Combine(Path.GetTempPath(), "vmcm-release-assembled");
                try
                {
                    if (CardPipeline.CheckRelease(cache, compat: true).Count > 0)
                    {
                        if (Directory.Exists(cache)) Directory.Delete(cache, recursive: true);
                        Directory.CreateDirectory(cache);
                        Core.Card.ReleaseAssembler.Assemble(dir.FullName, cache, allowStale: true);
                    }
                    return CardPipeline.CheckRelease(cache, compat: true).Count == 0 ? cache : null;
                }
                catch (Core.Card.ReleaseException) { return null; }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException or Core.Formats.FormatException) { return null; }
            }
        }
        catch (IOException) { }
        return null;
    }

    /// <summary>The version word of a menu image's build text; null when the image is not Aether's.</summary>
    static string? InstalledVersion(string autobootIso)
    {
        var (build, _) = Core.Card.ReleaseAssembler.BuildOf(autobootIso);
        if (build == null) return null;
        var parts = build.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return parts.Length >= 2 ? parts[1] : null;
    }

    /// <summary>Compares dotted versions number by number ("0.2" &lt; "0.10"). A part that is no number counts as 0; never
    /// throws.</summary>
    static int CompareVersions(string a, string b)
    {
        var pa = a.Split('.'); var pb = b.Split('.');
        for (int i = 0; i < Math.Max(pa.Length, pb.Length); i++)
        {
            int na = i < pa.Length && int.TryParse(pa[i], out var x) ? x : 0;
            int nb = i < pb.Length && int.TryParse(pb[i], out var y) ? y : 0;
            if (na != nb) return na.CompareTo(nb);
        }
        return 0;
    }

    public void RefreshPrepareCardState()
    {
        RefreshMenuModePanel();
        if (Load == null) { PrepareCardButton.IsVisible = false; return; }
        PrepareCardButton.IsVisible = true;
        string? installed = InstalledOnCard();
        string bundled = Credits.Version;
        var folderState = CardFolderMigration.Detect(Load.Root);
        if (folderState is CardFolderState.Old or CardFolderState.Both)
        {
            // a card with the old /vibemenu folder: this button moves it to /aether, or explains when both are there
            // (CardFolderMigration)
            PrepareCardButton.Content = $"Update card to {bundled}";
            PrepareCardButton.IsEnabled = folderState == CardFolderState.Old;
            ToolTip.SetTip(PrepareCardButton, folderState == CardFolderState.Old
                ? "This card was set up with an older version: Update card backs it up to this PC, then updates it"
                : CardFolderMigration.BothMessage(Load.Root));
            SetPrepareButtonReady(folderState == CardFolderState.Old);
        }
        else if (installed == null)
        {
            PrepareCardButton.Content = "Prepare SD Card for Aether";
            PrepareCardButton.IsEnabled = true;
            ToolTip.SetTip(PrepareCardButton, "Install Aether on this card and build its game list and covers");
            SetPrepareButtonReady(true);
        }
        else if (CompareVersions(installed, bundled) < 0)
        {
            PrepareCardButton.Content = $"Update card to {bundled}";
            PrepareCardButton.IsEnabled = true;
            ToolTip.SetTip(PrepareCardButton, $"Update this card from Aether {installed} to {bundled}");
            SetPrepareButtonReady(true);
        }
        else if (UpdateReason() is string why)
        {
            // The same version, but not its menu, launcher, database or covers. Prepare installs all of them together: a
            // menu and a launcher from two releases do not fit.
            PrepareCardButton.Content = $"Update card to {bundled}";
            PrepareCardButton.IsEnabled = true;
            ToolTip.SetTip(PrepareCardButton, why);
            SetPrepareButtonReady(true);
        }
        else
        {
            PrepareCardButton.Content = $"Aether {installed} installed";
            PrepareCardButton.IsEnabled = false;
            ToolTip.SetTip(PrepareCardButton, $"Aether {installed} is already on this card");
            SetPrepareButtonReady(false);
        }
    }

    /// <summary>Why a card of this version still needs Prepare, or null. Kept once for each opened card: the check hashes
    /// the menu image, and this runs after every save.</summary>
    CardLoad? _updateReasonFor;
    string? _updateReason;

    string? UpdateReason()
    {
        if (Load == null) return null;
        if (_updateReasonFor == Load) return _updateReason;
        _updateReasonFor = Load;
        return _updateReason = ComputeUpdateReason(Load);
    }

    string? ComputeUpdateReason(CardLoad load)
    {
        string? release = ReleaseOverrideForTests;
        string bundled = Path.Combine(AppContext.BaseDirectory, "release"), cache = Path.Combine(Path.GetTempPath(), "vmcm-release-assembled");
        release ??= new[] { bundled, cache }.FirstOrDefault(d => Directory.Exists(d) && CardPipeline.CheckRelease(d, compat: true).Count == 0);
        if (release != null)
        {
            try { if (CardPipeline.MenuPair(load.Root, release) is (CardPipeline.MenuPairState.Mismatched, string why)) return why; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
        // Games were added, removed or moved outside this program. The console only scans again when the names in the
        // card's root change, so the lists must be written here.
        if (load.Problem == null && CardEditSession.LibraryDrift(load) is string drift) return drift;
        // games the menu itself put on the list have no cover in ART.PAK yet
        var (uncovered, byMenu) = CardEditSession.UncoveredListed(load, r => r.HasBox || BestPackEntry(r.Key) != null);
        if (uncovered > 0)
            return $"{uncovered} game{(uncovered == 1 ? "" : "s")} on Aether's list {(uncovered == 1 ? "has" : "have")} no cover yet" +
                   (byMenu ? " (added by the menu)" : "") + $": Update card adds {(uncovered == 1 ? "its cover" : "their covers")}";
        int packOnly = load.Rows.Count(r => !r.Removed && !r.HasArt && r.PendingCover == null && !NoCoverAnywhere(r));
        return packOnly > 0 ? $"{packOnly} game{(packOnly == 1 ? "" : "s")} get their cover from the bundled cover pack" : null;
    }

    /// <summary>Shows the button green when there is something to do, plain otherwise.</summary>
    void SetPrepareButtonReady(bool ready)
    {
        PrepareCardButton.Classes.Set("prepare", ready);
        if (ready) PrepareCardButton.ClearValue(ForegroundProperty);
        else PrepareCardButton.Bind(ForegroundProperty, "Muted");
    }

    /// <summary>Installs Aether on the card and builds the card's lists and covers from its games (RunBuild).</summary>
    public async Task PrepareCard(MenuMode? preset = null)
    {
        string? release = FindBundledOrAssembledRelease();
        if (release == null) { Status.Text = global::VibeMenuCardManager.Core.About.AppLog.Say("The Card Manager's Aether files are missing: download the Card Manager again.", "No bundled Aether release was found (a dev build needs build/db, build/release and menu/ to assemble one)."); return; }
        ReleasePath.Text = release;
        // The question comes on a card without Aether, and when the mode is switched; an update keeps the mode. A missing
        // menu.bin is offered every time.
        string root = CardPath.Text?.Trim() ?? "";
        InstallChoice? choice = null;
        string? menuBin = null;
        if (root != "" && Directory.Exists(root))
        {
            var now = MenuImage.Mode(root);
            var kind = OfficialMenuPin.Kind(root);
            bool askMode = preset != null || now == null;
            if (askMode || kind == Core.Install.MenuBinKind.Missing)
            {
                choice = await (InstallAsk ?? InstallChoiceWindow.Ask)(this, new InstallContext(now, preset ?? now ?? MenuMode.Main,
                                                                                                MenuImage.RestorableBackup(root), kind, askMode));
                if (choice == null) { Status.Text = "Cancelled: nothing was written."; return; }
                if (!askMode) choice = new InstallChoice(now!.Value, false, choice.GetOfficialMenu);   // only the answer about menu.bin counts
            }
            else choice = new InstallChoice(now!.Value, false, false);
            if (choice.GetOfficialMenu && kind == Core.Install.MenuBinKind.Missing)
            {
                Status.Text = "Downloading the official Satiator menu...";
                try
                {
                    using var http = UpdateHttp();
                    byte[] bin = await OfficialMenuPin.FetchAsync(http);
                    menuBin = Path.Combine(Path.GetTempPath(), "aether-menu-" + Guid.NewGuid().ToString("N") + ".bin");
                    await File.WriteAllBytesAsync(menuBin, bin);
                }
                catch (Exception e) when (e is Core.Install.OfficialMenuException or IOException or UnauthorizedAccessException)
                {
                    Status.Text = $"The official Satiator menu could not be downloaded ({e.Message}): nothing was written. " +
                                  "Try again, or untick it to install without it.";
                    return;
                }
            }
        }
        try { await PrepareCardWith(choice, menuBin); }
        finally
        {
            if (menuBin != null)
                try { File.Delete(menuBin); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
    }

    async Task PrepareCardWith(InstallChoice? choice, string? menuBin)
    {
        // A card that already has Aether is backed up on this PC first, and nothing is written when that fails. For a card
        // with the old folder, RunBuild makes the backup.
        if (Load is { Root: not "" } l && InstalledOnCard() != null && CardFolderMigration.Detect(l.Root) != CardFolderState.Old
            && (AutoBackupOnOpen || Core.Backup.CardBackup.RootOverrideForTests != null))
        {
            Status.Text = "Backing up this card's own files to the PC before the update...";
            // Wait for the backup that opening the card started: two at once share one folder name and fail on each other's files.
            if (LastBackupTaskForTests is { IsCompleted: false } opening)
                try { await opening; } catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
            try
            {
                var target = CardTarget.Inspect(l.Root, SystemVolumes);
                var bm = Meter();
                _lastBackup = await Task.Run(() => Core.Backup.CardBackup.Snapshot(l.Root, target, DateTime.UtcNow, bm));
                Avalonia.Threading.Dispatcher.UIThread.RunJobs();   // the backup's last report first, then hide the bar
                EndWork();
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException)
            {
                EndWork();
                Status.Text = $"The PC backup before the update failed ({e.Message}): nothing was written.";
                return;
            }
        }
        await RunBuild(choice, menuBin);
        RefreshPrepareCardState();
    }
}
