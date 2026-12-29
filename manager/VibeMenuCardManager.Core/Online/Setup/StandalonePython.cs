// Aether Card Manager, GPL-3.0-or-later.
// The tunnel's own Python on a Mac and on Linux, from python-build-standalone at a fixed version. Never uses the player's.
using System.Formats.Tar;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Online.Setup;

public static class StandalonePython
{
    public sealed record Pin(string Target, string Version, string Release, string Sha256)
    {
        public string Url => $"https://github.com/astral-sh/python-build-standalone/releases/download/{Release}/cpython-{Version}%2B{Release}-{Target}-install_only_stripped.tar.gz";
        public string Stamp => Target + " " + Version + " " + Release + " " + Sha256;
    }

    // the last release with 3.12.10, the version Windows gets; each sha256 is from its own SHA256SUMS
    const string Release = "20250529";
    public static readonly Pin MacArm64 = new("aarch64-apple-darwin", BundledPython.X64.Version, Release, "2579c9ffcbb0a745f1de3d645612c7466269eb9a23316a54ece49d50c1c9122f");
    public static readonly Pin MacX64 = new("x86_64-apple-darwin", BundledPython.X64.Version, Release, "f171af578ecdbbcf63cbb0abd08f382df3e0d091e98c3161b3f84cd9d0acc0fd");
    public static readonly Pin LinuxX64 = new("x86_64-unknown-linux-gnu", BundledPython.X64.Version, Release, "f50d08e0304b15d752b22932047135c1dc02f81977b284e51288be9d90627bca");
    public static readonly Pin LinuxArm64 = new("aarch64-unknown-linux-gnu", BundledPython.X64.Version, Release, "235d0666528a8e948896f68c08964dc8dd14a54c68e5cbd4924594d2e20f81b9");

    public static Pin For(LocalOs os, Architecture arch) => (os, arch) switch
    {
        (LocalOs.Mac, Architecture.Arm64) => MacArm64,
        (LocalOs.Mac, Architecture.X64) => MacX64,
        (LocalOs.Linux, Architecture.X64) => LinuxX64,
        (LocalOs.Linux, Architecture.Arm64) => LinuxArm64,
        _ => throw new PlatformNotSupportedException($"There is no Python for {os} on {arch} to set Aether Online up with."),
    };

    public static string Dir(string root) => Path.Combine(root, "python");
    public static string Exe(string root) => Path.Combine(Dir(root), "bin", "python3");
    const string StampFile = "AETHER_PYTHON";

    /// <summary>True when this version is in the folder already.</summary>
    public static bool Installed(string root, Pin pin)
    {
        var stamp = Path.Combine(Dir(root), StampFile);
        return File.Exists(Exe(root)) && File.Exists(stamp) && File.ReadAllText(stamp).Trim() == pin.Stamp;
    }

    /// <summary>Downloads and checks the archive and unpacks it to &lt;root&gt;/python. On a failure nothing is left there.
    /// <param name="link">Tests on Windows: replaces the making of a symbolic link.</param></summary>
    public static async Task InstallAsync(HttpClient http, string root, Pin pin, CancellationToken ct = default, Action<string, string>? link = null)
    {
        if (Installed(root, pin)) return;
        byte[] b;
        using (var r = await http.GetAsync(pin.Url, ct))
        {
            r.EnsureSuccessStatusCode();
            b = await r.Content.ReadAsByteArrayAsync(ct);
        }
        if (!string.Equals(Convert.ToHexStringLower(SHA256.HashData(b)), pin.Sha256, StringComparison.OrdinalIgnoreCase))
            throw new TunnelSetupException(global::VibeMenuCardManager.Core.About.AppLog.Say("The download did not arrive whole: nothing was installed. Check the internet connection and try again.", $"Python {pin.Version} ({pin.Url}): the sha256 is not {pin.Sha256}"));

        var dir = Dir(root);
        var tmp = dir + ".tmp";
        if (Directory.Exists(tmp)) Directory.Delete(tmp, true);
        Directory.CreateDirectory(tmp);
        try
        {
            var links = Unpack(b, tmp);
            if (link == null)
                foreach (var (path, target) in links)
                {
                    if (File.Exists(path) || Directory.Exists(path)) File.Delete(path);
                    File.CreateSymbolicLink(path, target);
                }
            File.WriteAllText(Path.Combine(tmp, StampFile), pin.Stamp + "\n");
            if (Directory.Exists(dir)) Directory.Delete(dir, true);
            Directory.Move(tmp, dir);
            if (link != null)
                foreach (var (path, target) in links) link(dir + path[tmp.Length..], target);
        }
        catch (InvalidDataException e)
        {
            throw new TunnelSetupException($"Python {pin.Version}'s archive is not as expected ({e.Message}): nothing was installed.");
        }
        finally { if (Directory.Exists(tmp)) Directory.Delete(tmp, true); }
    }

    /// <summary>Unpacks the files and returns the links, which must be made last: no file may be written through one.
    /// Refuses anything that lies or points outside python/.</summary>
    static List<(string Path, string Target)> Unpack(byte[] archive, string tmp)
    {
        const string Top = "python/";
        var full = Path.GetFullPath(tmp) + Path.DirectorySeparatorChar;
        string Inside(string rel, string what)
        {
            var dest = Path.GetFullPath(Path.Combine(tmp, rel));
            if (!dest.StartsWith(full, StringComparison.Ordinal)) throw new InvalidDataException(what + " is outside its folder");
            return dest;
        }
        var links = new List<(string, string)>();
        using var tar = new TarReader(new GZipStream(new MemoryStream(archive), CompressionMode.Decompress));
        while (tar.GetNextEntry() is { } e)
        {
            var name = e.Name.Replace('\\', '/');
            if (name.StartsWith("./", StringComparison.Ordinal)) name = name[2..];
            if (e.EntryType is TarEntryType.ExtendedAttributes or TarEntryType.GlobalExtendedAttributes) continue;
            if (name.TrimEnd('/') == "python") continue;
            if (!name.StartsWith(Top, StringComparison.Ordinal) || name.Split('/').Contains("..")) throw new InvalidDataException(e.Name + " is outside its folder");
            var dest = Inside(name[Top.Length..], e.Name);
            switch (e.EntryType)
            {
                case TarEntryType.Directory:
                    Directory.CreateDirectory(dest);
                    break;
                case TarEntryType.RegularFile or TarEntryType.V7RegularFile:
                    Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
                    using (var f = File.Create(dest)) e.DataStream?.CopyTo(f);
                    if (!OperatingSystem.IsWindows()) File.SetUnixFileMode(dest, e.Mode & (UnixFileMode)0b111_111_111);
                    break;
                case TarEntryType.SymbolicLink:
                    if (e.LinkName.StartsWith('/') || Path.IsPathRooted(e.LinkName)) throw new InvalidDataException(e.Name + " links outside its folder");
                    Inside(Path.Combine(Path.GetDirectoryName(name[Top.Length..]) ?? "", e.LinkName), e.Name + "'s link");
                    Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
                    links.Add((dest, e.LinkName));
                    break;
                default:
                    throw new InvalidDataException(e.Name + " is of a kind this Python never holds");
            }
        }
        return links;
    }
}
