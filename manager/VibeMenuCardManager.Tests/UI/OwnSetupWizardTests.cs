// Aether Card Manager, GPL-3.0-or-later.
// The Windows wizard with Aether's own tunnel, headless, against a fake setup target: no Python, folder or netlink
// fields (the Card Manager brings its own Python), Install with a line per step, then the modem's COM port found and
// confirmed (with the firewall heads-up) before Test, Repair and Uninstall through the same target.
using Avalonia.Controls;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.UI;
using Platform = VibeMenuCardManager.UI.OnlineSetupWindow.Platform;

namespace VibeMenuCardManager.Tests.UI;

public class OwnSetupWizardTests
{
    sealed class FakeRun(string port, Rig rig) : IHelperRun
    {
        public event Action<string>? Line;
        public bool Running { get; private set; }
        public string? Failure => null;
        public IReadOnlyList<string> Lines() => [];
        public IReadOnlyList<string> Names => ["helper", "tunnel"];
        public Task<bool> StartAsync(CancellationToken ct = default) { rig.Started.Add(port); Running = true; Line?.Invoke("up"); return Task.FromResult(true); }
        public Task StopAsync() { Running = false; return Task.CompletedTask; }
    }

    sealed class FakeOwn(string root) : ISetupTarget
    {
        public int Installs, Uninstalls;
        /// <summary>What the real set-up does first: it stops the helper and the tunnel before it replaces their files.</summary>
        public Func<Task> Stop = () => Task.CompletedTask;
        public Func<bool> Up = () => false;
        public bool Fail;
        public string Name => "this Windows PC";
        public string? PageUrl => null;
        public void Dispose() { }
        public Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
        {
            var p = new SetupPlan();
            p.Steps.Add("Download Python 3.12.10 (python.org's own package, checked).");
            p.Steps.Add("Nothing else on this PC changes.");
            return Task.FromResult(p);
        }
        public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
        {
            Installs++;
            await Stop();
            foreach (var id in new[] { "python", "tunnel", "config", "packages", "helper" })
            {
                progress.Report(new SetupStep(id, "step " + id, StepState.Running));
                if (Fail && id == "packages") { progress.Report(new SetupStep(id, "step " + id, StepState.Failed, "pip could not reach PyPI")); return false; }
                progress.Report(new SetupStep(id, "step " + id, StepState.Done));
            }
            Directory.CreateDirectory(Path.Combine(root, "tunnel"));
            File.WriteAllText(Path.Combine(root, "tunnel", "tunnel.py"), "");
            return true;
        }
        public Task<List<SetupCheck>> TestAsync(CancellationToken ct = default) => Task.FromResult(new List<SetupCheck> { new("The helper is running", Up(), "") });
        public Task<SetupStatus> StatusAsync(CancellationToken ct = default) =>
            Task.FromResult(new SetupStatus { Installed = File.Exists(Path.Combine(root, "tunnel", "tunnel.py")), Running = false });
        public Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default) { Uninstalls++; return Task.FromResult((true, "Removed.")); }
        public Task<string> LogAsync(CancellationToken ct = default) => Task.FromResult("");
    }

    sealed class Rig : IDisposable
    {
        public readonly string Dir = Path.Combine(Path.GetTempPath(), "aether-ownwiz-" + Guid.NewGuid().ToString("N")[..8]);
        public FakeOwn Own = null!;
        public string? Detected = "COM4";
        public int PythonLookups;
        public PortState Port = PortState.Free;
        /// <summary>The ports the helper and the tunnel were started on, in order.</summary>
        public readonly List<string> Started = [];
        public bool Up => W.TunnelController!.Running;
        public readonly UiSettings Settings = new();
        public OnlineSetupWindow W = null!;
        string Root => Path.Combine(Dir, "aether-netlink");

        public OnlineSetupWindow Make()
        {
            Own = new FakeOwn(Root);
            W = new OnlineSetupWindow(new OnlineSetupDeps
            {
                NewRemote = _ => throw new InvalidOperationException(),
                NewLocal = _ => throw new InvalidOperationException("never LocalSetup on Windows with the own tunnel"),
                FindPython = _ => { PythonLookups++; return Task.FromResult(new PythonCheck(null, "none")); },
                ThisOs = LocalOs.Windows,
                Ask = (_, _) => Task.FromResult(true),
                Settings = Settings,
                SaveSettings = _ => { },
                Tunnel = new OwnTunnelDeps
                {
                    Root = Root,
                    Install = (_, _) => throw new InvalidOperationException("the old per-Python install is not used"),
                    Ports = () => ["COM1", "COM4"],
                    CheckPort = _ => Port,
                    NewSupervisor = com => new FakeRun(com, this),
                    NewSetup = () => Task.FromResult<ISetupTarget>(Own),
                    DetectModem = () => Detected,
                },
            });
            Own.Stop = () => W.TunnelController!.StopAsync();
            Own.Up = () => Up;
            W.Choose(Platform.Windows);
            W.Show();
            return W;
        }

        public void Dispose() { W?.Close(); if (Directory.Exists(Dir)) Directory.Delete(Dir, true); }
    }

    [Fact]
    public async Task There_is_no_Python_folder_or_netlink_field_on_Windows()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await Task.Yield();
            Assert.False(w.PythonFieldVisible);
            Assert.False(w.RootFieldVisible);
            Assert.False(w.NetlinkFieldVisible);
            await w.Start(manage: false);
            Assert.Equal(OnlineSetupWindow.Page.Preview, w.Current);
            Assert.True(w.InstallButton.IsEnabled);
            Assert.Equal(0, r.PythonLookups);                                              // never looks for the user's Python
            return 0;
        });
    }

    [Fact]
    public async Task Install_shows_each_step_then_asks_for_the_COM_port_found_with_the_firewall_note()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.Equal(1, r.Own.Installs);
            Assert.Equal(5, w.StepList.Children.Count);                                     // a line per step
            Assert.True(w.PortStep.IsVisible);
            Assert.Equal("COM4", w.PortStepCombo.SelectedItem);
            Assert.Contains("Found a modem on COM4", w.PortStepNote.Text);
            Assert.Contains("firewall", w.FirewallNote.Text, StringComparison.OrdinalIgnoreCase);
            Assert.False(w.GoTestButton.IsEnabled);                                         // the port first
            await w.ConfirmPort();
            Assert.Equal("COM4", r.Settings.OnlineTunnelCom);
            Assert.True(w.GoTestButton.IsEnabled);
            Assert.Equal("COM4", w.TunnelPorts.SelectedItem);
            return 0;
        });
    }

    [Fact]
    public async Task No_modem_found_says_so_and_the_port_can_still_be_chosen()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig { Detected = null };
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.Contains("No modem answered", w.PortStepNote.Text);
            w.PortStepCombo.SelectedItem = "COM1";
            await w.ConfirmPort();
            Assert.Equal("COM1", r.Settings.OnlineTunnelCom);
            return 0;
        });
    }

    [Fact]
    public async Task A_failed_step_is_shown_and_no_port_step_follows()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            r.Own.Fail = true;
            await w.Start(manage: false);
            r.Own.Fail = true;
            Assert.False(await w.Install());
            Assert.False(w.PortStep.IsVisible);
            Assert.False(w.ReadyCard.IsVisible);
            return 0;
        });
    }

    [Fact]
    public async Task Repair_and_uninstall_in_Manage_go_through_the_same_target()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: true);
            Assert.Equal(OnlineSetupWindow.Page.Manage, w.Current);
            Assert.True(w.TunnelCard.IsVisible);
            Assert.True(await w.InstallTunnel());                                           // Repair / Reinstall
            Assert.Equal(1, r.Own.Installs);
            Assert.True(await w.Uninstall());
            Assert.Equal(1, r.Own.Uninstalls);
            return 0;
        });
    }

    [Fact]
    public async Task Use_this_port_starts_the_helper_so_the_test_that_follows_passes()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.Empty(r.Started);                                                        // no port yet
            await w.ConfirmPort();
            await Task.Yield();
            Assert.Equal(["COM4"], r.Started);
            await w.GoTest();
            Assert.All(w.LastChecks, c => Assert.True(c.Ok, c.Title));
            Assert.True(r.Up);                                                              // the test stops nothing
            return 0;
        });
    }

    [Fact]
    public async Task Going_through_the_set_up_again_leaves_a_running_helper_running()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.True(await w.TunnelController!.StartAsync("COM4"));
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.True(r.Up);
            await w.ConfirmPort();
            await Task.Yield();
            Assert.Equal(["COM4", "COM4"], r.Started);                                      // back on its port, and not twice
            await w.GoTest();
            Assert.All(w.LastChecks, c => Assert.True(c.Ok, c.Title));
            return 0;
        });
    }

    [Fact]
    public async Task Another_port_moves_a_running_helper_to_it()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.True(await w.TunnelController!.StartAsync("COM4"));
            w.PortStepCombo.SelectedItem = "COM1";
            await w.ConfirmPort();
            await Task.Yield();
            Assert.Equal(["COM4", "COM1"], r.Started);
            Assert.True(r.Up);
            return 0;
        });
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Update_starts_a_helper_that_was_running_again_also_when_the_update_failed(bool fails)
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            Assert.True(await w.TunnelController!.StartAsync("COM4"));
            await w.Start(manage: true);
            r.Own.Fail = fails;
            Assert.Equal(!fails, await w.Update());
            Assert.True(r.Up);
            Assert.Equal(["COM4", "COM4"], r.Started);
            return 0;
        });
    }

    [Fact]
    public async Task Update_leaves_a_stopped_helper_stopped()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig();
            var w = r.Make();
            await w.Start(manage: true);
            Assert.True(await w.Update());
            Assert.Empty(r.Started);
            return 0;
        });
    }

    [Fact]
    public async Task A_port_in_use_says_why_nothing_was_started()
    {
        await HeadlessApp.Run(async () =>
        {
            using var r = new Rig { Port = PortState.Busy };
            var w = r.Make();
            await w.Start(manage: false);
            Assert.True(await w.Install());
            await w.ConfirmPort();
            await Task.Yield();
            Assert.Empty(r.Started);
            Assert.Equal(w.TunnelController!.Reason, w.PortStepNote.Text);
            Assert.True(w.ConfirmPortButton.IsEnabled);                                     // choose again
            return 0;
        });
    }
}
