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
        Assert.True(RunnerToken.OutOfTheEnvironment);                             // before any program is started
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
    // Linux, a real systemd user manager: the kind of log-in item found can differ between two openings of the Card
    // Manager (no session bus over ssh or su). Whatever kind set it up, Stop ends our runner, Uninstall leaves no runner
    // and no item, and a set-up after it runs exactly one runner with one listener on the helper's port.
    [SkippableFact]
    public async Task On_Linux_either_kind_of_item_is_stopped_and_removed_by_the_other_and_a_new_setup_runs_one_runner()
    {
        Skip.IfNot(Environment.GetEnvironmentVariable("AETHER_E2E") == "1", "set AETHER_E2E=1 to run (network; loads a log-in item)");
        Skip.IfNot(OperatingSystem.IsLinux(), "Linux only");
        Skip.If(Environment.GetEnvironmentVariable("AETHER_E2E_KIND") != null, "the run that forces one kind");
        Skip.If(LocalSetup.Listening(SetupChecks.HelperPort), "something already listens on 20011 here");
        Assert.True(RunnerToken.OutOfTheEnvironment);                             // before any program is started
        var os = LocalSetup.ThisOs;
        var run = new ProcessRunner();
        var config = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config");
        Skip.IfNot((await run.RunAsync("systemctl", ["--user", "show-environment"])).Ok, "no systemd user manager answers here");
        var pin = StandalonePython.For(os, RuntimeInformation.OSArchitecture);
        var temp = Path.Combine(Path.GetTempPath(), "aether-e2e-" + Guid.NewGuid().ToString("N")[..8]);
        var root = Path.Combine(temp, "Application Support", "aether-netlink");
        LoginItem Item(LoginKind k) => new(run, k, root, Path.Combine(temp, "home"), config);
        var unit = LoginItem.UnitPath(config);
        var desktop = LoginItem.DesktopPath(config);
        Assert.False(File.Exists(unit) || File.Exists(desktop), "an item is there already");
        var http = new HttpClient(new RunnerToken()) { Timeout = TimeSpan.FromMinutes(5) };

        async Task<int> Runners() => (await run.RunAsync("ps", ["-A", "-o", "args="])).Output.Split('\n').Count(l => l.Contains(root + "/helper/aether_run.py", StringComparison.Ordinal));
        async Task<int> Listeners() => (await run.RunAsync("ss", ["-ltnH"])).Output.Split('\n').Count(l => l.Contains(":" + SetupChecks.HelperPort + " ", StringComparison.Ordinal));
        async Task<bool> StaysAt(int n, string what)
        {
            if (!await Until(async () => await Runners() == n, 20)) { output.WriteLine($"{what}: {await Runners()} runner(s), wanted {n}"); return false; }
            await Task.Delay(8000);                                        // longer than the service's RestartSec=5
            output.WriteLine($"{what}: {await Runners()} runner(s)");
            return await Runners() == n;
        }
        async Task SetUp(LoginKind k, string what)
        {
            var steps = new Steps();
            Assert.True(await new UnixOwnSetup(run, http, new SetupKit(), root, os, pin, Item(k), null, () => Task.CompletedTask).InstallAsync(steps),
                        what + ": " + string.Join(" | ", steps.All.Where(s => s.State == StepState.Failed).Select(s => s.Id + ": " + s.Detail)));
            Assert.True(await Until(() => LocalSetup.Listening(SetupChecks.HelperPort), 90), what + ": the helper did not answer on 20011");
            Assert.True(await StaysAt(1, what), what + ": not exactly one runner");
            Assert.Equal(1, await Listeners());
            foreach (var pid in (await run.RunAsync("pgrep", ["-f", root + "/helper/"])).Output.Split('\n', StringSplitOptions.RemoveEmptyEntries))
            {
                string env;
                try { env = File.ReadAllText($"/proc/{pid.Trim()}/environ"); } catch (IOException) { continue; }   // it ended meanwhile
                Assert.DoesNotContain("AETHER_E2E_GITHUB_TOKEN", env);
            }
        }
        async Task Remove(LoginKind k, string what)
        {
            var (ok, text) = await new UnixOwnSetup(run, http, new SetupKit(), root, os, pin, Item(k), null, () => Task.CompletedTask).UninstallAsync();
            Assert.True(ok, what + ": " + text);
            Assert.True(await StaysAt(0, what), what + ": a runner is left after \"" + text + "\"");
            Assert.False(File.Exists(unit), what + ": the user service's file is left");
            Assert.False(File.Exists(desktop), what + ": the autostart entry is left");
            Assert.False(Directory.Exists(root), what + ": the folder is left");
            Assert.True(await Until(() => !LocalSetup.Listening(SetupChecks.HelperPort), 30), what + ": the helper still answers");
        }

        try
        {
            // what a real systemd answers for a unit it has no file for (the tests' stand-in answers the same)
            foreach (var a in new[] { new[] { "stop" }, ["disable", "--now"], ["is-active"], ["start"] })
            {
                var r = await run.RunAsync("systemctl", ["--user", .. a, LoginItem.UnitName]);
                output.WriteLine($"systemctl --user {string.Join(' ', a)} (no such unit): exit {r.ExitCode}: {(r.Output + r.Error).Trim()}");
            }

            // 1. set up as an autostart entry; the Card Manager opened again where systemd answers finds "a user service"
            await SetUp(LoginKind.Autostart, "set up as an autostart entry");
            Assert.Equal(LoginKind.SystemdUser, await LoginItem.KindAsync(run, os, config));
            var later = Item(LoginKind.SystemdUser);
            Assert.True(await later.RunningAsync());
            await later.StopAsync();
            Assert.True(await StaysAt(0, "Stop, by the other kind, after an autostart set-up"), "Stop left the autostart entry's runner");
            Assert.False(await later.RunningAsync());
            Assert.Null(await later.StartAsync());
            Assert.True(await Until(() => LocalSetup.Listening(SetupChecks.HelperPort), 90), "the helper did not answer after Start");
            Assert.True(await StaysAt(1, "Start, by the other kind"), "not exactly one runner after Start");
            await Remove(LoginKind.SystemdUser, "Uninstall, by the other kind, after an autostart set-up");
            await SetUp(LoginKind.SystemdUser, "set up again, as a user service");
            Assert.True(File.Exists(unit));
            // the user service's own runner is known by its control group (it is the one never ended by hand)
            var own = File.ReadAllText(Path.Combine(root, "run.pid")).Trim();
            var group = File.ReadAllText($"/proc/{own}/cgroup");
            output.WriteLine($"the user service's runner {own}: {group.Trim()}");
            Assert.Contains(LoginItem.UnitName, group);

            // 2. the same starting from the user service, driven by the other kind's item
            var other = Item(LoginKind.Autostart);
            Assert.True(await other.RunningAsync());
            await other.StopAsync();
            Assert.True(await StaysAt(0, "Stop, by the other kind, after a user-service set-up"), "Stop left the user service's runner (or systemd started it again)");
            Assert.Null(await other.StartAsync());
            Assert.True(await Until(() => LocalSetup.Listening(SetupChecks.HelperPort), 90), "the helper did not answer after Start");
            Assert.True(await StaysAt(1, "Start, by the other kind"), "not exactly one runner after Start");
            await Remove(LoginKind.Autostart, "Uninstall, by the other kind, after a user-service set-up");
            await SetUp(LoginKind.Autostart, "set up again, as an autostart entry");
            await Remove(LoginKind.Autostart, "the last Uninstall");
            output.WriteLine("both kinds: stopped, removed and set up again with one runner each time");
        }
        finally
        {
            await run.RunAsync("systemctl", ["--user", "disable", "--now", LoginItem.UnitName]);
            await run.RunAsync("pkill", ["-f", root + "/helper/"]);
            foreach (var f in new[] { unit, desktop }) if (File.Exists(f)) File.Delete(f);
            await run.RunAsync("systemctl", ["--user", "daemon-reload"]);
            if (Directory.Exists(temp)) Directory.Delete(temp, true);
        }
    }

    /// <summary>GitHub's runners share their addresses, and api.github.com allows an address 60 questions an hour
    /// without a name (seen: "403 (rate limit exceeded)" at the tunnel step on all three systems at once). The token in
    /// AETHER_E2E_GITHUB_TOKEN is taken out of the environment the first time it is asked for, before the set-up starts
    /// any program (pip, the runner, the helper and the tunnel never see it), and goes with questions to
    /// api.github.com alone. A player's set-up sends none.</summary>
    sealed class RunnerToken() : DelegatingHandler(new HttpClientHandler())
    {
        const string Name = "AETHER_E2E_GITHUB_TOKEN";
        static readonly string? Token = Take();

        static string? Take()
        {
            var t = Environment.GetEnvironmentVariable(Name);
            Environment.SetEnvironmentVariable(Name, null);
            return t is { Length: > 0 } ? t : null;
        }

        /// <summary>Called before anything is started: true once the environment no longer holds the token.</summary>
        public static bool OutOfTheEnvironment => (Token, Environment.GetEnvironmentVariable(Name)) is (_, null);

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            if (Token != null && request.RequestUri?.Host == "api.github.com")
                request.Headers.Authorization = new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", Token);
            return base.SendAsync(request, ct);
        }
    }
}
