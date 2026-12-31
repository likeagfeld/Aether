// Aether Card Manager, GPL-3.0-or-later.
// The Online helper pill and the wizard on a Mac or Linux PC, headless, where a log-in item (not the Card Manager) runs
// the helper and the tunnel: a Card Manager that opens while it runs shows it running and restarts nothing; Stop and
// Start drive it; a port this account may not open says the one command; no "start when the Card Manager opens" box
// (it starts at log-in); the wizard shows no Python, folder, netlink or password field. A fake stands in for the
// log-in item.
using Avalonia.Controls;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.UI;
using Platform = VibeMenuCardManager.UI.OnlineSetupWindow.Platform;

namespace VibeMenuCardManager.Tests.UI;

public class UnixOnlineHelperTests
{
    sealed class FakeRun(string port, Rig rig) : IHelperRun
    {
        public event Action<string>? Line;
        public bool Running { get; private set; }
        public string? Failure => null;
        public IReadOnlyList<string> Lines() => ["2026-12-23 10:00:00 [aether] starting"];
        public IReadOnlyList<string> Names => ["online"];
        public Task<bool> StartAsync(CancellationToken ct = default) { rig.Started.Add(port); rig.ItemRuns = Running = true; Line?.Invoke("up"); return Task.FromResult(true); }
        public Task StopAsync() { rig.Stops++; rig.ItemRuns = Running = false; return Task.CompletedTask; }
    }

    sealed class FakeOwn(string root) : ISetupTarget
    {
        public string Name => "this Mac";
        public string? PageUrl => null;
        public void Dispose() { }
        public Task<SetupPlan> PreviewAsync(CancellationToken ct = default) { var p = new SetupPlan(); p.Steps.Add("Download Python 3.12.10 (checked)."); return Task.FromResult(p); }
        public Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
        {
            progress.Report(new SetupStep("login", "Start it when you log in", StepState.Done));
            Directory.CreateDirectory(Path.Combine(root, "tunnel"));
            File.WriteAllText(Path.Combine(root, "tunnel", "tunnel.py"), "");
            return Task.FromResult(true);
        }
        public Task<List<SetupCheck>> TestAsync(CancellationToken ct = default) => Task.FromResult(new List<SetupCheck>());
        public Task<SetupStatus> StatusAsync(CancellationToken ct = default) => Task.FromResult(new SetupStatus { Installed = true });
        public Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default) => Task.FromResult((true, "Removed."));
        public Task<string> LogAsync(CancellationToken ct = default) => Task.FromResult("");
    }

    sealed class Rig : IDisposable
    {
        public readonly string Dir = Path.Combine(Path.GetTempPath(), "aether-ubar-" + Guid.NewGuid().ToString("N")[..8]);
        public string Root => Path.Combine(Dir, "aether-netlink");
        public readonly Dictionary<string, PortState> Ports = new() { ["/dev/ttyACM0"] = PortState.Free, ["/dev/ttyUSB0"] = PortState.Free };
        public readonly UiSettings Settings = new();
        public readonly List<string> Started = [], Chosen = [];
        public int Stops, PythonLookups;
        /// <summary>The log-in item runs (it started at log-in), on this port.</summary>
        public bool ItemRuns;
        public string ItemPort = "/dev/ttyACM0";
        public OnlineHelperController Ctl = null!;

        public Rig(bool installed = true)
        {
            if (!installed) return;
            Directory.CreateDirectory(Path.Combine(Root, "tunnel"));
            File.WriteAllText(Path.Combine(Root, "tunnel", "tunnel.py"), "");
        }

        public OwnTunnelDeps Deps() => new()
        {
            Root = Root,
            Install = (_, _) => throw new NotSupportedException(),
            Ports = () => Ports.Keys.ToList(),
            CheckPort = c => Ports.GetValueOrDefault(c, PortState.Missing),
            ExplainPort = (c, s) => s == PortState.Denied ? $"This account may not use the modem at {c} yet. Run this once in a terminal, then log out and back in:\n\nsudo usermod -aG dialout sam" : c + " is not on this computer.",
            StartsAtLogin = true,
            RunningPort = () => Task.FromResult(ItemRuns ? ItemPort : null),
            PortChosen = Chosen.Add,
            NewSupervisor = com => new FakeRun(com, this),
            NewSetup = () => Task.FromResult<ISetupTarget>(new FakeOwn(Root)),
            DetectModem = () => "/dev/ttyACM0",
        };

        public OnlineHelperBar Bar(LocalOs os = LocalOs.Linux)
        {
            Ctl = new OnlineHelperController(Deps(), Settings, _ => { });
            return new OnlineHelperBar(new OnlineHelperBarDeps
            {
                Controller = Ctl, Os = os, Settings = Settings, SaveSettings = _ => { },
                OpenSetup = () => Task.CompletedTask, Ask = (_, _) => Task.FromResult(true),
            });
        }

        public void Dispose() { if (Directory.Exists(Dir)) Directory.Delete(Dir, true); }
    }

    static void Pump() => Dispatcher.UIThread.RunJobs();

    [Fact]
    public async Task A_Card_Manager_that_opens_while_the_login_item_runs_shows_it_running_and_restarts_nothing()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig { ItemRuns = true };
            var b = r.Bar();
            await b.OnOpenedAsync();
            Pump();
            Assert.Equal("Online helper: Running · /dev/ttyACM0", b.PillText.Text);
            Assert.Equal("Green", b.PillColor);
            Assert.Equal(["/dev/ttyACM0"], r.Started);                    // taken up once, on the port it runs on
            Assert.Equal(0, r.Stops);
            Assert.Equal("/dev/ttyACM0", b.PortCombo.SelectedItem);
            return 0;
        });
    }

    [Fact]
    public async Task A_login_item_running_before_a_port_was_chosen_says_to_choose_it()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig { ItemRuns = true, ItemPort = "" };
            var b = r.Bar();
            await b.OnOpenedAsync();
            Pump();
            Assert.Equal("Online helper: Running · no modem port", b.PillText.Text);
            Assert.Contains("⚙", ToolTip.GetTip(b.Pill) as string);
            return 0;
        });
    }

    [Fact]
    public async Task A_stopped_login_item_is_not_started_by_opening_the_Card_Manager()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Settings.OnlineAutoStart = true;                             // a setting carried over from Windows means nothing here
            var b = r.Bar();
            await b.OnOpenedAsync();
            Pump();
            Assert.Equal("Online helper: Stopped", b.PillText.Text);
            Assert.Empty(r.Started);
            return 0;
        });
    }

    [Fact]
    public async Task One_click_stops_it_and_one_click_starts_it_on_the_chosen_port()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig { ItemRuns = true };
            var b = r.Bar();
            await b.OnOpenedAsync();
            await b.ClickPill();
            Pump();
            Assert.Equal(1, r.Stops);
            Assert.False(r.ItemRuns);
            Assert.Equal("Online helper: Stopped", b.PillText.Text);
            b.PortCombo.SelectedItem = "/dev/ttyUSB0";
            await b.ClickPill();
            Pump();
            Assert.Equal("/dev/ttyUSB0", r.Started[^1]);
            Assert.Equal("Online helper: Running · /dev/ttyUSB0", b.PillText.Text);
            return 0;
        });
    }

    [Fact]
    public async Task A_port_this_account_may_not_open_is_refused_with_the_one_command()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            r.Ports["/dev/ttyACM0"] = PortState.Denied;
            var b = r.Bar();
            b.PortCombo.SelectedItem = "/dev/ttyACM0";
            await b.ClickPill();
            Pump();
            Assert.Empty(r.Started);
            Assert.Equal("Warn", b.PillColor);
            Assert.Contains("sudo usermod -aG dialout sam", b.PartsStatus.Text);
            Assert.Contains("log out and back in", ToolTip.GetTip(b.Pill) as string);
            return 0;
        });
    }

    [Fact]
    public async Task The_gear_has_the_modems_port_and_no_start_with_the_Card_Manager_box()
    {
        await HeadlessApp.Run(() =>
        {
            using var r = new Rig();
            var b = r.Bar(LocalOs.Mac);
            Assert.True(b.PortRow.IsVisible);
            Assert.False(b.AutoStartCheck.IsVisible);
            Assert.Equal("Modem's port", ((TextBlock)b.PortRow.Children[0]).Text);
            return Task.FromResult(0);
        });
    }

    [Theory]
    [InlineData(LocalOs.Mac, Platform.Mac)]
    [InlineData(LocalOs.Linux, Platform.Linux)]
    public async Task The_wizard_asks_for_no_Python_folder_netlink_folder_or_password(LocalOs os, Platform p)
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig(installed: false);
            r.Ctl = new OnlineHelperController(r.Deps(), r.Settings, _ => { });
            var w = new OnlineSetupWindow(new OnlineSetupDeps
            {
                NewRemote = _ => throw new InvalidOperationException(),
                NewLocal = _ => throw new InvalidOperationException("install.sh is never run on this computer"),
                FindPython = _ => { r.PythonLookups++; return Task.FromResult(new PythonCheck(null, "none")); },
                ThisOs = os, Ask = (_, _) => Task.FromResult(true), Settings = r.Settings, SaveSettings = _ => { },
                Tunnel = r.Deps(),
            });
            w.Choose(p);
            w.Show();
            await Task.Yield();
            Assert.False(w.PythonFieldVisible);
            Assert.False(w.RootFieldVisible);
            Assert.False(w.NetlinkFieldVisible);
            Assert.False(w.SudoPassword.IsEffectivelyVisible);
            Assert.Contains("your password is never asked for", w.DetailText.Text);
            Assert.Contains("starts when you log in", w.DetailText.Text);

            await w.Start(manage: false);
            Assert.Equal(OnlineSetupWindow.Page.Preview, w.Current);
            Assert.Equal(0, r.PythonLookups);
            Assert.True(await w.Install());
            Assert.True(w.PortStep.IsVisible);
            Assert.Equal("/dev/ttyACM0", w.PortStepCombo.SelectedItem);
            r.ItemRuns = true;                                             // the set-up's last step started the log-in item
            await w.ConfirmPort();
            await Task.Yield();
            Assert.Equal(["/dev/ttyACM0"], r.Started);                     // the window shows it running
            Assert.Equal(["/dev/ttyACM0"], r.Chosen);                      // written where the log-in item's runner reads it
            Assert.Equal("/dev/ttyACM0", r.Settings.OnlineTunnelCom);
            w.Close();
            Assert.Equal(0, r.Stops);                                      // closing the window stops nothing
            return 0;
        });
    }
}
