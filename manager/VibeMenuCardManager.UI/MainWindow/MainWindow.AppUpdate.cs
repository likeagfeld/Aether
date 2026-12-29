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
    readonly MenuItem _autoUpdateItem = new() { Header = "Check for updates on start", ToggleType = MenuItemToggleType.CheckBox };
    /// <summary>The banner under the toolbar that offers a newer Card Manager.</summary>
    public readonly Border UpdateBanner = new() { IsVisible = false };
    /// <summary>Tests: the HTTP handler the update check and download use (never the network in a test).</summary>
    public HttpMessageHandler? UpdateHttpForTests;
    public Core.Update.ReleaseInfo? AvailableUpdate { get; private set; }

    /// <summary>Tests: the running build's identity, in place of this assembly's own.</summary>
    public Core.Update.BuildInfo? RunningBuildForTests;
    Core.Update.BuildInfo RunningBuild => RunningBuildForTests ?? Core.Update.BuildInfo.Running();

    HttpClient UpdateHttp() => UpdateHttpForTests != null ? new HttpClient(UpdateHttpForTests, disposeHandler: false) : new HttpClient();

    /// <summary>Asks GitHub for a newer Card Manager. Says so only when there is one; a manual check also reports "up to
    /// date" and "could not check".</summary>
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
    /// <summary>Tests: the folder the crash logs are looked for in, in place of the app-data folder.</summary>
    public string? CrashDirForTests;

    /// <summary>Says once in the banner why the last update did not install, or else that an earlier version's folder is
    /// left (OldFolderNotice).</summary>
    public void ShowUpdateFailure()
    {
        string appDir = (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');
        _updateFailure = Core.Update.AppUpdate.TakeFailure(UpdateFailedPath());
        // an update finished after a cut-off, or a file of the player's that was kept under another name
        if (Core.Update.AppUpdate.TakeFinished(UpdateFinishedPath()) is string finished) _updateFailure = _updateFailure == null ? finished : _updateFailure + " " + finished;
        // the app ended on an error last time: where its crash log is
        if (Core.About.CrashLog.TakeNotice(CrashDirForTests ?? AppDataDir.Get()) is string crashed) _updateFailure = _updateFailure == null ? crashed : _updateFailure + " " + crashed;
        // the start could not finish a cut-off update: said at every start until it is done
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

    /// <summary>Says once, for each state of it, where the folder an earlier update left beside the app's is and what is in
    /// it.</summary>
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

    public Task OldFolderNoticeTask { get; private set; } = Task.CompletedTask;

    /// <summary>Reads the old folder off the window's thread (it can hold thousands of files) and adds its notice to the
    /// banner.</summary>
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

    /// <summary>Downloads, checks and unpacks this platform's package; the updater script installs it once the window has
    /// closed. Where that cannot be done (macOS, a build that is not packaged, no package for this platform) the release
    /// page opens instead.</summary>
    public async Task InstallUpdate(Core.Update.ReleaseInfo r)
    {
        if (_installing != null) return;                    // a second click must not download into the same file
        if (_updater != null)
        {
            // Already prepared, but the window stayed open. Do not download again: one updater starts when the window closes.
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
                // an earlier update was cut off: its own updater must finish it, or put the old version back, first
                Core.Update.AppUpdate.Log(log, $"an update was cut off in {appDir}: its updater is run again when the window closes");
                // a power cut can damage the script itself: then it is written again; which package to delete is no longer known
                if (!Core.Update.AppUpdate.ScriptWhole(appDir))
                    Core.Update.AppUpdate.WriteScript(Path.Combine(appDir, Core.Update.AppUpdate.WorkName, Core.Update.AppUpdate.ScriptName(win)),
                        Core.Update.AppUpdate.Script(win, appDir, Path.Combine(appDir, win ? "AetherCardManager.exe" : "AetherCardManager"), log, UpdateFailedPath(), UpdateFinishedPath(), ""), win);
                _updater = Core.Update.AppUpdate.StartInfo(win, appDir, Environment.ProcessId, resume: true);
                Status.Text = "An earlier update was cut off: it is finished when the Card Manager closes, and the Card Manager starts again.";
                Close();
                return;
            }
            Core.Update.AppUpdate.Log(log, $"update to {r.Tag}: {asset.Name} ({asset.Size} B) into {appDir}");
            Core.Update.AppUpdate.Installed(appDir);        // throws when this copy has no list of its own files
            if (Core.Update.AppUpdate.Blocked(appDir) is string busy) throw new Core.Update.UpdateException(busy);
            // each test gets its own download folder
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
            // the program the updater starts again; the package stays until the update is in, since a failed one uses it again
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
            // catch everything: an exception that escapes a button's handler ends the app
            Core.Update.AppUpdate.Unstage(appDir);
            Core.Update.AppUpdate.Log(log, "not installed: " + (e is Core.Update.UpdateException ? e.Message : e.ToString()));
            Status.Text = $"The update was not installed: {e.Message.TrimEnd('.')}. Details: {log}";
        }
        finally { _installing = null; }
    }

    CancellationTokenSource? _installing;

    /// <summary>The updater of a prepared update; StartUpdater starts it.</summary>
    System.Diagnostics.ProcessStartInfo? _updater;
    /// <summary>True when the updater installs a new version; false when it finishes a cut-off update, whose plan must stay
    /// as it is.</summary>
    bool _planAgain;
    /// <summary>Only one updater may start in a run of the app.</summary>
    static int s_updaterStarted;

    /// <summary>Starts the updater once the window has really closed. Any earlier, a cancelled close would leave it waiting
    /// for this process to exit, and a second click would start another.</summary>
    void StartUpdater()
    {
        if (_updater is not { } start) return;
        _updater = null;
        string log = UpdateLogPath(), appDir = (AppDirForTests ?? AppContext.BaseDirectory).TrimEnd(Path.DirectorySeparatorChar, '/');
        try
        {
            // Plan again now: a file the player changed while the window stayed open (their own music) must be in the plan
            // to be kept.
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
    /// <summary>Tests: the folder the update installs into, in place of the app's own.</summary>
    public string? AppDirForTests;
    /// <summary>Tests: takes the updater's start in place of starting it.</summary>
    public Action<ProcessStartInfo>? StartUpdaterForTests;
    /// <summary>Tests: a volume's free bytes by its root, in place of the real ones.</summary>
    public Func<string, long?>? UpdateFreeSpaceForTests;
    /// <summary>Tests: the download's time limits and retries, in place of the defaults.</summary>
    public Core.Update.AppUpdate.DownloadOptions? UpdateDownloadForTests;

    /// <summary>The log of the download, the unpacking and the updater script's steps.</summary>
    public static string UpdateLogPath() => Path.Combine(AppDataDir.Get(), "update.log");

    public static string UpdateProgress(string name, long done, long total) =>
        FormattableString.Invariant(total > 0 ? $"Downloading {name}: {done / 1048576.0:N0} of {total / 1048576.0:N0} MB ({100 * done / total}%)"
                                              : (FormattableString)$"Downloading {name}: {done / 1048576.0:N0} MB");
}
