// Aether Card Manager, GPL-3.0-or-later.
// Aether's own NetLink tunnel on a Windows PC, kept apart from any netlink.py the user already runs: the Card Manager
// owns a folder (%LOCALAPPDATA%\aether-netlink) holding its own copy of the tunnel and its own netlink_config.ini.
// The tunnel (netlink.py, tunnel.py, modemClass.py, dial-tone.wav and the default netlink_config.ini) is eaudunord's
// Netlink project, github.com/eaudunord/Netlink, downloaded as it is: always the latest, all files from main's one
// current commit (fetched at that commit's sha, never the moving "main"), each checked against its git blob sha1 in
// that commit's tree. Nothing is written unless every file checks out. The commit installed is kept in
// tunnel\INSTALLED_COMMIT.
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>What an install fetched: the commit, and eaudunord's default netlink_config.ini at that commit.</summary>
public sealed record TunnelDownload(string Commit, string UpstreamConfig);

/// <summary>Setting up the own tunnel failed; the message says why in plain words.</summary>
public sealed class TunnelSetupException(string message) : Exception(message);

public static class OwnTunnel
{
    public const string Repo = "eaudunord/Netlink";
    public const string ConfigName = "netlink_config.ini";
    public const string CommitFile = "INSTALLED_COMMIT";
    /// <summary>The helper service's tunnel update (aether_service.py TunnelUpdater, which follows eaudunord's main
    /// between installs): PendingFile says new files are in place and have not run (the supervisor's next start of the
    /// tunnel is a trial; a running tunnel is never restarted for an update), the supervisor answers FailedFile when the
    /// tunnel does not come up on them, and RefusedFile names files it rolled back. All in the tunnel folder.</summary>
    public const string PendingFile = "AETHER_PENDING";
    public const string FailedFile = "AETHER_FAILED";
    public const string RefusedFile = "AETHER_REFUSED";

    /// <summary>The tunnel's files, written into &lt;root&gt;\tunnel as they are.</summary>
    public static readonly IReadOnlyList<string> FileNames = ["netlink.py", "tunnel.py", "modemClass.py", "dial-tone.wav"];

    public static string DefaultRoot => RootOverrideForTests ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "aether-netlink");
    /// <summary>Tests: a folder in place of this PC's own (a test never sees the real install).</summary>
    public static string? RootOverrideForTests;
    public static string TunnelDir(string root) => Path.Combine(root, "tunnel");

    /// <summary>git's blob id of `b`: sha1 of "blob &lt;length&gt;\0" + the bytes.</summary>
    public static string BlobSha(byte[] b) =>
        Convert.ToHexStringLower(SHA1.HashData([.. Encoding.ASCII.GetBytes("blob " + b.Length + "\0"), .. b]));

    static async Task<JsonElement> Api(HttpClient http, string path, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, "https://api.github.com/repos/" + Repo + "/" + path);
        req.Headers.UserAgent.Add(new ProductInfoHeaderValue("AetherCardManager", "1"));
        req.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
        using var r = await http.SendAsync(req, ct);
        // GitHub allows an address a number of questions an hour; a shared address (a campus, some mobile networks) can be over it
        if ((int)r.StatusCode is 403 or 429)
            throw new TunnelSetupException(global::VibeMenuCardManager.Core.About.AppLog.Say("GitHub is limiting downloads from your network right now. Try again in a few minutes.",
                $"api.github.com answered {(int)r.StatusCode} ({r.ReasonPhrase}) for {Repo}/{path}"));
        r.EnsureSuccessStatusCode();
        using var doc = JsonDocument.Parse(await r.Content.ReadAsStringAsync(ct));
        return doc.RootElement.Clone();
    }

    /// <summary>Downloads the latest tunnel at main's current commit, checks every file, then writes them (each via a
    /// temporary file and a rename) and INSTALLED_COMMIT. Throws, with nothing written, when a download fails
    /// (HttpRequestException) or a file is not in the commit or does not match its blob (InvalidDataException).</summary>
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
        // a checked install supersedes whatever the helper service's own updates left (rollback copies, a refusal,
        // a restart request or answer): those were about the files just replaced
        foreach (var name in FileNames.Append(CommitFile).Select(n => n + ".prev").Concat([RefusedFile, PendingFile, FailedFile]))
            File.Delete(Path.Combine(dir, name));
        return new TunnelDownload(commit, Encoding.UTF8.GetString(got[ConfigName]));
    }

    /// <summary>Our dial code: the Aether Online helper on this PC, its bytes passed through as they are.</summary>
    public const string ServerBlock = "[server:7926]\nname = Aether Online\nhost = 127.0.0.1\nport = 20011\nhandler = transparent\n";

    /// <summary>Writes &lt;root&gt;\tunnel\netlink_config.ini: eaudunord's default (`upstreamIni`) with any [server:7926]
    /// of its own taken out (configparser refuses a section twice), then ours appended at the end. Nothing we add
    /// holds the word "version": netlink.py reads its config version from the first line that does. netlink.py
    /// itself merges a newer upstream default into this file at start-up, keeping local-only server sections, so
    /// ours survives that. Writing the same default again leaves the file byte for byte the same.</summary>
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

    /// <summary>A setup run (a new install, Update helper, Repair): the first time, WriteConfig from eaudunord's default;
    /// after that the file is the player's and netlink.py's (it merges newer upstream defaults itself), so only the dial
    /// code is checked (EnsureDialCode) and everything else in it stays as it is.</summary>
    public static void WriteConfigIfNew(string root, string upstreamIni)
    {
        if (File.Exists(Path.Combine(TunnelDir(root), ConfigName))) EnsureDialCode(root);
        else WriteConfig(root, upstreamIni);
    }

    /// <summary>Checks the dial code in the tunnel's CURRENT netlink_config.ini (netlink.py's own update rewrites
    /// that file): when there is exactly one [server:7926] going to 127.0.0.1:20011 with handler transparent, the
    /// file is not touched at all; otherwise it is put right the way WriteConfig does it, every other entry kept.
    /// True when it had to change the file.</summary>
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

    /// <summary>eaudunord's PC entry point, tunnel.py (it loads netlink.py), run from the tunnel folder on the chosen
    /// port. --noupdate: tunnel.py's own updater asks at a prompt and fetches unchecked files; instead the helper
    /// service (aether_service.py TunnelUpdater) follows eaudunord's main with checked files, used from the tunnel's
    /// next start (PendingFile), which the supervisor answers (FailedFile when the tunnel does not come up on them).</summary>
    public static ChildSpec TunnelSpec(string python, string root, string com) =>
        new("tunnel", python, ["-u", "tunnel.py", "--com", com, "--noupdate"], TunnelDir(root))
        {
            TrialMarker = Path.Combine(TunnelDir(root), PendingFile),
            FailedMarker = Path.Combine(TunnelDir(root), FailedFile),
        };

    public static string LogPath(string root) => Path.Combine(root, "logs", "aether-netlink.log");

    /// <summary>The Aether Online helper, run exactly as install.ps1's Scheduled Task runs it. It is ready once it
    /// answers on port 20011 (up to 20 s); only then does the tunnel start.</summary>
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

    /// <summary>Where the Aether Online helper lives in our folder (written by WriteHelper from this build's kit).</summary>
    public static string HelperDir(string root) => Path.Combine(root, "helper");

    /// <summary>The helper as this build carries it (the vendored switchboard helper, its service wrapper and the
    /// Aether page theme), written into &lt;root&gt;\helper.</summary>
    public static void WriteHelper(SetupKit kit, string root)
    {
        var dir = HelperDir(root);
        Directory.CreateDirectory(Path.Combine(dir, "themes"));
        WriteAtomic(Path.Combine(dir, "aether_service.py"), kit.File(SetupKit.PcFiles["aether_service.py"]));
        WriteAtomic(Path.Combine(dir, "sbhelper.py"), kit.File(SetupKit.PcFiles["sbhelper.py"]));
        WriteAtomic(Path.Combine(dir, "themes", "aether.json"), kit.File(SetupKit.PcFiles["aether_theme.json"]));
    }

    /// <summary>What Start runs: our helper, then the tunnel once the helper answers, both with our venv's python and
    /// its Scripts first on PATH (so netlink.py's own "pip install pystun3" fallback could only ever reach the venv).</summary>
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

    // ---- the tunnel's own Python packages, in <root>\venv (never the user's Python) ----

    /// <summary>What netlink.py, tunnel.py and modemClass.py import beyond the standard library: pyserial (serial),
    /// requests, and pystun3 (stun), which netlink.py otherwise pip-installs into whatever Python runs it.</summary>
    public static readonly IReadOnlyList<string> Packages = ["pyserial", "requests", "pystun3"];

    public static string VenvDir(string root) => Path.Combine(root, "venv");
    public static string VenvPython(string root) => OperatingSystem.IsWindows()
        ? Path.Combine(VenvDir(root), "Scripts", "python.exe")
        : Path.Combine(VenvDir(root), "bin", "python");

    /// <summary>Null when `python` can make a virtual environment (venv and ensurepip are there), else why not.</summary>
    public static async Task<string?> CheckVenvSupportAsync(ILocalRunner run, string python, CancellationToken ct = default)
    {
        var r = await run.RunAsync(python, ["-c", "import venv, ensurepip"], null, ct);
        return r.Ok ? null : $"{python} is missing parts the NetLink tunnel needs. Install Python from python.org, or choose another python.exe.";
    }

    /// <summary>Makes &lt;root&gt;\venv with `python` (the only thing the user's Python is asked to do), then installs
    /// Packages with the venv's own pip and checks they import. Throws TunnelSetupException, with the reason, on any
    /// failure; nothing ever falls back to the user's Python or pip.</summary>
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

    /// <summary>Stops our children, then deletes our folder. Refuses any folder not named aether-netlink, so a
    /// user's own netlink folder can never be removed by mistake.</summary>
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
