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
    /// <summary>"No Build card setup" fix round: the one big, obvious action, not a menu item. Appears once a card
    /// has been read (OpenCard); RefreshPrepareCardState sets its text/enabled from the card's own installed
    /// Aether version (none, the bundled one, or older).</summary>
    public readonly Button PrepareCardButton = new() { Content = "Prepare SD Card for Aether", FontWeight = FontWeight.Bold, IsVisible = false, Padding = new Thickness(16, 8) };
    /// <summary>Tests answer "How should Aether start?" without a dialog (InstallChoiceWindow).</summary>
    public Func<Window, InstallContext, Task<InstallChoice?>>? InstallAsk;
    /// <summary>Tests: a pin for a fake official menu (the download goes through UpdateHttpForTests, never the network).</summary>
    public Core.Install.OfficialMenu? OfficialMenuForTests;
    Core.Install.OfficialMenu OfficialMenuPin => OfficialMenuForTests ?? Core.Install.OfficialMenu.Pinned;

    // =========================== Prepare SD Card for Aether ===========================

    /// <summary>The bundled release: next to the exe (a packaged build's own "release" folder), else -- a dev
    /// checkout -- ReleaseAssembler over build/release + build/db + tools/data/compat, cached under the temp
    /// folder so every OpenCard does not re-assemble it. Null when neither is there or complete.</summary>
    /// <summary>Tests: a fixed release folder, bypassing the exe-relative/dev-checkout auto-detection (which would
    /// otherwise depend on this machine's own build/ state).</summary>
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

    /// <summary>"Aether <build>" from an autoboot.iso's build string (ReleaseAssembler.BuildOf), just the version
    /// word; null when the image is not an Aether one at all.</summary>
    static string? InstalledVersion(string autobootIso)
    {
        var (build, _) = Core.Card.ReleaseAssembler.BuildOf(autobootIso);
        if (build == null) return null;
        var parts = build.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return parts.Length >= 2 ? parts[1] : null;
    }

    /// <summary>A plain dotted version compare ("0.1" &lt; "0.2" &lt; "0.10"): -1/0/1, non-numeric parts compare as 0
    /// (never throws on an odd build string).</summary>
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
            // the Aether rename: Update card moves /vibemenu to /aether (PC backup, checked, one rename); with both
            // folders it explains and changes nothing (CardFolderMigration)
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
            // same version, but the card's menu and LAUNCHER.BIN are not this release's pair, its GAMES.DB is older,
            // or the pack has covers it lacks: Prepare installs all of it together (never one file alone)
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

    /// <summary>Why an installed card of the bundled version still needs Prepare: CardPipeline.MenuPair against a
    /// release already at hand (never assembling one here), else games whose only cover is the pack's.</summary>
    /// <summary>One answer per opened card (MenuPair hashes the card's menu image, and RefreshPrepareCardState runs
    /// after every save and busy change): a new Load -- every OpenCard, every save's reopen -- asks again.</summary>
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
        // games added, removed or moved in Explorer since Aether's list was built: the console only rescans when the
        // card root's own names change, so Update card rebuilds LIBRARY.IDX, ART.PAK and the disc sets
        if (load.Problem == null && CardEditSession.LibraryDrift(load) is string drift) return drift;
        // games the menu put on the list itself (it rewrites LIBRARY.IDX after a card change) with no cover in ART.PAK yet
        var (uncovered, byMenu) = CardEditSession.UncoveredListed(load, r => r.HasBox || BestPackEntry(r.Key) != null);
        if (uncovered > 0)
            return $"{uncovered} game{(uncovered == 1 ? "" : "s")} on Aether's list {(uncovered == 1 ? "has" : "have")} no cover yet" +
                   (byMenu ? " (added by the menu)" : "") + $": Update card adds {(uncovered == 1 ? "its cover" : "their covers")}";
        int packOnly = load.Rows.Count(r => !r.Removed && !r.HasArt && r.PendingCover == null && !NoCoverAnywhere(r));
        return packOnly > 0 ? $"{packOnly} game{(packOnly == 1 ? "" : "s")} get their cover from the bundled cover pack" : null;
    }

    /// <summary>The Prepare button's two looks (mockup): a big green gradient with a glow when
    /// there is something to do, a flat grey (no glow) once Aether is already installed -- color only, never the
    /// button's own text (PrepareCardTests checks that string exactly).</summary>
    void SetPrepareButtonReady(bool ready)
    {
        // the "prepare" class (AppTheme.ApplyToWindow) is the green look in every state; without it, the plain button
        // fill and border with muted text
        PrepareCardButton.Classes.Set("prepare", ready);
        if (ready) PrepareCardButton.ClearValue(ForegroundProperty);
        else PrepareCardButton.Bind(ForegroundProperty, "Muted");
    }

    /// <summary>Installs the bundled Aether release and builds the card's data from its own games, bundled art and
    /// the card's own BOX.TGA covers (RunBuild/CardPipeline.Run, unchanged: backs up the old /autoboot.iso only, never
    /// touches menu.bin, confirms through CardWriteGuard, shows progress).</summary>
    public async Task PrepareCard(MenuMode? preset = null)
    {
        string? release = FindBundledOrAssembledRelease();
        if (release == null) { Status.Text = global::VibeMenuCardManager.Core.About.AppLog.Say("The Card Manager's Aether files are missing: download the Card Manager again.", "No bundled Aether release was found (a dev build needs build/db, build/release and menu/ to assemble one)."); return; }
        ReleasePath.Text = release;
        // how Aether starts: asked on a card without Aether and by the card panel's switch (the other mode first); an
        // update keeps the card's mode. The official menu.bin is offered whenever the card has none, an update too.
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
                if (!askMode) choice = new InstallChoice(now!.Value, false, choice.GetOfficialMenu);   // only the menu.bin answer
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
        // an in-place upgrade of a card that already has Aether: a PC backup of everything the user made first
        // (Core.Backup.CardBackup), and no write at all when that backup cannot be taken
        // (a card from before the Aether rename: the move's own backup of the whole /vibemenu is taken instead, in RunBuild)
        if (Load is { Root: not "" } l && InstalledOnCard() != null && CardFolderMigration.Detect(l.Root) != CardFolderState.Old
            && (AutoBackupOnOpen || Core.Backup.CardBackup.RootOverrideForTests != null))
        {
            Status.Text = "Backing up this card's own files to the PC before the update...";
            // the open's own background backup first (TriggerPcBackup): two snapshots at once share one
            // yyyyMMdd-HHmmss folder and fail on each other's files; once it is done this one finds the card
            // unchanged and adds nothing, or backs up what changed since
            if (LastBackupTaskForTests is { IsCompleted: false } opening)
                try { await opening; } catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
            try
            {
                var target = CardTarget.Inspect(l.Root, SystemVolumes);
                var bm = Meter();
                _lastBackup = await Task.Run(() => Core.Backup.CardBackup.Snapshot(l.Root, target, DateTime.UtcNow, bm));
                Avalonia.Threading.Dispatcher.UIThread.RunJobs();   // the backup's last report first, then the bar goes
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
