// Aether Card Manager, GPL-3.0-or-later.
// The installers the Aether Online setup runs, exactly as they are in the repository (online/dreampi, online/service),
// and the helper, the switchboard helper (online/helper: sbhelper.py and its page theme
// themes/aether.json, installed as themes/aether.json beside it), embedded in the app so a setup always runs the scripts this build was tested with. Nothing here
// installs anything itself: the setup copies these and runs them.
using System.Reflection;
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Online.Setup;

public sealed class SetupKit
{
    /// <summary>name on the DreamPi (in ~/aether-kit) -> embedded resource.</summary>
    public static readonly IReadOnlyDictionary<string, string> DreamPiFiles = new Dictionary<string, string>
    {
        ["install.sh"] = "kit/dreampi/install.sh",
        ["uninstall.sh"] = "kit/dreampi/uninstall.sh",
        ["aether_service.py"] = "kit/service/aether_service.py",
        ["sbhelper.py"] = "kit/sbhelper/sbhelper.py",
        ["aether_theme.json"] = "kit/sbhelper/themes/aether.json",
    };

    /// <summary>name in the PC's kit folder -> embedded resource (online/service's installers for Windows, Mac and Linux).</summary>
    public static readonly IReadOnlyDictionary<string, string> PcFiles = new Dictionary<string, string>
    {
        ["install.ps1"] = "kit/service/install.ps1",
        ["uninstall.ps1"] = "kit/service/uninstall.ps1",
        ["install.sh"] = "kit/service/install.sh",
        ["uninstall.sh"] = "kit/service/uninstall.sh",
        ["aether_service.py"] = "kit/service/aether_service.py",
        ["sbhelper.py"] = "kit/sbhelper/sbhelper.py",
        ["aether_theme.json"] = "kit/sbhelper/themes/aether.json",
    };

    /// <summary>What a Mac's or a Linux PC's log-in item runs in the Card Manager's own folder (online/service/aether_run.py).</summary>
    public const string Runner = "kit/service/aether_run.py";

    readonly Func<string, byte[]> _read;

    public SetupKit(Func<string, byte[]>? read = null) => _read = read ?? Embedded;

    public static byte[] Embedded(string resource)
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource)
                      ?? throw new InvalidOperationException("missing embedded " + resource);
        using var m = new MemoryStream();
        s.CopyTo(m);
        return m.ToArray();
    }

    /// <summary>A file's bytes; shell scripts with LF line ends (the DreamPi's bash refuses CR).</summary>
    public byte[] File(string resource)
    {
        var b = _read(resource);
        if (!resource.EndsWith(".sh", StringComparison.Ordinal)) return b;
        var o = new List<byte>(b.Length);
        for (int i = 0; i < b.Length; i++)
            if (!(b[i] == '\r' && i + 1 < b.Length && b[i + 1] == '\n')) o.Add(b[i]);
        return [.. o];
    }

    public IEnumerable<(string Name, byte[] Data)> DreamPi() => DreamPiFiles.Select(kv => (kv.Key, File(kv.Value)));

    /// <summary>online/service's installer for a Linux PC or a Mac, as copied there over SSH.</summary>
    public IEnumerable<(string Name, byte[] Data)> PcShell() =>
        new[] { "install.sh", "uninstall.sh", "aether_service.py", "sbhelper.py", "aether_theme.json" }.Select(n => (n, File(PcFiles[n])));

    /// <summary>The matchmaker the helper uses (sbhelper.py's MATCH_URL), for Test connection.</summary>
    public string MatchmakerUrl()
    {
        var m = System.Text.RegularExpressions.Regex.Match(System.Text.Encoding.UTF8.GetString(File(DreamPiFiles["sbhelper.py"])), "(?m)^MATCH_URL = \"([^\"]+)\"");
        return m.Success ? m.Groups[1].Value : "https://saturn.dreampipe.net/match_service.php";
    }

    /// <summary>The kit's online/service installers written to `dir` (for "This computer").</summary>
    public void WritePc(string dir)
    {
        Directory.CreateDirectory(dir);
        foreach (var (name, res) in PcFiles) System.IO.File.WriteAllBytes(Path.Combine(dir, name), File(res));
    }

    /// <summary>The helper this build carries, as md5sum prints it (the install is checked against it).</summary>
    public string HelperMd5() => Convert.ToHexStringLower(MD5.HashData(File(DreamPiFiles["sbhelper.py"])));
}
