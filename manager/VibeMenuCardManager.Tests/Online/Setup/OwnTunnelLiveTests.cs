// Aether Card Manager, GPL-3.0-or-later.
// Aether Online on this Windows PC end to end, with no modem, in a temporary aether-netlink folder: the real one-folder
// install (python.org's NuGet Python checked, eaudunord's latest tunnel checked, the settings, the packages in its
// own venv, the helper), then Start (the helper answers, then tunnel.py loads dial code 7926, fails on a COM port that
// is not there, is restarted once, and both stop), then Uninstall leaves nothing. Any Python of the user's is left
// exactly as it was. It uses the network, so it runs only with AETHER_E2E=1 (Windows).
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class OwnTunnelLiveTests
{
    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) { lock (All) All.Add(s); }
    }

    [SkippableFact]
    public async Task Install_start_stop_uninstall_on_this_PC_without_a_modem()
    {
        Skip.IfNot(Environment.GetEnvironmentVariable("AETHER_E2E") == "1", "set AETHER_E2E=1 to run (network)");
        Skip.IfNot(OperatingSystem.IsWindows(), "Windows only");
        Skip.If(LocalSetup.Listening(SetupChecks.HelperPort), "something already listens on 20011 here");
        var run = new ProcessRunner();
        var users = await PythonFinder.FindAsync(run, LocalOs.Windows);
        string? before = users.Ok ? (await run.RunAsync(users.Path!, ["-m", "pip", "freeze"])).Output : null;

        var root = Path.Combine(Path.GetTempPath(), "aether-e2e-" + Guid.NewGuid().ToString("N")[..8], "aether-netlink");
        try
        {
            using var setup = new OwnTunnelSetup(run, new HttpClient { Timeout = TimeSpan.FromMinutes(5) }, new SetupKit(), root,
                                                 BundledPython.For(System.Runtime.InteropServices.RuntimeInformation.OSArchitecture), null, () => Task.CompletedTask);
            var steps = new Steps();
            bool ok = await setup.InstallAsync(steps);
            Assert.True(ok, string.Join(" | ", steps.All.Where(s => s.State == StepState.Failed).Select(s => s.Id + ": " + s.Detail)));
            Assert.True(BundledPython.Installed(root, BundledPython.For(System.Runtime.InteropServices.RuntimeInformation.OSArchitecture)));

            var s = new TunnelSupervisor(new ProcessLauncher(), OwnTunnel.StartSpecs(root, "COM99"), OwnTunnel.LogPath(root));
            await s.StartAsync();
            for (int i = 0; i < 400 && s.Running; i++) await Task.Delay(100);
            Assert.False(s.Running);                                              // no COM99: restarted once, then both stopped
            var lines = s.Lines();
            Assert.Contains(lines, l => l.StartsWith("[helper] ", StringComparison.Ordinal));
            Assert.Contains(lines, l => l.Contains("Server ID codes loaded", StringComparison.Ordinal) && l.Contains("'7926'", StringComparison.Ordinal));
            Assert.Contains(lines, l => l.Contains("restarting it once", StringComparison.Ordinal));
            Assert.DoesNotContain(lines, l => l.Contains("Collecting", StringComparison.Ordinal) || l.Contains("Successfully installed", StringComparison.Ordinal));
            Assert.False(LocalSetup.Listening(SetupChecks.HelperPort));            // the helper stopped with the tunnel

            var (gone, text) = await setup.UninstallAsync();
            Assert.True(gone, text);
            Assert.False(Directory.Exists(root));
            if (before != null) Assert.Equal(before, (await run.RunAsync(users.Path!, ["-m", "pip", "freeze"])).Output);   // the user's Python untouched
        }
        finally
        {
            var parent = Path.GetDirectoryName(root)!;
            if (Directory.Exists(parent)) Directory.Delete(parent, true);
        }
    }
}
