// Aether Card Manager, GPL-3.0-or-later.
// Our own copy of eaudunord's NetLink tunnel (github.com/eaudunord/Netlink) in a folder of its own, apart from any the player runs.
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>What an install fetched: the commit, and the tunnel's own settings file.</summary>
public sealed record TunnelDownload(string Commit, string UpstreamConfig);

/// <summary>The set-up failed; the message says why in plain words.</summary>
public sealed class TunnelSetupException(string message) : Exception(message);

public static class OwnTunnel
{
    public const string Repo = "eaudunord/Netlink";
    public const string ConfigName = "netlink_config.ini";
    public const string CommitFile = "INSTALLED_COMMIT";
    /// <summary>How the helper and the supervisor agree on an update of the tunnel, by files in its folder. PendingFile:
    /// new files that have not run yet. FailedFile: the tunnel did not start with them. RefusedFile: files that were taken
    /// back.</summary>
    public const string PendingFile = "AETHER_PENDING";
    public const string FailedFile = "AETHER_FAILED";
    public const string RefusedFile = "AETHER_REFUSED";

    /// <summary>The tunnel's files, kept exactly as they are.</summary>
    public static readonly IReadOnlyList<string> FileNames = ["netlink.py", "tunnel.py", "modemClass.py", "dial-tone.wav"];

    public static string DefaultRoot => RootOverrideForTests ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "aether-netlink");
    /// <summary>Tests: another folder in place of this PC's own.</summary>
    public static string? RootOverrideForTests;
    public static string TunnelDir(string root) => Path.Combine(root, "tunnel");

    /// <summary>The id git gives a file's contents.</summary>
    public static string BlobSha(byte[] b) =>
        Convert.ToHexStringLower(SHA1.HashData([.. Encoding.ASCII.GetBytes("blob " + b.Length + "\0"), .. b]));

    static async Task<JsonElement> Api(HttpClient http, string path, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, "https://api.github.com/repos/" + Repo + "/" + path);
        req.Headers.UserAgent.Add(new ProductInfoHeaderValue("AetherCardManager", "1"));
        req.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
        using var r = await http.SendAsync(req, ct);
        // GitHub limits the questions of one address, which many people may share
        if ((int)r.StatusCode is 403 or 429)
            throw new TunnelSetupException(global::VibeMenuCardManager.Core.About.AppLog.Say("GitHub is limiting downloads from your network right now. Try again in a few minutes.",
                $"api.github.com answered {(int)r.StatusCode} ({r.ReasonPhrase}) for {Repo}/{path}"));
        r.EnsureSuccessStatusCode();
        using var doc = JsonDocument.Parse(await r.Content.ReadAsStringAsync(ct));
        return doc.RootElement.Clone();
    }

    /// <summary>Downloads the tunnel from one fixed commit, never the moving "main", and checks every file against git's
    /// own ids. Writes nothing unless all are right.</summary>
    public static async Task<TunnelDownload> InstallFilesAsync(HttpClient http, string root, CancellationToken ct = default)
    {
        var commit = (await Api(http, "commits/main", ct)).GetProperty("sha").GetString() ?? "";
        if (commit.Length != 40 || !commit.All(Uri.IsHexDigit)) throw new InvalidDataException(global::VibeMenuCardManager.Core.About.AppLog.Say("The NetLink tunnel could not be downloaded from GitHub. Try again later.", "GitHub did not name a commit for " + Repo + "."));
        var tree = await Api(http, "git/trees/" + commit + "?recursive=1", ct);
        var blobs = new Dictionary<string, string>();
        foreach (var e in tree.GetProperty("tree").EnumerateArray())
            if (e.GetProperty("type").GetString() == "blob" && e.GetProperty("path").GetString() is { } p && p.StartsWith("tunnel/"))
                blobs[p["tunnel/".Length..]] = e.GetProperty("sha").GetString() ?? "";

        var got = new Dictionary<string, byte[]>();
        foreach (var name in FileNames.Append(ConfigName))
        {
            if (!blobs.TryGetValue(name, out var want)) throw new InvalidDataException(global::VibeMenuCardManager.Core.About.AppLog.Say($"The NetLink tunnel's download is incomplete: nothing was installed. Try again later.", $"{name} is not in {Repo} at {commit}."));
            var url = $"https://raw.githubusercontent.com/{Repo}/{commit}/tunnel/{Uri.EscapeDataString(name)}";
            using var r = await http.GetAsync(url, ct);
            r.EnsureSuccessStatusCode();
            var b = await r.Content.ReadAsByteArrayAsync(ct);
            if (!string.Equals(BlobSha(b), want, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(global::VibeMenuCardManager.Core.About.AppLog.Say($"The NetLink tunnel's download was damaged: nothing was installed. Try again.", $"{name} from {Repo} at {commit} does not match its git blob: nothing was installed."));
            got[name] = b;
        }

        var dir = TunnelDir(root);
        Directory.CreateDirectory(dir);
        foreach (var name in FileNames) WriteAtomic(Path.Combine(dir, name), got[name]);
        WriteAtomic(Path.Combine(dir, CommitFile), Encoding.ASCII.GetBytes(commit + "\n"));
        // Remove what the helper's own updates left behind: it was about the files just replaced.
        foreach (var name in FileNames.Append(CommitFile).Select(n => n + ".prev").Concat([RefusedFile, PendingFile, FailedFile]))
            File.Delete(Path.Combine(dir, name));
        return new TunnelDownload(commit, Encoding.UTF8.GetString(got[ConfigName]));
    }

    /// <summary>Our dial code, which leads to the helper on this PC.</summary>
    public const string ServerBlock = "[server:7926]\nname = Aether Online\nhost = 127.0.0.1\nport = 20011\nhandler = transparent\n";

    /// <summary>Writes the tunnel's settings: its own defaults without any [server:7926], then ours at the end. Never write
    /// the word "version" in ours: netlink.py takes its version from the first line that has it.</summary>
    public static void WriteConfig(string root, string upstreamIni)
    {
        var text = upstreamIni.Replace("\r\n", "\n");
        var kept = new StringBuilder();
        bool skip = false;
        foreach (var line in text.Split('\n').Select((l, i) => (l, i)))
        {
            var t = line.l.Trim();
            if (t.StartsWith('[') && t.Contains(']')) skip = t[1..t.IndexOf(']')].Trim() == "server:7926";
            if (!skip) kept.Append(line.l).Append('\n');
        }
        var body = kept.ToString().TrimEnd('\n');
        var dir = TunnelDir(root);
        Directory.CreateDirectory(dir);
        WriteAtomic(Path.Combine(dir, ConfigName), new UTF8Encoding(false).GetBytes(body + "\n\n" + ServerBlock));
    }

    /// <summary>Writes the settings only the first time. After that the file is the player's and netlink.py's, and only our
    /// dial code is checked.</summary>
    public static void WriteConfigIfNew(string root, string upstreamIni)
    {
        if (File.Exists(Path.Combine(TunnelDir(root), ConfigName))) EnsureDialCode(root);
        else WriteConfig(root, upstreamIni);
    }

    /// <summary>Repairs our dial code in the present settings and keeps every other entry; the file is not touched when it
    /// is right. True when it was changed.</summary>
    public static bool EnsureDialCode(string root)
    {
        var path = Path.Combine(TunnelDir(root), ConfigName);
        var text = File.Exists(path) ? File.ReadAllText(path) : "";
        if (DialCodeRight(text)) return false;
        WriteConfig(root, text);
        return true;
    }

    static bool DialCodeRight(string text)
    {
        Dictionary<string, string>? ours = null;
        int count = 0;
        Dictionary<string, string>? cur = null;
        foreach (var raw in text.Replace("\r\n", "\n").Split('\n'))
        {
            var t = raw.Trim();
            if (t.StartsWith('[') && t.Contains(']'))
            {
                bool is7926 = t[1..t.IndexOf(']')].Trim() == "server:7926";
                cur = is7926 ? new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase) : null;
                if (is7926) { count++; ours = cur; }
                continue;
            }
            if (cur == null || t.Length == 0 || t.StartsWith(';') || t.StartsWith('#')) continue;
            int eq = t.IndexOfAny(['=', ':']);
            if (eq > 0) cur[t[..eq].Trim()] = t[(eq + 1)..].Trim();
        }
        if (count != 1 || ours == null) return false;
        return ours.GetValueOrDefault("host") == "127.0.0.1" && ours.GetValueOrDefault("port") == "20011"
               && string.Equals(ours.GetValueOrDefault("handler"), "transparent", StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>How the tunnel is run. --noupdate, because tunnel.py's own updater waits for an answer and fetches files
    /// unchecked; the helper updates it instead.</summary>
    public static ChildSpec TunnelSpec(string python, string root, string com) =>
        new("tunnel", python, ["-u", "tunnel.py", "--com", com, "--noupdate"], TunnelDir(root))
        {
            TrialMarker = Path.Combine(TunnelDir(root), PendingFile),
            FailedMarker = Path.Combine(TunnelDir(root), FailedFile),
        };

    public static string LogPath(string root) => Path.Combine(root, "logs", "aether-netlink.log");

    /// <summary>How the helper is run, as install.ps1 does it too. The tunnel must wait until it answers on port 20011.</summary>
    public static ChildSpec HelperSpec(string python, string helperDir, Func<int, bool>? listening = null) =>
        new("helper", python, ["-u", Path.Combine(helperDir, "aether_service.py"), "run", "--", "--host", "127.0.0.1", "--port", "20011",
                               "--udp-port", "20011", "--room", "-1", "--web-port", "7926", "--web-host", "auto", "--keep-line", "60"], helperDir)
        {
            Ready = async ct =>
            {
                var up = listening ?? LocalSetup.Listening;
                for (int i = 0; i < 80; i++)
                {
                    if (up(20011)) return true;
                    await Task.Delay(250, ct);
                }
                return up(20011);
            },
        };

    /// <summary>Where the helper is in our folder.</summary>
    public static string HelperDir(string root) => Path.Combine(root, "helper");

    /// <summary>Writes this version's helper into the folder.</summary>
    public static void WriteHelper(SetupKit kit, string root)
    {
        var dir = HelperDir(root);
        Directory.CreateDirectory(Path.Combine(dir, "themes"));
        WriteAtomic(Path.Combine(dir, "aether_service.py"), kit.File(SetupKit.PcFiles["aether_service.py"]));
        WriteAtomic(Path.Combine(dir, "sbhelper.py"), kit.File(SetupKit.PcFiles["sbhelper.py"]));
        WriteAtomic(Path.Combine(dir, "themes", "aether.json"), kit.File(SetupKit.PcFiles["aether_theme.json"]));
    }

    /// <summary>What Start runs, in order. Our own Python comes first on the PATH, so that nothing netlink.py installs can
    /// reach the player's.</summary>
    public static IReadOnlyList<ChildSpec> StartSpecs(string root, string com)
    {
        var py = VenvPython(root);
        var env = new Dictionary<string, string>
        {
            ["PATH"] = Path.GetDirectoryName(py)! + Path.PathSeparator + (Environment.GetEnvironmentVariable("PATH") ?? ""),
            ["VIRTUAL_ENV"] = VenvDir(root),
            ["PIP_DISABLE_PIP_VERSION_CHECK"] = "1",
        };
        return [HelperSpec(py, HelperDir(root)) with { Env = env },
                TunnelSpec(py, root, com) with { Env = env, Before = () => EnsureDialCode(root) ? "dial code 7926 put back in netlink_config.ini" : null }];
    }

    // the tunnel's own Python packages, in <root>\venv, never in the player's Python

    /// <summary>What the tunnel's files import. pystun3 is here because netlink.py would otherwise install it by itself.</summary>
    public static readonly IReadOnlyList<string> Packages = ["pyserial", "requests", "pystun3"];

    public static string VenvDir(string root) => Path.Combine(root, "venv");
    public static string VenvPython(string root) => OperatingSystem.IsWindows()
        ? Path.Combine(VenvDir(root), "Scripts", "python.exe")
        : Path.Combine(VenvDir(root), "bin", "python");

    /// <summary>Null when this Python can make a virtual environment, else why not.</summary>
    public static async Task<string?> CheckVenvSupportAsync(ILocalRunner run, string python, CancellationToken ct = default)
    {
        var r = await run.RunAsync(python, ["-c", "import venv, ensurepip"], null, ct);
        return r.Ok ? null : $"{python} is missing parts the NetLink tunnel needs. Install Python from python.org, or choose another python.exe.";
    }

    /// <summary>Makes the virtual environment and installs the packages in it. Throws TunnelSetupException on any failure
    /// and never falls back to the player's Python.</summary>
    public static async Task PrepareVenvAsync(ILocalRunner run, string python, string root, CancellationToken ct = default)
    {
        var venv = VenvDir(root);
        Directory.CreateDirectory(root);
        var r = await run.RunAsync(python, ["-m", "venv", venv], null, ct);
        var py = VenvPython(root);
        if (!r.Ok || !File.Exists(py))
            throw new TunnelSetupException(global::VibeMenuCardManager.Core.About.AppLog.Say($"{python} could not set up the NetLink tunnel: {Last(r)}. Nothing was installed into your Python.", $"{python} could not make the tunnel's virtual environment in {venv}: {Last(r)}. Nothing was installed into your Python."));
        r = await run.RunAsync(py, ["-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-cache-dir", .. Packages], null, ct);
        if (!r.Ok)
            throw new TunnelSetupException(global::VibeMenuCardManager.Core.About.AppLog.Say("What the NetLink tunnel needs could not be installed. Check the internet connection and try again.",
                $"The tunnel's packages ({string.Join(", ", Packages)}) did not install into its virtual environment: {Last(r)}"));
        r = await run.RunAsync(py, ["-c", "import serial, requests, stun"], null, ct);
        if (!r.Ok)
            throw new TunnelSetupException($"The NetLink tunnel's setup is incomplete: {Last(r)}");
    }

    static string Last(CommandResult r) =>
        (r.Error + "\n" + r.Output).Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).LastOrDefault() ?? $"exit code {r.ExitCode}";

    /// <summary>Stops ours, then deletes our folder. Refuses any folder not called aether-netlink, so that the player's own
    /// can never be deleted.</summary>
    public static async Task UninstallAsync(IHelperRun? running, string root)
    {
        var full = Path.TrimEndingDirectorySeparator(Path.GetFullPath(root));
        if (!string.Equals(Path.GetFileName(full), "aether-netlink", StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException(full + " is not Aether's own tunnel folder: nothing was removed.");
        if (running != null) await running.StopAsync();
        if (Directory.Exists(full)) Directory.Delete(full, recursive: true);
    }

    static void WriteAtomic(string path, byte[] b)
    {
        var tmp = path + ".tmp";
        File.WriteAllBytes(tmp, b);
        File.Move(tmp, path, overwrite: true);
    }
}
