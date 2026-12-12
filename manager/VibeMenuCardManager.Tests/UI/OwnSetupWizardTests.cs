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
    sealed class FakeOwn(string root) : ISetupTarget
    {
        public int Installs, Uninstalls;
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
        public Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
        {
            Installs++;
            foreach (var id in new[] { "python", "tunnel", "config", "packages", "helper" })
            {
                progress.Report(new SetupStep(id, "step " + id, StepState.Running));
                if (Fail && id == "packages") { progress.Report(new SetupStep(id, "step " + id, StepState.Failed, "pip could not reach PyPI")); return Task.FromResult(false); }
                progress.Report(new SetupStep(id, "step " + id, StepState.Done));
            }
            Directory.CreateDirectory(Path.Combine(root, "tunnel"));
            File.WriteAllText(Path.Combine(root, "tunnel", "tunnel.py"), "");
            return Task.FromResult(true);
        }
        public Task<List<SetupCheck>> TestAsync(CancellationToken ct = default) => Task.FromResult(new List<SetupCheck> { new("The helper is running", true, "ok") });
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
                    CheckPort = _ => PortState.Free,
                    NewSupervisor = _ => throw new InvalidOperationException(),
                    NewSetup = () => Task.FromResult<ISetupTarget>(Own),
                    DetectModem = () => Detected,
                },
            });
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
            w.ConfirmPort();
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
            w.ConfirmPort();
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
}
