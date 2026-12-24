// Aether Card Manager, GPL-3.0-or-later.
// The top bar's Online helper pill and its gear popup, headless, with fake child processes and a fake port list
// (never a real modem or process): every pill state, one click starting or stopping the helper and tunnel together,
// "Set up Aether Online" when nothing is installed, the popup's controls, the COM-change prompt, auto-start on open,
// Mac/Linux showing the installed helper only; and in the main window, the pill beside Save changes and the close prompt.
using Avalonia.Controls;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class OnlineHelperBarTests
{
    sealed class Child(Action<string> line) : IChild
    {
        readonly TaskCompletionSource<int> _exit = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public bool Killed;
        public Task<int> Exited => _exit.Task;
        public void Say(string s) => line(s);
        public void Kill() { Killed = true; _exit.TrySetResult(-1); }
        public void Dispose() { }
    }

    sealed class Launcher : IChildLauncher
    {
        public readonly List<(ChildSpec Spec, Child Child)> Started = [];
        public IChild Start(ChildSpec spec, Action<string> line) { var c = new Child(line); Started.Add((spec, c)); return c; }
    }

    sealed class Rig : IDisposable
    {
        public readonly string Dir = Path.Combine(Path.GetTempPath(), "aether-bar-" + Guid.NewGuid().ToString("N")[..8]);
        public readonly Dictionary<string, PortState> Ports = new() { ["COM1"] = PortState.Free, ["COM3"] = PortState.Free, ["COM4"] = PortState.Free };
        public readonly Launcher L = new();
        public readonly UiSettings Settings = new();
        public readonly List<string> Asked = [], Copied = [], Calls = [];
        public bool Answer = true;
        public int SetupOpened;
        public OnlineHelperController Ctl = null!;
        public OnlineHelperBar Bar = null!;
        public List<Window> Shown = [];
        public SetupStatus? MacStatus;
        public bool HelperPortTaken;

        public Rig(bool installed = true)
        {
            if (installed)
            {
                Directory.CreateDirectory(Path.Combine(Dir, "aether-netlink", "tunnel"));
                File.WriteAllText(Path.Combine(Dir, "aether-netlink", "tunnel", "tunnel.py"), "");
            }
        }

        public OnlineHelperBar Make(LocalOs os = LocalOs.Windows)
        {
            Ctl = new OnlineHelperController(new OwnTunnelDeps
            {
                Root = Path.Combine(Dir, "aether-netlink"),
                Install = (_, _) => Task.FromResult(new TunnelDownload(new string('a', 40), "")),
                Ports = () => Ports.Keys.ToList(),
                CheckPort = c => Ports[c],
                HelperPortInUse = () => HelperPortTaken,
                NewSupervisor = com => new TunnelSupervisor(L, [new ChildSpec("helper", "venv-python", ["h"], Dir), new ChildSpec("tunnel", "venv-python", ["t", com], Dir)], Path.Combine(Dir, "t.log")),
            }, Settings, _ => { });
            Bar = new OnlineHelperBar(new OnlineHelperBarDeps
            {
                Controller = os == LocalOs.Windows ? Ctl : null,
                Os = os,
                Settings = Settings,
                SaveSettings = _ => Calls.Add("save"),
                OpenSetup = () => { SetupOpened++; return Task.CompletedTask; },
                Ask = (t, _) => { Asked.Add(t); return Task.FromResult(Answer); },
                Update = () => { Calls.Add("update"); return Task.CompletedTask; },
                Repair = () => { Calls.Add("repair"); return Task.CompletedTask; },
                Uninstall = () => { Calls.Add("uninstall"); return Task.CompletedTask; },
                HelperStatus = () => Task.FromResult(MacStatus),
                CopyText = t => { Copied.Add(t); return Task.CompletedTask; },
                ShowWindow = w => { Shown.Add(w); return Task.CompletedTask; },
            });
            return Bar;
        }

        public void Dispose() { if (Directory.Exists(Dir)) Directory.Delete(Dir, true); }
    }

    static void Pump() => Dispatcher.UIThread.RunJobs();

    [Fact]
    public async Task The_pill_shows_each_state_and_one_click_starts_or_stops_both()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var b = r.Make();
            Assert.Equal("Online helper: Stopped", b.PillText.Text);
            Assert.Equal("Placeholder", b.PillColor);
            b.PortCombo.SelectedItem = "COM3";
            await b.ClickPill();
            Pump();
            Assert.Equal("Online helper: Running · COM3", b.PillText.Text);
            Assert.Equal("Green", b.PillColor);
            Assert.Equal(["helper", "tunnel"], r.L.Started.Select(s => s.Spec.Name));   // both, together
            Assert.Equal("helper ✓ tunnel ✓", b.PartsStatus.Text);
            await b.ClickPill();
            Pump();
            Assert.All(r.L.Started, s => Assert.True(s.Child.Killed));
            Assert.Equal("Online helper: Stopped", b.PillText.Text);
            return 0;
        });
    }

    [Fact]
    public async Task Starting_is_amber_and_disabled_and_a_busy_port_is_refused()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var b = r.Make();
            r.Ctl.Changed += () => { if (r.Ctl.State == HelperState.Starting) { b.Render(); Assert.Equal("Online helper: Starting…", b.PillText.Text); Assert.Equal("Gold", b.PillColor); Assert.False(b.Pill.IsEnabled); } };
            r.Ports["COM3"] = PortState.Busy;
            b.PortCombo.SelectedItem = "COM3";
            await b.ClickPill();
            Pump();
            Assert.Equal("Online helper: COM3 busy", b.PillText.Text);
            Assert.Equal("Warn", b.PillColor);
            Assert.Empty(r.L.Started);                                                  // never a second copy on a held port
            Assert.Contains("Close it", ToolTip.GetTip(b.Pill) as string);
            r.Ports["COM3"] = PortState.Free;
            await b.ClickPill();
            Pump();
            Assert.Equal("Online helper: Running · COM3", b.PillText.Text);
            await r.Ctl.StopAsync();
            return 0;
        });
    }

    [Fact]
    public async Task A_helper_port_held_by_another_program_is_refused_with_the_reason()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig { HelperPortTaken = true };
            var b = r.Make();
            b.PortCombo.SelectedItem = "COM3";
            await b.ClickPill();
            Pump();
            Assert.Empty(r.L.Started);                                                  // never two helpers on 20011
            Assert.Equal("Warn", b.PillColor);
            Assert.Contains("in the helper's way", ToolTip.GetTip(b.Pill) as string);
            return 0;
        });
    }

    [Fact]
    public async Task Nothing_installed_reads_Set_up_Aether_Online_and_opens_the_wizard()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig(installed: false);
            var b = r.Make();
            Assert.Equal("Set up Aether Online", b.PillText.Text);
            await b.ClickPill();
            Assert.Equal(1, r.SetupOpened);
            Assert.Empty(r.L.Started);
            return 0;
        });
    }

    [Fact]
    public async Task The_popup_lists_the_ports_refreshes_and_remembers_the_choice()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Settings.OnlineTunnelCom = "COM4";
            var b = r.Make();
            Assert.Equal(["COM1", "COM3", "COM4"], b.PortCombo.Items.Cast<string>());
            Assert.Equal("COM4", b.PortCombo.SelectedItem);                           // remembered
            r.Ports["COM7"] = PortState.Free;
            b.RefreshPortsButton.RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
            Assert.Contains("COM7", b.PortCombo.Items.Cast<string>());
            Assert.Equal("COM4", b.PortCombo.SelectedItem);
            await b.ChoosePortAsync("COM1");                                            // not running: no question
            Assert.Empty(r.Asked);
            Assert.Equal("COM1", r.Settings.OnlineTunnelCom);
            Assert.Contains("save", r.Calls);
            return 0;
        });
    }

    [Fact]
    public async Task Changing_the_port_while_running_asks_and_never_switches_silently()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var b = r.Make();
            b.PortCombo.SelectedItem = "COM3";
            await b.ClickPill();
            r.Answer = false;
            await b.ChoosePortAsync("COM4");
            Assert.Equal(["Restart the tunnel on COM4?"], r.Asked);
            Assert.Equal("COM3", b.PortCombo.SelectedItem);                            // declined: back to the running port
            Assert.Equal("COM3", r.Ctl.Com);
            Assert.Equal(2, r.L.Started.Count);
            r.Answer = true;
            await b.ChoosePortAsync("COM4");
            Pump();
            Assert.Equal("COM4", r.Ctl.Com);
            Assert.True(r.Ctl.Running);
            Assert.Equal(4, r.L.Started.Count);                                         // stopped, then started on COM4
            Assert.True(r.L.Started[1].Child.Killed);
            Assert.Equal("Online helper: Running · COM4", b.PillText.Text);
            await r.Ctl.StopAsync();
            return 0;
        });
    }

    [Fact]
    public async Task Start_when_the_Card_Manager_opens_is_off_by_default_and_starts_when_ticked()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var b = r.Make();
            Assert.False(b.AutoStartCheck.IsChecked);
            await b.OnOpenedAsync();
            Assert.Empty(r.L.Started);
            b.AutoStartCheck.IsChecked = true;
            Assert.True(r.Settings.OnlineAutoStart);
            Assert.Contains("save", r.Calls);
            r.Settings.OnlineTunnelCom = "COM3";
            await b.OnOpenedAsync();
            Assert.Equal("COM3", r.Ctl.Com);
            Assert.True(r.Ctl.Running);
            await r.Ctl.StopAsync();

            using var busy = new Rig();                                                 // a busy port at start: just the red pill
            busy.Settings.OnlineAutoStart = true;
            busy.Settings.OnlineTunnelCom = "COM3";
            busy.Ports["COM3"] = PortState.Busy;
            var bb = busy.Make();
            await bb.OnOpenedAsync();
            Pump();
            Assert.Equal("Online helper: COM3 busy", bb.PillText.Text);
            Assert.Empty(busy.Asked);
            return 0;
        });
    }

    [Fact]
    public async Task Show_log_opens_the_live_log_with_Copy()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var b = r.Make();
            b.PortCombo.SelectedItem = "COM3";
            await b.ClickPill();
            r.L.Started[1].Child.Say("Modem found at COM3");
            await b.ShowLog();
            Pump();
            var log = Assert.IsType<HelperLogWindow>(Assert.Single(r.Shown));
            Assert.Contains("[tunnel] Modem found at COM3", log.LogBox.Text);
            r.L.Started[0].Child.Say("listening");
            Pump();
            Assert.Contains("[helper] listening", log.LogBox.Text);                     // live
            Assert.Contains("Consolas", log.LogBox.FontFamily.ToString());
            await log.Copy();
            Assert.Contains("[tunnel] Modem found at COM3", Assert.Single(r.Copied));
            await r.Ctl.StopAsync();
            log.Close();
            return 0;
        });
    }

    [Fact]
    public async Task Updates_repair_and_uninstall_are_offered_and_the_last_two_are_confirmed()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var b = r.Make();
            await b.CheckForUpdates();
            Assert.Equal(["update"], r.Calls);
            r.Answer = false;
            await b.RepairAsync();
            await b.UninstallAsync();
            Assert.Equal(["update"], r.Calls);                                          // declined: nothing done
            Assert.Equal(2, r.Asked.Count);
            r.Answer = true;
            await b.RepairAsync();
            await b.UninstallAsync();
            Assert.Equal(["update", "repair", "uninstall"], r.Calls);
            return 0;
        });
    }

    [Fact]
    public async Task On_Mac_and_Linux_it_shows_the_installed_helper_and_no_COM_or_tunnel_controls()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.MacStatus = new SetupStatus { Installed = true, Running = true };
            var b = r.Make(LocalOs.Linux);
            await b.RefreshAsync();
            Assert.Equal("Online helper: Running", b.PillText.Text);
            Assert.False(b.PortRow.IsVisible);
            Assert.False(b.AutoStartCheck.IsVisible);
            await b.ClickPill();
            Assert.Equal(1, r.SetupOpened);                                             // its Manage page, never a tunnel
            Assert.Empty(r.L.Started);
            r.MacStatus = new SetupStatus { Installed = true, Running = false };
            await b.RefreshAsync();
            Assert.Equal("Online helper: Stopped", b.PillText.Text);
            r.MacStatus = null;
            await b.RefreshAsync();
            Assert.Equal("Set up Aether Online", b.PillText.Text);
            return 0;
        });
    }

    // ---- in the main window ----

    static (MainWindow W, Rig R) MainWithHelper(bool running)
    {
        var r = new Rig();
        r.Make();
        var w = new MainWindow(removableDriveListForTests: () => []);
        w.UseOnlineHelperForTests(r.Ctl);
        w.Show();
        if (running) { r.Bar.PortCombo.SelectedItem = "COM3"; r.Ctl.StartAsync("COM3").GetAwaiter().GetResult(); }
        Pump();
        return (w, r);
    }

    static string SetupBadge(MainWindow w) => ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>()
        .Single(i => i.Kind == MainWindow.LibraryView.OnlineSetup).Badge!;

    [Fact]
    public async Task The_setup_badge_and_the_welcome_card_follow_this_PCs_helper_not_a_stale_saved_state()
    {
        await HeadlessApp.Run(async () =>
        {
            string path = Path.Combine(Path.GetTempPath(), $"vmcm-uisettings-{Guid.NewGuid():N}.json");
            UiSettings.PathOverrideForTests = path;
            try
            {
                foreach (var saved in new string?[] { null, "attention" })      // set up elsewhere, or a test that failed once
                {
                    var s = UiSettings.Load();
                    s.OnlineSetupState = saved;
                    s.OnlineWelcomeDismissed = false;
                    s.Save();
                    var (w, r) = MainWithHelper(running: true);
                    using (r)
                    {
                        Assert.Equal("Ready", SetupBadge(w));
                        Assert.False(w.OnlineWelcomeCard.IsVisible);
                        w.Close();
                    }
                }
                var (w2, r2) = MainWithHelper(running: false);                  // installed, its port held by another program
                using (r2)
                {
                    r2.Ports["COM4"] = PortState.Busy;
                    await r2.Ctl.StartAsync("COM4");
                    Pump();
                    Assert.Equal("Needs attention", SetupBadge(w2));
                    w2.Close();
                }
            }
            finally { UiSettings.PathOverrideForTests = null; if (File.Exists(path)) File.Delete(path); }
            return 0;
        });
    }

    [Fact]
    public async Task The_pill_and_gear_sit_next_to_Save_changes_on_every_screen()
    {
        await HeadlessApp.Run(async () =>
        {
            var (w, r) = MainWithHelper(running: false);
            using var _ = r;
            var bar = w.OnlineBar;
            var parent = Assert.IsAssignableFrom<Panel>(w.SaveChangesButton.Parent);
            Assert.Same(parent, bar.Parent);
            Assert.Equal(parent.Children.IndexOf(w.SaveChangesButton) + 1, parent.Children.IndexOf(bar));
            Assert.Same(r.Ctl, bar.Controller);
            Assert.Equal("Online helper: Stopped", bar.PillText.Text);
            w.Close();
            await Task.Yield();
            return 0;
        });
    }

    [Fact]
    public async Task Closing_while_running_asks_stop_keep_running_or_cancel()
    {
        await HeadlessApp.Run(async () =>
        {
            foreach (var (decision, closes, stops) in new[]
                     {
                         (MainWindow.HelperCloseDecision.Cancel, false, false),
                         (MainWindow.HelperCloseDecision.Stop, true, true),
                         (MainWindow.HelperCloseDecision.KeepRunning, true, false),
                     })
            {
                var (w, r) = MainWithHelper(running: true);
                using var _ = r;
                int asked = 0;
                bool closed = false;
                w.Closed += (_, _) => closed = true;
                w.HelperCloseAsk = _ => { asked++; return Task.FromResult(decision); };
                w.Close();
                for (int i = 0; i < 50 && closed != closes; i++) { await Task.Delay(10); Pump(); }
                Assert.Equal(1, asked);
                Assert.Equal(closes, closed);
                Assert.Equal(!stops, r.Ctl.Running);
                if (!closed) { await r.Ctl.StopAsync(); w.Close(); Pump(); }
                else if (r.Ctl.Running) await r.Ctl.StopAsync();
            }

            var (w2, r2) = MainWithHelper(running: false);                               // not running: no question
            using var __ = r2;
            int asked2 = 0;
            bool closed2 = false;
            w2.Closed += (_, _) => closed2 = true;
            w2.HelperCloseAsk = _ => { asked2++; return Task.FromResult(MainWindow.HelperCloseDecision.Cancel); };
            w2.Close();
            Pump();
            Assert.Equal(0, asked2);
            Assert.True(closed2);
            return 0;
        });
    }
}
