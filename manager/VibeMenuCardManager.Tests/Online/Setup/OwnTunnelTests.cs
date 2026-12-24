// Aether Card Manager, GPL-3.0-or-later.
// Aether's own copy of eaudunord's NetLink tunnel on a PC: the latest files, all from main's one current commit and
// each checked against its git blob sha1 in that commit's tree (all or nothing), with a fake HTTP handler (never the
// network).
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class OwnTunnelTests : IDisposable
{
    readonly string _root = Path.Combine(Path.GetTempPath(), "aether-owntunnel-test-" + Guid.NewGuid().ToString("N")[..8]);
    public void Dispose() { if (Directory.Exists(_root)) Directory.Delete(_root, true); }

    const string Commit = "0123456789abcdef0123456789abcdef01234567";

    static string BlobSha(byte[] b) =>
        Convert.ToHexStringLower(SHA1.HashData([.. Encoding.ASCII.GetBytes("blob " + b.Length + "\0"), .. b]));

    static Dictionary<string, byte[]> Files() => new()
    {
        ["netlink.py"] = Encoding.UTF8.GetBytes("print('netlink')\n"),
        ["tunnel.py"] = Encoding.UTF8.GetBytes("print('tunnel')\n"),
        ["modemClass.py"] = Encoding.UTF8.GetBytes("class Modem: pass\n"),
        ["dial-tone.wav"] = [0x52, 0x49, 0x46, 0x46, 0, 1, 2, 3],
        ["netlink_config.ini"] = Encoding.UTF8.GetBytes("[Metadata]\nversion = 1\n"),
    };

    /// <summary>GitHub as seen by the installer: main's commit, its tree, and raw files at a commit (served = what
    /// raw.githubusercontent.com returns, tree = the blob shas the API lists).</summary>
    static FakeHttp GitHub(Dictionary<string, byte[]> served, Dictionary<string, byte[]>? tree = null, string commit = Commit) => new(req =>
    {
        var u = req.RequestUri!.ToString();
        if (u == "https://api.github.com/repos/eaudunord/Netlink/commits/main")
            return Json($$"""{"sha":"{{commit}}"}""");
        if (u == $"https://api.github.com/repos/eaudunord/Netlink/git/trees/{commit}?recursive=1")
            return Json($$"""{"sha":"t","tree":[{"path":"README.md","type":"blob","sha":"{{new string('e', 40)}}"},{{string.Join(",",
                (tree ?? served).Select(kv => $$"""{"path":"tunnel/{{kv.Key}}","type":"blob","sha":"{{BlobSha(kv.Value)}}"}"""))}}]}""");
        var prefix = $"https://raw.githubusercontent.com/eaudunord/Netlink/{commit}/tunnel/";
        if (u.StartsWith(prefix) && served.TryGetValue(u[prefix.Length..], out var b))
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(b) };
        return new HttpResponseMessage(HttpStatusCode.NotFound);
    });

    static HttpResponseMessage Json(string s) => new(HttpStatusCode.OK) { Content = new StringContent(s) };

    string Tunnel => Path.Combine(_root, "tunnel");
    bool TunnelEmpty => !Directory.Exists(Tunnel) || !Directory.EnumerateFileSystemEntries(Tunnel).Any();

    [Fact]
    public async Task The_latest_files_come_from_mains_one_commit_into_tunnel()
    {
        var files = Files();
        var fake = GitHub(files);
        var got = await OwnTunnel.InstallFilesAsync(new HttpClient(fake), _root);
        Assert.Equal(Commit, got.Commit);
        foreach (var name in OwnTunnel.FileNames) Assert.Equal(files[name], File.ReadAllBytes(Path.Combine(Tunnel, name)));
        Assert.Equal("[Metadata]\nversion = 1\n", got.UpstreamConfig);
        Assert.Equal(Commit, File.ReadAllText(Path.Combine(Tunnel, "INSTALLED_COMMIT")).Trim());
        var raw = fake.Asked.Where(u => u.StartsWith("https://raw.")).ToList();
        Assert.Equal(5, raw.Count);
        Assert.All(raw, u => Assert.StartsWith("https://raw.githubusercontent.com/eaudunord/Netlink/" + Commit + "/tunnel/", u));
        Assert.Empty(Directory.GetFiles(Tunnel, "*.tmp"));
    }

    [Fact]
    public async Task A_tampered_blob_writes_nothing_and_throws()
    {
        // the tree lists the real dial tone, the download is something else: the last file, so a per-file
        // download-check-write would have left the others behind
        var served = Files();
        var tree = Files();
        served["dial-tone.wav"] = [9, 9, 9];
        var x = await Assert.ThrowsAsync<InvalidDataException>(() => OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(served, tree)), _root));
        Assert.Contains("download was damaged", x.Message);
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains("dial-tone.wav"));       // which file: in the log
        Assert.True(TunnelEmpty);
    }

    [Fact]
    public async Task A_file_missing_from_the_commit_writes_nothing_and_throws()
    {
        var served = Files();
        served.Remove("modemClass.py");
        await Assert.ThrowsAsync<InvalidDataException>(() => OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(served)), _root));
        Assert.True(TunnelEmpty);
    }

    [Theory]
    [InlineData(HttpStatusCode.Forbidden, "rate limit exceeded")]
    [InlineData(HttpStatusCode.TooManyRequests, "Too Many Requests")]
    public async Task At_GitHubs_limit_the_player_reads_one_plain_line_and_the_log_keeps_the_answer(HttpStatusCode code, string reason)
    {
        // seen on the runners: "Response status code does not indicate success: 403 (rate limit exceeded)."
        var limited = new FakeHttp(_ => new HttpResponseMessage(code) { ReasonPhrase = reason });
        var x = await Assert.ThrowsAsync<TunnelSetupException>(() => OwnTunnel.InstallFilesAsync(new HttpClient(limited), _root));
        Assert.Equal("GitHub is limiting downloads from your network right now. Try again in a few minutes.", x.Message);
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains($"{(int)code} ({reason})") && l.Contains("api.github.com"));
        Assert.True(TunnelEmpty);
    }

    [Fact]
    public async Task A_failed_download_writes_nothing_and_throws()
    {
        var served = Files();
        var tree = Files();
        served.Remove("tunnel.py");
        await Assert.ThrowsAsync<HttpRequestException>(() => OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(served, tree)), _root));
        Assert.True(TunnelEmpty);
    }

    [Fact]
    public async Task A_reinstall_replaces_the_files_and_the_commit()
    {
        await OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(Files())), _root);
        var newer = Files();
        newer["netlink.py"] = Encoding.UTF8.GetBytes("print('newer')\n");
        const string c2 = "fedcba9876543210fedcba9876543210fedcba98";
        await OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(newer, commit: c2)), _root);
        Assert.Equal(newer["netlink.py"], File.ReadAllBytes(Path.Combine(Tunnel, "netlink.py")));
        Assert.Equal(c2, File.ReadAllText(Path.Combine(Tunnel, "INSTALLED_COMMIT")).Trim());
    }

    [Fact]
    public async Task A_reinstall_clears_what_the_helper_services_updates_left()
    {
        await OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(Files())), _root);
        string[] left = ["netlink.py.prev", "tunnel.py.prev", "modemClass.py.prev", "dial-tone.wav.prev", "INSTALLED_COMMIT.prev",
                         OwnTunnel.RefusedFile, OwnTunnel.PendingFile, OwnTunnel.FailedFile];
        foreach (var n in left) File.WriteAllText(Path.Combine(Tunnel, n), "x");
        await OwnTunnel.InstallFilesAsync(new HttpClient(GitHub(Files())), _root);   // Repair: a fresh, checked start
        foreach (var n in left) Assert.False(File.Exists(Path.Combine(Tunnel, n)), n);
    }

    // ---- our netlink_config.ini: the upstream default + dial code 7926 ----

    const string Upstream = "[Info]\n; comments\n\n[Metadata]\nversion = 202612111341\n\n[DCNet]\nenabled = yes\n\n" +
                            "[server:199401]\nname = Coup\nhost = h.example\nport = 4821\nshared_secret = Saturn2025!Net#Key\n\n" +
                            "[server:0118983344]\nname = Dragon's Dream\nhost = d.example\nport = 21340\nhandler = transparent\n";

    string Config => Path.Combine(Tunnel, "netlink_config.ini");

    /// <summary>The server sections Python's configparser reads, the way netlink.py's read_config does.</summary>
    static async Task<string> PythonServers(string path)
    {
        var py = await PythonFinder.FindAsync(new ProcessRunner(), LocalSetup.ThisOs);
        Skip.IfNot(py.Ok, "no Python 3 here");
        const string code = "import configparser, json, sys\ncfg = configparser.ConfigParser()\ncfg.read(sys.argv[1])\n" +
                            "print(json.dumps({s.split(':', 1)[1]: dict(cfg.items(s)) for s in cfg.sections() if s.startswith('server:')}, sort_keys=True))";
        var r = await new ProcessRunner().RunAsync(py.Path!, ["-c", code, path]);
        Assert.True(r.Ok, r.Error);
        return r.Output.Trim();
    }

    [SkippableFact]
    public async Task Our_config_is_the_upstream_default_plus_7926()
    {
        OwnTunnel.WriteConfig(_root, Upstream);
        var text = File.ReadAllText(Config);
        Assert.StartsWith(Upstream, text);
        var servers = System.Text.Json.JsonDocument.Parse(await PythonServers(Config)).RootElement;
        Assert.Equal(["0118983344", "199401", "7926"], servers.EnumerateObject().Select(p => p.Name));
        Assert.Equal("Saturn2025!Net#Key", servers.GetProperty("199401").GetProperty("shared_secret").GetString());
        var ours = servers.GetProperty("7926");
        Assert.Equal("127.0.0.1", ours.GetProperty("host").GetString());
        Assert.Equal("20011", ours.GetProperty("port").GetString());
        Assert.Equal("transparent", ours.GetProperty("handler").GetString());
        // netlink.py's extract_version takes the FIRST line containing "version": ours must never add one
        Assert.Equal(1, text.Split('\n').Count(l => l.Contains("version")));
    }

    [SkippableFact]
    public async Task An_upstream_7926_is_replaced_by_ours_once()
    {
        OwnTunnel.WriteConfig(_root, Upstream + "\n[server:7926]\nname = old\nhost = 10.0.0.9\nport = 1\n\n[server:199402]\nhost = x\nport = 2\n");
        var servers = System.Text.Json.JsonDocument.Parse(await PythonServers(Config)).RootElement;
        Assert.Equal("127.0.0.1", servers.GetProperty("7926").GetProperty("host").GetString());
        Assert.True(servers.TryGetProperty("199402", out _));
        Assert.Single(File.ReadAllLines(Config), l => l.Trim() == "[server:7926]");
    }

    [Fact]
    public void Writing_again_changes_nothing()
    {
        OwnTunnel.WriteConfig(_root, Upstream);
        var once = File.ReadAllBytes(Config);
        OwnTunnel.WriteConfig(_root, Upstream);
        Assert.Equal(once, File.ReadAllBytes(Config));
        Assert.Empty(Directory.GetFiles(Tunnel, "*.tmp"));
    }

    // ---- every Start: the dial code checked in the CURRENT file (netlink.py's own update may have changed it) ----

    const string Ours = "[server:7926]\nname = Aether Online\nhost = 127.0.0.1\nport = 20011\nhandler = transparent\n";
    const string Others = "[Metadata]\nversion = 202612111341\n\n[server:199401]\nname = Coup\nhost = h.example\nport = 4821\n\n[server:0118983344]\nhost = d.example\nport = 21340\nhandler = transparent\n";

    void Current(string text) { Directory.CreateDirectory(Tunnel); File.WriteAllText(Config, text); }

    [Fact]
    public void A_deleted_dial_code_is_put_back_and_the_others_are_kept()
    {
        Current(Others);
        Assert.True(OwnTunnel.EnsureDialCode(_root));
        var text = File.ReadAllText(Config);
        Assert.StartsWith(Others.TrimEnd('\n'), text);
        Assert.Single(text.Split('\n'), l => l.Trim() == "[server:7926]");
        Assert.Contains("[server:199401]\nname = Coup\nhost = h.example\nport = 4821", text);
        Assert.Contains("[server:0118983344]", text);
        Assert.EndsWith(Ours, text);
    }

    [Fact]
    public void A_changed_dial_code_is_corrected()
    {
        Current(Others + "\n[server:7926]\nname = Aether Online\nhost = 10.0.0.9\nport = 20011\nhandler = transparent\n");
        Assert.True(OwnTunnel.EnsureDialCode(_root));
        var text = File.ReadAllText(Config);
        Assert.DoesNotContain("10.0.0.9", text);
        Assert.EndsWith(Ours, text);
        Current(Others + "\n[server:7926]\nhost = 127.0.0.1\nport = 20011\n");                    // the handler gone
        Assert.True(OwnTunnel.EnsureDialCode(_root));
        Assert.EndsWith(Ours, File.ReadAllText(Config));
    }

    [Fact]
    public void A_right_dial_code_leaves_the_file_byte_for_byte()
    {
        // where netlink.py's merge put it, with its own line ends: still right, so not touched
        var text = "[Metadata]\r\nversion = 9\r\n\r\n[server:7926]\r\nname = Aether Online\r\nhost = 127.0.0.1\r\nport = 20011\r\nhandler = transparent\r\n\r\n[server:199401]\r\nhost = h\r\nport = 1\r\n";
        Current(text);
        var before = File.ReadAllBytes(Config);
        var when = File.GetLastWriteTimeUtc(Config);
        Assert.False(OwnTunnel.EnsureDialCode(_root));
        Assert.Equal(before, File.ReadAllBytes(Config));
        Assert.Equal(when, File.GetLastWriteTimeUtc(Config));
        Assert.False(OwnTunnel.EnsureDialCode(_root));                                       // and again
    }

    [Fact]
    public void Two_dial_code_blocks_become_one()
    {
        Current(Others + "\n" + Ours + "\n" + Ours);
        Assert.True(OwnTunnel.EnsureDialCode(_root));
        Assert.Single(File.ReadAllLines(Config), l => l.Trim() == "[server:7926]");
    }
}
