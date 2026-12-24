// Aether Card Manager, GPL-3.0-or-later.
// The own tunnel's Python on a Mac and on Linux: a python-build-standalone build of the same CPython the Windows
// set-up uses, one fixed archive per platform, checked by sha256 before a byte is unpacked, unpacked into
// <root>/python with its links and modes and nothing outside that folder. A fake HTTP handler and small stand-in
// archives (never the network).
using System.Formats.Tar;
using System.IO.Compression;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class StandalonePythonTests : IDisposable
{
    readonly string _base = Path.Combine(Path.GetTempPath(), "aether-spy-" + Guid.NewGuid().ToString("N")[..8]);
    string Root => Path.Combine(_base, "aether-netlink");
    public void Dispose() { if (Directory.Exists(_base)) Directory.Delete(_base, true); }

    public static byte[] Archive(params (string Name, string? Text, string? Link, int Mode)[] entries)
    {
        using var m = new MemoryStream();
        using (var gz = new GZipStream(m, CompressionLevel.Fastest, leaveOpen: true))
        using (var tar = new TarWriter(gz, TarEntryFormat.Pax))
            foreach (var (name, text, link, mode) in entries)
            {
                var e = new PaxTarEntry(link != null ? TarEntryType.SymbolicLink : TarEntryType.RegularFile, name) { Mode = (UnixFileMode)mode };
                if (link != null) e.LinkName = link;
                else e.DataStream = new MemoryStream(Encoding.UTF8.GetBytes(text!));
                tar.WriteEntry(e);
            }
        return m.ToArray();
    }

    const int X = 0b111_101_101, R = 0b110_100_100;      // 0755, 0644

    public static byte[] Small() => Archive(("python/bin/python3.12", "exe", null, X), ("python/bin/python3", null, "python3.12", X),
                                            ("python/lib/python3.12/os.py", "os", null, R), ("python/share/terminfo/2/2621", null, "../h/hp2621", X),
                                            ("python/share/terminfo/h/hp2621", "hp", null, R));

    public static StandalonePython.Pin PinFor(byte[] b) => StandalonePython.LinuxX64 with { Sha256 = Convert.ToHexStringLower(SHA256.HashData(b)) };

    static FakeHttp Serving(byte[] b) => new(req => req.RequestUri!.AbsoluteUri == StandalonePython.LinuxX64.Url
        ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(b) }
        : new HttpResponseMessage(HttpStatusCode.NotFound));

    /// <summary>Links as the unpacking asked for them (Windows cannot make them without a privilege; elsewhere they are real).</summary>
    readonly List<(string Path, string Target)> _links = [];
    Action<string, string>? Link => OperatingSystem.IsWindows() ? (p, t) => _links.Add((p, t)) : null;

    [Fact]
    public void One_fixed_archive_per_platform_of_the_same_Python_as_Windows()
    {
        // sha256: python-build-standalone release 20250529's own SHA256SUMS, and each archive downloaded and hashed (2026-12-23)
        var want = new (StandalonePython.Pin Pin, string Target, string Sha)[]
        {
            (StandalonePython.MacArm64, "aarch64-apple-darwin", "2579c9ffcbb0a745f1de3d645612c7466269eb9a23316a54ece49d50c1c9122f"),
            (StandalonePython.MacX64, "x86_64-apple-darwin", "f171af578ecdbbcf63cbb0abd08f382df3e0d091e98c3161b3f84cd9d0acc0fd"),
            (StandalonePython.LinuxX64, "x86_64-unknown-linux-gnu", "f50d08e0304b15d752b22932047135c1dc02f81977b284e51288be9d90627bca"),
            (StandalonePython.LinuxArm64, "aarch64-unknown-linux-gnu", "235d0666528a8e948896f68c08964dc8dd14a54c68e5cbd4924594d2e20f81b9"),
        };
        foreach (var (pin, target, sha) in want)
        {
            Assert.Equal((target, sha, "20250529"), (pin.Target, pin.Sha256, pin.Release));
            Assert.Equal(BundledPython.X64.Version, pin.Version);                 // the same CPython on every platform
            Assert.Equal($"https://github.com/astral-sh/python-build-standalone/releases/download/20250529/cpython-3.12.10%2B20250529-{target}-install_only_stripped.tar.gz", pin.Url);
        }
        Assert.Same(StandalonePython.MacArm64, StandalonePython.For(LocalOs.Mac, Architecture.Arm64));
        Assert.Same(StandalonePython.MacX64, StandalonePython.For(LocalOs.Mac, Architecture.X64));
        Assert.Same(StandalonePython.LinuxX64, StandalonePython.For(LocalOs.Linux, Architecture.X64));
        Assert.Same(StandalonePython.LinuxArm64, StandalonePython.For(LocalOs.Linux, Architecture.Arm64));
        Assert.Throws<PlatformNotSupportedException>(() => StandalonePython.For(LocalOs.Linux, Architecture.S390x));
        Assert.Throws<PlatformNotSupportedException>(() => StandalonePython.For(LocalOs.Windows, Architecture.X64));
    }

    [Fact]
    public void The_layout_is_one_python_folder_with_its_program_in_bin()
    {
        Assert.Equal(Path.Combine(Root, "python"), StandalonePython.Dir(Root));
        Assert.Equal(Path.Combine(Root, "python", "bin", "python3"), StandalonePython.Exe(Root));
    }

    [Fact]
    public async Task It_unpacks_into_our_python_folder_with_its_links_and_skips_a_second_download()
    {
        var b = Small();
        var fake = Serving(b);
        await StandalonePython.InstallAsync(new HttpClient(fake), Root, PinFor(b), link: Link);
        var bin = Path.Combine(Root, "python", "bin");
        Assert.Equal("exe", File.ReadAllText(Path.Combine(bin, "python3.12")));
        Assert.Equal("os", File.ReadAllText(Path.Combine(Root, "python", "lib", "python3.12", "os.py")));
        if (OperatingSystem.IsWindows())
            Assert.Equal([(Path.Combine(bin, "python3"), "python3.12"), (Path.Combine(Root, "python", "share", "terminfo", "2", "2621"), "../h/hp2621")], _links);
        else
        {
            Assert.Equal("python3.12", new FileInfo(Path.Combine(bin, "python3")).LinkTarget);
            Assert.Equal("exe", File.ReadAllText(StandalonePython.Exe(Root)));
            Assert.Equal("hp", File.ReadAllText(Path.Combine(Root, "python", "share", "terminfo", "2", "2621")));
            Assert.Equal((UnixFileMode)X, File.GetUnixFileMode(Path.Combine(bin, "python3.12")));
            Assert.Equal((UnixFileMode)R, File.GetUnixFileMode(Path.Combine(Root, "python", "lib", "python3.12", "os.py")));
            Assert.True(StandalonePython.Installed(Root, PinFor(b)));
            await StandalonePython.InstallAsync(new HttpClient(fake), Root, PinFor(b));
            Assert.Single(fake.Asked);                                              // already there: no download
        }
        Assert.False(Directory.Exists(Path.Combine(Root, "python.tmp")));
    }

    [Fact]
    public async Task An_archive_that_does_not_match_its_sha256_is_never_unpacked()
    {
        var b = Small();
        var pin = PinFor(b) with { Sha256 = new string('0', 64) };
        var x = await Assert.ThrowsAsync<TunnelSetupException>(() => StandalonePython.InstallAsync(new HttpClient(Serving(b)), Root, pin, link: Link));
        Assert.Equal("The download did not arrive whole: nothing was installed. Check the internet connection and try again.", x.Message);
        Assert.Contains(VibeMenuCardManager.Core.About.AppLog.Lines(), l => l.Contains("Python 3.12.10") && l.Contains("sha256"));
        Assert.False(Directory.Exists(Path.Combine(Root, "python")));
        Assert.False(Directory.Exists(Path.Combine(Root, "python.tmp")));
    }

    [Theory]
    [InlineData("python/../evil.txt", null)]             // a file outside the folder
    [InlineData("/abs/evil.txt", null)]
    [InlineData("python/bin/out", "../../../evil")]      // a link that points outside it
    [InlineData("python/bin/abs", "/etc/passwd")]
    [InlineData("other/file", null)]                     // not under python/ at all
    public async Task An_archive_that_reaches_outside_its_folder_installs_nothing(string name, string? link)
    {
        var b = Archive(("python/bin/python3.12", "exe", null, X), (name, link == null ? "no" : null, link, R));
        await Assert.ThrowsAsync<TunnelSetupException>(() => StandalonePython.InstallAsync(new HttpClient(Serving(b)), Root, PinFor(b), link: Link));
        Assert.False(Directory.Exists(Path.Combine(Root, "python")));
        Assert.False(Directory.Exists(Path.Combine(Root, "python.tmp")));
        Assert.False(File.Exists(Path.Combine(Root, "evil.txt")));
        Assert.False(File.Exists(Path.Combine(_base, "evil.txt")));
        Assert.Empty(_links);
    }

    [Fact]
    public async Task A_newer_pin_replaces_the_python_that_is_there()
    {
        var old = Archive(("python/bin/python3.12", "old", null, X), ("python/old-only", "x", null, R));
        await StandalonePython.InstallAsync(new HttpClient(Serving(old)), Root, PinFor(old), link: Link);
        var b = Small();
        Assert.False(StandalonePython.Installed(Root, PinFor(b)));
        await StandalonePython.InstallAsync(new HttpClient(Serving(b)), Root, PinFor(b), link: Link);
        Assert.Equal("exe", File.ReadAllText(Path.Combine(Root, "python", "bin", "python3.12")));
        Assert.False(File.Exists(Path.Combine(Root, "python", "old-only")));
    }
}
