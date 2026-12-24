// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on this Windows PC with Aether's own tunnel: everything goes into one folder (aether-netlink:
// its own Python, eaudunord's tunnel, its settings, the packages, the helper); no logon task, no install.ps1, never
// the user's Python. An earlier install (the "Aether sbhelper" logon task and %LOCALAPPDATA%\aether-sbhelper) is
// removed first with that install's own uninstall.ps1. Fake HTTP and a fake process runner (never the network or
// a real process).
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class OwnTunnelSetupTests : IDisposable
{
    readonly string _base = Path.Combine(Path.GetTempPath(), "aether-owns-" + Guid.NewGuid().ToString("N")[..8]);
    string Root => Path.Combine(_base, "aether-netlink");
    string Legacy => Path.Combine(_base, "old");
    public void Dispose() { if (Directory.Exists(_base)) Directory.Delete(_base, true); }

    const string Commit = "0123456789abcdef0123456789abcdef01234567";
    static readonly byte[] Py = Nupkg();
    static readonly BundledPython.Pin Pin = new("python", "3.12.10", Convert.ToHexStringLower(SHA256.HashData(Py)));

    static byte[] Nupkg()
    {
        using var m = new MemoryStream();
        using (var z = new ZipArchive(m, ZipArchiveMode.Create, leaveOpen: true))
            using (var w = new StreamWriter(z.CreateEntry("tools/python.exe").Open())) w.Write("exe");
        return m.ToArray();
    }

    static string BlobSha(byte[] b) => Convert.ToHexStringLower(SHA1.HashData([.. Encoding.ASCII.GetBytes("blob " + b.Length + "\0"), .. b]));

    static readonly Dictionary<string, byte[]> Tunnel = new()
    {
        ["netlink.py"] = "n"u8.ToArray(), ["tunnel.py"] = "t"u8.ToArray(), ["modemClass.py"] = "m"u8.ToArray(),
        ["dial-tone.wav"] = [1, 2], ["netlink_config.ini"] = "[Metadata]\nversion = 1\n"u8.ToArray(),
    };

    static FakeHttp Net(bool badPython = false) => new(req =>
    {
        var u = req.RequestUri!.ToString();
        if (u == Pin.Url) return Ok(badPython ? [9] : Py);
        if (u.EndsWith("/commits/main")) return Ok(Encoding.UTF8.GetBytes($$"""{"sha":"{{Commit}}"}"""));
        if (u.Contains("/git/trees/")) return Ok(Encoding.UTF8.GetBytes($$"""{"tree":[{{string.Join(",", Tunnel.Select(kv => $$"""{"path":"tunnel/{{kv.Key}}","type":"blob","sha":"{{BlobSha(kv.Value)}}"}"""))}}]}"""));
        var name = u.Split('/')[^1];
        return Tunnel.TryGetValue(name, out var b) ? Ok(b) : new HttpResponseMessage(HttpStatusCode.NotFound);
    });

    static HttpResponseMessage Ok(byte[] b) => new(HttpStatusCode.OK) { Content = new ByteArrayContent(b) };

    sealed class Steps : IProgress<SetupStep>
    {
        public readonly List<SetupStep> All = [];
        public void Report(SetupStep s) => All.Add(s);
        public List<string> Done => All.Where(s => s.State == StepState.Done).Select(s => s.Id).ToList();
    }

    /// <summary>The runner: the bundled Python makes the venv (its python.exe appears), pip and the import check pass,
    /// powershell runs the old uninstall.ps1.</summary>
    LocalSetupTests.FakeRunner Runner() => new((file, args, _) =>
    {
        if (args.Count > 1 && args[0] == "-m" && args[1] == "venv")
        {
            var vp = OwnTunnel.VenvPython(Root);
            Directory.CreateDirectory(Path.GetDirectoryName(vp)!);
            File.WriteAllText(vp, "");
        }
        if (file == "powershell" && Directory.Exists(Path.Combine(Legacy, "aether-sbhelper"))) Directory.Delete(Path.Combine(Legacy, "aether-sbhelper"), true);
        return new(0, "", "");
    });

    OwnTunnelSetup Make(LocalSetupTests.FakeRunner run, FakeHttp http, string? legacy = null, Func<Task>? stop = null, Func<int, bool>? listening = null) =>
        new(run, new HttpClient(http), new SetupKit(r => Encoding.UTF8.GetBytes("kit:" + r)), Root, Pin, legacy, stop ?? (() => Task.CompletedTask),
            listening ?? (_ => false), (_, _) => Task.FromResult(true));

    [Fact]
    public async Task The_preview_says_what_goes_into_the_one_folder_and_the_old_task_going_first()
    {
        var plain = await Make(Runner(), Net()).PreviewAsync();
        Assert.Null(plain.Refused);
        Assert.Contains(plain.Steps, s => s.Contains("Python 3.12.10"));
        Assert.Contains(plain.Steps, s => s.Contains(Root));
        Assert.DoesNotContain(plain.Steps, s => s.Contains("Aether sbhelper"));
        var upgrade = await Make(Runner(), Net(), legacy: Legacy).PreviewAsync();
        Assert.StartsWith("Remove the earlier Aether Online install", upgrade.Steps[0]);
        Assert.DoesNotContain("sbhelper", upgrade.Steps[0]);
    }

    [Fact]
    public async Task Install_puts_everything_in_one_folder_without_a_task_or_the_users_Python()
    {
        var run = Runner();
        var http = Net();
        var steps = new Steps();
        Assert.True(await Make(run, http).InstallAsync(steps));
        Assert.Equal(["python", "tunnel", "config", "packages", "helper"], steps.Done);
        Assert.True(File.Exists(BundledPython.Exe(Root)));
        Assert.True(File.Exists(Path.Combine(Root, "tunnel", "tunnel.py")));
        Assert.Contains("[server:7926]", File.ReadAllText(Path.Combine(Root, "tunnel", "netlink_config.ini")));
        Assert.Equal("kit:kit/service/aether_service.py", File.ReadAllText(Path.Combine(Root, "helper", "aether_service.py")));
        Assert.Equal("kit:kit/sbhelper/sbhelper.py", File.ReadAllText(Path.Combine(Root, "helper", "sbhelper.py")));
        Assert.True(File.Exists(Path.Combine(Root, "helper", "themes", "aether.json")));
        Assert.Equal(BundledPython.Exe(Root), run.Ran[0].File);                          // our Python makes the venv
        Assert.All(run.Ran.Skip(1), r => Assert.Equal(OwnTunnel.VenvPython(Root), r.File));
        Assert.DoesNotContain(run.Ran, r => r.File == "powershell" || r.File == "schtasks" || r.Args.Any(a => a.EndsWith("install.ps1")));
    }

    [Fact]
    public async Task An_earlier_install_is_removed_first_with_its_own_uninstall_script()
    {
        Directory.CreateDirectory(Path.Combine(Legacy, "aether-sbhelper"));
        var run = Runner();
        var steps = new Steps();
        Assert.True(await Make(run, Net(), legacy: Legacy).InstallAsync(steps));
        Assert.Equal("legacy", steps.Done[0]);
        var ps = Assert.Single(run.Ran, r => r.File == "powershell");
        Assert.EndsWith("uninstall.ps1", ps.Args[ps.Args.IndexOf("-File") + 1]);
        Assert.Equal(Legacy, ps.Env["AETHER_HOME"]);
        Assert.Equal(0, run.Ran.IndexOf(ps));                                             // before anything else
        Assert.False(Directory.Exists(Path.Combine(Legacy, "aether-sbhelper")));
    }

    [Fact]
    public async Task Update_helper_over_an_older_install_gets_this_builds_service_and_keeps_the_players_things()
    {
        Assert.True(await Make(Runner(), Net()).InstallAsync(new Steps()));
        string helper = Path.Combine(Root, "helper"), ini = Path.Combine(Root, "tunnel", "netlink_config.ini");
        File.WriteAllText(Path.Combine(helper, "aether_service.py"), "# an older service: DEFAULT_SOURCE = \"aether\"\n");
        var mine = File.ReadAllText(ini) + "\n[server:5551234]\nname = my own\nhost = 10.0.0.2\nport = 9\n";   // the player's own entry
        File.WriteAllText(ini, mine);
        var kept = new Dictionary<string, string>
        {
            ["netlink_player.txt"] = "Wary\n", ["sbhelper_state.json"] = "{\"room\": 3}\n",
            ["aether_service_status.json"] = "{\"result\": \"current\"}\n", ["sbhelper.refused"] = "ab\n",
        };
        foreach (var (n, t) in kept) File.WriteAllText(Path.Combine(helper, n), t);

        Assert.True(await Make(Runner(), Net()).InstallAsync(new Steps()));

        Assert.Equal("kit:kit/service/aether_service.py", File.ReadAllText(Path.Combine(helper, "aether_service.py")));
        Assert.False(File.Exists(Path.Combine(helper, "update_source")));            // none written: the service's default applies
        foreach (var (n, t) in kept) Assert.Equal(t, File.ReadAllText(Path.Combine(helper, n)));
        Assert.Equal(mine, File.ReadAllText(ini));                                     // the settings file is the player's now

        File.WriteAllText(Path.Combine(helper, "update_source"), "aether\n");          // a choice someone made by hand stays
        File.Delete(ini);                                                              // and a missing settings file is made again
        Assert.True(await Make(Runner(), Net()).InstallAsync(new Steps()));
        Assert.Equal("aether\n", File.ReadAllText(Path.Combine(helper, "update_source")));
        Assert.Contains("[server:7926]", File.ReadAllText(ini));
    }

    [Fact]
    public async Task A_failed_step_stops_there_and_says_why()
    {
        var run = Runner();
        var steps = new Steps();
        Assert.False(await Make(run, Net(badPython: true)).InstallAsync(steps));
        var failed = Assert.Single(steps.All, s => s.State == StepState.Failed);
        Assert.Equal("python", failed.Id);
        Assert.Contains("download was damaged", failed.Detail);
        Assert.Empty(run.Ran);
        Assert.False(Directory.Exists(Path.Combine(Root, "tunnel")));
    }

    [Fact]
    public async Task Status_and_uninstall()
    {
        bool stopped = false;
        var s = Make(Runner(), Net(), stop: () => { stopped = true; return Task.CompletedTask; }, listening: p => p == 20011);
        Assert.False((await s.StatusAsync()).Installed);
        Assert.True(await s.InstallAsync(new Steps()));
        var st = await s.StatusAsync();
        Assert.True(st.Installed);
        Assert.True(st.Running);
        Assert.Equal("ready", st.Badge);
        Assert.Equal("channel", st.Source);                                             // the service's default
        File.WriteAllText(Path.Combine(Root, "helper", "update_source"), "aether\n");
        Assert.Equal("aether", (await s.StatusAsync()).Source);
        var (ok, _) = await s.UninstallAsync();
        Assert.True(ok);
        Assert.True(stopped);
        Assert.False(Directory.Exists(Root));
    }

    [Fact]
    public async Task An_earlier_install_is_found_by_its_folder_or_its_task()
    {
        Assert.Null(await LegacyHelper.FindAsync(new LocalSetupTests.FakeRunner((_, _, _) => new(1, "", "not found")), [Legacy]));
        Directory.CreateDirectory(Path.Combine(Legacy, "aether-sbhelper"));
        Assert.Equal(Legacy, await LegacyHelper.FindAsync(new LocalSetupTests.FakeRunner((_, _, _) => new(1, "", "")), [Path.Combine(_base, "none"), Legacy]));
        Directory.Delete(Path.Combine(Legacy, "aether-sbhelper"));
        var q = new LocalSetupTests.FakeRunner((_, _, _) => new(0, "Aether sbhelper  Ready", ""));
        Assert.Equal(Legacy, await LegacyHelper.FindAsync(q, [Legacy]));                   // the task alone: its default folder
        Assert.Equal(["/Query", "/TN", "Aether sbhelper"], q.Ran.Single().Args);
    }

    [Fact]
    public void Start_runs_our_helper_then_the_tunnel_both_with_our_venv()
    {
        var specs = OwnTunnel.StartSpecs(Root, "COM3");
        Assert.Equal(["helper", "tunnel"], specs.Select(s => s.Name));
        Assert.Equal(Path.Combine(Root, "helper"), specs[0].WorkDir);
        Assert.All(specs, s => Assert.Equal(OwnTunnel.VenvPython(Root), s.File));
    }
}
