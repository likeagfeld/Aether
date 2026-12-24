// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on this computer: online/service's own installer for the OS (install.ps1 on Windows, install.sh
// on Linux and a Mac), copied out of the app to a temporary folder and run as it is: -DryRun / --dry-run for the
// Preview, then for real. What the installers let you choose is offered and checked first (LocalOptions.Validate):
// where the helper goes (AETHER_HOME: <folder>/aether-sbhelper; a Mac's is fixed, its launch agent lives in that
// home), the Python that runs it (-Python / AETHER_PYTHON, found by PythonFinder), and the NetLink tunnel folder whose
// netlink_config.ini gets dial code 7926. The modem's serial port is netlink.py's own setting, not the installer's.
// On Linux the installer needs sudo, which reads the password from stdin. Status and the log are read from the install
// folder.
using System.Diagnostics;
using System.Net.NetworkInformation;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum LocalOs { Windows, Linux, Mac }

public interface ILocalRunner
{
    Task<CommandResult> RunAsync(string file, IReadOnlyList<string> args, byte[]? stdin = null, CancellationToken ct = default,
                                 IReadOnlyDictionary<string, string>? env = null);
}

/// <summary>Runs a process, its output read to the end (stdin written and closed first).</summary>
public sealed class ProcessRunner : ILocalRunner
{
    public async Task<CommandResult> RunAsync(string file, IReadOnlyList<string> args, byte[]? stdin = null, CancellationToken ct = default,
                                              IReadOnlyDictionary<string, string>? env = null)
    {
        var psi = new ProcessStartInfo(file) { RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true, UseShellExecute = false, CreateNoWindow = true };
        foreach (var a in args) psi.ArgumentList.Add(a);
        if (env != null) foreach (var (k, v) in env) psi.Environment[k] = v;
        try
        {
            using var p = Process.Start(psi) ?? throw new InvalidOperationException("did not start");
            if (stdin != null) await p.StandardInput.BaseStream.WriteAsync(stdin, ct);
            p.StandardInput.Close();
            var o = p.StandardOutput.ReadToEndAsync(ct);
            var e = p.StandardError.ReadToEndAsync(ct);
            await p.WaitForExitAsync(ct);
            return new CommandResult(p.ExitCode, await o, await e);
        }
        catch (System.ComponentModel.Win32Exception x)
        {
            return new CommandResult(127, "", $"{file}: {x.Message}");
        }
    }
}

/// <summary>A Python found (or not) for the helper: its full path when it is 3.5 or newer, else why not.</summary>
public sealed record PythonCheck(string? Path, string Message)
{
    public bool Ok => Path != null;
}

public static class PythonFinder
{
    public const string DownloadUrl = "https://www.python.org/downloads/";
    const string Probe = "import sys; print(sys.executable); print(sys.version_info[:2] >= (3, 5)); print('%d.%d' % sys.version_info[:2])";

    /// <summary>`chosen` when given, else the usual names on the PATH (python and py on Windows, python3 elsewhere).</summary>
    public static async Task<PythonCheck> FindAsync(ILocalRunner run, LocalOs os, string? chosen = null, CancellationToken ct = default)
    {
        var tries = !string.IsNullOrWhiteSpace(chosen) ? [chosen.Trim()] : os == LocalOs.Windows ? new[] { "python", "py", "python3" } : ["python3"];
        string? old = null;
        foreach (var exe in tries)
        {
            var r = await run.RunAsync(exe, ["-c", Probe], null, ct);
            var lines = r.Output.Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).ToList();
            if (!r.Ok || lines.Count < 3) continue;
            if (lines[1] == "True") return new PythonCheck(lines[0], $"Python {lines[2]} at {lines[0]}");
            old = $"{lines[0]} is Python {lines[2]}: the helper needs 3.5 or newer.";
        }
        if (old != null) return new PythonCheck(null, old);
        return new PythonCheck(null, !string.IsNullOrWhiteSpace(chosen)
            ? $"{chosen} did not run as Python."
            : os == LocalOs.Windows ? "Python 3 was not found. Install it from python.org (tick \"Add python.exe to PATH\"), or choose python.exe below. The Microsoft Store's python shortcut does not count."
                                    : "python3 was not found. Install Python 3 (python.org, or your system's packages), or choose it below.");
    }
}

/// <summary>What "This computer" installs with, chosen in the window and checked by Validate.</summary>
public sealed record LocalOptions(LocalOs Os, string InstallRoot, string? Python, string? NetlinkDir, Secret? SudoPassword = null)
{
    public string InstallDir => Path.Combine(InstallRoot, "aether-sbhelper");

    public static string DefaultRoot(LocalOs os) => os == LocalOs.Windows
        ? Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)
        : Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);

    /// <summary>Only Windows and Linux let the folder be chosen (a Mac's launch agent lives in its home).</summary>
    public static bool RootChoosable(LocalOs os) => os != LocalOs.Mac;

    /// <summary>Problems with the choices, each one sentence, by field ("root", "python", "netlink"); none when fine.</summary>
    public Dictionary<string, string> Validate()
    {
        var p = new Dictionary<string, string>();
        if (string.IsNullOrWhiteSpace(InstallRoot) || !Path.IsPathFullyQualified(InstallRoot))
            p["root"] = "Choose a folder on this computer (a full path, like " + DefaultRoot(Os) + ").";
        else if (File.Exists(InstallRoot))
            p["root"] = InstallRoot + " is a file, not a folder.";
        else if (Path.GetPathRoot(InstallRoot) is { } drive && !Directory.Exists(drive))
            p["root"] = drive + " is not there on this computer.";
        if (Python == null) p["python"] = "No Python 3 was found: install it, or choose python" + (Os == LocalOs.Windows ? ".exe" : "3") + ".";
        if (!string.IsNullOrWhiteSpace(NetlinkDir))
        {
            if (!Directory.Exists(NetlinkDir)) p["netlink"] = NetlinkDir + " is not there.";
            else if (!File.Exists(Path.Combine(NetlinkDir, "netlink.py"))) p["netlink"] = "There is no netlink.py in " + NetlinkDir + ": choose the folder that holds it (the tunnel folder of eaudunord's Netlink).";
        }
        if (Os == LocalOs.Linux && (SudoPassword == null || SudoPassword.IsEmpty)) p["sudo"] = "Type your password: the installer runs with sudo.";
        return p;
    }
}

public sealed class LocalSetup : ISetupTarget
{
    readonly ILocalRunner _run;
    readonly LocalOptions _o;
    readonly SetupKit _kit;
    readonly Func<string, CancellationToken, Task<bool>> _probe;
    readonly Func<string?> _lan;
    readonly Func<int, bool> _listening;
    readonly Func<TimeSpan, CancellationToken, Task> _delay;
    string? _kitDir;

    public LocalSetup(ILocalRunner run, LocalOptions options, SetupKit? kit = null, Func<string, CancellationToken, Task<bool>>? probePage = null,
                      Func<string?>? lanAddress = null, Func<TimeSpan, CancellationToken, Task>? delay = null, Func<int, bool>? listening = null)
    {
        _run = run; _o = options; _kit = kit ?? new SetupKit();
        _probe = probePage ?? ((_, _) => Task.FromResult(false));
        _lan = lanAddress ?? (() => null);
        _delay = delay ?? Task.Delay;
        _listening = listening ?? Listening;
    }

    /// <summary>A TCP listener on `port` on this computer (read from the system's table: no connection is made).</summary>
    public static bool Listening(int port)
    {
        try { return IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(e => e.Port == port); }
        catch (NetworkInformationException) { return false; }
    }

    public static LocalOs ThisOs => OperatingSystem.IsWindows() ? LocalOs.Windows : OperatingSystem.IsMacOS() ? LocalOs.Mac : LocalOs.Linux;

    public LocalOptions Options => _o;
    LocalOs Os => _o.Os;
    string InstallDir => _o.InstallDir;
    string? NetlinkDir => string.IsNullOrWhiteSpace(_o.NetlinkDir) ? null : _o.NetlinkDir;

    public string Name => Os switch { LocalOs.Windows => "this Windows PC", LocalOs.Mac => "this Mac", _ => "this Linux PC" };
    public string? PageUrl { get; private set; }

    string KitDir()
    {
        if (_kitDir != null) return _kitDir;
        _kitDir = Path.Combine(Path.GetTempPath(), "aether-kit-" + Guid.NewGuid().ToString("N")[..8]);
        _kit.WritePc(_kitDir);
        return _kitDir;
    }

    /// <summary>The installer's command: its options as its own flags (Windows) or environment (install.sh).</summary>
    (string File, List<string> Args, bool Sudo, Dictionary<string, string> Env) Command(string script, bool dry)
    {
        string kit = KitDir();
        var env = new Dictionary<string, string>();
        bool root = LocalOptions.RootChoosable(Os);
        if (Os == LocalOs.Windows)
        {
            var a = new List<string> { "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", Path.Combine(kit, script + ".ps1") };
            if (script == "install" && NetlinkDir != null) a.AddRange(["-NetlinkDir", NetlinkDir]);
            if (script == "install" && _o.Python != null) a.AddRange(["-Python", _o.Python]);
            if (dry) a.Add("-DryRun");
            env["AETHER_HOME"] = _o.InstallRoot;
            return ("powershell", a, false, env);
        }
        var b = new List<string> { Path.Combine(kit, script + ".sh") };
        if (script == "install" && NetlinkDir != null) b.AddRange(["--netlink-dir", NetlinkDir]);
        if (dry) b.Add("--dry-run");
        if (root) env["AETHER_HOME"] = _o.InstallRoot;
        if (_o.Python != null) env["AETHER_PYTHON"] = _o.Python;
        bool sudo = Os == LocalOs.Linux && !dry;
        // sudo drops the caller's environment: it is passed through env(1) inside the sudo command instead
        return sudo ? ("sudo", ["-S", "-p", "", "env", .. env.Select(kv => kv.Key + "=" + kv.Value), "bash", .. b], true, [])
                    : ("bash", b, false, env);
    }

    async Task<CommandResult> Run(string script, bool dry, CancellationToken ct)
    {
        var (file, args, sudo, env) = Command(script, dry);
        if (!sudo) return await _run.RunAsync(file, args, null, ct, env);
        var line = _o.SudoPassword?.Line() ?? [(byte)'\n'];
        try { return await _run.RunAsync(file, args, line, ct, env); }
        finally { Array.Clear(line); }
    }

    public async Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
    {
        var r = await Run("install", dry: true, ct);
        var plan = SetupPlan.Explain(r.Output, r.Error);
        if (!r.Ok && plan.Refused == null) plan.Refused = "The installer's preview stopped: " + Last(r.Error, r.Output);
        return plan;
    }

    static string Last(params string[] texts) =>
        texts.Select(t => t.Trim()).FirstOrDefault(t => t.Length > 0)?.Split('\n').Last().Trim() ?? "no output";

    public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
    {
        var steps = new List<(string Id, string Title)> { ("install", "Run the installer"), ("helper", "The helper is running") };
        if (NetlinkDir != null) steps.Add(("routes", "Dial code 7926 is in place"));
        foreach (var (id, title) in steps) progress.Report(new SetupStep(id, title, StepState.Waiting));
        string T(string id) => steps.First(s => s.Id == id).Title;

        progress.Report(new SetupStep("install", T("install"), StepState.Running));
        var r = await Run("install", dry: false, ct);
        if (!r.Ok)
        {
            bool sudo = r.Error.Contains("incorrect password", StringComparison.OrdinalIgnoreCase) || r.Error.Contains("Sorry, try again", StringComparison.Ordinal);
            progress.Report(new SetupStep("install", T("install"), StepState.Failed, sudo ? "sudo refused the password: nothing was changed." : Last(r.Error, r.Output)));
            return false;
        }
        progress.Report(new SetupStep("install", T("install"), StepState.Done, InstallDir));

        progress.Report(new SetupStep("helper", T("helper"), StepState.Running));
        SetupStatus st = await StatusAsync(ct);
        for (int i = 0; i < 15 && !st.Running; i++)
        {
            await _delay(TimeSpan.FromSeconds(1), ct);
            st = await StatusAsync(ct);
        }
        if (!st.Running)
        {
            progress.Report(new SetupStep("helper", T("helper"), StepState.Failed, "it did not say it was up within 15 s: see View recent log"));
            return false;
        }
        progress.Report(new SetupStep("helper", T("helper"), StepState.Done));
        if (NetlinkDir != null)
        {
            bool ok = RouteInPlace();
            progress.Report(new SetupStep("routes", T("routes"), ok ? StepState.Done : StepState.Failed, ok ? "" : "Dial code 7926 is not in netlink_config.ini"));
            if (!ok) return false;
        }
        return true;
    }

    bool RouteInPlace()
    {
        if (NetlinkDir == null) return false;
        string ini = Path.Combine(NetlinkDir, "netlink_config.ini");
        return File.Exists(ini) && File.ReadAllText(ini).Contains("[server:7926]", StringComparison.Ordinal);
    }

    static JsonElement Json(string path)
    {
        try { return File.Exists(path) ? JsonDocument.Parse(File.ReadAllText(path)).RootElement.Clone() : default; }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return default; }
    }

    static bool Alive(JsonElement st)
    {
        if (st.ValueKind != JsonValueKind.Object || !st.TryGetProperty("pid", out var p) || !p.TryGetInt32(out int pid)) return false;
        try { using var proc = Process.GetProcessById(pid); return !proc.HasExited; }
        catch (Exception e) when (e is ArgumentException or InvalidOperationException) { return false; }
    }

    /// <summary>aether_service.py's configured_source: the word in update_source beside it when it is one it knows,
    /// else its default (SetupStatus.DefaultSource).</summary>
    public static string UpdateSource(string serviceDir)
    {
        try
        {
            var p = Path.Combine(serviceDir, "update_source");
            var w = File.Exists(p) ? File.ReadAllText(p).Trim().ToLowerInvariant() : "";
            return w is "channel" or "aether" or "r11" ? w : SetupStatus.DefaultSource;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return SetupStatus.DefaultSource; }
    }

    public Task<SetupStatus> StatusAsync(CancellationToken ct = default)
    {
        if (!Directory.Exists(InstallDir))
            return Task.FromResult(new SetupStatus { Installed = false, Error = "Aether Online is not installed in " + InstallDir + "." });
        var helper = Json(Path.Combine(InstallDir, "sbhelper_status.json"));
        var service = Json(Path.Combine(InstallDir, "aether_service_status.json"));
        string sb = Path.Combine(InstallDir, "sbhelper.py");
        var m = File.Exists(sb) ? System.Text.RegularExpressions.Regex.Match(File.ReadAllText(sb), @"(?m)^VERSION = (\d+)") : null;
        var obj = new Dictionary<string, object?>
        {
            ["helper_version"] = m is { Success: true } ? int.Parse(m.Groups[1].Value) : null,
            ["helper"] = helper.ValueKind == JsonValueKind.Object ? helper : null,
            ["service"] = service.ValueKind == JsonValueKind.Object ? service : null,
            ["routes"] = NetlinkDir != null ? new Dictionary<string, object> { ["ok"] = RouteInPlace() } : null,
            ["source"] = UpdateSource(InstallDir),
        };
        var st = SetupStatus.Parse(JsonSerializer.Serialize(obj), Alive(helper), false, _lan());
        if (st.PageUrl != null) PageUrl = st.PageUrl;
        return Task.FromResult(st);
    }

    public async Task<List<SetupCheck>> TestAsync(CancellationToken ct = default)
    {
        var st = await StatusAsync(ct);
        var list = new List<SetupCheck> { SetupChecks.Helper(st.Running, null, null) };
        list.Add(NetlinkDir != null ? SetupChecks.Route(RouteInPlace(), RouteInPlace() ? "netlink_config.ini sends 7926 to the helper" : "Dial code 7926 is not in netlink_config.ini", false)
                                    : SetupChecks.Listener(_listening(SetupChecks.HelperPort)));
        list.Add(await SetupChecks.Page(PageUrl, _probe, ct));
        string mm = _kit.MatchmakerUrl();
        bool reach = await _probe(mm, ct);
        list.Add(SetupChecks.Matchmaker(reach, mm, reach ? "" : "no answer from this computer"));
        return list;
    }

    public async Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default)
    {
        var r = await Run("uninstall", dry: false, ct);
        return (r.Ok, (r.Output + "\n" + r.Error).Trim());
    }

    public Task<string> LogAsync(CancellationToken ct = default)
    {
        string log = Path.Combine(InstallDir, "aether_service.log");
        try
        {
            if (!File.Exists(log)) return Task.FromResult("No log yet: " + log);
            using var f = new FileStream(log, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            using var rd = new StreamReader(f);
            var lines = rd.ReadToEnd().Split('\n');
            return Task.FromResult(string.Join('\n', lines.TakeLast(51)).Trim());
        }
        catch (IOException e) { return Task.FromResult(e.Message); }
    }

    public void Dispose()
    {
        _o.SudoPassword?.Dispose();
        if (_kitDir != null) try { Directory.Delete(_kitDir, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }
}
