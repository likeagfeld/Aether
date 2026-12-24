// VibeMenu Card Manager, GPL-3.0-or-later.
// The Card Manager's self-update, with a fake HTTP handler (never the network): the version compare, a 404/offline/
// no-release check read as "can't check", the asset for each platform, a size or SHA-256 mismatch refused. The install
// itself: UpdateKeepsOtherFilesTests; the download against a slow or broken server: DownloadTests.
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Tests.Update;

sealed class FakeHttp(Func<HttpRequestMessage, HttpResponseMessage> answer) : HttpMessageHandler
{
    public readonly List<string> Asked = [];
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        Asked.Add(request.RequestUri!.ToString());
        return Task.FromResult(answer(request));
    }
}

public class AppUpdateTests
{
    static HttpResponseMessage Ok(string body) => new(HttpStatusCode.OK) { Content = new StringContent(body) };
    static HttpResponseMessage Ok(byte[] body) => new(HttpStatusCode.OK) { Content = new ByteArrayContent(body) };

    static string Latest(string tag, params (string Name, long Size)[] assets) =>
        $$"""{"tag_name":"{{tag}}","body":"What's new","html_url":"https://github.com/likeagfeld/Aether/releases/tag/{{tag}}","assets":[{{string.Join(",",
            assets.Select(a => $$"""{"name":"{{a.Name}}","browser_download_url":"https://dl.example/{{a.Name}}","size":{{a.Size}}}"""))}}]}""";

    [Theory]
    [InlineData("0.1", "0.1.1", -1)]
    [InlineData("0.1.1", "0.2", -1)]
    [InlineData("0.2", "0.10", -1)]
    [InlineData("v0.2", "0.2.0", 0)]
    [InlineData("cardmanager-1.0", "0.9.9", 1)]
    public void Versions_compare_by_their_numbers(string a, string b, int want) => Assert.Equal(want, Math.Sign(AppVersion.Compare(a, b)));

    [Fact]
    public async Task A_404_offline_or_unparsable_answer_is_cant_check_never_an_error()
    {
        foreach (var answer in new Func<HttpRequestMessage, HttpResponseMessage>[]
                 {
                     _ => new HttpResponseMessage(HttpStatusCode.NotFound),                  // private repo, or no release yet
                     _ => throw new HttpRequestException("offline"),
                     _ => throw new TaskCanceledException("timeout"),
                     _ => Ok("<html>not json</html>"),
                     _ => Ok("""{"message":"no tag"}"""),
                 })
            Assert.Null(await AppUpdate.LatestAsync(new HttpClient(new FakeHttp(answer))));
    }

    [Fact]
    public async Task A_newer_release_is_found_with_its_notes_and_this_platforms_package()
    {
        var fake = new FakeHttp(_ => Ok(Latest("v0.2", ("AetherCardManager-win-x64-0.2.zip", 10), ("AetherCardManager-linux-x64-0.2.tar.gz", 11), ("SHA256SUMS.txt", 3))));
        var r = await AppUpdate.LatestAsync(new HttpClient(fake));
        Assert.Equal(AppUpdate.LatestUrl, Assert.Single(fake.Asked));
        Assert.Equal(("0.2", "What's new"), (r!.Version, r.Notes));
        Assert.Same(r, AppUpdate.Newer(r, "0.1"));
        Assert.Null(AppUpdate.Newer(r, "0.2"));
        Assert.Equal("AetherCardManager-win-x64-0.2.zip", AppUpdate.AssetFor(r, "win-x64")!.Name);
        Assert.Equal("AetherCardManager-linux-x64-0.2.tar.gz", AppUpdate.AssetFor(r, "linux-x64")!.Name);
        Assert.Null(AppUpdate.AssetFor(r, "osx-arm64"));     // the .app zip: the user installs it from the release page
        Assert.Null(AppUpdate.AssetFor(r, "win-arm64"));     // not in this release
    }

    [Fact]
    public async Task A_beta_releases_package_is_found_by_its_beta_name()
    {
        // package.ps1 -Beta: AetherCardManager-<rid>-<ver>-betaN.zip / .tar.gz, the tag's version still 0.3
        var fake = new FakeHttp(_ => Ok(Latest("v0.3-beta1", ("AetherCardManager-win-x64-0.3-beta1.zip", 10),
                                               ("AetherCardManager-linux-x64-0.3-beta1.tar.gz", 11), ("Aether-0.3-beta1-release-files.zip", 12))));
        var r = (await AppUpdate.LatestAsync(new HttpClient(fake)))!;
        Assert.Equal("0.3", r.Version);
        Assert.Equal("AetherCardManager-win-x64-0.3-beta1.zip", AppUpdate.AssetFor(r, "win-x64")!.Name);
        Assert.Equal("AetherCardManager-linux-x64-0.3-beta1.tar.gz", AppUpdate.AssetFor(r, "linux-x64")!.Name);
        Assert.Null(AppUpdate.AssetFor(r, "win-arm64"));
        Assert.Null(AppUpdate.AssetFor(r, "osx-arm64"));
        // another version's package or a look-alike name is never taken
        var odd = r with { Assets = [new("AetherCardManager-win-x64-0.30-beta1.zip", "u", 1), new("AetherCardManager-win-x64-0.3-betaX.zip", "u", 1),
                                     new("AetherCardManager-win-x64-0.3-beta1.zip.sig", "u", 1)] };
        Assert.Null(AppUpdate.AssetFor(odd, "win-x64"));
    }

    // 0.1, 0.2 and the 0.3 betas rename the whole app folder at an update (the player's own files with it), delete the
    // <folder>.old of the update before, and cannot take a zip with a folder inside. Their code cannot be changed, but
    // they pick their package by its name: these are their rules, word for word (v0.2's and v0.3-beta6's AssetFor).
    // With the names package.ps1 gives now they find none, and their InstallUpdate then opens the release page.
    [Theory]
    [InlineData("v0.3", "win-x64")]
    [InlineData("v0.3", "linux-arm64")]
    [InlineData("v0.3-beta7", "win-arm64")]
    [InlineData("v0.3-beta7", "linux-x64")]
    public void Earlier_versions_find_no_package_of_theirs_in_a_release_with_the_names_of_now(string tag, string rid)
    {
        string ver = AppVersion.Parse(tag)!, t = tag.TrimStart('v'), ext = rid.StartsWith("win-", StringComparison.Ordinal) ? ".zip" : ".tar.gz";
        string[] now = [.. new[] { "win-x64", "win-arm64", "osx-arm64", "osx-x64", "linux-x64", "linux-arm64" }
                              .Select(x => $"AetherCardManager-{x}-{t}" + (x.StartsWith("linux-", StringComparison.Ordinal) ? ".tar.gz" : ".zip")),
                        .. new[] { "linux-x64", "linux-arm64" }.Select(x => $"AetherCardManager-{x}-{t}.AppImage"), $"Aether-{t}-release-files.zip", "SHA256SUMS.txt", "version.json"];
        string v02 = $"AetherCardManager-{ver}-{rid}{ext}";
        var beta6 = new System.Text.RegularExpressions.Regex("^AetherCardManager-" + System.Text.RegularExpressions.Regex.Escape(ver) + "(?:-beta[1-9][0-9]?)?-" +
                                                             System.Text.RegularExpressions.Regex.Escape(rid) + System.Text.RegularExpressions.Regex.Escape(ext) + "$");
        Assert.DoesNotContain(now, n => n == v02 || beta6.IsMatch(n));
        // and this version takes the package of now, never one with the old name (the old flat layout)
        var r = new ReleaseInfo(ver, tag, "", AppUpdate.ReleasesPage, [.. now.Select(n => new ReleaseAsset(n, "u", 1))]);
        Assert.Equal($"AetherCardManager-{rid}-{t}{ext}", AppUpdate.AssetFor(r, rid)!.Name);
        Assert.Null(AppUpdate.AssetFor(r with { Assets = [new($"AetherCardManager-{t}-{rid}{ext}", "u", 1)] }, rid));
    }

    static (ReleaseInfo R, Func<HttpRequestMessage, HttpResponseMessage> Serve) Release(byte[] pkg, string sums, long? size = null)
    {
        string name = "AetherCardManager-win-x64-0.2.zip";
        var r = new ReleaseInfo("0.2", "v0.2", "", AppUpdate.ReleasesPage,
            [new(name, "https://dl.example/" + name, size ?? pkg.Length), new("SHA256SUMS.txt", "https://dl.example/SHA256SUMS.txt", sums.Length)]);
        return (r, req => req.RequestUri!.AbsolutePath.EndsWith(".txt", StringComparison.Ordinal) ? Ok(sums) : Ok(pkg));
    }

    [Fact]
    public async Task The_download_is_kept_only_when_its_size_and_sha256_match()
    {
        using var t = new TempCard();
        byte[] pkg = Encoding.ASCII.GetBytes("a package");
        string sha = Convert.ToHexStringLower(SHA256.HashData(pkg));
        string good = $"{sha}  AetherCardManager-win-x64-0.2.zip\n{new string('0', 64)}  other.zip\n";

        var (r, serve) = Release(pkg, good);
        string path = await AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], t.Dir);
        Assert.Equal(pkg, File.ReadAllBytes(path));

        string bad = good.Replace(sha, new string('f', 64));
        (r, serve) = Release(pkg, bad);
        string dir2 = Path.Combine(t.Dir, "b");
        var e = await Assert.ThrowsAsync<UpdateException>(() => AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], dir2));
        Assert.Contains("the download is damaged", e.Message);
        Assert.False(File.Exists(Path.Combine(dir2, r.Assets[0].Name)));

        (r, serve) = Release(pkg, good, size: pkg.Length + 1);          // a byte short, however often it is asked for
        Assert.Contains("the download stopped", (await Assert.ThrowsAsync<UpdateException>(() =>
            AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], Path.Combine(t.Dir, "c"), options: new(TimeSpan.FromSeconds(30), 3, TimeSpan.Zero)))).Message);
        (r, serve) = Release(pkg, good, size: pkg.Length - 1);          // a byte more than the release says
        Assert.Contains("the download stopped", (await Assert.ThrowsAsync<UpdateException>(() =>
            AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], Path.Combine(t.Dir, "c2")))).Message);
        Assert.Empty(Directory.GetFiles(Path.Combine(t.Dir, "c2")));

        (r, serve) = Release(pkg, $"{sha}  some-other-name.zip\n");
        Assert.Contains("the download could not be checked", (await Assert.ThrowsAsync<UpdateException>(() =>
            AppUpdate.DownloadVerifiedAsync(new HttpClient(new FakeHttp(serve)), r, r.Assets[0], Path.Combine(t.Dir, "d")))).Message);
    }
}
