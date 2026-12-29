// Aether Card Manager, GPL-3.0-or-later.
// The main window: the app's own update: check, banner, download, hand-over to the updater.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using System.Diagnostics;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Core.Backup;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // =========================== Card Manager updates ===========================

    readonly MenuItem _autoUpdateItem = new() { Header = "Check for updates on start", ToggleType = MenuItemToggleType.CheckBox };
    /// <summary>The "a newer Card Manager is available" banner under the toolbar: non-blocking, dismissable.</summary>
    public readonly Border UpdateBanner = new() { IsVisible = false };
    /// <summary>Tests: the HTTP handler the update check and download use (never the network in a test).</summary>
    public HttpMessageHandler? UpdateHttpForTests;
    /// <summary>The newer release the banner offers, if any.</summary>
    public Core.Update.ReleaseInfo? AvailableUpdate { get; private set; }

    /// <summary>Tests: the running build's identity (else this assembly's own, Core.Update.BuildInfo.Running).</summary>
    public Core.Update.BuildInfo? RunningBuildForTests;
    Core.Update.BuildInfo RunningBuild => RunningBuildForTests ?? Core.Update.BuildInfo.Running();

    HttpClient UpdateHttp() => UpdateHttpForTests != null ? new HttpClient(UpdateHttpForTests, disposeHandler: false) : new HttpClient();

    /// <summary>Asks GitHub for a newer Card Manager. Quiet unless there is one; Help > Check for updates (manual)
    /// also says "up to date" or "could not check" (offline, or no public release yet) in the status line.</summary>
    public async Task CheckForUpdates(bool manual)
    {
        if (manual) Status.Text = "Checking for a newer Aether Card Manager...";
        using var http = UpdateHttp();
        var check = await Core.Update.AppUpdate.CheckAsync(http, RunningBuild);
        AvailableUpdate = check.Newer;
        if (AvailableUpdate != null) ShowUpdateBanner(AvailableUpdate);
        else if (manual) Status.Text = !check.Reached ? "Could not check for updates (offline, or no public release yet)."
                                                      : $"The Card Manager is up to date ({Credits.Version}).";
    }

    /// <summary>The banner's first line: a newer version, or (the same version) a newer build of it.</summary>
    public static string UpdateHeadline(Core.Update.ReleaseInfo r, Core.Update.BuildInfo running) =>
        Core.Update.AppVersion.Compare(r.Version, running.Version) == 0
            ? $"A newer build of Aether {r.Version} is available" + (r.Prerelease || r.Build?.Prerelease == true ? " (pre-release)" : "")
            : $"Aether Card Manager {r.Version} is available (you have {running.Version})";

    static string UpdateFailedPath() => Path.Combine(AppDataDir.Get(), Core.Update.AppUpdate.FailedName);
    static string UpdateFinishedPath() => Path.Combine(AppDataDir.Get(), Core.Update.AppUpdate.FinishedName);
    string? _updateFailure;
    /// <summary>Tests: the folder the crash logs are looked for in (else the app-data folder).</summary>
    public string? CrashDirForTests;

    /// <summary>The last update did not install (the updater's failure file): the banner says why, once. Else an
    /// earlier version's leftover folder that may hold the player's files (OldFolderNotice).</summary>
    public void ShowUpdateFailure()
    {
        string appDir = (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');
        _updateFailure = Core.Update.AppUpdate.TakeFailure(UpdateFailedPath());
        // an update the updater finished after it was cut off, or a file of the player's it kept under another name
        if (Core.Update.AppUpdate.TakeFinished(UpdateFinishedPath()) is string finished) _updateFailure = _updateFailure == null ? finished : _updateFailure + " " + finished;
        // the app ended on an error last time: where its crash log is, said once (Core/About/CrashLog)
        if (Core.About.CrashLog.TakeNotice(CrashDirForTests ?? AppDataDir.Get()) is string crashed) _updateFailure = _updateFailure == null ? crashed : _updateFailure + " " + crashed;
        // still cut off (the one try at the start did not get it done): said at every start until it is
        if (Core.Update.AppUpdate.CutOff(appDir))
            _updateFailure = (_updateFailure == null ? "" : _updateFailure + " ") +
                $"An update was cut off and is not finished. Close every other program that uses {appDir}, " +
                $"then update again, or start \"{Core.Update.AppUpdate.FinishName(OperatingSystem.IsWindows())}\" in that folder.";
        if (_updateFailure == null) { OldFolderNoticeTask = ShowOldFolderNotice(); return; }
        var page = new Button { Content = "Download page" };
        var close = new Button { Content = "Close" };
        page.Click += (_, _) => AboutWindow.OpenUrl(Core.Update.AppUpdate.ReleasesPage);
        close.Click += (_, _) => { _updateFailure = null; UpdateBanner.IsVisible = false; };
        ShowBanner(new TextBlock { Text = _updateFailure, TextWrapping = Avalonia.Media.TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center }, page, close);
    }

    /// <summary>A &lt;folder&gt;.old an earlier version's update left beside the app's folder (it may hold the player's
    /// own files): where it is and what is in it, said once for each state of it.</summary>
    static string? OldFolderNotice(string appDir)
    {
        if (!Directory.Exists(appDir + ".old") || Core.Update.AppUpdate.OldFolderNotice(appDir) is not string notice) return null;
        string told = Path.Combine(AppDataDir.Get(), "old-folder-told.txt");
        try
        {
            if (File.Exists(told) && File.ReadAllText(told) == notice) return null;
            File.WriteAllText(told, notice);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return notice;
    }

    /// <summary>Tests: the look at the old folder that ShowUpdateFailure started.</summary>
    public Task OldFolderNoticeTask { get; private set; } = Task.CompletedTask;

    /// <summary>The old folder is read off the window's thread (it can hold thousands of files); its notice goes into
    /// the banner, beside the offer of a newer version when that is already showing.</summary>
    async Task ShowOldFolderNotice()
    {
        string appDir = (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');
        if (await Task.Run(() => OldFolderNotice(appDir)) is not string notice || _updateFailure != null) return;
        _updateFailure = notice;
        if (AvailableUpdate != null && UpdateBanner.IsVisible) { ShowUpdateBanner(AvailableUpdate); return; }
        var close = new Button { Content = "Close" };
        close.Click += (_, _) => { _updateFailure = null; UpdateBanner.IsVisible = false; };
        ShowBanner(new TextBlock { Text = notice, TextWrapping = Avalonia.Media.TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center }, close);
    }

    void ShowUpdateBanner(Core.Update.ReleaseInfo r)
    {
        string notes = _updateFailure ?? r.Notes.Trim();
        if (_updateFailure == null && notes.Length > 400) notes = notes[..400].TrimEnd() + "…";
        var install = new Button { Content = "Download & install", FontWeight = FontWeight.Bold, Classes = { "primary" } };
        var page = new Button { Content = "Release notes" };
        var later = new Button { Content = "Later" };
        install.Click += async (_, _) => await InstallUpdate(r);
        page.Click += (_, _) => AboutWindow.OpenUrl(r.HtmlUrl);
        later.Click += (_, _) => UpdateBanner.IsVisible = false;
        var text = new StackPanel { Spacing = 2, VerticalAlignment = VerticalAlignment.Center, Children =
        {
            new TextBlock { Text = UpdateHeadline(r, RunningBuild), FontWeight = FontWeight.Bold },
            new TextBlock { Text = notes, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), TextWrapping = Avalonia.Media.TextWrapping.Wrap, MaxHeight = _updateFailure == null ? 54 : double.PositiveInfinity, IsVisible = notes != "" },
        } };
        ShowBanner(text, install, page, later);
    }

    void ShowBanner(Control text, params Control[] choices)
    {
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, VerticalAlignment = VerticalAlignment.Center };
        buttons.Children.AddRange(choices);
        DockPanel.SetDock(buttons, Dock.Right);
        UpdateBanner.Classes.Add("pane");
        UpdateBanner.Margin = new Thickness(14, 0, 14, 8);
        UpdateBanner.Padding = new Thickness(14, 10);
        UpdateBanner.Bind(Border.BorderBrushProperty, "Acc");
        UpdateBanner.Child = new DockPanel { Children = { buttons, text } };
        UpdateBanner.IsVisible = true;
    }

    /// <summary>Download & install: this platform's package, downloaded to a file (progress in the status line; a
    /// stalled or dropped connection goes on from where it stopped), verified (size and SHA256SUMS.txt) and unpacked
    /// into the updater's own folder inside the app's; then an updater script replaces the Card Manager's own files
    /// once this window has closed and starts the new version (a failed install puts the old files back, starts the
    /// old version again and says why: ShowUpdateFailure). Nothing else in the folder is touched. Whatever goes wrong
    /// is said in the status line and written to the update log, and the app stays open. macOS, a non-packaged build,
    /// or a release without this platform's package: the release page opens instead.</summary>
    public async Task InstallUpdate(Core.Update.ReleaseInfo r)
    {
        if (_installing != null) return;                    // a second click: one download writes the file
        if (_updater != null)
        {
            // prepared already, and the window did not close then (unsaved changes, the online helper, a card write):
            // nothing is downloaded or prepared twice, and the one updater starts when the window does close
            Status.Text = $"Version {r.Version} is ready: it is installed when the Card Manager closes.";
            Close();
            return;
        }
        string rid = System.Runtime.InteropServices.RuntimeInformation.RuntimeIdentifier;
        string appDir = (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');
        bool packaged = Directory.Exists(Path.Combine(appDir, "release")) && File.Exists(Path.Combine(appDir, "NOTICE.txt"));
        if (Core.Update.AppUpdate.AssetFor(r, rid) is not { } asset || !packaged || OperatingSystem.IsMacOS())
        {
            AboutWindow.OpenUrl(r.HtmlUrl);
            Status.Text = "The release page is open: download and install the new version from there.";
            return;
        }
        string log = UpdateLogPath();
        using var cancel = _installing = new CancellationTokenSource();
        try
        {
            bool win = OperatingSystem.IsWindows();
            if (Core.Update.AppUpdate.CutOff(appDir))
            {
                // an earlier update was cut off: its own updater finishes it (or puts the old version back) first
                Core.Update.AppUpdate.Log(log, $"an update was cut off in {appDir}: its updater is run again when the window closes");
                // (the script can be what the power cut damaged: then it is written again; the package it would delete is not known any more)
                if (!Core.Update.AppUpdate.ScriptWhole(appDir))
                    Core.Update.AppUpdate.WriteScript(Path.Combine(appDir, Core.Update.AppUpdate.WorkName, Core.Update.AppUpdate.ScriptName(win)),
                        Core.Update.AppUpdate.Script(win, appDir, Path.Combine(appDir, win ? "AetherCardManager.exe" : "AetherCardManager"), log, UpdateFailedPath(), UpdateFinishedPath(), ""), win);
                _updater = Core.Update.AppUpdate.StartInfo(win, appDir, Environment.ProcessId, resume: true);
                Status.Text = "An earlier update was cut off: it is finished when the Card Manager closes, and the Card Manager starts again.";
                Close();
                return;
            }
            Core.Update.AppUpdate.Log(log, $"update to {r.Tag}: {asset.Name} ({asset.Size} B) into {appDir}");
            Core.Update.AppUpdate.Installed(appDir);        // no list of this copy's own files: refused before the download
            if (Core.Update.AppUpdate.Blocked(appDir) is string busy) throw new Core.Update.UpdateException(busy);     // nor after it
            // (tests: beside their own app folder, so one test's finished download is not another's)
            string tmp = Path.Combine(AppDirForTests != null ? AppDirForTests + "-download" : Path.GetTempPath(), "vmcm-update-" + r.Version);
            long there = new[] { asset.Name, asset.Name + ".part" }.Select(n => new FileInfo(Path.Combine(tmp, n))).Where(f => f.Exists).Select(f => f.Length).FirstOrDefault();
            Core.Update.AppUpdate.CheckSpace(appDir, tmp, asset.Size, there, UpdateFreeSpaceForTests);
            Status.Text = $"Downloading {asset.Name}...";
            using var http = UpdateHttp();
            http.Timeout = Timeout.InfiniteTimeSpan;        // DownloadVerifiedAsync limits silence, never the whole download
            var progress = new Progress<(long Done, long Total)>(at => Status.Text = UpdateProgress(asset.Name, at.Done, at.Total));
            string pkg = await Core.Update.AppUpdate.DownloadVerifiedAsync(http, r, asset, tmp, cancel.Token, progress, UpdateDownloadForTests,
                                                                           text => Core.Update.AppUpdate.Log(log, text));
            Status.Text = $"Unpacking {asset.Name}...";
            // the program the updater starts again; the package stays until the update is in (a failed one uses it again)
            string exe = AppDirForTests == null && Environment.ProcessPath is string me ? me : Path.Combine(appDir, win ? "AetherCardManager.exe" : "AetherCardManager");
            await Task.Run(() =>
            {
                string staged = Core.Update.AppUpdate.Stage(pkg, appDir);
                // the script before the plan: the updater does nothing without the plan's last file
                Core.Update.AppUpdate.WriteScript(Path.Combine(Path.GetDirectoryName(staged)!, Core.Update.AppUpdate.ScriptName(win)),
                    Core.Update.AppUpdate.Script(win, appDir, exe, log, UpdateFailedPath(), UpdateFinishedPath(), pkg), win);
                Core.Update.AppUpdate.Plan(appDir, staged);
            }, cancel.Token);
            _updater = Core.Update.AppUpdate.StartInfo(win, appDir, Environment.ProcessId);
            _planAgain = true;
            Core.Update.AppUpdate.Log(log, "prepared: the updater starts when the window has closed");
            Status.Text = $"Installing {r.Version}: the Card Manager restarts when this window closes.";
            Close();
        }
        catch (OperationCanceledException) when (cancel.IsCancellationRequested)
        {
            Core.Update.AppUpdate.Log(log, "stopped: the window closed");
        }
        catch (Exception e)
        {
            // every failure, of whatever kind: said here and logged. One that escaped would end the app (the button's handler)
            Core.Update.AppUpdate.Unstage(appDir);
            Core.Update.AppUpdate.Log(log, "not installed: " + (e is Core.Update.UpdateException ? e.Message : e.ToString()));
            Status.Text = $"The update was not installed: {e.Message.TrimEnd('.')}. Details: {log}";
        }
        finally { _installing = null; }
    }

    CancellationTokenSource? _installing;

    /// <summary>A prepared update's updater, started by StartUpdater.</summary>
    System.Diagnostics.ProcessStartInfo? _updater;
    /// <summary>The updater installs a staged version (not: finishes a cut-off update, whose plan stands).</summary>
    bool _planAgain;
    /// <summary>One updater a run of the app, whatever the windows do.</summary>
    static int s_updaterStarted;

    /// <summary>The window has closed (no Closing handler can cancel any more): the prepared update's updater is
    /// started, once. It waits for this process to exit. Were it started before, a cancelled close would leave it
    /// waiting, and a second click a second one beside it. A start that fails is logged and left for the next start
    /// of the app to say (the failure file).</summary>
    void StartUpdater()
    {
        if (_updater is not { } start) return;
        _updater = null;
        string log = UpdateLogPath(), appDir = (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');
        try
        {
            // The plan is made again now: the window may have stayed open for hours after a cancelled close, and a
            // file the player changed since (their own music copied over BGM.MUS) must be in it to be kept.
            if (_planAgain) Core.Update.AppUpdate.Plan(appDir, Path.Combine(appDir, Core.Update.AppUpdate.WorkName, "new"));
            if (StartUpdaterForTests != null) StartUpdaterForTests(start);
            else if (Interlocked.Exchange(ref s_updaterStarted, 1) == 0) Process.Start(start)?.Dispose();
            Core.Update.AppUpdate.Log(log, "the updater is started: " + string.Join(' ', start.ArgumentList));
        }
        catch (Exception e)
        {
            Core.Update.AppUpdate.Log(log, "the updater could not be started: " + e);
            Core.Update.AppUpdate.Unstage(appDir);
            string why = e is Core.Update.UpdateException ? e.Message.TrimEnd('.') : $"the updater could not be started ({e.Message.TrimEnd('.')})";
            try { File.WriteAllText(UpdateFailedPath(), $"{appDir}\n{why}\n\n{log}\n"); }
            catch (Exception x) when (x is IOException or UnauthorizedAccessException) { }
        }
    }
    /// <summary>Tests: the folder the update installs into (else the app's own).</summary>
    public string? AppDirForTests;
    /// <summary>Tests: takes the updater's start in place of starting it.</summary>
    public Action<ProcessStartInfo>? StartUpdaterForTests;
    /// <summary>Tests: a volume's free bytes by its root (else the volume's own).</summary>
    public Func<string, long?>? UpdateFreeSpaceForTests;
    /// <summary>Tests: the download's patience (else AppUpdate.DownloadOptions.Default).</summary>
    public Core.Update.AppUpdate.DownloadOptions? UpdateDownloadForTests;

    /// <summary>The update's log: the download, the unpacking and the updater script's steps.</summary>
    public static string UpdateLogPath() => Path.Combine(AppDataDir.Get(), "update.log");

    public static string UpdateProgress(string name, long done, long total) =>
        FormattableString.Invariant(total > 0 ? $"Downloading {name}: {done / 1048576.0:N0} of {total / 1048576.0:N0} MB ({100 * done / total}%)"
                                              : (FormattableString)$"Downloading {name}: {done / 1048576.0:N0} MB");
}
