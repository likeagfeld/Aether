// VibeMenu Card Manager, GPL-3.0-or-later.
// Help > Check for updates and the start-up check, with a fake HTTP handler: a newer release shows the banner (version
// and notes), the same version or a 404 (private repo, no release) says so in the status line, never a dialog.
using System.Net;
using Avalonia.Controls;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Tests.Update;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class UpdateCheckTests
{
    static async Task<(bool Banner, string Status, string? Version)> Check(Func<HttpRequestMessage, HttpResponseMessage> answer) =>
        await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { UpdateHttpForTests = new FakeHttp(answer) };
            await w.CheckForUpdates(manual: true);
            var r = (w.UpdateBanner.IsVisible, w.Status.Text ?? "", w.AvailableUpdate?.Version);
            w.Close();
            return r;
        });

    static HttpResponseMessage Tag(string tag) =>
        new(HttpStatusCode.OK) { Content = new StringContent($$"""{"tag_name":"{{tag}}","body":"Faster saves","html_url":"https://github.com/likeagfeld/Aether/releases/tag/{{tag}}","assets":[]}""") };

    [Fact]
    public async Task A_newer_release_shows_the_banner()
    {
        var (banner, _, ver) = await Check(_ => Tag("v9.9"));
        Assert.True(banner);
        Assert.Equal("9.9", ver);
    }

    [Fact]
    public async Task The_same_version_reads_up_to_date()
    {
        var (banner, status, _) = await Check(_ => Tag("v" + Credits.Version));
        Assert.False(banner);
        Assert.Contains("up to date", status);
    }

    [Fact]
    public async Task A_404_or_offline_reads_could_not_check_and_no_banner()
    {
        foreach (var answer in new Func<HttpRequestMessage, HttpResponseMessage>[] { _ => new HttpResponseMessage(HttpStatusCode.NotFound), _ => throw new HttpRequestException("offline") })
        {
            var (banner, status, _) = await Check(answer);
            Assert.False(banner);
            Assert.StartsWith("Could not check for updates", status);
        }
    }

    [Fact]
    public async Task An_update_that_did_not_install_is_said_at_the_next_start_and_kept_beside_the_offer()
    {
        string failed = Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), VibeMenuCardManager.Core.Update.AppUpdate.FailedName);
        static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));
        File.WriteAllText(failed, "C:\\Apps\\Aether\nIt is being used by another process.\nAetherCardManager\nC:\\t\\update.log\n");
        var (first, offer, again) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { UpdateHttpForTests = new FakeHttp(_ => Tag("v9.9")) };
            w.ShowUpdateFailure();
            string first = w.UpdateBanner.IsVisible ? Text(w.UpdateBanner.Child!) : "";
            await w.CheckForUpdates(manual: false);
            string offer = Text(w.UpdateBanner.Child!);
            w.Close();
            var next = new MainWindow(removableDriveListForTests: () => []);
            next.ShowUpdateFailure();
            bool again = next.UpdateBanner.IsVisible;
            next.Close();
            return (first, offer, again);
        });
        Assert.Contains("The update was not installed", first);
        Assert.Contains("C:\\Apps\\Aether could not be replaced: It is being used by another process. Still running from that folder: AetherCardManager.", first);
        Assert.Contains("9.9 is available", offer);
        Assert.Contains("The update was not installed", offer);
        Assert.False(again);
    }

    /// <summary>A packaged Card Manager's folder, as far as InstallUpdate looks.</summary>
    static string PackagedApp(string root)
    {
        string app = Path.Combine(root, "app");
        Directory.CreateDirectory(Path.Combine(app, "release"));
        File.WriteAllText(Path.Combine(app, "NOTICE.txt"), "notice");
        File.WriteAllText(Path.Combine(app, "aether-files.txt"), VibeMenuCardManager.Core.Update.AppUpdate.Sha(Path.Combine(app, "NOTICE.txt")) + "  NOTICE.txt\n");
        return app;
    }

    // 0.2: a download that ran into the client's time limit ended in a TaskCanceledException nothing caught, raised
    // from the button's handler: no message, and an unhandled exception on the window's thread ends the app.
    [SkippableFact]
    public async Task A_download_that_times_out_is_said_in_the_window_and_the_app_stays_open()
    {
        Skip.If(OperatingSystem.IsMacOS(), "macOS opens the release page");
        using var t = new TempCard();
        string app = PackagedApp(t.Dir), rid = System.Runtime.InteropServices.RuntimeInformation.RuntimeIdentifier;
        string name = UpdateAssetName("9.9", rid);
        string json = $$"""{"tag_name":"v9.9","body":"","html_url":"https://github.com/likeagfeld/Aether/releases/tag/v9.9","assets":[{"name":"{{name}}","browser_download_url":"https://dl.example/{{name}}","size":1000}]}""";
        var (status, closed) = await HeadlessApp.Run(async () =>
        {
            var http = new FakeHttp(q => q.RequestUri!.Host == "dl.example" ? throw new TaskCanceledException("the time limit") : new(HttpStatusCode.OK) { Content = new StringContent(json) });
            var w = new MainWindow(removableDriveListForTests: () => [])
            {
                UpdateHttpForTests = http, AppDirForTests = app, UpdateDownloadForTests = new(TimeSpan.FromSeconds(30), 2, TimeSpan.FromMilliseconds(10)),
            };
            bool closed = false;
            w.Closed += (_, _) => closed = true;
            await w.CheckForUpdates(manual: true);
            await w.InstallUpdate(w.AvailableUpdate!);
            var r = (w.Status.Text ?? "", closed);
            w.Close();
            return r;
        });
        Assert.Contains("The update was not installed", status);
        Assert.Contains("update.log", status);
        Assert.False(closed, "the window closed");
        Assert.Contains("not installed", File.ReadAllText(MainWindow.UpdateLogPath()));
    }

    // The whole of Download & install up to the updater's start: the package from a (fake) release, checked, unpacked
    // inside the app's folder, the plan written, the script started, the window closed. And a folder without the Card
    // Manager's list of its own files: refused before anything is downloaded. And an error of a kind nobody thought of
    // (the updater cannot be started): said in the window like any other, the staged version taken away again.
    [SkippableTheory]
    [InlineData("listed")]
    [InlineData("no list")]
    [InlineData("no start")]
    [InlineData("no room")]
    [InlineData("busy")]
    public async Task Download_and_install_stages_the_new_version_and_starts_the_updater(string what)
    {
        bool listed = what != "no list";
        Skip.If(OperatingSystem.IsMacOS(), "macOS opens the release page");
        Skip.If(what == "busy" && !OperatingSystem.IsWindows(), "the Windows updater's lock is an open file");
        using var t = new TempCard();
        var (app, http) = AppAndRelease(t.Dir);
        if (!listed) File.Delete(Path.Combine(app, "aether-files.txt"));
        File.WriteAllText(Path.Combine(app, "my disc.cue"), "mine");
        System.Diagnostics.ProcessStartInfo? started = null;
        var (status, closed) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { UpdateHttpForTests = http, AppDirForTests = app, StartUpdaterForTests = s => started = what == "no start" ? throw new InvalidOperationException("no shell here") : s };
            if (what == "no room") w.UpdateFreeSpaceForTests = _ => 10;
            // an updater at work in the folder (its lock is held): said before the download, not after it
            using var busy = what == "busy" ? new FileStream(Path.Combine(Directory.CreateDirectory(Path.Combine(app, VibeMenuCardManager.Core.Update.AppUpdate.WorkName)).FullName, "lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None) : null;
            bool closed = false;
            w.Closed += (_, _) => closed = true;
            await w.CheckForUpdates(manual: true);
            await w.InstallUpdate(w.AvailableUpdate!);
            var r = (w.Status.Text ?? "", closed);
            w.Close();
            return r;
        });
        string work = Path.Combine(app, VibeMenuCardManager.Core.Update.AppUpdate.WorkName);
        if (what == "busy")
        {
            Assert.False(closed);
            Assert.Contains("being installed right now", status);
            Assert.DoesNotContain(http.Asked, a => a.Contains("dl.example", StringComparison.Ordinal));
            return;
        }
        if (what == "no room")
        {
            Assert.False(closed);
            Assert.Contains("not enough free space", status);
            Assert.DoesNotContain(http.Asked, a => a.Contains("dl.example", StringComparison.Ordinal));
        }
        else if (what == "no start")
        {
            // the window has closed by then: the next start of the app says it (the failure file), nothing is left staged
            Assert.True(closed, status);
            Assert.Contains("the updater could not be started (no shell here)", VibeMenuCardManager.Core.Update.AppUpdate.TakeFailure(Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), VibeMenuCardManager.Core.Update.AppUpdate.FailedName)));
            Assert.False(Directory.Exists(work));
        }
        else if (listed)
        {
            Assert.True(closed, status);
            string script = Path.Combine(work, OperatingSystem.IsWindows() ? "update.ps1" : "update.sh");
            Assert.Contains(script, started!.ArgumentList);
            Assert.Equal(Environment.ProcessId.ToString(), started.ArgumentList[^1]);       // it waits for the app to exit
            Assert.True(File.Exists(script));
            Assert.Equal("aether-files.txt\nNOTICE.txt\n/end\n", File.ReadAllText(Path.Combine(work, "swap.txt")));
            Assert.Equal("notice 9.9", File.ReadAllText(Path.Combine(work, "new", "NOTICE.txt")));
        }
        else
        {
            Assert.False(closed);
            Assert.Null(started);
            Assert.Contains("this copy cannot update itself", status);
            Assert.DoesNotContain(http.Asked, a => a.Contains("dl.example", StringComparison.Ordinal));
            Assert.False(Directory.Exists(work));
        }
        Assert.Equal("mine", File.ReadAllText(Path.Combine(app, "my disc.cue")));
        Assert.Equal("notice", File.ReadAllText(Path.Combine(app, "NOTICE.txt")));      // nothing is replaced while the app runs
    }

    // 0.2 and earlier renamed the whole folder to <folder>.old at an update: at the next start of this version the
    // player is told where that is and that files of theirs may be in it, once.
    [Fact]
    public async Task A_folder_left_by_an_earlier_versions_update_is_said_at_the_start_once()
    {
        using var t = new TempCard();
        string app = PackagedApp(t.Dir), old = app + ".old";
        Directory.CreateDirectory(Path.Combine(old, "release"));
        File.WriteAllText(Path.Combine(old, "NOTICE.txt"), "notice");
        File.WriteAllText(Path.Combine(old, "my disc.cue"), "mine");
        static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));
        var (first, again) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app };
            w.ShowUpdateFailure();
            await w.OldFolderNoticeTask;
            string first = w.UpdateBanner.IsVisible ? Text(w.UpdateBanner.Child!) : "";
            w.Close();
            var next = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app };
            next.ShowUpdateFailure();
            await next.OldFolderNoticeTask;
            bool again = next.UpdateBanner.IsVisible;
            next.Close();
            return (first, again);
        });
        Assert.Contains(old, first);
        Assert.Contains("for example my disc.cue", first);
        Assert.False(again);
        Assert.Equal("mine", File.ReadAllText(Path.Combine(old, "my disc.cue")));
    }

    // Rudger's review (2026-12-23): the window's close can be cancelled (unsaved changes, "stop the online helper?", a
    // card write) when the updater is already waiting for the app to exit, and a second click started a second
    // updater: both ran at exit and moved each other's files (19 of his 20 runs broke the folder). The updater is
    // started when the window has really closed, and once.
    [SkippableFact]
    public async Task A_cancelled_close_and_a_second_click_start_one_updater_when_the_window_really_closes()
    {
        Skip.If(OperatingSystem.IsMacOS(), "macOS opens the release page");
        using var t = new TempCard();
        var (app, http) = AppAndRelease(t.Dir);
        var starts = new List<string>();
        var (atCancel, atSecond, atClose, downloads) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { UpdateHttpForTests = http, AppDirForTests = app, StartUpdaterForTests = s => starts.Add(s.FileName) };
            bool refuse = true, closed = false;
            w.Closing += (_, e) => e.Cancel = refuse;                       // "you have unsaved changes": Cancel
            w.Closed += (_, _) => closed = true;
            await w.CheckForUpdates(manual: true);
            await w.InstallUpdate(w.AvailableUpdate!);
            int atCancel = closed ? -1 : starts.Count;
            string work = Path.Combine(app, VibeMenuCardManager.Core.Update.AppUpdate.WorkName);
            File.WriteAllText(Path.Combine(work, "prepared once"), "");
            await w.InstallUpdate(w.AvailableUpdate!);                      // the button again
            int atSecond = closed || !File.Exists(Path.Combine(work, "prepared once")) ? -1 : starts.Count;       // nothing unpacked again
            // hours later the player has changed one of the Card Manager's files: the plan is made again at the close
            File.WriteAllText(Path.Combine(app, "NOTICE.txt"), "my own notes in the notice");
            refuse = false;
            w.Close();
            return (atCancel, atSecond, starts.Count, http.Asked.Count(a => a.Contains("dl.example", StringComparison.Ordinal)));
        });
        Assert.Equal((0, 0, 1), (atCancel, atSecond, atClose));
        Assert.Equal(1, downloads);
        Assert.Equal("NOTICE.txt\tNOTICE (your changed copy).txt\n/end\n", File.ReadAllText(Path.Combine(app, VibeMenuCardManager.Core.Update.AppUpdate.WorkName, "keep.txt")));
    }

    // Rudger's review (3): an update that was cut off is said at the start (when the one try to finish it there did not
    // get it done), and the Update button finishes it with its own updater before anything new is downloaded.
    [SkippableFact]
    public async Task An_update_that_was_cut_off_is_said_at_the_start_and_finished_by_the_update_button()
    {
        Skip.If(OperatingSystem.IsMacOS(), "macOS opens the release page");
        using var t = new TempCard();
        var (app, http) = AppAndRelease(t.Dir);
        string work = Path.Combine(app, VibeMenuCardManager.Core.Update.AppUpdate.WorkName);
        Directory.CreateDirectory(Path.Combine(work, "old"));
        File.WriteAllText(Path.Combine(work, "old", "NOTICE.txt"), "the installed version's only copy");
        File.WriteAllText(Path.Combine(work, "swap.txt"), "NOTICE.txt\n");
        File.WriteAllText(Path.Combine(work, VibeMenuCardManager.Core.Update.AppUpdate.ScriptName(OperatingSystem.IsWindows())), "");
        File.WriteAllText(Path.Combine(work, "resumed"), "");
        static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));
        System.Diagnostics.ProcessStartInfo? started = null;
        var (banner, closed) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { UpdateHttpForTests = http, AppDirForTests = app, StartUpdaterForTests = s => started = s };
            bool closed = false;
            w.Closed += (_, _) => closed = true;
            w.ShowUpdateFailure();
            string banner = w.UpdateBanner.IsVisible ? Text(w.UpdateBanner.Child!) : "";
            await w.CheckForUpdates(manual: true);
            await w.InstallUpdate(w.AvailableUpdate!);
            return (banner, closed);
        });
        Assert.Contains("An update was cut off and is not finished", banner);
        Assert.Contains(VibeMenuCardManager.Core.Update.AppUpdate.FinishName(OperatingSystem.IsWindows()), banner);
        Assert.True(closed);
        Assert.Equal("resume", started!.ArgumentList[^1]);
        // (the script in the folder was empty, as a power cut can leave it: it is written again before it is started)
        Assert.True(VibeMenuCardManager.Core.Update.AppUpdate.ScriptWhole(app));
        Assert.DoesNotContain(http.Asked, a => a.Contains("dl.example", StringComparison.Ordinal));
        Assert.Equal("the installed version's only copy", File.ReadAllText(Path.Combine(work, "old", "NOTICE.txt")));
    }

    [Fact]
    public async Task What_the_updater_kept_or_finished_is_said_at_the_next_start_once()
    {
        using var t = new TempCard();
        string note = Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), VibeMenuCardManager.Core.Update.AppUpdate.FinishedName);
        File.WriteAllText(note, "resumed\nrelease/BGM.MUS\trelease/BGM (your changed copy).MUS\n");
        static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));
        var (first, again) = await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = t.Dir };
            w.ShowUpdateFailure();
            string first = w.UpdateBanner.IsVisible ? Text(w.UpdateBanner.Child!) : "";
            w.Close();
            var next = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = t.Dir };
            next.ShowUpdateFailure();
            await next.OldFolderNoticeTask;
            bool again = next.UpdateBanner.IsVisible;
            next.Close();
            return (first, again);
        });
        Assert.Contains("An update that was cut off has now been finished", first);
        Assert.Contains("yours is release/BGM (your changed copy).MUS", first);
        Assert.False(again);
    }

    /// <summary>A packaged app folder and a (fake) release 9.9 with this platform's package: one file, NOTICE.txt.</summary>
    static (string App, FakeHttp Http) AppAndRelease(string root)
    {
        string app = PackagedApp(root), rid = System.Runtime.InteropServices.RuntimeInformation.RuntimeIdentifier;
        string name = UpdateAssetName("9.9", rid), src = Path.Combine(root, "src", "AetherCardManager"), pkg = Path.Combine(root, name);
        Directory.CreateDirectory(src);
        File.WriteAllText(Path.Combine(src, "NOTICE.txt"), "notice 9.9");
        File.WriteAllText(Path.Combine(src, "aether-files.txt"), VibeMenuCardManager.Core.Update.AppUpdate.Sha(Path.Combine(src, "NOTICE.txt")) + "  NOTICE.txt\n");
        if (name.EndsWith(".zip", StringComparison.Ordinal)) System.IO.Compression.ZipFile.CreateFromDirectory(src, pkg, System.IO.Compression.CompressionLevel.Fastest, includeBaseDirectory: true);
        else
        {
            using var gz = new System.IO.Compression.GZipStream(File.Create(pkg), System.IO.Compression.CompressionLevel.Fastest);
            System.Formats.Tar.TarFile.CreateFromDirectory(src, gz, includeBaseDirectory: true);
        }
        byte[] bytes = File.ReadAllBytes(pkg);
        string json = $$"""{"tag_name":"v9.9","body":"","html_url":"https://github.com/likeagfeld/Aether/releases/tag/v9.9","assets":[{"name":"{{name}}","browser_download_url":"https://dl.example/{{name}}","size":{{bytes.Length}}}]}""";
        return (app, new FakeHttp(q => q.RequestUri!.Host == "dl.example" ? new(HttpStatusCode.OK) { Content = new ByteArrayContent(bytes) } : new(HttpStatusCode.OK) { Content = new StringContent(json) }));
    }

    [Fact]
    public void The_downloads_progress_reads_in_megabytes() =>
        Assert.Equal("Downloading a.zip: 300 of 1,158 MB (25%)", MainWindow.UpdateProgress("a.zip", 314_572_800, 1_214_072_049));

    static string UpdateAssetName(string version, string rid) =>
        $"AetherCardManager-{rid}-{version}" + (rid.StartsWith("win-", StringComparison.Ordinal) ? ".zip" : ".tar.gz");
}
