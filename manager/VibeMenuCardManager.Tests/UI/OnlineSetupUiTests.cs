// Aether Card Manager, GPL-3.0-or-later.
// The Set up Aether Online window, headless, against the fake DreamPi and a fake process runner: the platform cards
// (this computer's picked first, arrow keys move), DreamPi -> host key confirmed -> the dry run's plan with nothing
// installed -> Install ticked -> ready -> Test with a result and a fix hint per check; the refusal, a wrong password, a
// host that is down; another Mac over SSH; another Windows PC's steps (the kit saved, the one-liner copied); this
// computer's choices checked (Python missing, a tunnel folder without netlink.py); Manage and Uninstall; the state the
// sidebar badge shows. In the main window: the sidebar entry and its badge, the Aether Online bucket's button, and the
// one-time welcome card.
using Avalonia.Controls;
using Avalonia.Input;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Online.Setup;
using VibeMenuCardManager.UI;
using Platform = VibeMenuCardManager.UI.OnlineSetupWindow.Platform;

namespace VibeMenuCardManager.Tests.UI;

public class OnlineSetupUiTests
{
    sealed class Rig : IDisposable
    {
        public readonly string Dir = Path.Combine(Path.GetTempPath(), "aether-setupui-" + Guid.NewGuid().ToString("N")[..8]);
        public readonly FakePi Pi = new();
        public readonly List<string> Opened = [], Asked = [], Copied = [];
        public readonly List<string?> States = [];
        public readonly List<RemoteKind> Kinds = [];
        public readonly List<LocalOptions> LocalMade = [];
        public PythonCheck Python = new("C:\\Python312\\python.exe", "Python 3.12 at C:\\Python312\\python.exe");
        public string? Picked;
        public bool Answer = true;
        public OnlineSetupWindow W = null!;

        public Rig() => Directory.CreateDirectory(Dir);

        public OnlineSetupWindow Make(LocalOs os = LocalOs.Windows, Platform? pick = Platform.DreamPi)
        {
            W = new OnlineSetupWindow(new OnlineSetupDeps
            {
                NewRemote = k => { Kinds.Add(k); return new DreamPiSetup(Pi, new KnownHosts(Path.Combine(Dir, "known-hosts.json")), probePage: (_, _) => Task.FromResult(true), kind: k); },
                NewLocal = o =>
                {
                    LocalMade.Add(o);
                    return new LocalSetup(new LocalSetupTests.FakeRunner((_, _, _) => new(0, "aether-install: would copy sbhelper.py and aether_service.py to X\n", "")), o,
                                          delay: (_, _) => Task.CompletedTask);
                },
                FindPython = _ => Task.FromResult(Python),
                ThisOs = os,
                Ask = (t, _) => { Asked.Add(t); return Task.FromResult(Answer); },
                OpenUrl = Opened.Add,
                CopyText = t => { Copied.Add(t); return Task.CompletedTask; },
                Pick = (_, _) => Task.FromResult(Picked),
                StateChanged = States.Add,
            });
            if (pick is Platform p) W.Choose(p);
            W.Address.Text = "192.168.50.96";
            W.SshPort.Text = "2222";
            W.Password.Text = Pi.Password;
            W.Show();
            return W;
        }

        public void Dispose()
        {
            W?.Close();
            if (Directory.Exists(Dir)) Directory.Delete(Dir, true);
        }
    }

    static List<string> Texts(Panel p) => p.Children.SelectMany(c => c is DockPanel d ? d.Children.OfType<TextBlock>().Select(t => t.Text ?? "") : []).ToList();

    [Fact]
    public async Task This_computers_platform_is_picked_first_and_the_arrow_keys_move_between_the_cards()
    {
        await HeadlessApp.Run(async () =>
        {
            foreach (var (os, want) in new[] { (LocalOs.Windows, Platform.Windows), (LocalOs.Mac, Platform.Mac), (LocalOs.Linux, Platform.Linux) })
            {
                using var r = new Rig();
                var w = r.Make(os, pick: null);
                await Task.Yield();
                Assert.Equal(want, w.Selected);
                Assert.Equal("Install…", w.ConnectButton.Content);
                Assert.Equal(4, w.PlatformCards.Count);
                Assert.Equal(r.Python.Path, w.PythonPath.Text);                  // looked for at once
            }
            using var k = new Rig();
            var kw = k.Make(LocalOs.Windows, pick: null);
            kw.PlatformCards[Platform.Windows].RaiseEvent(new KeyEventArgs { RoutedEvent = InputElement.KeyDownEvent, Key = Key.Left });
            Assert.Equal(Platform.DreamPi, kw.Selected);
            Assert.Equal("Connect and preview", kw.ConnectButton.Content);
            kw.PlatformCards[Platform.DreamPi].RaiseEvent(new KeyEventArgs { RoutedEvent = InputElement.KeyDownEvent, Key = Key.Right });
            Assert.Equal(Platform.Windows, kw.Selected);
            return 0;
        });
    }

    [Fact]
    public async Task The_whole_DreamPi_setup_trust_preview_install_ready_test()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.Equal("pi", w.User.Text);
            await w.Start(manage: false);
            Assert.Equal("", w.Password.Text);                                  // read once, then emptied
            Assert.Equal(OnlineSetupWindow.Page.Preview, w.Current);
            Assert.True(w.TrustCard.IsVisible);
            Assert.Equal(r.Pi.HostKey, w.Fingerprint.Text);
            Assert.Equal(0, r.Pi.Logins);
            Assert.False(w.InstallButton.IsEnabled);
            Assert.False(w.InstallButton.IsVisible);

            await w.Trust();
            Assert.False(w.TrustCard.IsVisible);
            Assert.Contains(Texts(w.PlanList), t => t.StartsWith("Add dial code 7926", StringComparison.Ordinal));
            Assert.Contains("Nothing has been changed yet", w.PreviewNote.Text);
            Assert.True(w.InstallButton.IsEnabled);
            Assert.False(r.Pi.Installed);
            Assert.DoesNotContain(r.Pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));

            Assert.True(await w.Install());
            Assert.Equal(OnlineSetupWindow.Page.Install, w.Current);
            Assert.True(r.Pi.Installed);
            Assert.Equal(6, Texts(w.StepList).Count(t => t == "✓"));
            Assert.True(w.ReadyCard.IsVisible);
            Assert.Equal("http://192.168.50.96:7926/", (w.PageLink.Content as TextBlock)?.Text);
            w.PageLink.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Assert.Equal(["http://192.168.50.96:7926/"], r.Opened);
            Assert.Equal("ready", r.States.Last());

            await w.GoTest();
            Assert.Equal(OnlineSetupWindow.Page.Test, w.Current);
            Assert.Equal(4, w.LastChecks.Count);
            Assert.All(w.LastChecks, c => Assert.True(c.Ok, c.Detail));
            Assert.Equal("All good: your Saturn can go online", w.TestSummaryTitle.Text);
            Assert.Equal(4, w.TestList.Children.Count);

            r.Pi.MatchmakerUp = false;                                         // one failure: its hint is shown
            await w.Test();
            Assert.Equal("One thing needs attention", w.TestSummaryTitle.Text);
            Assert.Equal("attention", r.States.Last());
            var bad = w.TestList.Children.OfType<Border>().Last();
            Assert.Contains("How to fix it", string.Concat(((bad.Child as DockPanel)!.Children[1] as StackPanel)!.Children.OfType<TextBlock>()
                                                         .Select(t => t.Inlines != null && t.Inlines.Count > 0 ? string.Concat(t.Inlines.OfType<Avalonia.Controls.Documents.Run>().Select(x => x.Text)) : t.Text)));
            return 0;
        });
    }

    [Fact]
    public async Task A_7926_route_elsewhere_shows_why_and_Install_stays_off()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Pi.Refuses = true;
            var w = r.Make();
            await w.Start(manage: false);
            await w.Trust();
            Assert.True(w.ProblemCard.IsVisible);
            Assert.Equal("Nothing will be installed", w.ProblemTitle.Text);
            Assert.Contains("far.example.net", w.ProblemText.Text);
            Assert.False(w.InstallButton.IsVisible);
            Assert.False(await w.Install());
            Assert.DoesNotContain(r.Pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));
            return 0;
        });
    }

    [Fact]
    public async Task Wrong_password_host_down_and_bad_fields_go_back_to_Where_with_the_reason()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            new KnownHosts(Path.Combine(r.Dir, "known-hosts.json")).Remember(new SshTarget("192.168.50.96", 2222, "pi"), r.Pi.HostKey);
            w.Password.Text = "nope";
            await w.Start(manage: false);
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.Contains("refused that username or password", w.WhereError.Text);
            Assert.Equal("", w.Password.Text);
            r.Pi.Down = true;
            w.Password.Text = r.Pi.Password;
            await w.Start(manage: false);
            Assert.Contains("Could not reach 192.168.50.96:2222", w.WhereError.Text);
            w.Password.Text = "";
            await w.Start(manage: false);
            Assert.Equal("Fix what is marked above, then continue.", w.WhereError.Text);
            w.SshPort.Text = "99999";
            w.Password.Text = "x";
            await w.Start(manage: false);
            Assert.Empty(r.Pi.Commands);
            return 0;
        });
    }

    [Fact]
    public async Task Another_Mac_is_set_up_over_SSH_without_sudo()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make(LocalOs.Windows, Platform.Mac);
            Assert.True(w.RemoteNetlinkDir.IsEffectivelyVisible);
            Assert.Contains("Remote Login", w.DetailText.Text);
            w.User.Text = "me";
            await w.Start(manage: false);
            await w.Trust();
            Assert.Equal([RemoteKind.Mac], r.Kinds);
            Assert.True(w.InstallButton.IsVisible);
            Assert.True(await w.Install());
            Assert.DoesNotContain(r.Pi.Commands, c => c.Contains("sudo", StringComparison.Ordinal));
            Assert.Contains("bash ~/aether-kit/install.sh", r.Pi.Commands);
            return 0;
        });
    }

    [Fact]
    public async Task Another_Windows_PC_gets_the_steps_the_kit_and_the_one_liner()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make(LocalOs.Linux, Platform.Windows);
            Assert.False(w.ConnectButton.IsEffectivelyVisible);
            Assert.True(w.OneLiner.IsEffectivelyVisible);
            Assert.Contains("install.ps1", w.OneLiner.Text);
            await w.CopyOneLiner();
            Assert.Equal([w.OneLiner.Text!], r.Copied);
            Assert.Equal("Copied", w.CopyButton.Content);
            r.Picked = r.Dir;
            await w.SaveKit();
            foreach (var f in SetupKit.PcFiles.Keys) Assert.True(File.Exists(Path.Combine(r.Dir, "aether-kit", f)), f);
            Assert.Contains(Path.Combine(r.Dir, "aether-kit"), w.SavedKit.Text);
            await w.Start(manage: false);                                       // nothing to connect to
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.Empty(r.Kinds);
            return 0;
        });
    }

    [Fact]
    public async Task This_computers_choices_are_checked_with_a_clear_message()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Python = new PythonCheck(null, "Python 3 was not found. Install it from python.org.");
            var w = r.Make(LocalOs.Windows, pick: null);
            await w.LookForPython();
            Assert.True(w.PythonLink.IsVisible);
            w.PythonLink.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Assert.Equal([PythonFinder.DownloadUrl], r.Opened);
            w.NetlinkDir.Text = r.Dir;                                          // no netlink.py there
            w.InstallRoot.Text = "not\\a\\full\\path";
            await w.Start(manage: false);
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.Empty(r.LocalMade);
            Assert.True(w.WhereError.IsVisible);

            r.Python = new PythonCheck("C:\\Python312\\python.exe", "Python 3.12");
            File.WriteAllText(Path.Combine(r.Dir, "netlink.py"), "");
            w.InstallRoot.Text = r.Dir;
            w.PythonPath.Text = "";
            await w.Start(manage: false);
            var o = Assert.Single(r.LocalMade);
            Assert.Equal((r.Dir, r.Python.Path, r.Dir), (o.InstallRoot, o.Python, o.NetlinkDir));   // no own tunnel wired: the old choice
            Assert.Equal(OnlineSetupWindow.Page.Preview, w.Current);
            Assert.True(w.InstallButton.IsVisible);
            return 0;
        });
    }

    [Fact]
    public void Where_updates_come_from_in_plain_words()
    {
        Assert.Contains("The helper updates itself", OnlineSetupWindow.UpdateText("channel"));
        Assert.Contains("from another source", OnlineSetupWindow.UpdateText("r11"));
        Assert.Contains("from an earlier Aether release", OnlineSetupWindow.UpdateText("aether"));
        foreach (var s in new[] { "channel", "r11", "aether" })
        {
            Assert.Contains("every 15 minutes", OnlineSetupWindow.UpdateText(s));
            Assert.DoesNotContain("R11", OnlineSetupWindow.UpdateText(s) + OnlineSetupWindow.SourceText(s));
        }
        Assert.Equal("Another source (set by hand)", OnlineSetupWindow.SourceText("r11"));
        foreach (var s in new[] { "channel", "r11", "aether" })
            Assert.DoesNotContain("Rudger", OnlineSetupWindow.UpdateText(s) + OnlineSetupWindow.SourceText(s));      // never named in a status line
    }

    [Fact]
    public async Task Manage_shows_the_status_the_update_switch_off_and_uninstalls_after_asking()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Pi.Installed = true;
            var w = r.Make();
            await w.Start(manage: true);
            await w.Trust();
            Assert.Equal(OnlineSetupWindow.Page.Manage, w.Current);
            Assert.Equal("Running", w.HelperValue.Text);
            Assert.Equal("7", w.VersionValue.Text);
            Assert.StartsWith("The lobby", w.RoomValue.Text);
            Assert.StartsWith("Dial codes OK, put back at ", w.RoutesValue.Text);
            Assert.EndsWith("(up to date)", w.UpdateValue.Text);
            Assert.Equal("Aether", w.SourceValue.Text);
            Assert.Equal("Updated from Aether automatically", w.UpdateTitle.Text);
            Assert.False(w.UpdateToggle.IsEnabled);                     // shows what the service does; not a choice here
            Assert.True(w.UpdateToggle.IsChecked);
            Assert.Contains("every 15 minutes", w.UpdateNote.Text);
            Assert.Contains("between games", w.UpdateNote.Text);
            Assert.DoesNotContain("after the switch", w.UpdateNote.Text + w.UpdateTitle.Text);
            Assert.Equal("ready", r.States.Last());

            await w.ShowLog();
            Assert.Contains("sbhelper version 7", w.LogText.Text);

            r.Answer = false;
            Assert.False(await w.Uninstall());
            Assert.True(r.Pi.Installed);
            r.Answer = true;
            Assert.True(await w.Uninstall());
            Assert.False(r.Pi.Installed);
            Assert.Equal("Not installed", w.HelperValue.Text);
            Assert.Contains("was removed", w.ManageNote.Text);
            Assert.Null(r.States.Last());
            return 0;
        });
    }

    [Fact]
    public async Task Update_from_Manage_runs_the_installer_again()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Pi.Installed = true;
            var w = r.Make();
            await w.Start(manage: true);
            await w.Trust();
            Assert.True(await w.Update());
            Assert.True(w.ReadyCard.IsVisible);
            Assert.Single(r.Pi.Commands, c => c == "sudo -S -p '' bash ~/aether-kit/install.sh");
            Assert.True(r.Pi.Commands.IndexOf("cd ~/aether-kit && AETHER_USER=$(id -un) bash install.sh --dry-run")
                        < r.Pi.Commands.IndexOf("sudo -S -p '' bash ~/aether-kit/install.sh"));
            return 0;
        });
    }

    static T WithSettings<T>(Func<string, T> f)
    {
        string path = Path.Combine(Path.GetTempPath(), $"vmcm-uisettings-{Guid.NewGuid():N}.json");
        UiSettings.PathOverrideForTests = path;
        VibeMenuCardManager.Core.Online.Setup.OwnTunnel.RootOverrideForTests = path + ".tunnel";     // nothing installed
        try { return f(path); }
        finally { UiSettings.PathOverrideForTests = null; VibeMenuCardManager.Core.Online.Setup.OwnTunnel.RootOverrideForTests = null; if (File.Exists(path)) File.Delete(path); }
    }

    [Fact]
    public async Task The_main_window_has_the_entry_with_its_badge_and_the_one_time_welcome_card()
    {
        await HeadlessApp.Run(() => Task.FromResult(WithSettings(path =>
        {
            var main = new MainWindow(removableDriveListForTests: () => []);
            var items = ((IEnumerable<object>)main.ViewsList.ItemsSource!).ToList();
            var entry = items.OfType<MainWindow.NavViewItem>().Single(i => i.Kind == MainWindow.LibraryView.OnlineSetup);
            Assert.Equal("Set up Aether Online", entry.Text);
            Assert.Equal("Not set up", entry.Badge);
            Assert.NotNull(entry.Logo);
            Assert.Contains("ONLINE", items);                                    // no card open: it has its own section
            Assert.True(main.OnlineWelcomeCard.IsVisible);
            main.OnlineWelcomeDismissButton.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Assert.False(main.OnlineWelcomeCard.IsVisible);
            main.Close();

            var again = new MainWindow(removableDriveListForTests: () => []);    // remembered
            Assert.False(again.OnlineWelcomeCard.IsVisible);
            again.Close();

            var s = UiSettings.Load();
            s.OnlineWelcomeDismissed = false;
            s.OnlineSetupState = "attention";
            s.Save();
            var third = new MainWindow(removableDriveListForTests: () => []);
            Assert.False(third.OnlineWelcomeCard.IsVisible);                    // set up already: no welcome
            Assert.Equal("Needs attention", ((IEnumerable<object>)third.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>()
                                                .Single(i => i.Kind == MainWindow.LibraryView.OnlineSetup).Badge);
            Assert.Equal(("Ready", "Green"), MainWindow.OnlineSetupBadge("ready"));
            third.Close();
            return 0;
        })));
    }

    [Fact]
    public async Task The_menu_the_sidebar_and_the_welcome_card_open_it()
    {
        await HeadlessApp.Run(async () =>
        {
            string path = Path.Combine(Path.GetTempPath(), $"vmcm-uisettings-{Guid.NewGuid():N}.json");
            UiSettings.PathOverrideForTests = path;
            try
            {
                var main = new MainWindow(removableDriveListForTests: () => []);
                var shown = new List<OnlineSetupWindow>();
                main.OnlineSetupPrompt = (_, w) => { shown.Add(w); return Task.CompletedTask; };
                await main.ShowOnlineSetup();
                main.OnlineWelcomeSetupButton.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
                main.ViewsList.SelectedItem = ((IEnumerable<object>)main.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>()
                                                  .Single(i => i.Kind == MainWindow.LibraryView.OnlineSetup);
                for (int i = 0; i < 5 && shown.Count < 3; i++) await Task.Yield();
                Assert.True(shown.Count >= 2);
                Assert.All(shown, w => Assert.Equal("Set up Aether Online", w.Title));
                Assert.False(main.OnlineWelcomeCard.IsVisible);                 // opening it counts as seen
                main.Close();
            }
            finally { UiSettings.PathOverrideForTests = null; if (File.Exists(path)) File.Delete(path); }
            return 0;
        });
    }

    // ---- Aether's own NetLink tunnel on this Windows PC: Manage's tunnel card ----

    sealed class TunnelChild(Action<string> line) : IChild
    {
        readonly TaskCompletionSource<int> _exit = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public bool Killed;
        public Task<int> Exited => _exit.Task;
        public void Say(string s) => line(s);
        public void Kill() { Killed = true; _exit.TrySetResult(-1); }
        public void Dispose() { }
    }

    sealed class TunnelLauncher : IChildLauncher
    {
        public readonly List<(ChildSpec Spec, TunnelChild Child)> Started = [];
        public IChild Start(ChildSpec spec, Action<string> line) { var c = new TunnelChild(line); Started.Add((spec, c)); return c; }
    }

    [Fact]
    public async Task Manage_on_Windows_installs_starts_and_stops_the_own_tunnel_with_its_live_log()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var ports = new Dictionary<string, PortState> { ["COM1"] = PortState.Free, ["COM3"] = PortState.Busy };
            var launcher = new TunnelLauncher();
            int installs = 0;
            string? installedWith = null;
            string? startedCom = null;
            var w = new OnlineSetupWindow(new OnlineSetupDeps
            {
                NewRemote = _ => throw new InvalidOperationException(),
                NewLocal = o => new LocalSetup(new LocalSetupTests.FakeRunner((_, _, _) => new(0, "", "")), o, delay: (_, _) => Task.CompletedTask),
                FindPython = _ => Task.FromResult(r.Python),
                ThisOs = LocalOs.Windows,
                CopyText = t => { r.Copied.Add(t); return Task.CompletedTask; },
                Tunnel = new OwnTunnelDeps
                {
                    Root = Path.Combine(r.Dir, "aether-netlink"),
                    Install = (py, _) => { installs++; installedWith = py; var d = Path.Combine(r.Dir, "aether-netlink", "tunnel"); Directory.CreateDirectory(d); File.WriteAllText(Path.Combine(d, "tunnel.py"), ""); return Task.FromResult(new TunnelDownload(new string('a', 40), "")); },
                    Ports = () => ports.Keys.ToList(),
                    CheckPort = c => ports[c],
                    NewSupervisor = com => { startedCom = com; return new TunnelSupervisor(launcher, [new ChildSpec("tunnel", "venv-python", ["tunnel.py"], r.Dir)], Path.Combine(r.Dir, "t.log")); },
                },
            });
            r.W = w;
            w.InstallRoot.Text = r.Dir;
            w.Show();
            await w.Start(manage: true);
            Assert.Equal(OnlineSetupWindow.Page.Manage, w.Current);
            Assert.True(w.TunnelCard.IsVisible);
            Assert.Equal(["COM1", "COM3"], w.TunnelPorts.Items.Cast<string>());

            Assert.True(await w.InstallTunnel());
            Assert.Equal(1, installs);
            Assert.Contains("The NetLink tunnel is installed", w.TunnelNote.Text);

            w.TunnelPorts.SelectedItem = "COM3";                   // the user's own netlink.py holds it
            Assert.False(await w.StartTunnel());
            Assert.Empty(launcher.Started);
            Assert.Contains("COM3", w.TunnelNote.Text);
            Assert.Contains("Close it", w.TunnelNote.Text);

            w.TunnelPorts.SelectedItem = "COM1";
            Assert.True(await w.StartTunnel());
            Assert.Equal("COM1", startedCom);
            Assert.Equal("venv-python", Assert.Single(launcher.Started).Spec.File);   // the venv's, never the user's Python
            Assert.Equal(r.Python.Path, installedWith);                                  // the user's Python only makes the venv
            Assert.False(w.TunnelStartButton.IsEnabled);
            Assert.True(w.TunnelStopButton.IsEnabled);
            launcher.Started[0].Child.Say("Modem found at COM1");
            Avalonia.Threading.Dispatcher.UIThread.RunJobs();
            Assert.Contains("[tunnel] Modem found at COM1", w.TunnelLog.Text);

            await w.CopyTunnelLog();
            Assert.Contains("[tunnel] Modem found at COM1", Assert.Single(r.Copied));

            await w.StopTunnel();
            Assert.True(launcher.Started[0].Child.Killed);
            Assert.True(w.TunnelStartButton.IsEnabled);
            return 0;
        });
    }

    [Fact]
    public async Task The_tunnel_card_is_only_on_Windows()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make(LocalOs.Linux, pick: null);
            Assert.False(w.TunnelCard.IsVisible);
            await Task.Yield();
            return 0;
        });
    }

    sealed class TunnelRig : IDisposable
    {
        public readonly Rig R = new();
        public readonly Dictionary<string, PortState> Ports = new() { ["COM1"] = PortState.Free, ["COM3"] = PortState.Busy };
        public readonly TunnelLauncher Launcher = new();
        public string? SavePath;
        public UiSettings? Settings;
        public Action<UiSettings>? SaveSettings;
        public int Installs;
        public string? InstallFails, VenvProblem;
        public OnlineHelperController? Shared;
        public LocalOptions? LastOptions;
        public OnlineSetupWindow W = null!;

        public async Task<OnlineSetupWindow> Make()
        {
            var tunnelDir = Path.Combine(R.Dir, "aether-netlink", "tunnel");
            Directory.CreateDirectory(tunnelDir);
            File.WriteAllText(Path.Combine(tunnelDir, "tunnel.py"), "");
            W = new OnlineSetupWindow(new OnlineSetupDeps
            {
                NewRemote = _ => throw new InvalidOperationException(),
                NewLocal = o => { LastOptions = o; return new LocalSetup(new LocalSetupTests.FakeRunner((_, args, _) =>
                {
                    if (!args.Contains("-DryRun"))                                  // the real install: the helper comes up
                    {
                        Directory.CreateDirectory(o.InstallDir);
                        File.WriteAllText(Path.Combine(o.InstallDir, "sbhelper_status.json"), $$"""{"state": "idle", "pid": {{Environment.ProcessId}}, "version": 7}""");
                    }
                    return new(0, "aether-install: would copy sbhelper.py and aether_service.py to X\n", "");
                }), o, delay: (_, _) => Task.CompletedTask); },
                FindPython = _ => Task.FromResult(R.Python),
                ThisOs = LocalOs.Windows,
                CopyText = t => { R.Copied.Add(t); return Task.CompletedTask; },
                Ask = (_, _) => Task.FromResult(true),
                SaveAs = _ => Task.FromResult(SavePath),
                Settings = Settings,
                SaveSettings = SaveSettings,
                Tunnel = new OwnTunnelDeps
                {
                    Root = Path.Combine(R.Dir, "aether-netlink"),
                    Install = (_, _) => { Installs++; return InstallFails != null ? Task.FromException<TunnelDownload>(new TunnelSetupException(InstallFails)) : Task.FromResult(new TunnelDownload(new string('a', 40), "")); },
                    CheckVenv = _ => Task.FromResult(VenvProblem),
                    Ports = () => Ports.Keys.ToList(),
                    CheckPort = c => Ports[c],
                    NewSupervisor = com => new TunnelSupervisor(Launcher, [new ChildSpec("tunnel", "venv-python", ["tunnel.py"], R.Dir)], Path.Combine(R.Dir, "t.log")),
                    Shared = Shared,
                },
            });
            R.W = W;
            W.InstallRoot.Text = R.Dir;
            W.Show();
            await W.Start(manage: true);
            return W;
        }

        public void Say(string line)
        {
            Launcher.Started[^1].Child.Say(line);
            Avalonia.Threading.Dispatcher.UIThread.RunJobs();
        }

        public void Dispose() => R.Dispose();
    }

    [Fact]
    public async Task The_tunnel_status_line_says_stopped_running_or_waiting_for_a_busy_port()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig();
            var w = await t.Make();
            Assert.Equal("Stopped", w.TunnelState.Text);
            w.TunnelPorts.SelectedItem = "COM3";
            Assert.False(await w.StartTunnel());
            Assert.Equal("Waiting: COM3 is in use by another program", w.TunnelState.Text);
            w.TunnelPorts.SelectedItem = "COM1";
            Assert.True(await w.StartTunnel());
            Assert.Equal("Running: helper ✓ tunnel ✓ (COM1)", w.TunnelState.Text);
            Assert.False(w.TunnelStartButton.IsEnabled);
            Assert.True(w.TunnelStopButton.IsEnabled);
            await w.StopTunnel();
            Assert.Equal("Stopped", w.TunnelState.Text);
            Assert.True(w.TunnelStartButton.IsEnabled);
            Assert.False(w.TunnelStopButton.IsEnabled);
            return 0;
        });
    }

    [Fact]
    public async Task The_COM_port_is_remembered()
    {
        // no UiSettings.PathOverrideForTests here: that static is shared with the UI tests running alongside (they all
        // dispatch onto the one headless UI thread), so holding or clearing it across awaits made their settings
        // reads and writes land in the wrong file; the window's save goes through a seam instead
        await HeadlessApp.Run(async () =>
        {
            var saved = new List<string?>();
            var s = new UiSettings { OnlineTunnelCom = "COM3" };
            using (var t = new TunnelRig { Settings = s, SaveSettings = x => saved.Add(x.OnlineTunnelCom) })
            {
                var w = await t.Make();
                Assert.Equal("COM3", w.TunnelPorts.SelectedItem);
                w.TunnelPorts.SelectedItem = "COM1";
                Assert.True(await w.StartTunnel());
                await w.StopTunnel();
            }
            Assert.Equal("COM1", s.OnlineTunnelCom);
            Assert.Contains("COM1", saved);
            return 0;
        });
    }

    [Fact]
    public async Task The_log_is_monospace_follows_new_lines_and_pauses_when_scrolled_up()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig();
            var w = await t.Make();
            Assert.Contains("Consolas", w.TunnelLog.FontFamily.ToString());
            Assert.True(await w.StartTunnel());
            t.Say("one");
            Assert.True(w.TunnelFollow.IsChecked);
            Assert.Equal(w.TunnelLog.Text!.Length, w.TunnelLog.CaretIndex);
            w.TunnelLog.CaretIndex = 0;
            w.TunnelLog.RaiseEvent(new Avalonia.Input.PointerWheelEventArgs(w.TunnelLog, new Avalonia.Input.Pointer(Avalonia.Input.Pointer.GetNextFreeId(), Avalonia.Input.PointerType.Mouse, true),
                w, default, 0, new Avalonia.Input.PointerPointProperties(), Avalonia.Input.KeyModifiers.None, new Avalonia.Vector(0, 1))
                { RoutedEvent = InputElement.PointerWheelChangedEvent });
            Assert.False(w.TunnelFollow.IsChecked);                     // scrolled up: paused
            t.Say("two");
            Assert.Contains("[tunnel] two", w.TunnelLog.Text);
            Assert.Equal(0, w.TunnelLog.CaretIndex);                    // stays where the user is reading
            w.TunnelFollow.IsChecked = true;                            // resume
            Assert.Equal(w.TunnelLog.Text!.Length, w.TunnelLog.CaretIndex);
            await w.StopTunnel();
            return 0;
        });
    }

    [Fact]
    public async Task The_log_is_copied_and_saved()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig();
            var w = await t.Make();
            Assert.True(await w.StartTunnel());
            t.Say("Modem found at COM1");
            await w.CopyTunnelLog();
            Assert.Contains("[tunnel] Modem found at COM1", Assert.Single(t.R.Copied));
            t.SavePath = Path.Combine(t.R.Dir, "saved.log");
            Assert.True(await w.SaveTunnelLog());
            Assert.Contains("[tunnel] Modem found at COM1", File.ReadAllText(t.SavePath));
            t.SavePath = null;                                          // cancelled
            Assert.False(await w.SaveTunnelLog());
            await w.StopTunnel();
            return 0;
        });
    }

    [Fact]
    public async Task On_Windows_the_wizard_has_no_netlink_folder_choice_and_installs_the_own_tunnel()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig();
            var w = await t.Make();
            Assert.False(w.NetlinkFieldVisible);
            w.NetlinkDir.Text = t.R.Dir;                                  // left over from before: never used on Windows
            await w.Start(manage: false);
            Assert.Null(t.LastOptions!.NetlinkDir);
            Assert.Equal(OnlineSetupWindow.Page.Preview, w.Current);
            Assert.True(await w.Install());
            Assert.Equal(1, t.Installs);
            Assert.Contains("The NetLink tunnel is installed", w.TunnelNote.Text);
            return 0;
        });
    }

    [Fact]
    public async Task Off_Windows_the_netlink_folder_choice_stays()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make(LocalOs.Linux, pick: null);
            Assert.True(w.NetlinkFieldVisible);
            await Task.Yield();
            return 0;
        });
    }

    [Fact]
    public async Task Uninstall_on_Windows_stops_the_tunnel_and_deletes_its_folder()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig();
            var w = await t.Make();
            Assert.True(await w.StartTunnel(), w.TunnelNote.Text + " | " + w.TunnelState.Text);
            Assert.True(await w.Uninstall(), w.ManageNote.Text);                  // the reason, if it ever fails
            Assert.True(t.Launcher.Started[0].Child.Killed);
            Assert.False(Directory.Exists(Path.Combine(t.R.Dir, "aether-netlink")));
            Assert.Equal("Stopped", w.TunnelState.Text);
            return 0;
        });
    }

    [Fact]
    public async Task A_Python_without_venv_support_is_refused_before_anything_is_installed()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig { VenvProblem = "C:\\Python312\\python.exe cannot make a virtual environment" };
            var w = await t.Make();
            await w.Start(manage: false);
            Assert.Equal(OnlineSetupWindow.Page.Where, w.Current);
            Assert.True(w.FieldProblemShown("python"));
            Assert.Contains("virtual environment", w.FieldProblemText("python"));       // the rig's own stand-in text
            Assert.Equal(0, t.Installs);
            return 0;
        });
    }

    [Fact]
    public async Task A_failed_venv_install_is_said_plainly_and_Install_does_not_report_ready()
    {
        await HeadlessApp.Run(async () =>
        {
            using var t = new TunnelRig { InstallFails = "The tunnel's packages (pyserial, requests, pystun3) did not install into its virtual environment: no network" };
            var w = await t.Make();
            await w.Start(manage: false);
            Assert.False(await w.Install());
            Assert.Contains("did not install into its virtual environment", w.TunnelNote.Text);
            return 0;
        });
    }

    [Fact]
    public async Task The_top_bar_and_Manage_share_one_tunnel_and_closing_Manage_leaves_it_running()
    {
        await HeadlessApp.Run(async () =>
        {
            using var first = new TunnelRig();
            var w1 = await first.Make();
            var ctl = w1.TunnelController!;
            Assert.True(await w1.StartTunnel());
            Assert.Equal(HelperState.Running, ctl.State);
            using var second = new TunnelRig { Shared = ctl };
            var w2 = await second.Make();
            Assert.Same(ctl, w2.TunnelController);
            Assert.Equal("Running: helper ✓ tunnel ✓ (COM1)", w2.TunnelState.Text);   // the same tunnel, not a second one
            Assert.True(await w2.StartTunnel());
            Assert.Single(first.Launcher.Started);
            w2.Close();
            Assert.True(ctl.Running);                                                  // a shared one is not stopped
            await ctl.StopAsync();
            return 0;
        });
    }
}
