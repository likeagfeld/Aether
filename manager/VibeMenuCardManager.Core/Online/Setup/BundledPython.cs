// Aether Card Manager, GPL-3.0-or-later.
// The tunnel's own Python on Windows, from python.org's NuGet package at a fixed version. Never touches the player's.
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Online.Setup;

public static class BundledPython
{
    public sealed record Pin(string Package, string Version, string Sha256)
    {
        public string Url => $"https://api.nuget.org/v3-flatcontainer/{Package}/{Version}/{Package}.{Version}.nupkg";
        public string Stamp => Package + " " + Version + " " + Sha256;
    }

    // sha256, also checked against NuGet's own published hash of the package
    public static readonly Pin X64 = new("python", "3.12.10", "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8");
    public static readonly Pin Arm64 = new("pythonarm64", "3.12.10", "e397423b13b1f1db294cd822b13a695b9f95193f2dc4572ff30dd5cd83b99c37");

    public static Pin For(Architecture arch) => arch == Architecture.Arm64 ? Arm64 : X64;

    public static string Dir(string root) => Path.Combine(root, "python");
    public static string Exe(string root) => Path.Combine(Dir(root), "python.exe");
    const string StampFile = "AETHER_PYTHON";

    /// <summary>True when this version is in the folder already.</summary>
    public static bool Installed(string root, Pin pin)
    {
        var stamp = Path.Combine(Dir(root), StampFile);
        return File.Exists(Exe(root)) && File.Exists(stamp) && File.ReadAllText(stamp).Trim() == pin.Stamp;
    }

    /// <summary>Downloads and checks the package and unpacks its tools folder to &lt;root&gt;\python. On a failure nothing
    /// is left there.</summary>
    public static async Task InstallAsync(HttpClient http, string root, Pin? pin = null, CancellationToken ct = default)
    {
        pin ??= For(RuntimeInformation.OSArchitecture);
        if (Installed(root, pin)) return;
        byte[] b;
        using (var r = await http.GetAsync(pin.Url, ct))
        {
            r.EnsureSuccessStatusCode();
            b = await r.Content.ReadAsByteArrayAsync(ct);
        }
        if (!string.Equals(Convert.ToHexStringLower(SHA256.HashData(b)), pin.Sha256, StringComparison.OrdinalIgnoreCase))
            throw new TunnelSetupException(global::VibeMenuCardManager.Core.About.AppLog.Say($"The Python download was damaged: nothing was installed. Try again.", $"Python ({pin.Package} {pin.Version}) from NuGet did not match its sha256: nothing was installed."));

        var dir = Dir(root);
        var tmp = dir + ".tmp";
        if (Directory.Exists(tmp)) Directory.Delete(tmp, true);
        Directory.CreateDirectory(tmp);
        var tmpFull = Path.GetFullPath(tmp) + Path.DirectorySeparatorChar;
        try
        {
            using var z = new ZipArchive(new MemoryStream(b), ZipArchiveMode.Read);
            foreach (var e in z.Entries)
            {
                if (!e.FullName.StartsWith("tools/", StringComparison.Ordinal) || e.FullName.EndsWith('/')) continue;
                var dest = Path.GetFullPath(Path.Combine(tmp, e.FullName["tools/".Length..]));
                if (!dest.StartsWith(tmpFull, StringComparison.OrdinalIgnoreCase)) continue;      // never outside the folder
                Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
                e.ExtractToFile(dest, overwrite: true);
            }
            File.WriteAllText(Path.Combine(tmp, StampFile), pin.Stamp + "\n");
            if (Directory.Exists(dir)) Directory.Delete(dir, true);
            Directory.Move(tmp, dir);
        }
        finally { if (Directory.Exists(tmp)) Directory.Delete(tmp, true); }
    }
}
