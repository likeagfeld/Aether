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
        Assert.Contains("dial-tone.wav", x.Message);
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
}
