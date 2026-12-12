// Aether Card Manager, GPL-3.0-or-later.
// The own NetLink tunnel end to end on this PC, with no modem, in a temporary aether-netlink folder: the latest
// eaudunord tunnel from GitHub (checked), our config read by Python as netlink.py reads it, tunnel.py started by the
// supervisor with its own venv's python on a COM port that is not there (it starts, fails, is restarted once, then both stop), then Uninstall
// leaves nothing. It uses the network and Python with pyserial and requests, so it runs only with AETHER_E2E=1.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class OwnTunnelLiveTests
{
    [SkippableFact]
    public async Task Install_start_stop_uninstall_on_this_PC_without_a_modem()
    {
        Skip.IfNot(Environment.GetEnvironmentVariable("AETHER_E2E") == "1", "set AETHER_E2E=1 to run (network + Python)");
        var py = await PythonFinder.FindAsync(new ProcessRunner(), LocalSetup.ThisOs);
        Skip.IfNot(py.Ok, "no Python 3 here");
        var root = Path.Combine(Path.GetTempPath(), "aether-e2e-" + Guid.NewGuid().ToString("N")[..8], "aether-netlink");
        try
        {
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
            var got = await OwnTunnel.InstallFilesAsync(http, root);
            OwnTunnel.WriteConfig(root, got.UpstreamConfig);
            await OwnTunnel.PrepareVenvAsync(new ProcessRunner(), py.Path!, root);       // its own packages, in its own venv
            var where = await new ProcessRunner().RunAsync(OwnTunnel.VenvPython(root), ["-c", "import stun, serial, requests; print(stun.__file__); print(serial.__file__); print(requests.__file__)"]);
            Assert.True(where.Ok, where.Error);
            Assert.All(where.Output.Split('\n', StringSplitOptions.RemoveEmptyEntries), f => Assert.StartsWith(OwnTunnel.VenvDir(root), f.Trim(), StringComparison.OrdinalIgnoreCase));
            Assert.Equal(got.Commit, File.ReadAllText(Path.Combine(root, "tunnel", "INSTALLED_COMMIT")).Trim());

            const string code = "import configparser, sys\ncfg = configparser.ConfigParser()\ncfg.read(sys.argv[1])\n" +
                                "print(' '.join(s.split(':', 1)[1] for s in cfg.sections() if s.startswith('server:')))\nprint(cfg['server:7926']['host'], cfg['server:7926']['port'])";
            var r = await new ProcessRunner().RunAsync(py.Path!, ["-c", code, Path.Combine(root, "tunnel", "netlink_config.ini")]);
            Assert.True(r.Ok, r.Error);
            Assert.Contains("7926", r.Output);
            Assert.Contains("199401", r.Output);
            Assert.Contains("127.0.0.1 20011", r.Output);

            var specs = new[] { OwnTunnel.StartSpecs(root, "COM99")[1] };                    // the tunnel alone (no helper files here)
            Assert.Equal(OwnTunnel.VenvPython(root), specs.Single().File);
            var s = new TunnelSupervisor(new ProcessLauncher(), specs, OwnTunnel.LogPath(root));
            s.Start();
            for (int i = 0; i < 300 && s.Running; i++) await Task.Delay(100);
            Assert.False(s.Running);                                              // no COM99: started, restarted once, stopped
            var lines = s.Lines();
            Assert.Contains(lines, l => l.StartsWith("[tunnel] ", StringComparison.Ordinal));
            Assert.Contains(lines, l => l.Contains("restarting it once", StringComparison.Ordinal));
            Assert.NotNull(s.Failure);
            Assert.DoesNotContain(lines, l => l.Contains("Collecting", StringComparison.Ordinal) || l.Contains("Successfully installed", StringComparison.Ordinal));   // netlink.py pip-installed nothing
            Assert.Contains(lines, l => l.Contains("Server ID codes loaded", StringComparison.Ordinal) && l.Contains("'7926'", StringComparison.Ordinal));   // netlink.py read our config

            await OwnTunnel.UninstallAsync(s, root);
            Assert.False(Directory.Exists(root));
        }
        finally
        {
            var parent = Path.GetDirectoryName(root)!;
            if (Directory.Exists(parent)) Directory.Delete(parent, true);
        }
    }
}
