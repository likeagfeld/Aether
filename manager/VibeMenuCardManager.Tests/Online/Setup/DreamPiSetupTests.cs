// Aether Card Manager, GPL-3.0-or-later.
// Set up Aether Online against the fake DreamPi: the host key confirmed on first use (and no password sent before),
// a changed key refused, the dry run shown before anything changes (only ~/aether-kit written, no sudo), sudo with the
// password on stdin and never in a command, the install's checks, the error paths (wrong password, host down, 7926 sent
// elsewhere, sudo refusing), status, test connection, update, uninstall and the log.
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public sealed class DreamPiSetupTests : IDisposable
{
    readonly string _dir = Path.Combine(Path.GetTempPath(), "aether-setup-" + Guid.NewGuid().ToString("N")[..8]);
    readonly FakePi _pi = new();
    readonly SshTarget _t = new("192.168.50.96", 2222, "pi");
    readonly List<string> _probed = [];

    KnownHosts Known => new(Path.Combine(_dir, "known-hosts.json"));

    DreamPiSetup New(bool pageUp = true) => new(_pi, Known, probePage: (u, _) => { _probed.Add(u); return Task.FromResult(pageUp); });

    public void Dispose()
    {
        if (Directory.Exists(_dir)) Directory.Delete(_dir, true);
    }

    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) => All.Add(s);
        public SetupStep Last(string id) => All.Last(s => s.Id == id);
    }

    async Task<DreamPiSetup> Trusted()
    {
        var s = New();
        Assert.Equal(ConnectKind.NeedsTrust, (await s.ConnectAsync(_t, new Secret(_pi.Password))).Kind);
        Assert.Equal(ConnectKind.Connected, (await s.TrustAsync()).Kind);
        return s;
    }

    [Fact]
    public async Task First_connect_asks_to_trust_the_host_key_before_any_password_is_sent_and_remembers_it()
    {
        using var s = New();
        var o = await s.ConnectAsync(_t, new Secret(_pi.Password));
        Assert.Equal(ConnectKind.NeedsTrust, o.Kind);
        Assert.Equal(_pi.HostKey, o.Fingerprint);
        Assert.Equal(0, _pi.Logins);                       // the key was refused before the login
        Assert.Null(Known.Get(_t));
        Assert.Empty(_pi.Commands);
        var c = await s.TrustAsync();
        Assert.Equal(ConnectKind.Connected, c.Kind);
        Assert.Equal(1, _pi.Logins);
        Assert.Equal(_pi.HostKey, Known.Get(_t));
        using var again = New();                           // the next time: no question
        Assert.Equal(ConnectKind.Connected, (await again.ConnectAsync(_t, new Secret(_pi.Password))).Kind);
        Assert.Null(Known.Get(_t with { Port = 22 }));     // per host and port
    }

    [Fact]
    public async Task A_changed_host_key_is_refused_and_nothing_is_sent()
    {
        using (await Trusted()) { }
        int logins = _pi.Logins;
        _pi.HostKey = "SHA256:SomethingElseAnsweringAtThatAddress000000000";
        using var s = New();
        var o = await s.ConnectAsync(_t, new Secret(_pi.Password));
        Assert.Equal(ConnectKind.KeyChanged, o.Kind);
        Assert.Equal(logins, _pi.Logins);
        Assert.NotEqual(o.Fingerprint, o.Known);
        await Assert.ThrowsAsync<InvalidOperationException>(() => s.TrustAsync());   // no way to trust it from here
        Assert.NotEqual(_pi.HostKey, Known.Get(_t));
    }

    [Fact]
    public async Task Wrong_password_and_host_down_say_so()
    {
        using var s = New();
        Known.Remember(_t, _pi.HostKey);
        var o = await s.ConnectAsync(_t, new Secret("wrong"));
        Assert.Equal(ConnectKind.AuthFailed, o.Kind);
        Assert.Contains("refused that username or password", o.Message);
        _pi.Down = true;
        o = await s.ConnectAsync(_t, new Secret(_pi.Password));
        Assert.Equal(ConnectKind.Unreachable, o.Kind);
        Assert.Contains("Could not reach 192.168.50.96:2222", o.Message);
        Assert.Empty(_pi.Commands);
    }

    [Fact]
    public async Task Preview_writes_only_the_kit_runs_no_sudo_and_shows_the_plan()
    {
        using var s = await Trusted();
        var plan = await s.PreviewAsync();
        Assert.Null(plan.Refused);
        Assert.Empty(plan.Unknown);
        Assert.All(_pi.Uploads, u => Assert.StartsWith("aether-kit/", u.Path));
        Assert.Equal(["aether-kit/install.sh", "aether-kit/uninstall.sh", "aether-kit/aether_service.py", "aether-kit/sbhelper.py", "aether-kit/aether_theme.json"], _pi.Uploads.Select(u => u.Path));
        Assert.DoesNotContain(_pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));
        Assert.All(_pi.Runs, r => Assert.Null(r.Stdin));
        Assert.Equal(["mkdir -p ~/aether-kit", "sed -i 's/\\r$//' ~/aether-kit/*.sh", "cd ~/aether-kit && AETHER_USER=$(id -un) bash install.sh --dry-run"], _pi.Commands);
        Assert.False(_pi.Installed);
        Assert.Contains(plan.Steps, x => x.StartsWith("Add dial code 7926 to DreamPi's settings", StringComparison.Ordinal));
        Assert.Contains(plan.Steps, x => x.StartsWith("Check the dial codes every 15 minutes", StringComparison.Ordinal));
        Assert.Equal("http://192.168.50.96:7926/", plan.PageUrl);
        // the scripts go over with LF only (bash on the Pi refuses CR), byte for byte the repository's otherwise
        var sh = _pi.Uploaded("install.sh")!;
        Assert.DoesNotContain((byte)'\r', sh);
        Assert.Equal(File.ReadAllBytes(Repo.P("online/dreampi/install.sh")).Where(b => b != '\r'), sh);
        Assert.Equal(File.ReadAllBytes(Repo.P("online/helper/sbhelper.py")), _pi.Uploaded("sbhelper.py"));     // the switchboard helper
        Assert.Equal(File.ReadAllBytes(Repo.P("online/helper/themes/aether.json")), _pi.Uploaded("aether_theme.json"));
    }

    [Fact]
    public async Task Install_runs_sudo_with_the_password_on_stdin_and_ticks_every_step()
    {
        using var s = await Trusted();
        await s.PreviewAsync();
        int before = _pi.Commands.Count;
        var steps = new Steps();
        Assert.True(await s.InstallAsync(steps));
        var sudo = _pi.Runs.Single(r => r.Command.StartsWith("sudo", StringComparison.Ordinal));
        Assert.Equal("sudo -S -p '' bash ~/aether-kit/install.sh", sudo.Command);
        Assert.Equal(Encoding.UTF8.GetBytes(_pi.Password + "\n"), sudo.Stdin);
        Assert.True(_pi.Commands.IndexOf(sudo.Command) >= before);           // only after the preview
        foreach (var id in new[] { "copy", "install", "helper", "file", "routes", "watch" })
            Assert.Equal(StepState.Done, steps.Last(id).State);
        Assert.Equal(StepState.Waiting, steps.All.First().State);            // all listed first, then ticked
        Assert.Equal("http://192.168.50.96:7926/", s.PageUrl);
        // the password is in no command, upload or wire record: only in sudo's stdin
        var secret = new Secret(_pi.Password);
        Assert.DoesNotContain(_pi.Commands, secret.In);
        Assert.DoesNotContain(_pi.Wire, secret.In);
        Assert.DoesNotContain(_pi.Uploads, u => secret.In(Encoding.UTF8.GetString(u.Data)));
        Assert.DoesNotContain(steps.All, x => secret.In(x.Detail) || secret.In(x.Title));
    }

    [Fact]
    public async Task Update_helper_sends_this_builds_service_and_never_an_update_source()
    {
        // install.sh copies the kit's aether_service.py over an older one and restarts the helper with it (online/service
        // test_service.py Installers.test_dreampi_update_over_an_older_install); nothing here writes update_source
        using var s = await Trusted();
        Assert.True(await s.InstallAsync(new Steps()));
        var svc = _pi.Uploaded("aether_service.py")!;
        Assert.Equal(File.ReadAllBytes(Repo.P("online/service/aether_service.py")), svc);
        Assert.Contains("DEFAULT_SOURCE = \"channel\"", Encoding.UTF8.GetString(svc));
        Assert.DoesNotContain(_pi.Commands, c => c.Contains("update_source", StringComparison.Ordinal));
        Assert.DoesNotContain(_pi.Uploads, u => u.Path.Contains("update_source", StringComparison.Ordinal));
    }

    [Fact]
    public async Task The_page_port_comes_from_the_installer_never_assumed()
    {
        _pi.PagePort = "7926";
        using var s = await Trusted();
        Assert.Equal("http://192.168.50.96:7926/", (await s.PreviewAsync()).PageUrl);
        Assert.True(await s.InstallAsync(new Steps()));
        Assert.Equal("http://192.168.50.96:7926/", s.PageUrl);
        // a Manage-only session (no preview): from the helper's own --web-port
        using var m = New();
        await m.ConnectAsync(_t, new Secret(_pi.Password));
        var st = await m.StatusAsync();
        Assert.Equal("http://192.168.50.96:7926/", st.PageUrl);
        Assert.Equal("http://192.168.50.96:7926/", m.PageUrl);
    }

    [Fact]
    public async Task A_7926_route_to_another_host_is_refused_at_preview_and_install_changes_nothing()
    {
        _pi.Refuses = true;
        using var s = await Trusted();
        var plan = await s.PreviewAsync();
        Assert.NotNull(plan.Refused);
        Assert.Contains("far.example.net:20011", plan.Refused);
        Assert.Contains("nothing will be installed", plan.Refused);
        var steps = new Steps();
        Assert.False(await s.InstallAsync(steps));
        Assert.Equal(StepState.Failed, steps.Last("install").State);
        Assert.Contains("another server", steps.Last("install").Detail);
        Assert.False(_pi.Installed);
    }

    [Fact]
    public async Task Sudo_refusing_the_password_stops_the_install()
    {
        using var s = await Trusted();
        _pi.Password = "changed since login";
        var steps = new Steps();
        Assert.False(await s.InstallAsync(steps));
        Assert.Equal("sudo refused the password: nothing was changed.", steps.Last("install").Detail);
        Assert.False(_pi.Installed);
        Assert.Equal(StepState.Waiting, steps.Last("helper").State);
    }

    [Fact]
    public async Task A_helper_file_that_is_not_this_builds_fails_its_check()
    {
        using var s = await Trusted();
        _pi.HelperOnPi = "VERSION = 6\n"u8.ToArray();
        var steps = new Steps();
        Assert.False(await s.InstallAsync(steps));
        Assert.Equal(StepState.Failed, steps.Last("file").State);
        Assert.Contains("not the one this Card Manager installs", steps.Last("file").Detail);
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains(new SetupKit().HelperMd5()));       // which file it expected: in the log
        Assert.Equal(StepState.Waiting, steps.Last("routes").State);
    }

    [Fact]
    public async Task Shared_helper_skips_the_file_check_and_checks_R11s_service()
    {
        _pi.Shared = true;
        using var s = await Trusted();
        var plan = await s.PreviewAsync();
        Assert.True(plan.Shared);
        Assert.Contains(plan.Steps, x => x.StartsWith("A helper already answers dial code 7926", StringComparison.Ordinal));
        Assert.Contains(plan.Steps, x => x.StartsWith("Remove an earlier Aether helper service", StringComparison.Ordinal));
        Assert.Null(plan.PageUrl);
        var steps = new Steps();
        Assert.True(await s.InstallAsync(steps));
        Assert.Equal(StepState.Skipped, steps.Last("file").State);
        Assert.Contains("systemctl is-active sbhelper", _pi.Commands);
        Assert.DoesNotContain("md5sum ~/aether-sbhelper/sbhelper.py", _pi.Commands);
    }

    [Fact]
    public async Task Status_test_update_uninstall_and_log()
    {
        using var s = await Trusted();
        Assert.False((await s.StatusAsync()).Installed);
        await s.PreviewAsync();
        Assert.True(await s.InstallAsync(new Steps()));
        var st = await s.StatusAsync();
        Assert.True(st.Installed);
        Assert.True(st.Running);
        Assert.Equal(7, st.HelperVersion);
        Assert.Equal("-1", st.Room);
        Assert.Equal("current", st.UpdateResult);
        Assert.StartsWith("Dial codes OK, put back at ", st.RoutesText);
        Assert.Equal("channel", st.Source);                         // the service's default, as its status says

        var checks = await s.TestAsync();
        Assert.Equal(["The helper is running", "Dial code 7926 is in place", "The companion page answers", "The matchmaker is reachable"], checks.Select(c => c.Title));
        Assert.All(checks, c => Assert.True(c.Ok, c.Detail));
        Assert.Equal(["http://192.168.50.96:7926/"], _probed);

        _pi.Uploads.Clear();
        Assert.True(await s.UpdateAsync(new Steps()));
        Assert.Equal(5, _pi.Uploads.Count);                                  // the kit: installers, service, helper, its page theme
        Assert.Equal(2, _pi.Commands.Count(c => c == "sudo -S -p '' bash ~/aether-kit/install.sh"));

        _pi.JournalNeedsSudo = true;
        var log = await s.LogAsync();
        Assert.Contains("sbhelper version 7 listening", log);
        Assert.Contains("sudo -S -p '' journalctl -u aether-sbhelper -n 50 --no-pager", _pi.Commands);

        var (ok, _) = await s.UninstallAsync();
        Assert.True(ok);
        Assert.False(_pi.Installed);
        Assert.Contains("sudo -S -p '' bash ~/aether-kit/uninstall.sh", _pi.Commands);
        checks = await s.TestAsync();
        Assert.False(checks[0].Ok);
        Assert.False(checks[1].Ok);
    }

    [Fact]
    public async Task The_page_not_answering_fails_only_that_check()
    {
        var s = new DreamPiSetup(_pi, Known, probePage: (_, _) => Task.FromResult(false));
        Known.Remember(_t, _pi.HostKey);
        await s.ConnectAsync(_t, new Secret(_pi.Password));
        await s.PreviewAsync();
        await s.InstallAsync(new Steps());
        var checks = await s.TestAsync();
        Assert.True(checks[0].Ok);
        Assert.True(checks[1].Ok);
        Assert.False(checks[2].Ok);
        Assert.True(checks[3].Ok);
        Assert.Contains("did not answer", checks[2].Detail);
        Assert.Contains("home network", checks[2].Hint);
        _pi.MatchmakerUp = false;
        checks = await s.TestAsync();
        Assert.False(checks[3].Ok);
        Assert.DoesNotContain("dreampipe", checks[3].Detail);
        Assert.Contains("internet connection", checks[3].Hint);
        Assert.All(checks.Where(c => c.Ok), c => Assert.Equal("", c.Hint));
        s.Dispose();
    }

    [Fact]
    public async Task A_Linux_PC_over_SSH_runs_online_services_installer_with_sudo()
    {
        Known.Remember(_t, _pi.HostKey);
        using var s = new DreamPiSetup(_pi, Known, probePage: (_, _) => Task.FromResult(true), kind: RemoteKind.Linux) { NetlinkDir = "/home/me/netlink tunnel" };
        Assert.Equal(ConnectKind.Connected, (await s.ConnectAsync(_t, new Secret(_pi.Password))).Kind);
        var plan = await s.PreviewAsync();
        Assert.Empty(plan.Unknown);
        Assert.Contains("cd ~/aether-kit && bash install.sh --netlink-dir '/home/me/netlink tunnel' --dry-run", _pi.Commands);
        Assert.Equal(File.ReadAllBytes(Repo.P("online/service/install.sh")).Where(b => b != '\r'), _pi.Uploaded("install.sh"));
        Assert.DoesNotContain(_pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));
        var steps = new Steps();
        Assert.True(await s.InstallAsync(steps));
        var sudo = _pi.Runs.Single(r => r.Command.StartsWith("sudo", StringComparison.Ordinal));
        Assert.Equal("sudo -S -p '' bash ~/aether-kit/install.sh --netlink-dir '/home/me/netlink tunnel'", sudo.Command);
        Assert.Equal(Encoding.UTF8.GetBytes(_pi.Password + "\n"), sudo.Stdin);
        Assert.Equal(["copy", "install", "helper", "file", "routes"], steps.All.Select(x => x.Id).Distinct());
        Assert.Contains("python3 ~/aether-sbhelper/aether_service.py ensure-routes '/home/me/netlink tunnel/netlink_config.ini' --dry-run", _pi.Commands);
        var checks = await s.TestAsync();
        Assert.Equal("Dial code 7926 is in place", checks[1].Title);
    }

    [Fact]
    public async Task A_Mac_over_SSH_runs_as_the_user_and_checks_the_listener_without_a_tunnel_folder()
    {
        Known.Remember(_t, _pi.HostKey);
        using var s = new DreamPiSetup(_pi, Known, probePage: (_, _) => Task.FromResult(true), kind: RemoteKind.Mac);
        await s.ConnectAsync(_t, new Secret(_pi.Password));
        await s.PreviewAsync();
        Assert.Contains("sed -i '' 's/\\r$//' ~/aether-kit/*.sh", _pi.Commands);
        var steps = new Steps();
        Assert.True(await s.InstallAsync(steps));
        Assert.DoesNotContain(_pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));
        Assert.Contains("bash ~/aether-kit/install.sh", _pi.Commands);
        Assert.Contains(_pi.Commands, c => c.StartsWith("launchctl list net.aether.sbhelper", StringComparison.Ordinal));
        Assert.Contains("md5 -r ~/aether-sbhelper/sbhelper.py", _pi.Commands);
        Assert.Equal(["copy", "install", "helper", "file"], steps.All.Select(x => x.Id).Distinct());
        var checks = await s.TestAsync();
        Assert.Equal(["The helper is running", "The helper is listening", "The companion page answers", "The matchmaker is reachable"], checks.Select(c => c.Title));
        Assert.Contains("aether helper started", await s.LogAsync());
        Assert.True((await s.UninstallAsync()).Ok);
        Assert.Contains("bash ~/aether-kit/uninstall.sh", _pi.Commands);
        var after = await s.TestAsync();
        Assert.False(after[1].Ok);
        Assert.Contains("Update helper", after[1].Hint);
    }

    [Fact]
    public void Shell_words_are_quoted()
    {
        Assert.Equal("'/a b/it'\\''s'", DreamPiSetup.Quote("/a b/it's"));
        Assert.StartsWith("python3 -c 'import sys", SetupChecks.ReachCommand("https://x/y"));
        Assert.EndsWith(" 'https://x/y'", SetupChecks.ReachCommand("https://x/y"));
        Assert.Equal("https://saturn.dreampipe.net/match_service.php", new SetupKit().MatchmakerUrl());
    }

    [Fact]
    public void The_secret_is_zeroed_on_dispose()
    {
        var s = new Secret("hunter2");
        var line = s.Line();
        Assert.Equal("hunter2\n"u8.ToArray(), line);
        s.Dispose();
        Assert.True(s.IsEmpty);
        Assert.False(s.In("hunter2"));
    }
}
