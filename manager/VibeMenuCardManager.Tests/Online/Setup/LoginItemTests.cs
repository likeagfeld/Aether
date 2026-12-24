// Aether Card Manager, GPL-3.0-or-later.
// What starts Aether Online when the player logs in on a Mac or on Linux: a launch agent (~/Library/LaunchAgents), a
// systemd user service, or, where there is no systemd user manager, an autostart entry. The three files word for word
// (a folder with a space in it included), where they go, and the commands that load, stop and remove them: all in the
// player's own account, never sudo. A fake process runner (never a real launchctl or systemctl).
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class LoginItemTests : IDisposable
{
    readonly string _home = Path.Combine(Path.GetTempPath(), "aether-login-" + Guid.NewGuid().ToString("N")[..8]);
    public void Dispose() { if (Directory.Exists(_home)) Directory.Delete(_home, true); }

    const string MacRoot = "/Users/sam/Library/Application Support/aether-netlink";
    const string LinuxRoot = "/home/sam/.local/share/aether-netlink";

    [Fact]
    public void It_runs_our_runner_with_our_own_python_from_our_folder()
    {
        Assert.Equal([MacRoot + "/venv/bin/python", "-u", MacRoot + "/helper/aether_run.py", "--root", MacRoot], LoginItem.Command(MacRoot));
    }

    [Fact]
    public void The_launch_agent_word_for_word()
    {
        Assert.Equal("""
            <?xml version="1.0" encoding="UTF-8"?>
            <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
            <plist version="1.0">
            <dict>
              <key>Label</key><string>net.aether.online</string>
              <key>ProgramArguments</key>
              <array>
                <string>/Users/sam/Library/Application Support/aether-netlink/venv/bin/python</string>
                <string>-u</string>
                <string>/Users/sam/Library/Application Support/aether-netlink/helper/aether_run.py</string>
                <string>--root</string>
                <string>/Users/sam/Library/Application Support/aether-netlink</string>
              </array>
              <key>WorkingDirectory</key><string>/Users/sam/Library/Application Support/aether-netlink</string>
              <key>RunAtLoad</key><true/>
              <key>KeepAlive</key><true/>
              <key>ProcessType</key><string>Interactive</string>
              <key>StandardOutPath</key><string>/Users/sam/Library/Application Support/aether-netlink/logs/login-item.log</string>
              <key>StandardErrorPath</key><string>/Users/sam/Library/Application Support/aether-netlink/logs/login-item.log</string>
            </dict>
            </plist>

            """.Replace("\r\n", "\n"), LoginItem.Plist(MacRoot));
    }

    [Fact]
    public void A_folder_name_with_xml_in_it_is_escaped_in_the_launch_agent()
    {
        Assert.Contains("<string>/Users/a&amp;b &lt;c&gt;/aether-netlink</string>", LoginItem.Plist("/Users/a&b <c>/aether-netlink"));
    }

    [Fact]
    public void The_user_service_word_for_word()
    {
        Assert.Equal("""
            [Unit]
            Description=Aether Online (the helper and the NetLink tunnel)

            [Service]
            ExecStart="/home/sam/.local/share/aether-netlink/venv/bin/python" "-u" "/home/sam/.local/share/aether-netlink/helper/aether_run.py" "--root" "/home/sam/.local/share/aether-netlink"
            Restart=always
            RestartSec=5

            [Install]
            WantedBy=default.target

            """.Replace("\r\n", "\n"), LoginItem.Unit(LinuxRoot));
    }

    [Fact]
    public void A_folder_with_a_space_a_percent_or_a_dollar_stays_one_word_in_the_user_service()
    {
        Assert.Contains("\"--root\" \"/home/a b/50%/$x/aether-netlink\"".Replace("%", "%%").Replace("$", "$$"), LoginItem.Unit("/home/a b/50%/$x/aether-netlink"));
    }

    [Fact]
    public void The_autostart_entry_word_for_word()
    {
        Assert.Equal("""
            [Desktop Entry]
            Type=Application
            Name=Aether Online
            Comment=The Aether Online helper and the NetLink tunnel
            Exec="/home/sam/.local/share/aether-netlink/venv/bin/python" "-u" "/home/sam/.local/share/aether-netlink/helper/aether_run.py" "--root" "/home/sam/.local/share/aether-netlink"
            Terminal=false
            NoDisplay=true

            """.Replace("\r\n", "\n"), LoginItem.Desktop(LinuxRoot));
        Assert.Contains("\"--root\" \"/home/a b/50%%/\\\\$x/aether-netlink\"", LoginItem.Desktop("/home/a b/50%/$x/aether-netlink"));
    }

    [Fact]
    public void Where_each_file_goes()
    {
        Assert.Equal(Path.Combine("/Users/sam", "Library", "LaunchAgents", "net.aether.online.plist"), LoginItem.PlistPath("/Users/sam"));
        Assert.Equal(Path.Combine("/home/sam/.config", "systemd", "user", "aether-online.service"), LoginItem.UnitPath("/home/sam/.config"));
        Assert.Equal(Path.Combine("/home/sam/.config", "autostart", "aether-online.desktop"), LoginItem.DesktopPath("/home/sam/.config"));
    }

    // ---- loading, stopping, removing ----

    string Root => Path.Combine(_home, "aether-netlink");
    string Config => Path.Combine(_home, ".config");

    LocalSetupTests.FakeRunner Runner(Func<string, IReadOnlyList<string>, CommandResult?>? answer = null) =>
        new((file, args, _) => answer?.Invoke(file, args) ?? (file == "id" ? new(0, "501\n", "") : file == "launchctl" && args[0] == "print" ? new(113, "", "") : new(0, "", "")));

    static List<string> Lines(LocalSetupTests.FakeRunner r) => r.Ran.Select(x => x.File + " " + string.Join(' ', x.Args)).ToList();

    [Fact]
    public async Task A_Mac_writes_the_agent_and_loads_it_for_this_user_only()
    {
        var run = Runner();
        var item = new LoginItem(run, LoginKind.Launchd, Root, _home, Config);
        Assert.Null(await item.InstallAsync());
        var plist = LoginItem.PlistPath(_home);
        Assert.Equal(LoginItem.Plist(Root), File.ReadAllText(plist));
        Assert.Equal(["id -u", "launchctl bootout gui/501/net.aether.online", "launchctl bootout user/501/net.aether.online", "launchctl bootstrap gui/501 " + plist],
                     Lines(run).Where(l => !l.StartsWith("launchctl print")));
        Assert.DoesNotContain(run.Ran, r => r.File == "sudo");
    }

    [Fact]
    public async Task A_Mac_without_a_desktop_session_loads_it_in_the_users_own_domain()
    {
        var run = Runner((f, a) => f == "launchctl" && a[0] == "bootstrap" && a[1] == "gui/501" ? new(5, "", "Bootstrap failed: 5: Input/output error") : null);
        var item = new LoginItem(run, LoginKind.Launchd, Root, _home, Config);
        Assert.Null(await item.InstallAsync());
        Assert.Equal("launchctl bootstrap user/501 " + LoginItem.PlistPath(_home), Lines(run)[^1]);
    }

    [Fact]
    public async Task A_Mac_that_will_not_load_the_agent_says_so_and_keeps_no_file()
    {
        var run = Runner((f, a) => f == "launchctl" && a[0] == "bootstrap" ? new(5, "", "Bootstrap failed: 5: Input/output error") : null);
        var item = new LoginItem(run, LoginKind.Launchd, Root, _home, Config);
        Assert.Equal("This Mac would not start Aether Online at log-in. Nothing was left behind.", await item.InstallAsync());
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains("Bootstrap failed: 5: Input/output error"));       // why: in the log
        Assert.False(File.Exists(LoginItem.PlistPath(_home)));
    }

    [Fact]
    public async Task A_Mac_stops_starts_asks_and_removes()
    {
        bool loaded = false;
        var run = Runner((f, a) =>
        {
            if (f != "launchctl") return null;
            if (a[0] == "bootstrap") loaded = true;
            if (a[0] == "bootout") loaded = false;
            return a[0] == "print" ? new(loaded && a[1].StartsWith("gui/") ? 0 : 113, "", "") : null;
        });
        var item = new LoginItem(run, LoginKind.Launchd, Root, _home, Config);
        await item.InstallAsync();
        run.Ran.Clear();
        Assert.True(await item.RunningAsync());
        Assert.Equal(["id -u", "launchctl print gui/501/net.aether.online"], Lines(run));
        run.Ran.Clear();
        await item.StopAsync();
        Assert.Equal(["id -u", "launchctl bootout gui/501/net.aether.online", "launchctl bootout user/501/net.aether.online"], Lines(run).Where(l => !l.StartsWith("launchctl print")));
        Assert.True(File.Exists(LoginItem.PlistPath(_home)));                       // stopped until the next log-in, or Start
        run.Ran.Clear();
        Assert.Null(await item.StartAsync());
        Assert.Equal("launchctl bootstrap gui/501 " + LoginItem.PlistPath(_home), Lines(run)[^1]);
        await item.UninstallAsync();
        Assert.False(File.Exists(LoginItem.PlistPath(_home)));
    }

    [Fact]
    public async Task A_Macs_stop_returns_only_once_launchd_has_let_the_agent_go()
    {
        // seen on a runner (macos-15-intel): right after bootout, launchctl print still found the agent
        int lingering = 3;
        var run = Runner((f, a) => f == "launchctl" && a[0] == "print" ? new(a[1].StartsWith("gui/") && lingering-- > 0 ? 0 : 113, "", "") : null);
        var item = new LoginItem(run, LoginKind.Launchd, Root, _home, Config, settle: TimeSpan.FromMilliseconds(5));
        await item.StopAsync();
        Assert.True(lingering <= 0);
        Assert.False(await item.RunningAsync());
    }

    [Fact]
    public async Task Linux_with_a_systemd_user_manager_uses_a_user_service_and_never_sudo()
    {
        var run = Runner();
        Assert.Equal(LoginKind.SystemdUser, await LoginItem.KindAsync(run, LocalOs.Linux, Config));
        Assert.Equal("systemctl --user show-environment", Lines(run)[0]);
        run.Ran.Clear();
        var item = new LoginItem(run, LoginKind.SystemdUser, Root, _home, Config);
        Assert.Null(await item.InstallAsync());
        Assert.Equal(LoginItem.Unit(Root), File.ReadAllText(LoginItem.UnitPath(Config)));
        Assert.Equal(["systemctl --user daemon-reload", "systemctl --user enable aether-online.service", "systemctl --user restart aether-online.service"], Lines(run));
        run.Ran.Clear();
        await item.StopAsync();
        Assert.Null(await item.StartAsync());
        Assert.True(await item.RunningAsync());
        await item.UninstallAsync();
        Assert.Equal(["systemctl --user stop aether-online.service", "systemctl --user start aether-online.service", "systemctl --user is-active --quiet aether-online.service",
                      "systemctl --user disable --now aether-online.service", "systemctl --user daemon-reload"], Lines(run));
        Assert.False(File.Exists(LoginItem.UnitPath(Config)));
        Assert.DoesNotContain(run.Ran, r => r.File == "sudo");
    }

    [Fact]
    public async Task Linux_without_a_systemd_user_manager_falls_back_to_an_autostart_entry()
    {
        var none = Runner((f, _) => f == "systemctl" ? new(1, "", "Failed to connect to bus: No medium found") : null);
        Assert.Equal(LoginKind.Autostart, await LoginItem.KindAsync(none, LocalOs.Linux, Config));
        var gone = Runner((f, _) => f == "systemctl" ? new(127, "", "systemctl: not found") : null);
        Assert.Equal(LoginKind.Autostart, await LoginItem.KindAsync(gone, LocalOs.Linux, Config));
        Assert.Equal(LoginKind.Launchd, await LoginItem.KindAsync(gone, LocalOs.Mac, Config));
    }

    [Fact]
    public async Task The_autostart_entry_starts_it_now_and_stops_only_our_own_runner()
    {
        var started = new List<IReadOnlyList<string>>();
        var killed = new List<int>();
        var alive = new Dictionary<int, string> { [4242] = "/x/venv/bin/python -u " + Root + "/helper/aether_run.py --root " + Root, [77] = "/usr/bin/vim notes.txt" };
        var item = new LoginItem(Runner(), LoginKind.Autostart, Root, _home, Config, detach: started.Add, commandOf: pid => alive.GetValueOrDefault(pid), kill: pid => { killed.Add(pid); alive.Remove(pid); });
        Assert.Null(await item.InstallAsync());
        Assert.Equal(LoginItem.Desktop(Root), File.ReadAllText(LoginItem.DesktopPath(Config)));
        Assert.Equal([LoginItem.Command(Root)], started);
        Assert.False(await item.RunningAsync());                                   // no runner has written its pid yet

        Directory.CreateDirectory(Root);
        File.WriteAllText(Path.Combine(Root, "run.pid"), "4242\n");
        Assert.True(await item.RunningAsync());
        Assert.Null(await item.StartAsync());
        Assert.Single(started);                                                     // already running: not started twice
        await item.StopAsync();
        Assert.Equal([4242], killed);

        File.WriteAllText(Path.Combine(Root, "run.pid"), "77\n");                  // a pid that is somebody else's by now
        Assert.False(await item.RunningAsync());
        await item.StopAsync();
        Assert.Equal([4242], killed);
        await item.UninstallAsync();
        Assert.False(File.Exists(LoginItem.DesktopPath(Config)));
    }

    // ---- Linux: the kind found can differ between two runs of the Card Manager (no session bus over ssh or su) ----

    sealed class Linux
    {
        public readonly List<IReadOnlyList<string>> Started = [];
        public readonly List<int> Killed = [];
        public readonly Dictionary<int, string> Alive = [];
        public readonly HashSet<int> Service = [];           // the pids in the user service's control group
        public bool Bus = true;
        public int Next = 5000;
        public LocalSetupTests.FakeRunner Run = null!;
    }

    /// <summary>A Linux PC whose systemctl answers as a real one does (run 51590078331 on ubuntu-24.04 printed these):
    /// with no unit file, stop and start exit 5, disable exits 1, is-active exits 4; with one, start and restart run
    /// the service's runner (in the service's control group, its pid in run.pid), stop and disable end it, and a
    /// runner of the service that is killed by hand is started again (Restart=always). Nothing answers without
    /// `Bus`. 4242 is a runner an autostart entry started earlier, when `strayRunner`.</summary>
    (Linux, Func<LoginKind, LoginItem>) LinuxPc(bool strayRunner)
    {
        var pc = new Linux();
        string cmd = "/x/venv/bin/python -u " + Root + "/helper/aether_run.py --root " + Root;
        void ServiceRuns()
        {
            if (pc.Service.Count > 0) return;
            int pid = pc.Next++;
            pc.Alive[pid] = cmd; pc.Service.Add(pid);
            Directory.CreateDirectory(Root);
            File.WriteAllText(Path.Combine(Root, "run.pid"), pid + "\n");
        }
        void ServiceEnds() { foreach (var p in pc.Service) pc.Alive.Remove(p); pc.Service.Clear(); }
        pc.Run = Runner((f, a) =>
        {
            if (f != "systemctl") return null;
            if (!pc.Bus) return new(1, "", "Failed to connect to bus: No medium found");
            bool file = File.Exists(LoginItem.UnitPath(Config));
            if (a.Contains("is-active")) return new(pc.Service.Count > 0 ? 0 : file ? 3 : 4, "", "");
            if (a.Contains("restart") || a.Contains("start"))
            {
                if (!file) return new(5, "", "Failed to start aether-online.service: Unit aether-online.service not found.");
                ServiceEnds(); ServiceRuns();
                return null;
            }
            if (a.Contains("stop"))
            {
                if (!file && pc.Service.Count == 0) return new(5, "", "Failed to stop aether-online.service: Unit aether-online.service not loaded.");
                ServiceEnds();
                return null;
            }
            if (a.Contains("disable") || a.Contains("enable"))
            {
                if (!file) return new(1, "", "Failed to disable unit: Unit file aether-online.service does not exist.");
                if (a.Contains("--now")) ServiceEnds();
            }
            return null;
        });
        if (strayRunner)
        {
            pc.Alive[4242] = cmd;
            Directory.CreateDirectory(Root);
            File.WriteAllText(Path.Combine(Root, "run.pid"), "4242\n");
            Directory.CreateDirectory(Path.GetDirectoryName(LoginItem.DesktopPath(Config))!);
            File.WriteAllText(LoginItem.DesktopPath(Config), LoginItem.Desktop(Root));
        }
        return (pc, kind => new LoginItem(pc.Run, kind, Root, _home, Config, detach: pc.Started.Add, commandOf: pid => pc.Alive.GetValueOrDefault(pid),
                                          kill: pid =>
                                          {
                                              pc.Killed.Add(pid); pc.Alive.Remove(pid);
                                              if (pc.Service.Remove(pid)) ServiceRuns();        // Restart=always
                                          },
                                          cgroupOf: pid => pc.Service.Contains(pid) ? "0::/user.slice/user-1000.slice/user@1000.service/app.slice/aether-online.service\n"
                                                                                    : "0::/user.slice/user-1000.slice/session-3.scope\n"));
    }

    /// <summary>How many runners there are now: the service's and any started by hand or by the autostart entry.</summary>
    static int Runners(Linux pc) => pc.Alive.Count + pc.Started.Count;

    [Fact]
    public async Task Set_up_as_an_autostart_entry_then_repaired_as_a_user_service_leaves_one_runner_and_one_item()
    {
        var (pc, item) = LinuxPc(strayRunner: true);
        Assert.Equal(LoginKind.SystemdUser, await LoginItem.KindAsync(pc.Run, LocalOs.Linux, Config));
        Assert.Null(await item(LoginKind.SystemdUser).InstallAsync());
        Assert.Equal([4242], pc.Killed);                                           // never two runners on one modem port
        Assert.Equal(1, Runners(pc));
        Assert.False(File.Exists(LoginItem.DesktopPath(Config)));                  // and one item, not two
        Assert.True(File.Exists(LoginItem.UnitPath(Config)));
    }

    [Fact]
    public async Task Set_up_as_an_autostart_entry_then_uninstalled_as_a_user_service_leaves_nothing()
    {
        var (pc, item) = LinuxPc(strayRunner: true);
        Assert.True(await item(LoginKind.SystemdUser).UninstallAsync());
        Assert.Equal(0, Runners(pc));
        Assert.False(File.Exists(LoginItem.DesktopPath(Config)));                  // nothing left to start a deleted folder at log-in
        Assert.False(File.Exists(LoginItem.UnitPath(Config)));
    }

    [Fact]
    public async Task A_runner_of_the_other_kind_counts_as_running_is_not_started_twice_and_is_stopped_by_Stop()
    {
        var (pc, item) = LinuxPc(strayRunner: true);
        var it = item(LoginKind.SystemdUser);
        Assert.True(await it.RunningAsync());
        Assert.Null(await it.StartAsync());
        Assert.Equal(1, Runners(pc));
        await it.StopAsync();
        Assert.Equal(0, Runners(pc));
        Assert.False(await it.RunningAsync());
    }

    [Fact]
    public async Task A_user_service_set_up_earlier_is_remembered_when_systemd_does_not_answer_and_no_second_runner_is_started()
    {
        var (pc, item) = LinuxPc(strayRunner: false);
        Assert.Null(await item(LoginKind.SystemdUser).InstallAsync());
        pc.Bus = false;                                                            // the Card Manager opened over ssh or su
        Assert.Equal(LoginKind.SystemdUser, await LoginItem.KindAsync(pc.Run, LocalOs.Linux, Config));   // by its file
        Assert.Equal("Aether Online could not be reached from here. Open the Card Manager from your own desktop and try again.",
                     await item(LoginKind.SystemdUser).InstallAsync());
        Assert.Empty(pc.Started);
        Assert.True(File.Exists(LoginItem.UnitPath(Config)));                      // still the one item
        Assert.False(File.Exists(LoginItem.DesktopPath(Config)));
        Assert.Equal(1, Runners(pc));
    }

    [Fact]
    public async Task After_an_autostart_set_up_the_user_service_kind_stops_it_and_removes_it_though_systemd_knows_no_such_unit()
    {
        // seen on a runner with a real systemd (run 51590078331): Stop left the autostart entry's runner
        var (pc, item) = LinuxPc(strayRunner: true);
        var it = item(LoginKind.SystemdUser);
        await it.StopAsync();
        Assert.Equal([4242], pc.Killed);
        Assert.False(await it.RunningAsync());
        Assert.Null(await it.StartAsync());                                        // by the entry that is there: no unit to start
        Assert.Equal([LoginItem.Command(Root)], pc.Started);
        pc.Started.Clear(); pc.Alive[4243] = pc.Alive.GetValueOrDefault(4242) ?? "/x/venv/bin/python -u " + Root + "/helper/aether_run.py --root " + Root;
        File.WriteAllText(Path.Combine(Root, "run.pid"), "4243\n");
        Assert.True(await it.UninstallAsync());
        Assert.Equal(0, Runners(pc));
        Assert.False(File.Exists(LoginItem.DesktopPath(Config)));
    }

    [Fact]
    public async Task After_a_user_service_set_up_the_autostart_kind_stops_it_through_systemd_and_removes_both()
    {
        var (pc, item) = LinuxPc(strayRunner: false);
        Assert.Null(await item(LoginKind.SystemdUser).InstallAsync());
        var it = item(LoginKind.Autostart);
        Assert.True(await it.RunningAsync());
        await it.StopAsync();
        Assert.Equal(0, Runners(pc));
        Assert.Empty(pc.Killed);                                                   // stopped by systemd, not killed to be started again
        Assert.Null(await it.StartAsync());
        Assert.Equal(1, Runners(pc));
        Assert.Empty(pc.Started);                                                  // the service again, not a second runner beside it
        Assert.True(await it.UninstallAsync());
        Assert.Equal(0, Runners(pc));
        Assert.False(File.Exists(LoginItem.UnitPath(Config)));
        Assert.Null(await it.InstallAsync());                                      // set up again: one runner
        Assert.Equal(1, Runners(pc));
    }

    [Fact]
    public async Task A_user_service_that_systemd_will_not_stop_from_here_is_said_to_run_still_and_nothing_is_removed()
    {
        var (pc, item) = LinuxPc(strayRunner: false);
        Assert.Null(await item(LoginKind.SystemdUser).InstallAsync());
        pc.Bus = false;
        var it = item(LoginKind.SystemdUser);
        await it.StopAsync();
        Assert.Empty(pc.Killed);                                                   // never ended by hand: systemd would start it again
        Assert.True(await it.RunningAsync());                                      // and the pill keeps saying so
        Assert.False(await it.UninstallAsync());
        Assert.True(File.Exists(LoginItem.UnitPath(Config)));
        Assert.Equal(1, Runners(pc));
    }

    [Fact]
    public void What_the_player_is_told_it_is()
    {
        Assert.Equal("a launch agent", LoginItem.Words(LoginKind.Launchd));
        Assert.Equal("a user service", LoginItem.Words(LoginKind.SystemdUser));
        Assert.Equal("an autostart entry", LoginItem.Words(LoginKind.Autostart));
    }
}
