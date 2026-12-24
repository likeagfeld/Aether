// Aether Card Manager, GPL-3.0-or-later.
// The own tunnel's Python packages live in its own virtual environment (<root>\venv), never the user's Python: the
// venv made by the chosen Python, its packages installed by the venv's own pip, the tunnel and the helper run by the
// venv's python with the venv's Scripts first on PATH (netlink.py's own "pip install pystun3" fallback then lands in
// the venv too). A Python that cannot make a venv, or a failed install, is said plainly; there is no global fallback.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class OwnTunnelVenvTests : IDisposable
{
    readonly string _root = Path.Combine(Path.GetTempPath(), "aether-venv-test-" + Guid.NewGuid().ToString("N")[..8], "aether-netlink");
    public void Dispose() { var p = Path.GetDirectoryName(_root)!; if (Directory.Exists(p)) Directory.Delete(p, true); }

    const string Py = @"C:\Python312\python.exe";
    string VenvPy => OwnTunnel.VenvPython(_root);

    /// <summary>A Python that makes the venv (its python.exe appears) and whose venv pip and import check succeed.</summary>
    LocalSetupTests.FakeRunner Runner(int venvExit = 0, int pipExit = 0, int importExit = 0) => new((file, args, _) =>
    {
        if (args.Count > 1 && args[0] == "-m" && args[1] == "venv")
        {
            if (venvExit == 0) { Directory.CreateDirectory(Path.GetDirectoryName(VenvPy)!); File.WriteAllText(VenvPy, ""); }
            return new(venvExit, "", venvExit == 0 ? "" : "Error: Command '-m ensurepip' returned non-zero exit status 1.");
        }
        if (args.Count > 1 && args[0] == "-m" && args[1] == "pip") return new(pipExit, "", pipExit == 0 ? "" : "ERROR: Could not find a version that satisfies the requirement pystun3");
        if (args.Count > 0 && args[0] == "-c") return new(importExit, "", importExit == 0 ? "" : "ModuleNotFoundError: No module named 'stun'");
        return new(1, "", "unexpected");
    });

    [Fact]
    public async Task The_venv_is_made_in_our_folder_and_its_own_pip_installs_the_tunnels_packages()
    {
        var run = Runner();
        await OwnTunnel.PrepareVenvAsync(run, Py, _root);
        Assert.Equal(Py, run.Ran[0].File);
        Assert.Equal(["-m", "venv", Path.Combine(_root, "venv")], run.Ran[0].Args);
        Assert.All(run.Ran.Skip(1), r => Assert.Equal(VenvPy, r.File));        // the user's Python makes the venv, nothing else
        var pip = run.Ran.Single(r => r.Args.Contains("pip"));
        Assert.Equal(["-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-cache-dir", "pyserial", "requests", "pystun3"], pip.Args);
        Assert.Contains(run.Ran, r => r.Args.Count > 1 && r.Args[0] == "-c" && r.Args[1].Contains("import serial, requests, stun"));
        Assert.StartsWith(Path.GetFullPath(_root), Path.GetFullPath(VenvPy));
    }

    [Fact]
    public async Task A_Python_that_cannot_make_a_venv_is_said_plainly_and_nothing_else_runs()
    {
        var run = Runner(venvExit: 1);
        var x = await Assert.ThrowsAsync<TunnelSetupException>(() => OwnTunnel.PrepareVenvAsync(run, Py, _root));
        Assert.Contains("could not set up the NetLink tunnel", x.Message);
        Assert.Single(run.Ran);                                                 // no pip, and never the user's pip
    }

    [Fact]
    public async Task A_failed_package_install_is_said_plainly()
    {
        var x = await Assert.ThrowsAsync<TunnelSetupException>(() => OwnTunnel.PrepareVenvAsync(Runner(pipExit: 1), Py, _root));
        Assert.Contains("could not be installed", x.Message);
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains("pystun3"));       // which packages: in the log
        var y = await Assert.ThrowsAsync<TunnelSetupException>(() => OwnTunnel.PrepareVenvAsync(Runner(importExit: 1), Py, _root));
        Assert.Contains("stun", y.Message);
    }

    [Fact]
    public async Task Venv_support_is_checked_up_front()
    {
        var ok = new LocalSetupTests.FakeRunner((_, _, _) => new(0, "", ""));
        Assert.Null(await OwnTunnel.CheckVenvSupportAsync(ok, Py));
        Assert.Equal(["-c", "import venv, ensurepip"], ok.Ran.Single().Args);
        var no = new LocalSetupTests.FakeRunner((_, _, _) => new(1, "", "ModuleNotFoundError: No module named 'ensurepip'"));
        Assert.Contains("is missing parts the NetLink tunnel needs", await OwnTunnel.CheckVenvSupportAsync(no, Py));
    }

    [Fact]
    public void The_tunnel_and_the_helper_run_with_the_venvs_python_and_its_Scripts_first_on_PATH()
    {
        foreach (var s in OwnTunnel.StartSpecs(_root, "COM3"))
        {
            Assert.Equal(VenvPy, s.File);
            Assert.StartsWith(Path.GetDirectoryName(VenvPy)! + Path.PathSeparator, s.Env!["PATH"]);
            Assert.Equal(Path.Combine(_root, "venv"), s.Env["VIRTUAL_ENV"]);
        }
    }
}
