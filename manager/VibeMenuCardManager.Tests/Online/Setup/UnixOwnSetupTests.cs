// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on this Mac or Linux PC, the same one folder as on Windows: its own Python (checked), eaudunord's
// tunnel (checked), the tunnel's settings with dial code 7926, its packages, the helper and the runner, and one log-in
// item in the player's own account. Never the player's Python, never sudo. An earlier install.sh set-up is removed first
// on a Mac; on Linux, where that needs a password, the player is told the one command instead. Fake HTTP and a fake
// process runner (never the network or a real process).
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class UnixOwnSetupTests : IDisposable
{
    readonly string _base = Path.Combine(Path.GetTempPath(), "aether-unix-" + Guid.NewGuid().ToString("N")[..8]);
    string Home => Path.Combine(_base, "home");
    string Root => Path.Combine(Home, "aether-netlink");
    string Config => Path.Combine(Home, ".config");
    public void Dispose() { if (Directory.Exists(_base)) Directory.Delete(_base, true); }

    const string Commit = "0123456789abcdef0123456789abcdef01234567";
    static readonly byte[] Py = StandalonePythonTests.Small();
    static readonly StandalonePython.Pin Pin = StandalonePythonTests.PinFor(Py);

    static string BlobSha(byte[] b) => Convert.ToHexStringLower(SHA1.HashData([.. Encoding.ASCII.GetBytes("blob " + b.Length + "\0"), .. b]));

    static readonly Dictionary<string, byte[]> Tunnel = new()
    {
        ["netlink.py"] = "n"u8.ToArray(), ["tunnel.py"] = "t"u8.ToArray(), ["modemClass.py"] = "m"u8.ToArray(),
        ["dial-tone.wav"] = [1, 2], ["netlink_config.ini"] = "[Metadata]\nversion = 1\n"u8.ToArray(),
    };

    static FakeHttp Net(bool badPython = false) => new(req =>
    {
        var u = req.RequestUri!.AbsoluteUri;
        if (u == Pin.Url) return Ok(badPython ? [9] : Py);
        if (u.EndsWith("/commits/main")) return Ok(Encoding.UTF8.GetBytes($$"""{"sha":"{{Commit}}"}"""));
        if (u.Contains("/git/trees/")) return Ok(Encoding.UTF8.GetBytes($$"""{"tree":[{{string.Join(",", Tunnel.Select(kv => $$"""{"path":"tunnel/{{kv.Key}}","type":"blob","sha":"{{BlobSha(kv.Value)}}"}"""))}}]}"""));
        var name = u.Split('/')[^1];
        return Tunnel.TryGetValue(name, out var b) ? Ok(b) : new HttpResponseMessage(HttpStatusCode.NotFound);
    });

    static HttpResponseMessage Ok(byte[] b) => new(HttpStatusCode.OK) { Content = new ByteArrayContent(b) };

    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) => All.Add(s);
        public List<string> Done => All.Where(s => s.State == StepState.Done).Select(s => s.Id).ToList();
    }

    bool _active;

    /// <summary>Our Python makes the venv (its python appears); systemctl keeps whether the user service runs; bash runs
    /// the earlier install's uninstall.sh.</summary>
    LocalSetupTests.FakeRunner Runner(string? loginFails = null) => new((file, args, _) =>
    {
        if (args.Count > 1 && args[0] == "-m" && args[1] == "venv")
        {
            var vp = OwnTunnel.VenvPython(Root);
            Directory.CreateDirectory(Path.GetDirectoryName(vp)!);
            File.WriteAllText(vp, "");
        }
        if (file == "systemctl")
        {
            if (loginFails != null && args.Contains("enable")) return new(1, "", loginFails);
            if (args.Contains("restart") || args.Contains("start")) _active = true;
            if (args.Contains("stop") || args.Contains("disable")) _active = false;
            if (args.Contains("is-active")) return new(_active ? 0 : 3, "", "");
        }
        if (file == "launchctl" && args[0] == "print") return new(113, "", "Could not find service");
        if (file == "bash" && Directory.Exists(Path.Combine(Home, "aether-sbhelper"))) Directory.Delete(Path.Combine(Home, "aether-sbhelper"), true);
        return new(0, "", "");
    });

    UnixOwnSetup Make(LocalSetupTests.FakeRunner run, FakeHttp http, LocalOs os = LocalOs.Linux, EarlierUnixInstall? earlier = null, Func<Task>? stop = null,
                      Func<int, bool>? listening = null, Func<string?>? modem = null) =>
        new(run, new HttpClient(http), new SetupKit(r => Encoding.UTF8.GetBytes("kit:" + r)), Root, os, Pin,
            new LoginItem(run, os == LocalOs.Mac ? LoginKind.Launchd : LoginKind.SystemdUser, Root, Home, Config), earlier, stop ?? (() => Task.CompletedTask),
            listening ?? (_ => false), (_, _) => Task.FromResult(true), link: (p, t) => File.WriteAllText(p, "link:" + t), modemProblem: modem);

    [Fact]
    public async Task The_preview_says_what_goes_into_the_one_folder_and_that_nothing_needs_a_password()
    {
        var plan = await Make(Runner(), Net()).PreviewAsync();
        Assert.Null(plan.Refused);
        Assert.Equal(
        [
            $"Download Python 3.12.10 (checked) into {Path.Combine(Root, "python")}.",
            $"Download eaudunord's NetLink tunnel (the latest, checked) into {Path.Combine(Root, "tunnel")}.",
            "Add dial code 7926 to the tunnel's own settings (settings already there are kept).",
            "Install the tunnel's packages (pyserial, requests, pystun3) into its own Python.",
            $"Copy the Aether Online helper into {Path.Combine(Root, "helper")}.",
            "Start it when you log in (a user service), and start it now.",
            "Nothing else on this Linux PC changes: no change to any Python or NetLink tunnel of your own, and your password is never asked for. You can stop and start it from the Card Manager.",
        ], plan.Steps);
        var mac = await Make(Runner(), Net(), LocalOs.Mac).PreviewAsync();
        Assert.Contains("Start it when you log in (a launch agent), and start it now.", mac.Steps);
        Assert.StartsWith("Nothing else on this Mac changes", mac.Steps[^1]);
    }

    [Fact]
    public async Task Install_puts_everything_in_one_folder_and_one_login_item_without_sudo_or_the_players_Python()
    {
        var run = Runner();
        var steps = new Steps();
        Assert.True(await Make(run, Net()).InstallAsync(steps));
        Assert.Equal(["python", "tunnel", "config", "packages", "helper", "login"], steps.Done);
        Assert.True(File.Exists(StandalonePython.Exe(Root)));
        Assert.True(File.Exists(Path.Combine(Root, "tunnel", "tunnel.py")));
        Assert.Contains("[server:7926]", File.ReadAllText(Path.Combine(Root, "tunnel", "netlink_config.ini")));
        Assert.Equal("kit:kit/service/aether_service.py", File.ReadAllText(Path.Combine(Root, "helper", "aether_service.py")));
        Assert.Equal("kit:kit/service/aether_run.py", File.ReadAllText(Path.Combine(Root, "helper", "aether_run.py")));
        Assert.Equal("kit:kit/sbhelper/sbhelper.py", File.ReadAllText(Path.Combine(Root, "helper", "sbhelper.py")));
        Assert.True(File.Exists(Path.Combine(Root, "helper", "themes", "aether.json")));
        Assert.Equal(LoginItem.Unit(Root), File.ReadAllText(LoginItem.UnitPath(Config)));
        Assert.True(_active);

        Assert.Equal(StandalonePython.Exe(Root), run.Ran[0].File);                       // our Python makes the venv
        var pip = run.Ran.Single(r => r.Args.Contains("pip"));
        Assert.Equal(OwnTunnel.VenvPython(Root), pip.File);
        Assert.Contains("--no-cache-dir", pip.Args);                                    // nothing left in the player's caches
        Assert.All(run.Ran, r => Assert.True(r.File == "systemctl" || r.File.StartsWith(Root, StringComparison.Ordinal), r.File));
        Assert.All(run.Ran.Where(r => r.File == "systemctl"), r => Assert.Equal("--user", r.Args[0]));
        Assert.DoesNotContain(run.Ran, r => r.File == "sudo" || r.Args.Contains("sudo"));
    }

    [Fact]
    public async Task What_was_running_is_stopped_before_its_files_are_replaced()
    {
        var http = Net();
        int askedAtStop = -1;
        Assert.True(await Make(Runner(), http, stop: () => { askedAtStop = http.Asked.Count; return Task.CompletedTask; }).InstallAsync(new Steps()));
        Assert.Equal(0, askedAtStop);
    }

    [Fact]
    public async Task A_Python_that_did_not_arrive_whole_stops_the_setup_before_anything_runs()
    {
        var run = Runner();
        var steps = new Steps();
        Assert.False(await Make(run, Net(badPython: true)).InstallAsync(steps));
        var failed = Assert.Single(steps.All, s => s.State == StepState.Failed);
        Assert.Equal("python", failed.Id);
        Assert.Contains("did not arrive whole", failed.Detail);
        Assert.Empty(run.Ran);                                                          // never executed unverified
        Assert.False(Directory.Exists(Path.Combine(Root, "python")));
        Assert.False(File.Exists(LoginItem.UnitPath(Config)));
    }

    [Fact]
    public async Task A_login_item_the_computer_refuses_fails_its_step_in_plain_words()
    {
        var steps = new Steps();
        Assert.False(await Make(Runner(loginFails: "Failed to enable unit: Access denied"), Net()).InstallAsync(steps));
        var failed = Assert.Single(steps.All, s => s.State == StepState.Failed);
        Assert.Equal(("login", "This computer would not start Aether Online at log-in. Nothing was left behind."), (failed.Id, failed.Detail));
        Assert.False(File.Exists(LoginItem.UnitPath(Config)));
    }

    [Fact]
    public async Task Installing_again_keeps_the_players_settings_and_the_helpers_own_files()
    {
        Assert.True(await Make(Runner(), Net()).InstallAsync(new Steps()));
        string helper = Path.Combine(Root, "helper"), ini = Path.Combine(Root, "tunnel", "netlink_config.ini");
        var mine = File.ReadAllText(ini) + "\n[server:5551234]\nname = my own\nhost = 10.0.0.2\nport = 9\n";
        File.WriteAllText(ini, mine);
        File.WriteAllText(Path.Combine(helper, "sbhelper_state.json"), "{\"room\": 3}\n");
        File.WriteAllText(Path.Combine(Root, "port"), "/dev/ttyACM0\n");
        Assert.True(await Make(Runner(), Net()).InstallAsync(new Steps()));
        Assert.Equal(mine, File.ReadAllText(ini));
        Assert.Equal("{\"room\": 3}\n", File.ReadAllText(Path.Combine(helper, "sbhelper_state.json")));
        Assert.Equal("/dev/ttyACM0\n", File.ReadAllText(Path.Combine(Root, "port")));
    }

    // ---- an earlier install.sh set-up ----

    [Fact]
    public void An_earlier_install_is_found_by_its_folder_its_service_or_its_launch_agent()
    {
        string units = Path.Combine(_base, "etc-systemd");
        Assert.Null(EarlierUnixInstall.Find(LocalOs.Linux, [Home], units));
        Directory.CreateDirectory(units);
        File.WriteAllText(Path.Combine(units, "aether-sbhelper.service"), "");
        Assert.Equal(new EarlierUnixInstall(Home, NeedsPassword: true), EarlierUnixInstall.Find(LocalOs.Linux, [Home], units));
        Assert.Null(EarlierUnixInstall.Find(LocalOs.Mac, [Home], units));

        string other = Path.Combine(_base, "chosen");
        Directory.CreateDirectory(Path.Combine(other, "aether-sbhelper"));
        Assert.Equal(new EarlierUnixInstall(other, NeedsPassword: true), EarlierUnixInstall.Find(LocalOs.Linux, [Home, other], Path.Combine(_base, "none")));
        Assert.Equal(new EarlierUnixInstall(other, NeedsPassword: false), EarlierUnixInstall.Find(LocalOs.Mac, [other], units));

        Directory.CreateDirectory(Path.Combine(Home, "Library", "LaunchAgents"));
        File.WriteAllText(Path.Combine(Home, "Library", "LaunchAgents", "net.aether.sbhelper.plist"), "");
        Assert.Equal(new EarlierUnixInstall(Home, NeedsPassword: false), EarlierUnixInstall.Find(LocalOs.Mac, [Home], units));
    }

    [Fact]
    public async Task On_a_Mac_an_earlier_install_is_removed_with_its_own_uninstall_script_and_our_Python()
    {
        Directory.CreateDirectory(Path.Combine(Home, "aether-sbhelper"));
        var run = Runner();
        var steps = new Steps();
        var setup = Make(run, Net(), LocalOs.Mac, new EarlierUnixInstall(Home, false));
        Assert.Contains("Remove the earlier Aether helper (its launch agent and " + Path.Combine(Home, "aether-sbhelper") + "; a NetLink settings file it changed gets its own settings back).", (await setup.PreviewAsync()).Steps);
        Assert.True(await setup.InstallAsync(steps));
        Assert.Equal(["python", "earlier", "tunnel", "config", "packages", "helper", "login"], steps.Done);
        var sh = Assert.Single(run.Ran, r => r.File == "bash");
        Assert.EndsWith("uninstall.sh", sh.Args[0]);
        Assert.Equal(StandalonePython.Exe(Root), sh.Env["AETHER_PYTHON"]);
        Assert.Equal(Home, sh.Env["AETHER_HOME"]);
        Assert.False(Directory.Exists(Path.Combine(Home, "aether-sbhelper")));
        Assert.DoesNotContain(run.Ran, r => r.File == "sudo");
    }

    [Fact]
    public async Task On_Linux_an_earlier_system_service_is_never_removed_for_the_player_who_is_told_the_one_command()
    {
        Directory.CreateDirectory(Path.Combine(Home, "aether-sbhelper"));
        var run = Runner();
        var setup = Make(run, Net(), LocalOs.Linux, new EarlierUnixInstall(Home, true));
        var plan = await setup.PreviewAsync();
        string script = Path.Combine(Root, "earlier", "uninstall.sh");
        Assert.Equal("An earlier Aether helper runs on this computer as a system service. Removing it needs your password, which the Card Manager never asks for. " +
                     "Run this once in a terminal, then click Preview again:\n\n" +
                     $"sudo env AETHER_HOME=\"{Home}\" bash \"{script}\"", plan.Refused);
        Assert.Equal("kit:kit/service/uninstall.sh", File.ReadAllText(script));
        var steps = new Steps();
        Assert.False(await setup.InstallAsync(steps));                                  // and Install does not go round it
        Assert.Equal("earlier", Assert.Single(steps.All, s => s.State == StepState.Failed).Id);
        Assert.Empty(run.Ran);
        Assert.True(Directory.Exists(Path.Combine(Home, "aether-sbhelper")));
    }

    // ---- afterwards ----

    [Fact]
    public async Task Status_test_and_uninstall()
    {
        bool up = false, stopped = false;
        var run = Runner();
        string? modem = null;
        var s = Make(run, Net(), stop: () => { stopped = true; return Task.CompletedTask; }, listening: _ => up, modem: () => modem);
        Assert.Equal("this Linux PC", s.Name);
        Assert.False((await s.StatusAsync()).Installed);
        Assert.True(await s.InstallAsync(new Steps()));
        up = true;
        var st = await s.StatusAsync();
        Assert.True(st.Installed && st.Running);
        Assert.Equal("ready", st.Badge);

        var checks = await s.TestAsync();
        Assert.All(checks, c => Assert.True(c.Ok, c.Title));
        Assert.Equal(["Aether Online is installed", "It starts when you log in", "The helper is running", "The matchmaker is reachable"], checks.Select(c => c.Title).Take(4));

        modem = "This account may not use the modem at /dev/ttyACM0 yet.";
        var denied = (await s.TestAsync()).Single(c => c.Title == "This account may use the modem");
        Assert.False(denied.Ok);
        Assert.Equal("This account may not use the modem at /dev/ttyACM0 yet.", denied.Detail);

        stopped = false;
        var (ok, text) = await s.UninstallAsync();
        Assert.True(ok, text);
        Assert.True(stopped);
        Assert.Equal($"Removed {Root} and the log-in item.", text);
        Assert.False(Directory.Exists(Root));
        Assert.False(File.Exists(LoginItem.UnitPath(Config)));
        Assert.False(_active);
        Assert.DoesNotContain(run.Ran, r => r.File == "sudo");
    }

    [Fact]
    public async Task Uninstall_says_it_still_runs_and_removes_nothing_when_the_log_in_item_will_not_let_go()
    {
        // a Mac whose launchd keeps listing the agent whatever it is asked
        var run = new LocalSetupTests.FakeRunner((file, args, _) => new(file == "launchctl" && args[0] == "bootout" ? 5 : 0, file == "id" ? "501" : "", ""));
        var item = new LoginItem(run, LoginKind.Launchd, Root, Home, Config, settle: TimeSpan.FromMilliseconds(1));
        Directory.CreateDirectory(Path.Combine(Root, "helper"));
        File.WriteAllText(Path.Combine(Root, "port"), "/dev/cu.usbmodem1\n");
        Directory.CreateDirectory(Path.GetDirectoryName(item.FilePath)!);
        File.WriteAllText(item.FilePath, "x");
        var s = new UnixOwnSetup(run, new HttpClient(Net()), new SetupKit(r => Encoding.UTF8.GetBytes("kit:" + r)), Root, LocalOs.Mac, Pin, item, null, () => Task.CompletedTask,
                                 _ => true, (_, _) => Task.FromResult(true));
        var (ok, text) = await s.UninstallAsync();
        Assert.False(ok);
        Assert.Equal("Aether Online is still running and could not be stopped from here. Log out and back in, then try again. Nothing was removed.", text);
        Assert.True(File.Exists(Path.Combine(Root, "port")));
        Assert.True(File.Exists(item.FilePath));
    }
}
