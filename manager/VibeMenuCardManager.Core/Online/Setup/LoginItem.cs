// Aether Card Manager, GPL-3.0-or-later.
// Starts the helper and the tunnel when the player logs in on a Mac or on Linux, from the player's own account, without a password.
using System.Diagnostics;
using System.Security;
using System.Text;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum LoginKind { Launchd, SystemdUser, Autostart }

public sealed class LoginItem
{
    public const string Label = "net.aether.online";
    public const string UnitName = "aether-online.service";
    public const string DesktopName = "aether-online.desktop";
    public const string PidFile = "run.pid";

    public static string PlistPath(string home) => Path.Combine(home, "Library", "LaunchAgents", Label + ".plist");
    public static string UnitPath(string configHome) => Path.Combine(configHome, "systemd", "user", UnitName);
    public static string DesktopPath(string configHome) => Path.Combine(configHome, "autostart", DesktopName);

    /// <summary>What the log-in item runs, with our own folder's Python.</summary>
    public static IReadOnlyList<string> Command(string root) => [root + "/venv/bin/python", "-u", root + "/helper/aether_run.py", "--root", root];

    public static string Words(LoginKind k) => k switch { LoginKind.Launchd => "a launch agent", LoginKind.SystemdUser => "a user service", _ => "an autostart entry" };

    public static string Plist(string root)
    {
        static string X(string s) => SecurityElement.Escape(s);
        var sb = new StringBuilder();
        sb.Append("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n");
        sb.Append("<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n");
        sb.Append("<plist version=\"1.0\">\n<dict>\n");
        sb.Append($"  <key>Label</key><string>{Label}</string>\n");
        sb.Append("  <key>ProgramArguments</key>\n  <array>\n");
        foreach (var a in Command(root)) sb.Append($"    <string>{X(a)}</string>\n");
        sb.Append("  </array>\n");
        sb.Append($"  <key>WorkingDirectory</key><string>{X(root)}</string>\n");
        sb.Append("  <key>RunAtLoad</key><true/>\n  <key>KeepAlive</key><true/>\n");
        sb.Append("  <key>ProcessType</key><string>Interactive</string>\n");      // or macOS slows the process down
        sb.Append($"  <key>StandardOutPath</key><string>{X(root)}/logs/login-item.log</string>\n");
        sb.Append($"  <key>StandardErrorPath</key><string>{X(root)}/logs/login-item.log</string>\n");
        sb.Append("</dict>\n</plist>\n");
        return sb.ToString();
    }

    /// <summary>Quotes a word for systemd, where % and $ are doubled.</summary>
    static string UnitWord(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("%", "%%").Replace("$", "$$") + "\"";

    public static string Unit(string root) =>
        "[Unit]\nDescription=Aether Online (the helper and the NetLink tunnel)\n\n" +
        "[Service]\nExecStart=" + string.Join(' ', Command(root).Select(UnitWord)) + "\nRestart=always\nRestartSec=5\n\n" +
        "[Install]\nWantedBy=default.target\n";

    /// <summary>Quotes a word for a desktop entry: a backslash before its special characters, itself doubled, and %
    /// doubled.</summary>
    static string DesktopWord(string s)
    {
        var sb = new StringBuilder("\"");
        foreach (char c in s)
        {
            if (c == '\\') sb.Append(@"\\\\");
            else if (c is '"' or '`' or '$') sb.Append(@"\\").Append(c);
            else if (c == '%') sb.Append("%%");
            else sb.Append(c);
        }
        return sb.Append('"').ToString();
    }

    public static string Desktop(string root) =>
        "[Desktop Entry]\nType=Application\nName=Aether Online\nComment=The Aether Online helper and the NetLink tunnel\n" +
        "Exec=" + string.Join(' ', Command(root).Select(DesktopWord)) + "\nTerminal=false\nNoDisplay=true\n";

    /// <summary>launchd on a Mac; on Linux systemd when it answers, else an autostart entry. A service set up earlier
    /// counts by its file: over ssh systemd does not answer, and there must never be a second item beside it.</summary>
    public static async Task<LoginKind> KindAsync(ILocalRunner run, LocalOs os, string configHome, CancellationToken ct = default)
    {
        if (os == LocalOs.Mac) return LoginKind.Launchd;
        if (File.Exists(UnitPath(configHome))) return LoginKind.SystemdUser;
        return (await run.RunAsync("systemctl", ["--user", "show-environment"], null, ct)).Ok ? LoginKind.SystemdUser : LoginKind.Autostart;
    }

    readonly ILocalRunner _run;
    readonly string _root, _home, _config;
    readonly Action<IReadOnlyList<string>> _detach;
    readonly Func<int, string?> _commandOf;
    readonly Action<int> _kill;
    readonly Func<int, string?> _cgroupOf;
    readonly TimeSpan _settle;

    /// <param name="configHome">Linux: $XDG_CONFIG_HOME, else ~/.config.</param>
    /// <param name="detach">Starts a command that goes on after the Card Manager closes.</param>
    /// <param name="commandOf">The command line of a running process, or null.</param>
    /// <param name="kill">Asks a process to end.</param>
    /// <param name="cgroupOf">Linux: a process's control group, which tells the service's own runner from another.</param>
    public LoginItem(ILocalRunner run, LoginKind kind, string root, string home, string configHome,
                     Action<IReadOnlyList<string>>? detach = null, Func<int, string?>? commandOf = null, Action<int>? kill = null, TimeSpan? settle = null, Func<int, string?>? cgroupOf = null)
    {
        _cgroupOf = cgroupOf ?? CgroupOf;
        _settle = settle ?? TimeSpan.FromMilliseconds(250);
        _run = run; Kind = kind; _root = root; _home = home; _config = configHome;
        _detach = detach ?? Detach;
        _commandOf = commandOf ?? CommandOf;
        _kill = kill ?? (pid => _run.RunAsync("kill", [pid.ToString()]).GetAwaiter().GetResult());
    }

    public LoginKind Kind { get; }

    /// <summary>The one for this computer.</summary>
    public static async Task<LoginItem> HereAsync(ILocalRunner run, LocalOs os, string root, CancellationToken ct = default)
    {
        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var config = Environment.GetEnvironmentVariable("XDG_CONFIG_HOME") is { Length: > 0 } x && Path.IsPathRooted(x) ? x : Path.Combine(home, ".config");
        return new LoginItem(run, await KindAsync(run, os, config, ct), root, home, config);
    }

    public string FilePath => Kind switch { LoginKind.Launchd => PlistPath(_home), LoginKind.SystemdUser => UnitPath(_config), _ => DesktopPath(_config) };
    string Text => Kind switch { LoginKind.Launchd => Plist(_root), LoginKind.SystemdUser => Unit(_root), _ => Desktop(_root) };
    public bool Written => File.Exists(FilePath);

    static string Last(CommandResult r) =>
        (r.Output + "\n" + r.Error).Split('\n').Select(l => l.Trim()).LastOrDefault(l => l.Length > 0) ?? $"exit code {r.ExitCode}";

    async Task<string> Uid(CancellationToken ct) => (await _run.RunAsync("id", ["-u"], null, ct)).Output.Trim();

    Task<CommandResult> Ctl(CancellationToken ct, params string[] args) => _run.RunAsync("systemctl", ["--user", .. args], null, ct);

    /// <summary>Writes the item and starts it, again when it runs already. Null when done; else why not, and the file is
    /// gone again.</summary>
    public async Task<string?> InstallAsync(CancellationToken ct = default)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(FilePath)!);
        Directory.CreateDirectory(Path.Combine(_root, "logs"));
        bool before = Written;
        File.WriteAllText(FilePath, Text, new UTF8Encoding(false));
        string? bad;
        switch (Kind)
        {
            case LoginKind.Launchd:
                var uid = await Uid(ct);
                await Bootout(uid, ct);
                bad = await Bootstrap(uid, ct);
                break;
            case LoginKind.SystemdUser:
                bad = null;
                // A runner that is still there after the service stopped belongs to an autostart entry from an earlier
                // set-up: end it.
                if (File.Exists(DesktopPath(_config)) || RunnerPid() != null)
                {
                    await Ctl(ct, "stop", UnitName);
                    await EndRunner(ct);
                    if (File.Exists(DesktopPath(_config))) File.Delete(DesktopPath(_config));
                }
                foreach (var a in new[] { new[] { "daemon-reload" }, ["enable", UnitName], ["restart", UnitName] })
                {
                    var r = await Ctl(ct, a);
                    if (!r.Ok) { bad = Last(r); break; }
                }
                // systemd does not answer, but its file was here before: the service may be running, so take nothing away
                // and start nothing else.
                if (bad != null && before) return global::VibeMenuCardManager.Core.About.AppLog.Say("Aether Online could not be reached from here. Open the Card Manager from your own desktop and try again.", "systemctl --user did not answer for " + UnitName + ": " + bad);
                break;
            default:
                await StopAsync(ct);
                if (File.Exists(UnitPath(_config)) && RunnerPid() == null)
                {
                    // remove an earlier service, or two items would start at log-in
                    await Ctl(ct, "disable", "--now", UnitName);
                    foreach (var f in new[] { UnitPath(_config), Path.Combine(_config, "systemd", "user", "default.target.wants", UnitName) })
                        if (File.Exists(f) || new FileInfo(f).LinkTarget != null) File.Delete(f);
                    await Ctl(ct, "daemon-reload");
                }
                if (RunnerPid() != null)
                {
                    if (!before) File.Delete(FilePath);
                    return StillRuns + " Nothing was changed.";
                }
                _detach(Command(_root));
                return null;
        }
        if (bad == null) return null;
        await UninstallAsync(ct);
        return global::VibeMenuCardManager.Core.About.AppLog.Say($"This {(Kind == LoginKind.Launchd ? "Mac" : "computer")} would not start Aether Online at log-in. Nothing was left behind.", $"the log-in item ({Words(Kind)}, {FilePath}) was refused: {bad}");
    }

    async Task Bootout(string uid, CancellationToken ct)
    {
        foreach (var d in new[] { "gui", "user" }) await _run.RunAsync("launchctl", ["bootout", $"{d}/{uid}/{Label}"], null, ct);
        // launchd still lets the old item go when bootout returns, and refuses a start right after it
        for (int i = 0; i < 60 && await Loaded(uid, ct); i++) await Task.Delay(_settle, ct);
    }

    async Task<bool> Loaded(string uid, CancellationToken ct)
    {
        foreach (var d in new[] { "gui", "user" })
            if ((await _run.RunAsync("launchctl", ["print", $"{d}/{uid}/{Label}"], null, ct)).Ok) return true;
        return false;
    }

    /// <summary>Tries the desktop session first, then the user's own domain.</summary>
    async Task<string?> Bootstrap(string uid, CancellationToken ct)
    {
        var r = await _run.RunAsync("launchctl", ["bootstrap", "gui/" + uid, FilePath], null, ct);
        if (r.Ok) return null;
        var u = await _run.RunAsync("launchctl", ["bootstrap", "user/" + uid, FilePath], null, ct);
        return u.Ok ? null : Last(r);
    }

    int? RunnerPid()
    {
        try
        {
            var p = Path.Combine(_root, PidFile);
            if (!File.Exists(p) || !int.TryParse(File.ReadAllText(p).Trim(), out int pid)) return null;
            return _commandOf(pid) is { } cmd && cmd.Contains(_root + "/helper/aether_run.py", StringComparison.Ordinal) ? pid : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>Shown when our runner could not be ended from here.</summary>
    public const string StillRuns = "Aether Online is still running and could not be stopped from here. Log out and back in, then try again.";

    /// <summary>Ends our runner, found by its process id and command line, never by what systemctl says. The service's own
    /// runner is left alone while the service is up: systemd would only start it again.</summary>
    async Task EndRunner(CancellationToken ct)
    {
        if (RunnerPid() is not { } pid) return;
        if (_cgroupOf(pid) is { } g && g.Contains(UnitName, StringComparison.Ordinal)) return;
        _kill(pid);
        for (int i = 0; i < 60 && _commandOf(pid) != null && RunnerPid() == pid; i++) await Task.Delay(250, ct);
    }

    public async Task<bool> RunningAsync(CancellationToken ct = default)
    {
        switch (Kind)
        {
            case LoginKind.Launchd:
                return await Loaded(await Uid(ct), ct);
            case LoginKind.SystemdUser:
                return (await Ctl(ct, "is-active", "--quiet", UnitName)).Ok || RunnerPid() != null;   // or a runner of the other kind
            default:
                return RunnerPid() != null || File.Exists(UnitPath(_config)) && (await Ctl(ct, "is-active", "--quiet", UnitName)).Ok;
        }
    }

    /// <summary>Starts it when it is not running; null when it runs, else why not.</summary>
    public async Task<string?> StartAsync(CancellationToken ct = default)
    {
        switch (Kind)
        {
            case LoginKind.Launchd:
                if (await RunningAsync(ct)) return null;
                return await Bootstrap(await Uid(ct), ct);
            default:
                if (RunnerPid() != null) return null;       // one runs already, of either kind: never start a second
                // start the item that is there, whichever kind this session found
                if (Kind == LoginKind.SystemdUser ? File.Exists(UnitPath(_config)) || !File.Exists(DesktopPath(_config)) : File.Exists(UnitPath(_config)))
                {
                    var r = await Ctl(ct, "start", UnitName);
                    return r.Ok ? null : Last(r);
                }
                _detach(Command(_root));
                return null;
        }
    }

    public async Task StopAsync(CancellationToken ct = default)
    {
        switch (Kind)
        {
            case LoginKind.Launchd: await Bootout(await Uid(ct), ct); break;
            default:
                if (Kind == LoginKind.SystemdUser || File.Exists(UnitPath(_config))) await Ctl(ct, "stop", UnitName);
                await EndRunner(ct);
                break;
        }
    }

    /// <summary>Stops it and deletes its files, of either kind on Linux. False, with nothing deleted, when it still runs.</summary>
    public async Task<bool> UninstallAsync(CancellationToken ct = default)
    {
        if (Kind == LoginKind.Launchd)
        {
            var uid = await Uid(ct);
            await Bootout(uid, ct);
            if (await Loaded(uid, ct)) return false;
            if (File.Exists(FilePath)) File.Delete(FilePath);
            return true;
        }
        bool unit = Kind == LoginKind.SystemdUser || File.Exists(UnitPath(_config));
        if (unit) await Ctl(ct, "disable", "--now", UnitName);
        await EndRunner(ct);
        if (RunnerPid() != null) return false;
        foreach (var f in new[] { UnitPath(_config), DesktopPath(_config), Path.Combine(_config, "systemd", "user", "default.target.wants", UnitName) })
            if (File.Exists(f) || new FileInfo(f).LinkTarget != null) File.Delete(f);
        if (unit) await Ctl(ct, "daemon-reload");
        return true;
    }

    static string? CgroupOf(int pid)
    {
        try { return File.ReadAllText($"/proc/{pid}/cgroup"); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    static string? CommandOf(int pid)
    {
        try { return File.ReadAllText($"/proc/{pid}/cmdline").Replace('\0', ' ').Trim(); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>Starts a command in the background that does not end with the Card Manager.</summary>
    static void Detach(IReadOnlyList<string> cmd)
    {
        var psi = new ProcessStartInfo("/bin/sh") { UseShellExecute = false, CreateNoWindow = true };
        foreach (var a in new[] { "-c", "nohup \"$@\" >/dev/null 2>&1 &", "sh" }.Concat(cmd)) psi.ArgumentList.Add(a);
        using var p = Process.Start(psi);
        p?.WaitForExit(5000);
    }
}
