// Aether Card Manager, GPL-3.0-or-later.
// The menu music's pin: what a pinned manifest is (one file, its pieces on main), that the committed one is pinned,
// that a packaged build is refused while it is empty or unpinned (Music/Music.targets, with package.ps1's
// -p:AetherMusicPin=required), that manager/release/music_manifest.py cuts pieces and writes one that passes, and
// that main's manifest is followed when it names a newer music version.
using System.Diagnostics;
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Music;

public class MusicManifestTests
{
    const string Base = "https://raw.githubusercontent.com/likeagfeld/Aether/main/music/1/";
    static readonly string Sha = new('a', 64);

    static string Piece(int n, long bytes, string? sha = null, string? name = null) =>
        $"\n    {{ \"piece\": \"{name ?? $"BGM.MUS.{n:D3}"}\", \"bytes\": {bytes}, \"piece_sha256\": \"{sha ?? new string("0123456789abcdef"[n % 16], 64)}\" }}";

    /// <summary>24 pieces of 40 MiB (the last one the rest) for the 991,250,432 B of Entry().</summary>
    static readonly string Pieces = string.Join(",", Enumerable.Range(1, 24).Select(n => Piece(n, n < 24 ? 41943040 : 991250432 - 23 * 41943040L))) + "\n  ";

    static string Json(string files, string baseUrl = Base, string version = "2", string music = "1", string? pieces = null) =>
        $"{{\n  \"version\": {version},\n  \"music_version\": {music},\n  \"base_url\": \"{baseUrl}\",\n  \"files\": [{files}],\n  \"pieces\": [{pieces ?? Pieces}]\n}}\n";

    static string Entry(string name = "BGM.MUS", string path = "aether/MUSIC/BGM.MUS", string size = "991250432", string? sha = null) =>
        $"\n    {{ \"name\": \"{name}\", \"card_path\": \"{path}\", \"size\": {size}, \"sha256\": \"{sha ?? Sha}\" }}\n  ";

    public static readonly TheoryData<string, string> Unpinned = new()
    {
        { "empty", Json("") },
        { "no sha256", Json(Entry(sha: "")) },
        { "a short sha256", Json(Entry(sha: new string('a', 63))) },
        { "an upper-case sha256", Json(Entry(sha: new string('A', 64))) },
        { "no size", Json(Entry(size: "0")) },
        { "another name", Json(Entry(name: "MIX.MUS")) },
        { "another card path", Json(Entry(path: "aether/BGM.MUS")) },
        { "two files", Json(Entry() + "," + Entry()) },
        { "another host", Json(Entry(), baseUrl: "https://example.com/music/1/") },
        { "plain http", Json(Entry(), baseUrl: "http://raw.githubusercontent.com/likeagfeld/Aether/main/music/1/") },
        { "a release, not main", Json(Entry(), baseUrl: "https://github.com/likeagfeld/Aether/releases/download/music-1/") },
        { "another branch", Json(Entry(), baseUrl: "https://raw.githubusercontent.com/likeagfeld/Aether/AO/music/1/") },
        { "the folder of another music version", Json(Entry(), music: "2") },
        { "no music version", Json(Entry(), music: "0") },
        { "another version", Json(Entry(), version: "1") },
        { "no pieces", Json(Entry(), pieces: "") },
        { "a piece missing from the row", Json(Entry(size: "100"), pieces: Piece(1, 60) + "," + Piece(3, 40)) },
        { "pieces that are not the file's size", Json(Entry(size: "100"), pieces: Piece(1, 60) + "," + Piece(2, 41)) },
        { "a piece over 50 MiB", Json(Entry(size: "52428901"), pieces: Piece(1, 52428801) + "," + Piece(2, 100)) },
        { "a piece with no hash", Json(Entry(size: "100"), pieces: Piece(1, 60) + "," + Piece(2, 40, sha: "")) },
    };

    [Fact]
    public void A_pinned_manifest_names_one_file_its_size_its_hash_and_its_pieces_on_main()
    {
        var m = MusicManifest.Parse(Json(Entry()));
        Assert.NotNull(m);
        Assert.Equal(new MusicFile("BGM.MUS", 991250432, Sha), m.File);
        Assert.Equal(1, m.MusicVersion);
        Assert.Equal(24, m.Pieces.Count);
        Assert.Equal(new MusicPiece("BGM.MUS.001", 41943040, new string('1', 64)), m.Pieces[0]);
        Assert.Equal(991250432, m.Pieces.Sum(p => p.Size));
        Assert.All(m.Pieces, p => Assert.True(p.Size <= MusicManifest.MaxPiece));
        Assert.Equal(Base + "BGM.MUS.024", m.PieceUrl(m.Pieces[23]));
        Assert.Equal("945 MB", m.SizeText);
        Assert.Empty(MusicManifest.Problems(Json(Entry())));
    }

    [Theory]
    [MemberData(nameof(Unpinned))]
    public void Anything_less_is_not_a_pin(string what, string json)
    {
        Assert.True(MusicManifest.Problems(json).Count > 0, what);
        Assert.Null(MusicManifest.Parse(json));
    }

    [Fact]
    public void The_committed_manifest_is_embedded_and_is_empty_or_pinned_never_half_filled()
    {
        string committed = File.ReadAllText(Repo.P("manager/VibeMenuCardManager.Core/Music/music-manifest.json"));
        Assert.Equal(committed.ReplaceLineEndings("\n"), MusicManifest.EmbeddedText()!.ReplaceLineEndings("\n"));
        var problems = MusicManifest.Problems(committed);
        if (problems.Count > 0) Assert.Equal(["no file is listed (the release cut fills it in: manager/release/music_manifest.py)"], problems);
        Assert.Equal(problems.Count == 0, MusicManifest.Pinned != null);
    }

    [Fact]
    public void The_committed_manifest_is_pinned()
    {
        var m = MusicManifest.Pinned;
        Assert.NotNull(m);
        Assert.Equal(new MusicFile("BGM.MUS", 991250432, "60599b716ecd7c597e7555a37be8bcde53f83fd046c940ff5a2951f24efc3335"), m.File);
        Assert.Equal((1, Base), (m.MusicVersion, m.BaseUrl));
    }

    [Fact]
    public void A_test_run_has_no_music_to_offer_unless_a_test_brings_its_own()
    {
        // TestAppData: the build's own pin (945 MB on GitHub) is never what a test prepares a card with
        Assert.Null(MusicManifest.Current);
    }

    [Fact]
    public void Mains_manifest_is_asked_for_where_this_repository_keeps_it()
    {
        // every build that is out asks main for this path: the file can never be moved or renamed
        const string Raw = "https://raw.githubusercontent.com/likeagfeld/Aether/main/";
        Assert.Equal(Raw + "manager/VibeMenuCardManager.Core/Music/music-manifest.json", MusicManifest.OnMain);
        Assert.True(File.Exists(Repo.P(MusicManifest.OnMain[Raw.Length..])));
    }

    // ---- main's manifest: a build follows a newer music version (main only has the newest pieces) ----

    static MusicManifest Have(int music = 1) => MusicManifest.Parse(Json(Entry(), music: music.ToString(), baseUrl: Base.Replace("/1/", $"/{music}/")))!;

    static async Task<(MusicManifest Got, MusicCache Cache, List<string> Asked)> Follow(TempCard t, string? onMain, MusicManifest have, int status = 200)
    {
        var cache = new MusicCache(Path.Combine(t.Dir, "app-data", "music"));
        var http = new FakeHttp(_ => onMain == null || status != 200
            ? new HttpResponseMessage(status == 200 ? System.Net.HttpStatusCode.NotFound : (System.Net.HttpStatusCode)status)
            : new HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new StringContent(onMain) });
        var got = await MusicManifest.FollowMainAsync(new HttpClient(http), have, cache, "https://main.example/music-manifest.json");
        return (got, cache, http.Asked);
    }

    [Fact]
    public async Task A_newer_music_version_on_main_is_followed_and_kept_on_this_PC()
    {
        using var t = new TempCard();
        string newer = Json(Entry(sha: new string('c', 64)), music: "2", baseUrl: Base.Replace("/1/", "/2/"));
        var (got, cache, asked) = await Follow(t, newer, Have());
        Assert.Equal(["https://main.example/music-manifest.json"], asked);
        Assert.Equal((2, new string('c', 64), Base.Replace("/1/", "/2/")), (got.MusicVersion, got.File.Sha256, got.BaseUrl));
        Assert.Equal(2, cache.Manifest()?.MusicVersion);
        // from then on, with no network: this PC's newest is main's, and a later build that pins a newer one wins again
        Assert.Equal(2, MusicManifest.Newest(Have(), cache)?.MusicVersion);
        Assert.Equal(3, MusicManifest.Newest(Have(3), cache)?.MusicVersion);
        Assert.Null(MusicManifest.Newest(null, cache));                  // a build that pins no music offers none
    }

    [Theory]
    [InlineData("same")]
    [InlineData("older")]
    [InlineData("not a manifest")]
    [InlineData("half filled")]
    [InlineData("404")]
    [InlineData("503")]
    public async Task Anything_else_on_main_changes_nothing(string what)
    {
        using var t = new TempCard();
        var have = Have(2);
        string? onMain = what switch
        {
            "same" => Json(Entry(sha: new string('c', 64)), music: "2", baseUrl: Base.Replace("/1/", "/2/")),
            "older" => Json(Entry()),
            "not a manifest" => "<html>sign in to the hotel Wi-Fi</html>",
            "half filled" => Json(Entry(), music: "3"),                  // music version 3 with version 1's folder
            _ => null,
        };
        var (got, cache, _) = await Follow(t, onMain, have, what == "503" ? 503 : 200);
        Assert.Same(have, got);
        Assert.Null(cache.Manifest());
    }

    [Fact]
    public async Task A_manifest_that_is_not_mains_own_is_not_followed_and_main_is_not_asked()
    {
        using var t = new TempCard();
        var cache = new MusicCache(Path.Combine(t.Dir, "music"));
        var http = new FakeHttp(_ => throw new InvalidOperationException("asked"));
        var local = Have() with { BaseUrl = "http://127.0.0.1:9/" };
        Assert.Same(local, await MusicManifest.FollowMainAsync(new HttpClient(http), local, cache));
        var whole = new MusicManifest(Base, Have().File);                // no pieces: a mirror with the whole file
        Assert.Same(whole, await MusicManifest.FollowMainAsync(new HttpClient(http), whole, cache, "https://main.example/m.json"));
        Assert.Empty(http.Asked);
    }

    static (int Exit, string Log) Check(string manifest, bool required)
    {
        var psi = new ProcessStartInfo("dotnet", ["msbuild", Repo.P("manager/VibeMenuCardManager.Core/Music/Music.targets"), "-nologo", "-t:AetherMusicPinCheck",
                                                  "-p:AetherMusicManifest=" + manifest, .. required ? ["-p:AetherMusicPin=required"] : Array.Empty<string>()])
            { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        using var p = Process.Start(psi)!;
        string log = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
        p.WaitForExit();
        return (p.ExitCode, log);
    }

    [Fact]
    public void A_packaged_build_is_refused_with_an_empty_manifest_and_a_developers_build_is_not()
    {
        using var t = new TempCard();
        string f = Path.Combine(t.Dir, "m.json");
        File.WriteAllText(f, Json("", pieces: ""));
        var (exit, log) = Check(f, required: true);
        Assert.True(exit != 0, log);
        Assert.Contains("lists no file", log);
        Assert.Equal(0, Check(f, required: false).Exit);
        File.WriteAllText(f, Json(Entry()));
        var ok = Check(f, required: true);
        Assert.True(ok.Exit == 0, ok.Log);
    }

    /// <summary>Music.targets reads the text with patterns: these four need arithmetic, and are left to Problems and to
    /// music_manifest.py check, which package.ps1 runs before it publishes.</summary>
    static readonly string[] NotSeenByTheBuild = ["the folder of another music version", "a piece missing from the row", "pieces that are not the file's size", "a piece over 50 MiB"];

    public static TheoryData<string, string> UnpinnedToTheBuild()
    {
        var d = new TheoryData<string, string>();
        foreach (var row in Unpinned)
            if (!NotSeenByTheBuild.Contains((string)row[0])) d.Add((string)row[0], (string)row[1]);
        return d;
    }

    [Theory]
    [MemberData(nameof(UnpinnedToTheBuild))]
    public void A_packaged_build_is_refused_with_an_unpinned_manifest(string what, string json)
    {
        using var t = new TempCard();
        string f = Path.Combine(t.Dir, "m.json");
        File.WriteAllText(f, json);
        var (exit, log) = Check(f, required: true);
        Assert.True(exit != 0, what + "\n" + log);
        Assert.Contains("menu music:", log);
    }

    [Fact]
    public void The_check_is_part_of_the_Core_build_and_packaging_asks_for_it()
    {
        Assert.Contains("<Import Project=\"Music\\Music.targets\" />", File.ReadAllText(Repo.P("manager/VibeMenuCardManager.Core/VibeMenuCardManager.Core.csproj")));
        string ps1 = File.ReadAllText(Repo.P("manager/release/package.ps1"));
        Assert.Contains("-p:AetherMusicPin=required", ps1);
    }

    [SkippableFact]
    public void The_tool_writes_a_manifest_from_a_folder_that_passes_and_checks_a_folder_against_it()
    {
        string? py = new[] { "python", "python3" }.FirstOrDefault(n =>
        {
            try { using var p = Process.Start(new ProcessStartInfo(n, ["--version"]) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false })!; p.WaitForExit(); return p.ExitCode == 0; }
            catch (System.ComponentModel.Win32Exception) { return false; }
        });
        Skip.If(py == null, "no Python here");
        using var t = new TempCard();
        byte[] body = TempCard.DataBytes(3, 70_000);
        string folder = Path.Combine(t.Dir, "in"), cut = Path.Combine(t.Dir, "music"), outFile = Path.Combine(t.Dir, "music-manifest.json");
        Directory.CreateDirectory(folder);
        File.WriteAllBytes(Path.Combine(folder, "BGM.MUS"), body);
        (int Exit, string Log) Tool(params string[] a)
        {
            using var p = Process.Start(new ProcessStartInfo(py!, [Repo.P("manager/release/music_manifest.py"), .. a]) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false })!;
            string log = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
            p.WaitForExit();
            return (p.ExitCode, log);
        }
        var made = Tool("make", folder, "--pieces", cut, "--piece-size", "30000", "--out", outFile);
        Assert.True(made.Exit == 0, made.Log);
        string json = File.ReadAllText(outFile);
        Assert.DoesNotContain("\r", json);
        var m = MusicManifest.Parse(json);
        Assert.NotNull(m);
        Assert.Equal(new MusicFile("BGM.MUS", body.Length, Convert.ToHexStringLower(SHA256.HashData(body))), m.File);
        Assert.Equal(new MusicPiece[] { new("BGM.MUS.001", 30000, Convert.ToHexStringLower(SHA256.HashData(body.AsSpan(0, 30000)))),
                                        new("BGM.MUS.002", 30000, Convert.ToHexStringLower(SHA256.HashData(body.AsSpan(30000, 30000)))),
                                        new("BGM.MUS.003", 10000, Convert.ToHexStringLower(SHA256.HashData(body.AsSpan(60000)))) }, m.Pieces);
        Assert.Equal(body.AsSpan(30000, 30000).ToArray(), File.ReadAllBytes(Path.Combine(cut, "1", "BGM.MUS.002")));
        Assert.Equal(Base + "BGM.MUS.003", m.PieceUrl(m.Pieces[2]));
        var built = Check(outFile, required: true);
        Assert.True(built.Exit == 0, built.Log);
        Assert.Equal(0, Tool("check", outFile, folder, "--pieces", cut).Exit);
        File.WriteAllBytes(Path.Combine(cut, "1", "BGM.MUS.002"), new byte[30000]);
        Assert.NotEqual(0, Tool("check", outFile, "--pieces", cut).Exit);
        File.WriteAllBytes(Path.Combine(folder, "BGM.MUS"), TempCard.DataBytes(4, 70_000));      // another mix: the pin no longer fits
        Assert.NotEqual(0, Tool("check", outFile, folder).Exit);
        Assert.Equal(MusicManifest.Pinned != null, Tool("check", Repo.P("manager/VibeMenuCardManager.Core/Music/music-manifest.json")).Exit == 0);
    }
}
