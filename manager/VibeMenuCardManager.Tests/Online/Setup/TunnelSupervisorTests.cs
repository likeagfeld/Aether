// Aether Card Manager, GPL-3.0-or-later.
// The own tunnel's supervisor with fake child processes (never a real one): Start runs the helper then the tunnel,
// their lines go to the ring and the log file, a child that exits is restarted once, a second exit stops both, and
// Stop ends both. Also the commands it runs.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class TunnelSupervisorTests : IDisposable
{
    readonly string _dir = Path.Combine(Path.GetTempPath(), "aether-sup-test-" + Guid.NewGuid().ToString("N")[..8]);
    public void Dispose() { if (Directory.Exists(_dir)) Directory.Delete(_dir, true); }
    string Log => Path.Combine(_dir, "logs", "aether-netlink.log");

    sealed class FakeChild(ChildSpec spec, Action<string> line) : IChild
    {
        public readonly ChildSpec Spec = spec;
        readonly TaskCompletionSource<int> _exit = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public bool Killed;
        public Task<int> Exited => _exit.Task;
        public void Say(string s) => line(s);
        public void Exit(int code) => _exit.TrySetResult(code);
        public void Kill() { Killed = true; _exit.TrySetResult(-1); }
        public void Dispose() { }
    }

    sealed class FakeLauncher : IChildLauncher
    {
        public readonly List<FakeChild> Started = [];
        public IChild Start(ChildSpec spec, Action<string> line)
        {
            var c = new FakeChild(spec, line);
            lock (Started) Started.Add(c);
            return c;
        }
        public FakeChild Last(string name) { lock (Started) return Started.Last(c => c.Spec.Name == name); }
        public int Count { get { lock (Started) return Started.Count; } }
    }

    static readonly ChildSpec[] Specs =
    [
        new("helper", "python", ["-u", "aether_service.py"], "h"),
        new("tunnel", "python", ["-u", "tunnel.py"], "t"),
    ];

    static async Task Until(Func<bool> ok)
    {
        for (int i = 0; i < 200 && !ok(); i++) await Task.Delay(10);
        Assert.True(ok());
    }

    // The supervisor says it no longer runs, then writes its last line to the log: a test that ends on the first alone
    // deletes the log's folder while that line is written ("aether-netlink.log ... is being used by another process").
    static Task Stopped(TunnelSupervisor s) => Until(() => !s.Running && s.Lines().LastOrDefault() == "[aether] stopped");

    [Fact]
    public async Task Start_runs_the_helper_then_the_tunnel_and_their_lines_are_kept()
    {
        var l = new FakeLauncher();
        var s = new TunnelSupervisor(l, Specs, Log);
        var seen = new List<string>();
        s.Line += x => { lock (seen) seen.Add(x); };
        s.Start();
        Assert.True(s.Running);
        Assert.Equal(["helper", "tunnel"], l.Started.Select(c => c.Spec.Name));
        l.Last("tunnel").Say("Modem found at COM3");
        l.Last("helper").Say("listening on 20011");
        Assert.Contains("[tunnel] Modem found at COM3", s.Lines());
        Assert.Contains("[helper] listening on 20011", s.Lines());
        lock (seen) Assert.Contains("[tunnel] Modem found at COM3", seen);
        Assert.Contains("[tunnel] Modem found at COM3", File.ReadAllText(Log));
        await s.StopAsync();
    }

    [Fact]
    public async Task Stop_ends_both()
    {
        var l = new FakeLauncher();
        var s = new TunnelSupervisor(l, Specs, Log);
        s.Start();
        await s.StopAsync();
        Assert.All(l.Started, c => Assert.True(c.Killed));
        Assert.False(s.Running);
        Assert.Equal(2, l.Count); // no restart after a Stop
    }

    [Fact]
    public async Task A_child_that_exits_is_restarted_once_then_both_stop()
    {
        var l = new FakeLauncher();
        var s = new TunnelSupervisor(l, Specs, Log);
        s.Start();
        l.Last("tunnel").Exit(1);
        await Until(() => l.Count == 3);
        Assert.Equal("tunnel", l.Started[2].Spec.Name);
        Assert.True(s.Running);
        l.Last("tunnel").Exit(1);
        await Stopped(s);
        Assert.Equal(3, l.Count);
        Assert.True(l.Started[0].Killed); // the helper is stopped too
        Assert.NotNull(s.Failure);
        Assert.Contains("tunnel", s.Failure);
        Assert.Contains(s.Lines(), x => x.Contains("restarting", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void The_ring_keeps_the_last_lines_and_the_log_rotates()
    {
        var l = new FakeLauncher();
        var s = new TunnelSupervisor(l, Specs, Log, ringLines: 3, rotateBytes: 200);
        s.Start();
        for (int i = 0; i < 20; i++) l.Last("tunnel").Say("line " + i + new string('x', 20));
        Assert.Equal(3, s.Lines().Count);
        Assert.StartsWith("[tunnel] line 19", s.Lines()[^1]);
        Assert.True(File.Exists(Log + ".1"));
        Assert.True(new FileInfo(Log).Length <= 200 + 64);
    }

    [Fact]
    public void The_tunnel_runs_from_its_folder_on_the_chosen_port_without_updating_itself()
    {
        var spec = OwnTunnel.TunnelSpec(@"C:\py\python.exe", @"C:\r", "COM3");
        Assert.Equal(@"C:\py\python.exe", spec.File);
        Assert.Equal(Path.Combine(@"C:\r", "tunnel"), spec.WorkDir);
        Assert.Equal(["-u", "tunnel.py", "--com", "COM3", "--noupdate"], spec.Args);
    }

    [Fact]
    public void The_helper_runs_as_install_ps1_ran_it_and_comes_first()
    {
        var h = OwnTunnel.HelperSpec(@"C:\py\python.exe", @"C:\h");
        Assert.Equal(["-u", Path.Combine(@"C:\h", "aether_service.py"), "run", "--", "--host", "127.0.0.1", "--port", "20011", "--udp-port", "20011",
                      "--room", "-1", "--web-port", "7926", "--web-host", "auto", "--keep-line", "60"], h.Args);
        Assert.Equal(@"C:\h", h.WorkDir);
        Assert.NotNull(h.Ready);                                            // the tunnel waits for it to answer
        Assert.Equal(["helper", "tunnel"], OwnTunnel.StartSpecs(@"C:\r", "COM3").Select(x => x.Name));
    }

    [Fact]
    public async Task Uninstall_stops_both_and_deletes_the_folder()
    {
        var root = Path.Combine(_dir, "aether-netlink");
        Directory.CreateDirectory(Path.Combine(root, "tunnel"));
        File.WriteAllText(Path.Combine(root, "tunnel", "netlink.py"), "x");
        var l = new FakeLauncher();
        var s = new TunnelSupervisor(l, Specs, Path.Combine(_dir, "elsewhere.log"));
        s.Start();
        await OwnTunnel.UninstallAsync(s, root);
        Assert.All(l.Started, c => Assert.True(c.Killed));
        Assert.False(Directory.Exists(root));
    }

    [Fact]
    public async Task Uninstall_never_deletes_a_folder_that_is_not_ours()
    {
        var other = Path.Combine(_dir, "netlink");
        Directory.CreateDirectory(other);
        await Assert.ThrowsAsync<InvalidOperationException>(() => OwnTunnel.UninstallAsync(null, other));
        Assert.True(Directory.Exists(other));
    }

    [Fact]
    public async Task The_tunnel_starts_only_once_the_helper_answers_and_a_helper_that_never_does_stops_both()
    {
        var l = new FakeLauncher();
        var answered = new TaskCompletionSource<bool>();
        var specs = new[] { Specs[0] with { Ready = _ => answered.Task }, Specs[1] };
        var s = new TunnelSupervisor(l, specs, Log);
        var start = s.StartAsync();
        Assert.Equal(["helper"], l.Started.Select(c => c.Spec.Name));      // the tunnel waits
        answered.SetResult(true);
        Assert.True(await start);
        Assert.Equal(["helper", "tunnel"], l.Started.Select(c => c.Spec.Name));
        Assert.Equal(["helper", "tunnel"], s.Names);
        await s.StopAsync();

        var l2 = new FakeLauncher();
        var s2 = new TunnelSupervisor(l2, [Specs[0] with { Ready = _ => Task.FromResult(false) }, Specs[1]], Log);
        Assert.False(await s2.StartAsync());
        Assert.False(s2.Running);
        Assert.Equal(["helper"], l2.Started.Select(c => c.Spec.Name));      // never a tunnel without its helper
        Assert.True(l2.Started[0].Killed);
        Assert.Contains("helper", s2.Failure);
    }

    sealed class FailingLauncher(string bad) : IChildLauncher
    {
        public readonly FakeLauncher Inner = new();
        public IChild Start(ChildSpec spec, Action<string> line) =>
            spec.Name == bad ? throw new System.ComponentModel.Win32Exception("not found") : Inner.Start(spec, line);
    }

    [Fact]
    public async Task One_that_fails_to_start_stops_the_other()
    {
        var l = new FailingLauncher("tunnel");
        var s = new TunnelSupervisor(l, Specs, Log);
        Assert.False(await s.StartAsync());
        Assert.False(s.Running);
        Assert.True(l.Inner.Started.Single().Killed);                       // the helper is not left running alone
        Assert.Contains("tunnel", s.Failure);
    }

    [Fact]
    public async Task The_helper_exiting_for_good_stops_the_tunnel_too()
    {
        var l = new FakeLauncher();
        var s = new TunnelSupervisor(l, Specs, Log);
        await s.StartAsync();
        l.Last("helper").Exit(1);
        await Until(() => l.Count == 3);
        l.Last("helper").Exit(1);
        await Stopped(s);
        Assert.True(l.Last("tunnel").Killed);
        Assert.Contains("helper", s.Failure);
    }

    [Fact]
    public async Task A_childs_Before_runs_before_each_launch_and_its_note_is_logged()
    {
        var l = new FakeLauncher();
        int ran = 0;
        var specs = new[] { Specs[0], Specs[1] with { Before = () => { ran++; return "dial code 7926 put back in netlink_config.ini"; } } };
        var s = new TunnelSupervisor(l, specs, Log);
        Assert.True(await s.StartAsync());
        Assert.Equal(1, ran);
        var lines = s.Lines().ToList();
        int note = lines.IndexOf("[aether] dial code 7926 put back in netlink_config.ini");
        Assert.True(note >= 0);
        l.Last("tunnel").Exit(1);                                                    // the restart checks again
        await Until(() => l.Count == 3);
        Assert.Equal(2, ran);
        await s.StopAsync();
    }

    // ---- the helper service's tunnel update (aether_service.py TunnelUpdater): AETHER_PENDING in, AETHER_FAILED out ----

    string Pending => Path.Combine(_dir, "AETHER_PENDING");
    string Failed => Path.Combine(_dir, "AETHER_FAILED");

    ChildSpec[] Marked() => [Specs[0], Specs[1] with { TrialMarker = Pending, FailedMarker = Failed }];

    void Update() { Directory.CreateDirectory(_dir); File.WriteAllText(Pending, "commit\n"); }

    TunnelSupervisor New(FakeLauncher l, TimeSpan? failWait = null) =>
        new(l, Marked(), Log, pollEvery: TimeSpan.FromMilliseconds(10), trialWindow: TimeSpan.FromMinutes(1), failWait: failWait ?? TimeSpan.FromMinutes(1));

    [Fact]
    public async Task An_update_while_the_tunnel_runs_never_restarts_it()
    {
        // a classic NetLink call through the tunnel to another dial code is invisible to the helper's busy()
        var l = new FakeLauncher();
        var s = New(l);
        Assert.True(await s.StartAsync());
        var running = l.Last("tunnel");
        Update();
        await Task.Delay(200);                                                       // many poll periods
        Assert.Equal(2, l.Count);
        Assert.False(running.Killed);
        Assert.True(File.Exists(Pending));                                           // left for the next start
        await s.StopAsync();
    }

    [Fact]
    public async Task The_next_start_runs_the_new_files_on_trial_and_a_later_exit_is_counted_as_usual()
    {
        var l = new FakeLauncher();
        Update();
        var s = New(l);
        Assert.True(await s.StartAsync());
        Assert.False(File.Exists(Pending));                                          // taken by this start
        Assert.Contains(s.Lines(), x => x.Contains("updated files", StringComparison.Ordinal));
        await s.StopAsync();

        var l2 = new FakeLauncher();
        Update();
        var s2 = new TunnelSupervisor(l2, Marked(), Log, trialWindow: TimeSpan.Zero);  // up past its trial
        Assert.True(await s2.StartAsync());
        l2.Last("tunnel").Exit(1);                                                   // an ordinary exit: restarted once
        await Until(() => l2.Count == 3);
        Assert.False(File.Exists(Failed));
        Assert.True(s2.Running);
        await s2.StopAsync();
    }

    [Fact]
    public async Task A_start_on_new_files_that_does_not_come_up_waits_for_the_rollback_then_starts_again()
    {
        var l = new FakeLauncher();
        Update();
        var s = New(l);
        Assert.True(await s.StartAsync());
        l.Last("tunnel").Exit(1);                                                    // the new tunnel stops at once
        await Until(() => File.Exists(Failed));
        Assert.Contains("exit 1", File.ReadAllText(Failed));
        await Task.Delay(100);
        Assert.True(s.Running);                                                      // nothing stopped, the bad files not run again
        Assert.Equal(2, l.Count);
        File.Delete(Failed);                                                         // the service put the previous files back
        await Until(() => l.Count == 3);
        Assert.Equal("tunnel", l.Started[2].Spec.Name);
        Assert.True(s.Running);
        l.Last("tunnel").Exit(1);                                                    // the rolled-back one keeps its one restart
        await Until(() => l.Count == 4);
        Assert.True(s.Running);
        await s.StopAsync();
    }

    [Fact]
    public async Task No_rollback_after_a_failed_update_stops_both_and_says_why()
    {
        var l = new FakeLauncher();
        Update();
        var s = New(l, failWait: TimeSpan.FromMilliseconds(50));
        Assert.True(await s.StartAsync());
        l.Last("tunnel").Exit(1);
        await Stopped(s);
        Assert.True(l.Started[0].Killed);
        Assert.Contains("tunnel", s.Failure);
    }

    [Fact]
    public void The_tunnel_and_the_helper_service_use_the_same_files()
    {
        var spec = OwnTunnel.TunnelSpec(@"C:\py\python.exe", @"C:\r", "COM3");
        Assert.Equal(Path.Combine(@"C:\r", "tunnel", "AETHER_PENDING"), spec.TrialMarker);
        Assert.Equal(Path.Combine(@"C:\r", "tunnel", "AETHER_FAILED"), spec.FailedMarker);
        var svc = System.Text.Encoding.UTF8.GetString(SetupKit.Embedded(SetupKit.PcFiles["aether_service.py"]));
        Assert.Contains("TUNNEL_PENDING = \"" + OwnTunnel.PendingFile + "\"", svc);
        Assert.Contains("TUNNEL_FAILED = \"" + OwnTunnel.FailedFile + "\"", svc);
        Assert.Contains("TUNNEL_REFUSED = \"" + OwnTunnel.RefusedFile + "\"", svc);
        Assert.Contains("TUNNEL_COMMIT = \"" + OwnTunnel.CommitFile + "\"", svc);
        Assert.Contains("TUNNEL_FILES = (" + string.Join(", ", OwnTunnel.FileNames.Select(n => "\"" + n + "\"")) + ")", svc);
        Assert.DoesNotContain("AETHER_RESTART", svc);
    }

    [Fact]
    public void Every_Start_of_the_tunnel_checks_the_dial_code_in_the_current_file()
    {
        var root = Path.Combine(_dir, "aether-netlink");
        Directory.CreateDirectory(Path.Combine(root, "tunnel"));
        File.WriteAllText(Path.Combine(root, "tunnel", "netlink_config.ini"), "[server:199401]\nhost = h\nport = 1\n");
        var tunnel = OwnTunnel.StartSpecs(root, "COM3")[1];
        Assert.Equal("dial code 7926 put back in netlink_config.ini", tunnel.Before!());
        Assert.Null(tunnel.Before!());                                                // right now: nothing to say, nothing written
        Assert.Contains("[server:7926]", File.ReadAllText(Path.Combine(root, "tunnel", "netlink_config.ini")));
    }
}
