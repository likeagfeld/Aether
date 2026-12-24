// Aether Card Manager, GPL-3.0-or-later.
// The menu music's pin: what a pinned manifest is, that the committed one is either empty (a developer's build: no
// music offered) or pinned, that a packaged build is refused while it is empty or unpinned (Music/Music.targets, with
// package.ps1's -p:AetherMusicPin=required), and that manager/release/music_manifest.py writes one that passes.
using System.Diagnostics;
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Music;

namespace VibeMenuCardManager.Tests.Music;

public class MusicManifestTests
{
    const string Base = "https://github.com/likeagfeld/Aether/releases/download/music-1/";
    static readonly string Sha = new('a', 64);

    static string Json(string files, string baseUrl = Base, string version = "1") =>
        $"{{\n  \"version\": {version},\n  \"base_url\": \"{baseUrl}\",\n  \"files\": [{files}]\n}}\n";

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
        { "another host", Json(Entry(), baseUrl: "https://example.com/music/") },
        { "plain http", Json(Entry(), baseUrl: "http://github.com/likeagfeld/Aether/releases/download/music-1/") },
        { "another version", Json(Entry(), version: "2") },
    };

    [Fact]
    public void A_pinned_manifest_names_one_file_its_size_its_hash_and_a_release_of_this_repository()
    {
        var m = MusicManifest.Parse(Json(Entry()));
        Assert.NotNull(m);
        Assert.Equal(new MusicFile("BGM.MUS", 991250432, Sha), m.File);
        Assert.Equal(Base + "BGM.MUS", m.Url);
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
        File.WriteAllText(f, Json(""));
        var (exit, log) = Check(f, required: true);
        Assert.True(exit != 0, log);
        Assert.Contains("lists no file", log);
        Assert.Equal(0, Check(f, required: false).Exit);
        File.WriteAllText(f, Json(Entry()));
        var ok = Check(f, required: true);
        Assert.True(ok.Exit == 0, ok.Log);
    }

    [Theory]
    [MemberData(nameof(Unpinned))]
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
        string folder = Path.Combine(t.Dir, "music"), outFile = Path.Combine(t.Dir, "music-manifest.json");
        Directory.CreateDirectory(folder);
        File.WriteAllBytes(Path.Combine(folder, "BGM.MUS"), body);
        (int Exit, string Log) Tool(params string[] a)
        {
            using var p = Process.Start(new ProcessStartInfo(py!, [Repo.P("manager/release/music_manifest.py"), .. a]) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false })!;
            string log = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
            p.WaitForExit();
            return (p.ExitCode, log);
        }
        var made = Tool("make", folder, "--tag", "music-1", "--out", outFile);
        Assert.True(made.Exit == 0, made.Log);
        string json = File.ReadAllText(outFile);
        Assert.DoesNotContain("\r", json);
        var m = MusicManifest.Parse(json);
        Assert.NotNull(m);
        Assert.Equal(new MusicFile("BGM.MUS", body.Length, Convert.ToHexStringLower(SHA256.HashData(body))), m.File);
        Assert.Equal(Base + "BGM.MUS", m.Url);
        Assert.Equal(0, Check(outFile, required: true).Exit);
        Assert.Equal(0, Tool("check", outFile, folder).Exit);
        File.WriteAllBytes(Path.Combine(folder, "BGM.MUS"), TempCard.DataBytes(4, 70_000));      // another mix: the pin no longer fits
        Assert.NotEqual(0, Tool("check", outFile, folder).Exit);
        Assert.Equal(MusicManifest.Pinned != null, Tool("check", Repo.P("manager/VibeMenuCardManager.Core/Music/music-manifest.json")).Exit == 0);
    }
}
