// Aether Card Manager, GPL-3.0-or-later.
// Aether Online on this Mac or Linux PC end to end, for real and with no modem, in a temporary folder whose path holds a
// space (as a Mac's Application Support does): the pinned Python downloaded and checked, eaudunord's tunnel, the
// packages, the helper and the runner; the log-in item written and loaded (a launch agent, a systemd user service, or
// with AETHER_E2E_KIND=autostart the autostart entry); the helper answering on 20011; a modem that is not there waited
// for; the tunnel started on a device that is no modem and started again; Stop, Start, then Uninstall leaving nothing.
// It uses the network and this account's launchd or systemd, so it runs only with AETHER_E2E=1, and never on Windows.
using System.Runtime.InteropServices;
using VibeMenuCardManager.Core.Online.Setup;
using Xunit.Abstractions;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class UnixOwnLiveTests(ITestOutputHelper output)
{
    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) { lock (All) All.Add(s); }
    }

    static async Task<bool> Until(Func<bool> ok, int seconds)
    {
        for (int i = 0; i < seconds * 4 && !ok(); i++) await Task.Delay(250);
        return ok();
    }

    static async Task<bool> Until(Func<Task<bool>> ok, int seconds)
    {
        for (int i = 0; i < seconds * 2; i++)
        {
            if (await ok()) return true;
            await Task.Delay(500);
        }
        return await ok();
    }

    [SkippableFact]
    public async Task Install_login_item_stop_start_uninstall_on_this_computer_without_a_modem()
    {
        Skip.IfNot(Environment.GetEnvironmentVariable("AETHER_E2E") == "1", "set AETHER_E2E=1 to run (network; loads a log-in item)");
        Skip.If(OperatingSystem.IsWindows(), "a Mac or Linux only");
        Skip.If(LocalSetup.Listening(SetupChecks.HelperPort), "something already listens on 20011 here");
        var os = LocalSetup.ThisOs;
        var run = new ProcessRunner();
        var pin = StandalonePython.For(os, RuntimeInformation.OSArchitecture);
        var kind = Environment.GetEnvironmentVariable("AETHER_E2E_KIND") == "autostart" ? LoginKind.Autostart : await LoginItem.KindAsync(run, os, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config"));
        output.WriteLine($"{os} {RuntimeInformation.OSArchitecture}: {pin.Target}, log-in item: {LoginItem.Words(kind)}");

        var temp = Path.Combine(Path.GetTempPath(), "aether-e2e-" + Guid.NewGuid().ToString("N")[..8]);
        var root = Path.Combine(temp, "Application Support", "aether-netlink");
        // a launch agent and an autostart entry are loaded from any folder; a systemd user manager reads only its own
        var real = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var config = kind == LoginKind.SystemdUser ? Path.Combine(real, ".config") : Path.Combine(temp, "home", ".config");
        var login = new LoginItem(run, kind, root, Path.Combine(temp, "home"), config);
        Assert.False(File.Exists(login.FilePath), login.FilePath + " is there already");
        string kept = "";
        string Log() => File.Exists(OwnTunnel.LogPath(root)) ? kept = File.ReadAllText(OwnTunnel.LogPath(root)) : "";
        try
        {
            using var setup = new UnixOwnSetup(run, new HttpClient(new RunnerToken()) { Timeout = TimeSpan.FromMinutes(5) }, new SetupKit(), root, os, pin, login, null, () => Task.CompletedTask);
            var steps = new Steps();
            bool ok = await setup.InstallAsync(steps);
            Assert.True(ok, string.Join(" | ", steps.All.Where(s => s.State == StepState.Failed).Select(s => s.Id + ": " + s.Detail)));

            // the pinned Python, run from our folder
            Assert.True(StandalonePython.Installed(root, pin));
            var v = await run.RunAsync(StandalonePython.Exe(root), ["--version"]);
            Assert.Equal("Python " + pin.Version, (v.Output + v.Error).Trim());
            var where = await run.RunAsync(OwnTunnel.VenvPython(root), ["-c", "import sys, serial, requests, stun; print(sys.prefix); print(sys.base_prefix)"]);
            Assert.True(where.Ok, where.Error);
            Assert.Equal([Path.Combine(root, "venv"), Path.Combine(root, "python")], where.Output.Trim().Split('\n').Select(l => l.Trim()));
            var help = await run.RunAsync(OwnTunnel.VenvPython(root), [Path.Combine(OwnTunnel.HelperDir(root), "sbhelper.py"), "--help"]);
            Assert.True(help.Ok && help.Output.Contains("--web-port"), help.Output + help.Error);
            output.WriteLine("python: " + (v.Output + v.Error).Trim() + "; venv imports serial, requests, stun; sbhelper.py --help runs");

            long bytes = new DirectoryInfo(root).EnumerateFiles("*", SearchOption.AllDirectories).Where(f => f.LinkTarget == null).Sum(f => f.Length);
            output.WriteLine($"the folder: {bytes / 1048576.0:0.0} MiB (python, venv, tunnel, helper)");

            // the log-in item is loaded and the helper answers
            Assert.True(File.Exists(login.FilePath));
            output.WriteLine("log-in item: " + login.FilePath);
            if (kind == LoginKind.Launchd)
            {
                var uid = (await run.RunAsync("id", ["-u"])).Output.Trim();
                foreach (var d in new[] { "gui", "user" })
                    output.WriteLine($"launchctl print {d}/{uid}/{LoginItem.Label}: " + ((await run.RunAsync("launchctl", ["print", $"{d}/{uid}/{LoginItem.Label}"])).Ok ? "loaded" : "not there"));
            }
            Assert.True(await Until(() => LocalSetup.Listening(SetupChecks.HelperPort), 90), "the helper did not answer on 20011\n" + Log());
            Assert.True(await login.RunningAsync());
            Assert.True((await setup.StatusAsync()).Running);
            Assert.All((await setup.TestAsync()).Where(c => c.Title != "The matchmaker is reachable"), c => Assert.True(c.Ok, c.Title + ": " + c.Detail));
            Assert.True(await Until(() => Log().Contains("no modem port is chosen"), 20), Log());

            // a modem that is not plugged in is waited for
            File.WriteAllText(Path.Combine(root, "port"), "/dev/ttyAETHER-none\n");
            Assert.True(await Until(() => Log().Contains("waiting for the modem at /dev/ttyAETHER-none"), 20), Log());

            // a device that is no modem: the tunnel starts with dial code 7926 loaded, stops, and is started again
            File.WriteAllText(Path.Combine(root, "port"), "/dev/null\n");
            Assert.True(await Until(() => Log().Contains("[aether] tunnel exited"), 60), Log());
            var log = Log();
            Assert.Contains("[tunnel] ", log);
            Assert.Contains("'7926'", log);
            Assert.DoesNotContain("Successfully installed", log);                 // the tunnel found its packages in the venv
            Assert.True(LocalSetup.Listening(SetupChecks.HelperPort));            // the helper is left running

            // Stop, Start
            await login.StopAsync();
            Assert.True(await Until(() => !LocalSetup.Listening(SetupChecks.HelperPort), 30), "the helper still answers after Stop");
            Assert.False(await login.RunningAsync());
            Assert.Null(await login.StartAsync());
            Assert.True(await Until(() => LocalSetup.Listening(SetupChecks.HelperPort), 90), "the helper did not answer after Start\n" + Log());
            Assert.True(await login.RunningAsync());
            output.WriteLine("stop and start: done");

            // Uninstall
            Log();
            var (gone, text) = await setup.UninstallAsync();
            Assert.True(gone, text);
            Assert.False(Directory.Exists(root));
            Assert.False(File.Exists(login.FilePath));
            Assert.True(await Until(async () => !await login.RunningAsync() && !LocalSetup.Listening(SetupChecks.HelperPort), 30), "something of it still runs");
            var ps = await run.RunAsync("ps", ["-A", "-o", "args="]);
            Assert.DoesNotContain(ps.Output.Split('\n'), l => l.Contains(root, StringComparison.Ordinal));
            output.WriteLine("uninstall: the folder, the log-in item and every process of it are gone");
        }
        finally
        {
            output.WriteLine("---- the log's last lines ----");
            Log();
            foreach (var l in kept.Split('\n').TakeLast(60)) output.WriteLine(l);
            try { await login.UninstallAsync(); } catch (Exception e) when (e is IOException or InvalidOperationException) { }
            if (Directory.Exists(temp)) Directory.Delete(temp, true);
        }
    }
    /// <summary>GitHub's runners share their addresses, and api.github.com allows an address 60 questions an hour
    /// without a name (seen: "403 (rate limit exceeded)" at the tunnel step on all three systems at once). With
    /// AETHER_E2E_GITHUB_TOKEN set, questions to api.github.com alone carry it; a player's set-up sends none.</summary>
    sealed class RunnerToken() : DelegatingHandler(new HttpClientHandler())
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            if (Environment.GetEnvironmentVariable("AETHER_E2E_GITHUB_TOKEN") is { Length: > 0 } t && request.RequestUri?.Host == "api.github.com")
                request.Headers.Authorization = new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", t);
            return base.SendAsync(request, ct);
        }
    }
}
