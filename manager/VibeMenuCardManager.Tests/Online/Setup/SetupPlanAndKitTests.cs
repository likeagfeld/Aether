// Aether Card Manager, GPL-3.0-or-later.
// The installers' dry runs in plain words (every line of the real output known, so a script change can not hide a
// step), the embedded kit (the repository's files, byte for byte), and "This computer" through online/service's own
// installer with a fake process runner.
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class SetupPlanTests
{
    [Fact]
    public void A_fresh_DreamPi_in_plain_words()
    {
        var p = SetupPlan.Explain(new FakePi().DryRunFresh);
        Assert.Empty(p.Unknown);
        Assert.Null(p.Refused);
        Assert.False(p.Shared);
        Assert.Equal(
        [
            "Add dial code 7926 to DreamPi's settings (netlink_config.ini), pointing at the helper on 127.0.0.1:20011. A dated backup of the file is kept first; nothing else in it changes.",
            "Run the Aether Online helper, answering dial code 7926. It starts at boot and keeps itself up to date, never during a call or a game.",
            "Copy Aether's files to ~/aether-sbhelper.",
            "Serve the companion page at http://192.168.50.96:7926/ (on your home network only).",
            "Add a guard that puts the dial codes back at boot and whenever netlink.py rewrites its settings file.",
            "Check the dial codes every 15 minutes; DreamPi is restarted only if one had to be put back and no call is up.",
            "Restart DreamPi once so it reads the new dial codes, only if no call is up.",
        ], p.Steps);
    }

    [Fact]
    public void Shared_again_and_refused()
    {
        var shared = SetupPlan.Explain(FakePi.DryRunShared);
        Assert.Empty(shared.Unknown);
        Assert.True(shared.Shared);
        Assert.Null(shared.PageUrl);
        Assert.Contains("Point Aether's earlier dial code 199469 at the same helper (it used port 20069), for discs made with it.", shared.Steps);

        var again = SetupPlan.Explain(FakePi.DryRunAgain);
        Assert.Empty(again.Unknown);
        Assert.True(again.RoutesInPlace);
        Assert.DoesNotContain(again.Steps, s => s.StartsWith("Restart DreamPi", StringComparison.Ordinal));

        var refused = SetupPlan.Explain(FakePi.RefuseOut, FakePi.RefuseErr);
        Assert.NotNull(refused.Refused);
        Assert.Contains("far.example.net:20011", refused.Refused);
        Assert.Contains("goes to another host", refused.Raw);
        Assert.NotNull(SetupPlan.Explain("", FakePi.RefuseErr).Refused);      // the message alone is enough
    }

    [Fact]
    public void An_unknown_would_line_is_shown_as_it_is_never_dropped()
    {
        var p = SetupPlan.Explain("aether-install: would: frobnicate the flux capacitor\naether-install: some note\n");
        Assert.Equal(["would: frobnicate the flux capacitor"], p.Unknown);
        Assert.Contains("would: frobnicate the flux capacitor", p.Steps);
    }

    [Fact]
    public void The_PC_installers_dry_runs()
    {
        var win = SetupPlan.Explain("""
            aether-install: would copy sbhelper.py and aether_service.py to C:\Users\me\AppData\Local\aether-sbhelper
            aether-install: would add [server:7926] -> 127.0.0.1:20011 to C:\netlink\tunnel\netlink_config.ini (an old [server:199469] of ours repointed)
            aether-install: would: Register-ScheduledTask 'Aether sbhelper' at log-on of me: C:\Python\pythonw.exe -u "x\aether_service.py" run -- --port 20011
            """);
        Assert.Empty(win.Unknown);
        Assert.Equal(3, win.Steps.Count);
        Assert.Contains("Start the helper when you log on to Windows (the scheduled task \"Aether sbhelper\").", win.Steps);
        Assert.Contains(@"Add dial code 7926 to C:\netlink\tunnel\netlink_config.ini, pointing at the helper. A dated backup of the file is kept first.", win.Steps);
        var linux = SetupPlan.Explain("""
            aether-install: would route 7926 in /home/me/netlink/tunnel/netlink_config.ini:
            aether-install:   helper=ours
            aether-install:   port=20011
            aether-install:   would: add [server:7926] -> 127.0.0.1:20011
            aether-install: would: mkdir -p /home/me/aether-sbhelper
            aether-install: would: install -m 0644 /k/aether_service.py /home/me/aether-sbhelper/aether_service.py
            aether-install: would write /etc/systemd/system/aether-sbhelper.service
            aether-install: would: systemctl daemon-reload
            aether-install: would: systemctl enable --now aether-sbhelper.service
            """);
        Assert.Empty(linux.Unknown);
        Assert.Contains("Add dial code 7926 to /home/me/netlink/tunnel/netlink_config.ini, pointing at the helper (other entries left as they are). A dated backup of the file is kept first.", linux.Steps);
    }
}

public class SetupKitTests
{
    [Theory]
    [InlineData("kit/dreampi/install.sh", "online/dreampi/install.sh")]
    [InlineData("kit/dreampi/uninstall.sh", "online/dreampi/uninstall.sh")]
    [InlineData("kit/service/aether_service.py", "online/service/aether_service.py")]
    [InlineData("kit/service/install.ps1", "online/service/install.ps1")]
    [InlineData("kit/service/uninstall.ps1", "online/service/uninstall.ps1")]
    [InlineData("kit/service/install.sh", "online/service/install.sh")]
    [InlineData("kit/service/uninstall.sh", "online/service/uninstall.sh")]
    [InlineData("kit/sbhelper/sbhelper.py", "online/helper/sbhelper.py")]
    [InlineData("kit/sbhelper/themes/aether.json", "online/helper/themes/aether.json")]
    public void The_kit_is_the_repositorys_files(string resource, string repo)
    {
        Assert.Equal(File.ReadAllBytes(Repo.P(repo)), SetupKit.Embedded(resource));
    }

    [Fact]
    public void Scripts_lose_CR_and_nothing_else_does()
    {
        var kit = new SetupKit(r => Encoding.ASCII.GetBytes("a\r\nb\r\n\r"));
        Assert.Equal("a\nb\n\r"u8.ToArray(), kit.File("x.sh"));
        Assert.Equal("a\r\nb\r\n\r"u8.ToArray(), kit.File("x.py"));
    }

    [Fact]
    public void The_PC_kit_is_written_whole()
    {
        string dir = Path.Combine(Path.GetTempPath(), "aether-pckit-" + Guid.NewGuid().ToString("N")[..8]);
        try
        {
            new SetupKit().WritePc(dir);
            Assert.Equal(SetupKit.PcFiles.Keys.Order(), Directory.GetFiles(dir).Select(Path.GetFileName).Order()!);
        }
        finally { Directory.Delete(dir, true); }
    }
}

public sealed class LocalSetupTests : IDisposable
{
    readonly string _root = Path.Combine(Path.GetTempPath(), "aether-local-" + Guid.NewGuid().ToString("N")[..8]);
    string Home => Path.Combine(_root, "aether-sbhelper");

    public LocalSetupTests() => Directory.CreateDirectory(_root);

    public void Dispose()
    {
        if (Directory.Exists(_root)) Directory.Delete(_root, true);
    }

    internal sealed class FakeRunner(Func<string, IReadOnlyList<string>, byte[]?, CommandResult> answer) : ILocalRunner
    {
        public readonly List<(string File, List<string> Args, byte[]? Stdin, Dictionary<string, string> Env)> Ran = [];

        public Task<CommandResult> RunAsync(string file, IReadOnlyList<string> args, byte[]? stdin = null, CancellationToken ct = default,
                                            IReadOnlyDictionary<string, string>? env = null)
        {
            Ran.Add((file, [.. args], stdin == null ? null : (byte[])stdin.Clone(), env == null ? [] : new Dictionary<string, string>(env)));
            return Task.FromResult(answer(file, args, stdin));
        }
    }

    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) => All.Add(s);
    }

    void HelperUp()
    {
        Directory.CreateDirectory(Home);
        File.WriteAllText(Path.Combine(Home, "sbhelper_status.json"), $$"""{"state": "idle", "pid": {{Environment.ProcessId}}, "version": 7}""");
    }

    string Tunnel()
    {
        string nl = Path.Combine(_root, "tunnel");
        Directory.CreateDirectory(nl);
        File.WriteAllText(Path.Combine(nl, "netlink.py"), "# stub\n");
        return nl;
    }

    [Fact]
    public async Task Updates_come_from_the_channel_unless_update_source_says_r11_or_aether()
    {
        // aether_service.py DEFAULT_SOURCE since the merge (2026-12-15): the setup shows what the service does
        Assert.Equal("channel", new SetupStatus().Source);
        Assert.Equal("channel", SetupStatus.Parse("{\"helper_version\": 7}", true, false, null).Source);
        Assert.Equal("aether", SetupStatus.Parse("{\"source\": \"aether\"}", true, false, null).Source);
        Assert.Contains("DEFAULT_SOURCE = \"" + new SetupStatus().Source + "\"", File.ReadAllText(Repo.P("online/service/aether_service.py")));
        HelperUp();
        using var s = new LocalSetup(new FakeRunner((_, _, _) => new(0, "", "")), new LocalOptions(LocalOs.Windows, _root, "py", null));
        Assert.Equal("channel", (await s.StatusAsync()).Source);
        File.WriteAllText(Path.Combine(Home, "update_source"), "r11\n");
        Assert.Equal("r11", (await s.StatusAsync()).Source);
        File.WriteAllText(Path.Combine(Home, "update_source"), "AETHER\n");             // chosen by hand on this PC
        Assert.Equal("aether", (await s.StatusAsync()).Source);
        File.WriteAllText(Path.Combine(Home, "update_source"), "someone-else\n");       // unknown: the service's default
        Assert.Equal("channel", (await s.StatusAsync()).Source);
    }

    [Fact]
    public async Task Update_helper_over_an_older_install_runs_this_builds_service_and_writes_no_update_source()
    {
        // the user, 2026-12-14: the service only changes through a setup run, so Update helper must put this build's in
        // (it follows R11's main by default); an update_source file is a choice made by hand and is never written here
        string nl = Tunnel();
        Directory.CreateDirectory(Home);
        File.WriteAllText(Path.Combine(Home, "aether_service.py"), "DEFAULT_SOURCE = \"aether\"\n");
        byte[]? service = null;
        var run = new FakeRunner((_, args, _) =>
        {
            if (!args.Contains("-DryRun"))
            {
                service = File.ReadAllBytes(Path.Combine(Path.GetDirectoryName(args[4])!, "aether_service.py"));
                HelperUp();
                File.WriteAllText(Path.Combine(nl, "netlink_config.ini"), "[server:7926]\n");
            }
            return new(0, "aether-install: done\n", "");
        });
        using var s = new LocalSetup(run, new LocalOptions(LocalOs.Windows, _root, @"C:\Python312\python.exe", nl), delay: (_, _) => Task.CompletedTask);
        Assert.True(await s.InstallAsync(new Steps()));
        Assert.Equal(File.ReadAllBytes(Repo.P("online/service/aether_service.py")), service);   // what install.ps1 copies over the old one
        Assert.Contains("DEFAULT_SOURCE = \"channel\"", Encoding.UTF8.GetString(service!));
        Assert.DoesNotContain(run.Ran, r => r.Args.Concat(r.Env.Keys).Concat(r.Env.Values).Any(a => a.Contains("update_source")));
        foreach (var script in new[] { "online/service/install.ps1", "online/service/install.sh", "online/dreampi/install.sh" })
            Assert.DoesNotContain("update_source", File.ReadAllText(Repo.P(script)));
    }

    [Fact]
    public async Task Windows_previews_with_DryRun_then_installs_with_the_chosen_folder_and_Python()
    {
        string nl = Tunnel();
        var run = new FakeRunner((_, args, _) =>
        {
            if (!args.Contains("-DryRun")) { HelperUp(); File.WriteAllText(Path.Combine(nl, "netlink_config.ini"), "[server:7926]\n"); }
            return new(0, args.Contains("-DryRun") ? "aether-install: would copy sbhelper.py and aether_service.py to X\n" : "aether-install: done\n", "");
        });
        var o = new LocalOptions(LocalOs.Windows, _root, @"C:\Python312\python.exe", nl);
        Assert.Empty(o.Validate());
        using var s = new LocalSetup(run, o, delay: (_, _) => Task.CompletedTask, probePage: (_, _) => Task.FromResult(true));
        var plan = await s.PreviewAsync();
        Assert.Equal(["Copy the helper's files to X."], plan.Steps);
        var (file, args, stdin, env) = run.Ran.Single();
        Assert.Equal("powershell", file);
        Assert.Equal(["-NoProfile", "-ExecutionPolicy", "Bypass", "-File"], args.Take(4));
        Assert.EndsWith("install.ps1", args[4]);
        Assert.True(File.Exists(args[4]));                                    // the kit, written out
        Assert.Equal(["-NetlinkDir", nl, "-Python", @"C:\Python312\python.exe", "-DryRun"], args.Skip(5));
        Assert.Equal(_root, env["AETHER_HOME"]);                              // install.ps1's own folder override
        Assert.Null(stdin);
        Assert.False(Directory.Exists(Home));                                 // the preview changed nothing
        var steps = new Steps();
        Assert.True(await s.InstallAsync(steps));
        Assert.DoesNotContain("-DryRun", run.Ran[1].Args);
        Assert.All(steps.All.GroupBy(x => x.Id), g => Assert.Equal(StepState.Done, g.Last().State));
        var st = await s.StatusAsync();
        Assert.True(st.Running);
        Assert.True(st.RoutesOk);
        Assert.Equal("ready", st.Badge);
        var checks = await s.TestAsync();
        Assert.Equal(["The helper is running", "Dial code 7926 is in place", "The companion page answers", "The matchmaker is reachable"], checks.Select(c => c.Title));
        Assert.False(checks[2].Ok);                                           // no page address known without a LAN address
        Assert.True(checks[3].Ok);
    }

    [Fact]
    public async Task Linux_runs_sudo_with_the_password_on_stdin_and_its_choices_through_env()
    {
        var run = new FakeRunner((_, _, _) => new(0, "", ""));
        using var s = new LocalSetup(run, new LocalOptions(LocalOs.Linux, _root, "/usr/bin/python3", null, new Secret("pw")), delay: (_, _) => Task.CompletedTask);
        await s.PreviewAsync();
        Assert.Equal("bash", run.Ran[0].File);
        Assert.Equal("--dry-run", run.Ran[0].Args[^1]);
        Assert.Null(run.Ran[0].Stdin);
        Assert.Equal(_root, run.Ran[0].Env["AETHER_HOME"]);
        Assert.Equal("/usr/bin/python3", run.Ran[0].Env["AETHER_PYTHON"]);
        Assert.False(await s.InstallAsync(new Steps()));                      // no helper status appears: not up
        Assert.Equal("sudo", run.Ran[1].File);
        Assert.Equal(["-S", "-p", "", "env", "AETHER_HOME=" + _root, "AETHER_PYTHON=/usr/bin/python3", "bash"], run.Ran[1].Args.Take(7));
        Assert.Equal("pw\n"u8.ToArray(), run.Ran[1].Stdin);
        Assert.DoesNotContain(run.Ran, r => r.Args.Any(a => a == "pw"));
    }

    [Fact]
    public async Task Mac_runs_bash_without_sudo_keeps_its_home_and_a_failed_installer_says_why()
    {
        var run = new FakeRunner((_, args, _) => args.Contains("--dry-run") ? new(0, "", "") : new(1, "", "needs python3 3.5 or newer\n"));
        using var s = new LocalSetup(run, new LocalOptions(LocalOs.Mac, _root, "/opt/homebrew/bin/python3", null));
        var steps = new Steps();
        Assert.False(await s.InstallAsync(steps));
        Assert.Equal("bash", run.Ran.Single().File);
        Assert.False(run.Ran[0].Env.ContainsKey("AETHER_HOME"));              // a Mac's launch agent lives in its home
        Assert.Equal("/opt/homebrew/bin/python3", run.Ran[0].Env["AETHER_PYTHON"]);
        Assert.Equal("needs python3 3.5 or newer", steps.All.Last().Detail);
        Assert.False((await s.StatusAsync()).Installed);
        Assert.Null((await s.StatusAsync()).Badge);
        Assert.False(LocalOptions.RootChoosable(LocalOs.Mac));
    }

    [Fact]
    public async Task Without_a_tunnel_folder_the_listener_is_checked_and_each_failure_has_a_hint()
    {
        using var s = new LocalSetup(new FakeRunner((_, _, _) => new(0, "", "")), new LocalOptions(LocalOs.Windows, _root, "python", null),
                                     listening: port => port == 20011, probePage: (_, _) => Task.FromResult(false));
        var checks = await s.TestAsync();
        Assert.Equal(["The helper is running", "The helper is listening", "The companion page answers", "The matchmaker is reachable"], checks.Select(c => c.Title));
        Assert.True(checks[1].Ok);
        Assert.All(checks.Where(c => !c.Ok), c => Assert.NotEqual("", c.Hint));
        Assert.Contains("Update helper", checks[0].Hint);
    }

    [Fact]
    public void Validate_says_what_is_wrong_with_each_choice()
    {
        string file = Path.Combine(_root, "a-file");
        File.WriteAllText(file, "");
        string empty = Path.Combine(_root, "empty");
        Directory.CreateDirectory(empty);
        Assert.Contains("full path", new LocalOptions(LocalOs.Windows, "relative\\x", "py", null).Validate()["root"]);
        Assert.Contains("is a file", new LocalOptions(LocalOs.Windows, file, "py", null).Validate()["root"]);
        Assert.Contains("No Python 3", new LocalOptions(LocalOs.Windows, _root, null, null).Validate()["python"]);
        Assert.Contains("is not there", new LocalOptions(LocalOs.Windows, _root, "py", Path.Combine(_root, "nope")).Validate()["netlink"]);
        Assert.Contains("no netlink.py", new LocalOptions(LocalOs.Windows, _root, "py", empty).Validate()["netlink"]);
        Assert.Contains("sudo", new LocalOptions(LocalOs.Linux, _root, "python3", null).Validate()["sudo"]);
        Assert.Empty(new LocalOptions(LocalOs.Linux, _root, "python3", Tunnel(), new Secret("x")).Validate());
        Assert.Equal(Path.Combine(_root, "aether-sbhelper"), new LocalOptions(LocalOs.Windows, _root, "py", null).InstallDir);
    }
}

public class PythonFinderTests
{
    static LocalSetupTests.FakeRunner Runner(Dictionary<string, CommandResult> answers) =>
        new((file, _, _) => answers.TryGetValue(file, out var r) ? r : new CommandResult(127, "", file + ": not found"));

    [Fact]
    public async Task The_Store_alias_is_skipped_and_py_is_found()
    {
        var run = Runner(new()
        {
            ["python"] = new(9009, "", "Python was not found; run without arguments to install from the Microsoft Store"),
            ["py"] = new(0, "C:\\Python312\\python.exe\nTrue\n3.12\n", ""),
        });
        var c = await PythonFinder.FindAsync(run, LocalOs.Windows);
        Assert.True(c.Ok);
        Assert.Equal("C:\\Python312\\python.exe", c.Path);
        Assert.Equal("Python 3.12 at C:\\Python312\\python.exe", c.Message);
        Assert.Equal(["python", "py"], run.Ran.Select(r => r.File));
    }

    [Fact]
    public async Task Too_old_missing_and_a_wrong_choice_say_so()
    {
        var old = await PythonFinder.FindAsync(Runner(new() { ["python3"] = new(0, "/usr/bin/python3\nFalse\n3.4\n", "") }), LocalOs.Linux);
        Assert.False(old.Ok);
        Assert.Contains("is Python 3.4: the helper needs 3.5 or newer", old.Message);
        var none = await PythonFinder.FindAsync(Runner([]), LocalOs.Windows);
        Assert.False(none.Ok);
        Assert.Contains("python.org", none.Message);
        var wrong = await PythonFinder.FindAsync(Runner([]), LocalOs.Mac, "/Applications/Notes.app");
        Assert.Equal("/Applications/Notes.app did not run as Python.", wrong.Message);
        var chosen = await PythonFinder.FindAsync(Runner(new() { ["/opt/py/bin/python3"] = new(0, "/opt/py/bin/python3\nTrue\n3.11\n", "") }), LocalOs.Linux, "/opt/py/bin/python3");
        Assert.True(chosen.Ok);
    }
}
