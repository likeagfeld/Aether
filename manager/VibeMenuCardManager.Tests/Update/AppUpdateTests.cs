// VibeMenu Card Manager, GPL-3.0-or-later.
// The Card Manager's self-update, with a fake HTTP handler (never the network): the version compare, a 404/offline/
// no-release check read as "can't check", the asset for each platform, a size or SHA-256 mismatch refused, the folder
// swap and its rollback, and the updater script doing the same swap.
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Tests.Update;

sealed class FakeHttp(Func<HttpRequestMessage, HttpResponseMessage> answer) : HttpMessageHandler
{
    public readonly List<string> Asked = [];
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        Asked.Add(request.RequestUri!.ToString());
        return Task.FromResult(answer(request));
    }
}

public class AppUpdateTests
{
    static HttpResponseMessage Ok(string body) => new(HttpStatusCode.OK) { Content = new StringContent(body) };
    static HttpResponseMessage Ok(byte[] body) => new(HttpStatusCode.OK) { Content = new ByteArrayContent(body) };

    static string Latest(string tag, params (string Name, long Size)[] assets) =>
        $$"""{"tag_name":"{{tag}}","body":"What's new","html_url":"https://github.com/likeagfeld/Aether/releases/tag/{{tag}}","assets":[{{string.Join(",",
            assets.Select(a => $$"""{"name":"{{a.Name}}","browser_download_url":"https://dl.example/{{a.Name}}","size":{{a.Size}}}"""))}}]}""";

    [Theory]
    [InlineData("0.1", "0.1.1", -1)]
    [InlineData("0.1.1", "0.2", -1)]
    [InlineData("0.2", "0.10", -1)]
    [InlineData("v0.2", "0.2.0", 0)]
    [InlineData("cardmanager-1.0", "0.9.9", 1)]
    public void Versions_compare_by_their_numbers(string a, string b, int want) => Assert.Equal(want, Math.Sign(AppVersion.Compare(a, b)));

    [Fact]
    public async Task A_404_offline_or_unparsable_answer_is_cant_check_never_an_error()
    {
        foreach (var answer in new Func<HttpRequestMessage, HttpResponseMessage>[]
                 {
                     _ => new HttpResponseMessage(HttpStatusCode.NotFound),                  // private repo, or no release yet
                     _ => throw new HttpRequestException("offline"),
                     _ => throw new TaskCanceledException("timeout"),
                     _ => Ok("<html>not json</html>"),
                     _ => Ok("""{"message":"no tag"}"""),
                 })
            Assert.Null(await AppUpdate.LatestAsync(new HttpClient(new FakeHttp(answer))));
    }

    [Fact]
    public async Task A_newer_release_is_found_with_its_notes_and_this_platforms_package()
    {
        var fake = new FakeHttp(_ => Ok(Latest("v0.2", ("AetherCardManager-0.2-win-x64.zip", 10), ("AetherCardManager-0.2-linux-x64.tar.gz", 11), ("SHA256SUMS.txt", 3))));
        var r = await AppUpdate.LatestAsync(new HttpClient(fake));
        Assert.Equal(AppUpdate.LatestUrl, Assert.Single(fake.Asked));
        Assert.Equal(("0.2", "What's new"), (r!.Version, r.Notes));
        Assert.Same(r, AppUpdate.Newer(r, "0.1"));
        Assert.Null(AppUpdate.Newer(r, "0.2"));
        Assert.Equal("AetherCardManager-0.2-win-x64.zip", AppUpdate.AssetFor(r, "win-x64")!.Name);
        Assert.Equal("AetherCardManager-0.2-linux-x64.tar.gz", AppUpdate.AssetFor(r, "linux-x64")!.Name);
        Assert.Null(AppUpdate.AssetFor(r, "osx-arm64"));     // the .app zip: the user installs it from the release page
        Assert.Null(AppUpdate.AssetFor(r, "win-arm64"));     // not in this release
    }

    [Fact]
    public async Task A_beta_releases_package_is_found_by_its_beta_name()
    {
        // package.ps1 -Beta: AetherCardManager-<ver>-betaN-<rid>.zip / .tar.gz, the tag's version still 0.3
        var fake = new FakeHttp(_ => Ok(Latest("v0.3-beta1", ("AetherCardManager-0.3-beta1-win-x64.zip", 10),
                                               ("AetherCardManager-0.3-beta1-linux-x64.tar.gz", 11), ("Aether-0.3-beta1-release-files.zip", 12))));
        var r = (await AppUpdate.LatestAsync(new HttpClient(fake)))!;
        Assert.Equal("0.3", r.Version);
        Assert.Equal("AetherCardManager-0.3-beta1-win-x64.zip", AppUpdate.AssetFor(r, "win-x64")!.Name);
        Assert.Equal("AetherCardManager-0.3-beta1-linux-x64.tar.gz", AppUpdate.AssetFor(r, "linux-x64")!.Name);
        Assert.Null(AppUpdate.AssetFor(r, "win-arm64"));
        Assert.Null(AppUpdate.AssetFor(r, "osx-arm64"));
        // another version's package or a look-alike name is never taken
        var odd = r with { Assets = [new("AetherCardManager-0.30-beta1-win-x64.zip", "u", 1), new("AetherCardManager-0.3-betaX-win-x64.zip", "u", 1),
                                     new("AetherCardManager-0.3-beta1-win-x64.zip.sig", "u", 1)] };
        Assert.Null(AppUpdate.AssetFor(odd, "win-x64"));
    }

    static (ReleaseInfo R, Func<HttpRequestMessage, HttpResponseMessage> Serve) Release(byte[] pkg, string sums, long? size = null)
    {
        string name = "AetherCardManager-0.2-win-x64.zip";
        var r = new ReleaseInfo("0.2", "v0.2", "", AppUpdate.ReleasesPage,
            [new(name, "https://dl.example/" + name, size ?? pkg.Length), new("SHA256SUMS.txt", "https://dl.example/SHA256SUMS.txt", sums.Length)]);
        return (r, req => req.RequestUri!.AbsolutePath.EndsWith(".txt", StringComparison.Ordinal) ? Ok(sums) : Ok(pkg));
    }

    [Fact]
    public async Task The_download_is_kept_only_when_its_size_and_sha256_match()
    {
        using var t = new TempCard();
        byte[] pkg = Encoding.ASCII.GetBytes("a package");
        string sha = Convert.ToHexStringLower(SHA256.HashData(pkg));
        string good = $"{sha}  AetherCardManager-0.2-win-x64.zip\n{new string('0', 64)}  other.zip\n";

        var (r, serve) = Release(pkg, good);
        string path = await AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], t.Dir);
        Assert.Equal(pkg, File.ReadAllBytes(path));

        string bad = good.Replace(sha, new string('f', 64));
        (r, serve) = Release(pkg, bad);
        string dir2 = Path.Combine(t.Dir, "b");
        var e = await Assert.ThrowsAsync<UpdateException>(() => AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], dir2));
        Assert.Contains("SHA-256", e.Message);
        Assert.False(File.Exists(Path.Combine(dir2, r.Assets[0].Name)));

        (r, serve) = Release(pkg, good, size: pkg.Length + 1);
        Assert.Contains("the release says", (await Assert.ThrowsAsync<UpdateException>(() =>
            AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], Path.Combine(t.Dir, "c")))).Message);

        (r, serve) = Release(pkg, $"{sha}  some-other-name.zip\n");
        Assert.Contains("no line", (await Assert.ThrowsAsync<UpdateException>(() =>
            AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], Path.Combine(t.Dir, "d")))).Message);
    }

    static string App(string root, string version)
    {
        string app = Path.Combine(root, "VibeMenuCardManager");
        Directory.CreateDirectory(Path.Combine(app, "release"));
        File.WriteAllText(Path.Combine(app, "version.txt"), version);
        File.WriteAllText(Path.Combine(app, "release", "autoboot.iso"), "menu " + version);
        return app;
    }

    [Fact]
    public void A_staged_package_swaps_in_and_the_old_version_is_kept()
    {
        using var t = new TempCard();
        string app = App(t.Dir, "0.1");
        string zip = Path.Combine(t.Dir, "pkg.zip");
        string src = App(Path.Combine(t.Dir, "src"), "0.2");
        ZipFile.CreateFromDirectory(src, zip);
        string staged = AppUpdate.Stage(zip, app);
        AppUpdate.Swap(app, staged);
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Equal("0.1", File.ReadAllText(Path.Combine(app + ".old", "version.txt")));
        Assert.False(Directory.Exists(staged));
    }

    [Fact]
    public void A_swap_that_fails_rolls_back_to_the_old_version()
    {
        using var t = new TempCard();
        string app = App(t.Dir, "0.1");
        string staged = App(Path.Combine(t.Dir, "staged"), "0.2");
        Assert.Throws<IOException>(() => AppUpdate.Swap(app, staged, (from, to) => { if (from == staged) throw new IOException("injected: the new folder is locked"); }));
        Assert.Equal("0.1", File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Equal("menu 0.1", File.ReadAllText(Path.Combine(app, "release", "autoboot.iso")));
        Assert.False(Directory.Exists(app + ".old"));
    }

    /// <summary>The updater script itself (PowerShell, Windows only): the swap, and the rollback when the staged
    /// folder is gone. The relaunched "exe" is a harmless stand-in.</summary>
    [SkippableTheory]
    [InlineData(true)]
    [InlineData(false)]
    public void The_windows_updater_script_swaps_or_rolls_back(bool stagedExists)
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        using var t = new TempCard();
        string app = App(t.Dir, "0.1");
        string staged = Path.Combine(t.Dir, "VibeMenuCardManager.update");
        if (stagedExists) Directory.Move(App(Path.Combine(t.Dir, "s"), "0.2"), staged);
        string script = Path.Combine(t.Dir, "update.ps1");
        WriteUpdater(script, app, staged);
        Assert.Equal(stagedExists ? 0 : 1, RunUpdater(script, t.Dir));
        Assert.Equal(stagedExists ? "0.2" : "0.1", File.ReadAllText(Path.Combine(app, "version.txt")));
    }

    /// <summary>Runs an updater script the way the app starts it, from `cwd`; the exit code.</summary>
    static int RunUpdater(string script, string cwd)
    {
        var p = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("powershell.exe",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]) { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = cwd })!;
        Assert.True(p.WaitForExit(60_000));
        return p.ExitCode;
    }

    // The Beta 5 report (2026-12-18): "Download & install" closed the window and nothing came back. An app started from
    // Explorer has its own folder as the working folder, the updater inherited it, and Windows renames no folder that is a
    // process's working folder: the updater blocked itself.
    [SkippableFact]
    public void The_updater_started_in_the_apps_own_folder_still_swaps_it()
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        using var t = new TempCard();
        string app = App(t.Dir, "0.1"), staged = Path.Combine(t.Dir, "VibeMenuCardManager.update");
        Directory.Move(App(Path.Combine(t.Dir, "s"), "0.2"), staged);
        string script = Path.Combine(t.Dir, "update.ps1");
        WriteUpdater(script, app, staged);
        Assert.Equal(0, RunUpdater(script, app));
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Null(AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt")));
    }

    /// <summary>The stand-in for the app the updater starts again: it notes that it ran, and from where.</summary>
    static string Restarted(string app)
    {
        string exe = Path.Combine(app, "app.cmd");
        File.WriteAllText(exe, "@echo ran> \"%~dp0..\\restarted.txt\"\r\n");
        return exe;
    }

    static void WriteUpdater(string script, string app, string staged, string? exe = null, int[]? waits = null)
    {
        string dir = Path.GetDirectoryName(script)!;
        AppUpdate.WriteScript(script, AppUpdate.Script(windows: true, pid: 0, app, staged, exe ?? Path.Combine(Environment.SystemDirectory, "where.exe"),
                                                       Path.Combine(dir, "update.log"), Path.Combine(dir, "failed.txt"), waits ?? [50, 50]), windows: true);
    }

    static void WaitFor(string file)
    {
        for (int i = 0; i < 100 && !File.Exists(file); i++) Thread.Sleep(100);
        Assert.True(File.Exists(file), file + " was not made: the app was not started again");
    }

    [SkippableTheory]
    [InlineData(true)]      // the first rename: something holds a file in the app's folder
    [InlineData(false)]     // the second: something holds a file in the new version's
    public void A_blocked_rename_starts_the_old_version_again_and_says_why(bool first)
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        using var t = new TempCard();
        string app = App(t.Dir, "0.1"), staged = Path.Combine(t.Dir, "VibeMenuCardManager.update");
        Directory.Move(App(Path.Combine(t.Dir, "s"), "0.2"), staged);
        string script = Path.Combine(t.Dir, "update.ps1"), failed = Path.Combine(t.Dir, "failed.txt");
        WriteUpdater(script, app, staged, Restarted(app));
        using (new FileStream(Path.Combine(first ? app : staged, "version.txt"), FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Equal(1, RunUpdater(script, app));
        Assert.Equal("0.1", File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Equal("menu 0.1", File.ReadAllText(Path.Combine(app, "release", "autoboot.iso")));
        Assert.False(Directory.Exists(app + ".old"));
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        string log = File.ReadAllText(Path.Combine(t.Dir, "update.log"));
        Assert.Contains("not updated", log);
        Assert.Equal(3, log.Split('\n').Count(l => l.Contains(first ? "rename " + app + " to" : "rename " + staged + " to", StringComparison.Ordinal)));   // tried again
        string said = AppUpdate.TakeFailure(failed)!;
        Assert.Contains("still the old version", said);
        Assert.Contains(app, said);
        Assert.Contains("update.log", said);
        Assert.Null(AppUpdate.TakeFailure(failed));                  // said once
    }

    [SkippableFact]
    public void A_folder_let_go_of_while_the_updater_waits_is_updated()
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        using var t = new TempCard();
        string app = App(Path.Combine(t.Dir, "José's [games]"), "0.1"), staged = app + ".update";     // and a folder with an accent, a quote, brackets
        Directory.Move(App(Path.Combine(t.Dir, "s"), "0.2"), staged);
        string script = Path.Combine(t.Dir, "update.ps1"), log = Path.Combine(t.Dir, "update.log");
        WriteUpdater(script, app, staged, waits: [.. Enumerable.Repeat(200, 100)]);
        var hold = new FileStream(Path.Combine(app, "version.txt"), FileMode.Open, FileAccess.Read, FileShare.Read);
        var free = Task.Run(() => { for (int i = 0; i < 300 && !File.Exists(log); i++) Thread.Sleep(50); hold.Dispose(); });
        Assert.Equal(0, RunUpdater(script, t.Dir));
        free.Wait();
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        Assert.Contains("rename", File.ReadAllText(log));
    }

    [SkippableFact]
    public void An_older_backup_that_cannot_be_removed_does_not_end_the_update_silently()
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "the PowerShell updater is the Windows one");
        using var t = new TempCard();
        string app = App(t.Dir, "0.2"), staged = Path.Combine(t.Dir, "VibeMenuCardManager.update"), old = app + ".old";
        Directory.Move(App(Path.Combine(t.Dir, "s"), "0.3"), staged);
        Directory.Move(App(Path.Combine(t.Dir, "o"), "0.1"), old);
        string script = Path.Combine(t.Dir, "update.ps1");
        WriteUpdater(script, app, staged, Restarted(app));
        using (new FileStream(Path.Combine(old, "version.txt"), FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Equal(1, RunUpdater(script, t.Dir));
        Assert.Equal("0.2", File.ReadAllText(Path.Combine(app, "version.txt")));
        WaitFor(Path.Combine(t.Dir, "restarted.txt"));
        Assert.NotNull(AppUpdate.TakeFailure(Path.Combine(t.Dir, "failed.txt")));
    }
}
