// Aether Card Manager, GPL-3.0-or-later.
// The tunnel's own Python on Windows: python.org's official NuGet package at a fixed version, checked by sha256
// before anything is written, its tools\ folder unpacked into <root>\python (nothing else on the PC: no installer,
// PATH or registry). With a fake HTTP handler and a small stand-in package (never the network).
using System.IO.Compression;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online.Setup;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class BundledPythonTests : IDisposable
{
    readonly string _root = Path.Combine(Path.GetTempPath(), "aether-pytest-" + Guid.NewGuid().ToString("N")[..8], "aether-netlink");
    public void Dispose() { var p = Path.GetDirectoryName(_root)!; if (Directory.Exists(p)) Directory.Delete(p, true); }

    static byte[] Nupkg()
    {
        using var m = new MemoryStream();
        using (var z = new ZipArchive(m, ZipArchiveMode.Create, leaveOpen: true))
        {
            foreach (var (name, text) in new[] { ("tools/python.exe", "exe"), ("tools/Lib/venv/__init__.py", "venv"), ("python.nuspec", "spec"), ("tools/../evil.txt", "no") })
            {
                using var w = new StreamWriter(z.CreateEntry(name).Open());
                w.Write(text);
            }
        }
        return m.ToArray();
    }

    static BundledPython.Pin PinFor(byte[] b) => new("python", "3.12.10", Convert.ToHexStringLower(SHA256.HashData(b)));

    static FakeHttp Serving(byte[] b) => new(req => req.RequestUri!.ToString() == "https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg"
        ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(b) }
        : new HttpResponseMessage(HttpStatusCode.NotFound));

    [Fact]
    public void The_pins_are_python_orgs_package_at_a_fixed_version_for_x64_and_arm64()
    {
        Assert.Equal(("python", "3.12.10"), (BundledPython.X64.Package, BundledPython.X64.Version));
        Assert.Equal(("pythonarm64", "3.12.10"), (BundledPython.Arm64.Package, BundledPython.Arm64.Version));
        Assert.Equal("0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8", BundledPython.X64.Sha256);
        Assert.Equal("e397423b13b1f1db294cd822b13a695b9f95193f2dc4572ff30dd5cd83b99c37", BundledPython.Arm64.Sha256);
        Assert.Same(BundledPython.Arm64, BundledPython.For(Architecture.Arm64));
        Assert.Same(BundledPython.X64, BundledPython.For(Architecture.X64));
    }

    [Fact]
    public async Task It_unpacks_tools_into_our_python_folder_and_skips_a_second_download()
    {
        var b = Nupkg();
        var fake = Serving(b);
        await BundledPython.InstallAsync(new HttpClient(fake), _root, PinFor(b));
        Assert.Equal("exe", File.ReadAllText(BundledPython.Exe(_root)));
        Assert.Equal("venv", File.ReadAllText(Path.Combine(_root, "python", "Lib", "venv", "__init__.py")));
        Assert.False(File.Exists(Path.Combine(_root, "python", "python.nuspec")));        // only tools\
        Assert.False(File.Exists(Path.Combine(_root, "evil.txt")));                         // nothing outside the folder
        await BundledPython.InstallAsync(new HttpClient(fake), _root, PinFor(b));
        Assert.Single(fake.Asked);                                                          // already there: no download
    }

    [Fact]
    public async Task A_package_that_does_not_match_its_sha256_writes_nothing()
    {
        var b = Nupkg();
        var pin = PinFor(b) with { Sha256 = new string('0', 64) };
        var x = await Assert.ThrowsAsync<TunnelSetupException>(() => BundledPython.InstallAsync(new HttpClient(Serving(b)), _root, pin));
        Assert.Contains("download was damaged", x.Message);
        Assert.False(Directory.Exists(Path.Combine(_root, "python")));
    }
}
