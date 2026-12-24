// Aether Card Manager, GPL-3.0-or-later.
// What starts Aether Online when the player logs in on a Mac or on Linux, all in the player's own account (nothing
// here needs a password): a launch agent on a Mac (~/Library/LaunchAgents/net.aether.online.plist), a systemd user
// service on Linux (~/.config/systemd/user/aether-online.service) or, where no systemd user manager answers, an
// autostart entry (~/.config/autostart/aether-online.desktop). Each runs helper/aether_run.py with the own folder's
// Python; that runner starts the helper and the tunnel and keeps them up. Stop ends it until the next log-in (or
// Start); Uninstall stops it and removes the one file.
// The names are new ones: an earlier install.sh set-up (net.aether.sbhelper, aether-sbhelper.service) is another
// thing and is never touched from here.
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

    /// <summary>The runner, with the own folder's Python (its venv, where the tunnel's packages are).</summary>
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
        sb.Append("  <key>ProcessType</key><string>Interactive</string>\n");      // a game's bytes are not to be throttled
        sb.Append($"  <key>StandardOutPath</key><string>{X(root)}/logs/login-item.log</string>\n");
        sb.Append($"  <key>StandardErrorPath</key><string>{X(root)}/logs/login-item.log</string>\n");
        sb.Append("</dict>\n</plist>\n");
        return sb.ToString();
    }

    /// <summary>One systemd word: quoted, with systemd's own specials (% and $) doubled.</summary>
    static string UnitWord(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("%", "%%").Replace("$", "$$") + "\"";

    public static string Unit(string root) =>
        "[Unit]\nDescription=Aether Online (the helper and the NetLink tunnel)\n\n" +
        "[Service]\nExecStart=" + string.Join(' ', Command(root).Select(UnitWord)) + "\nRestart=always\nRestartSec=5\n\n" +
        "[Install]\nWantedBy=default.target\n";

    /// <summary>One Exec word of a desktop entry: quoted, its specials behind a backslash (itself doubled by the file's
    /// own string rule), % doubled.</summary>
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

    /// <summary>A Mac has launchd; Linux a systemd user manager when one answers, else the autostart entry. A user
    /// service set up earlier is remembered by its file: a Card Manager opened where systemd does not answer (over ssh
    /// or su) must not set up a second item beside it.</summary>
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
    readonly TimeSpan _settle;

    /// <param name="home">The player's home folder (a Mac's launch agents live in it).</param>
    /// <param name="configHome">Linux: $XDG_CONFIG_HOME, else ~/.config.</param>
    /// <param name="detach">Autostart: starts a command that outlives the Card Manager.</param>
    /// <param name="commandOf">Autostart: a running process's command line, or null.</param>
    /// <param name="kill">Autostart: asks a process to end (SIGTERM).</param>
    public LoginItem(ILocalRunner run, LoginKind kind, string root, string home, string configHome,
                     Action<IReadOnlyList<string>>? detach = null, Func<int, string?>? commandOf = null, Action<int>? kill = null, TimeSpan? settle = null)
    {
        _settle = settle ?? TimeSpan.FromMilliseconds(250);
        _run = run; Kind = kind; _root = root; _home = home; _config = configHome;
        _detach = detach ?? Detach;
        _commandOf = commandOf ?? CommandOf;
        _kill = kill ?? (pid => _run.RunAsync("kill", [pid.ToString()]).GetAwaiter().GetResult());
    }

    public LoginKind Kind { get; }

    /// <summary>This computer's: the kind found by KindAsync, the real home and config folders.</summary>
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

    /// <summary>Writes the file and starts it now, on the files in the folder as they are (an item already running is
    /// started again). Null when done, else why not in plain words, with the file taken away again.</summary>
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
                // an autostart entry from an earlier set-up (systemd did not answer then), or a runner it started:
                // the service is stopped first, so a runner still there is that one, and it is ended
                if (File.Exists(DesktopPath(_config)) || RunnerPid() != null)
                {
                    if ((await Ctl(ct, "stop", UnitName)).Ok) await EndRunner(ct);
                    File.Delete(DesktopPath(_config));
                }
                foreach (var a in new[] { new[] { "daemon-reload" }, ["enable", UnitName], ["restart", UnitName] })
                {
                    var r = await Ctl(ct, a);
                    if (!r.Ok) { bad = Last(r); break; }
                }
                // its file was here before and systemd does not answer now: the service may well be running, so
                // nothing is taken away and nothing else is started
                if (bad != null && before) return $"This computer's user services did not answer ({bad}). Open the Card Manager from your desktop session and try again.";
                break;
            default:
                await StopAsync(ct);
                _detach(Command(_root));
                return null;
        }
        if (bad == null) return null;
        await UninstallAsync(ct);
        return $"This {(Kind == LoginKind.Launchd ? "Mac" : "computer")} did not accept the log-in item ({bad}). Nothing was left behind.";
    }

    async Task Bootout(string uid, CancellationToken ct)
    {
        foreach (var d in new[] { "gui", "user" }) await _run.RunAsync("launchctl", ["bootout", $"{d}/{uid}/{Label}"], null, ct);
        // bootout returns while launchd is still letting the agent go: a start right behind it would be refused
        for (int i = 0; i < 60 && await Loaded(uid, ct); i++) await Task.Delay(_settle, ct);
    }

    async Task<bool> Loaded(string uid, CancellationToken ct)
    {
        foreach (var d in new[] { "gui", "user" })
            if ((await _run.RunAsync("launchctl", ["print", $"{d}/{uid}/{Label}"], null, ct)).Ok) return true;
        return false;
    }

    /// <summary>The desktop session's domain first; the user's own when there is no desktop session.</summary>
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

    /// <summary>Asks our runner (the pid in run.pid, when it is our runner) to end, and waits for it.</summary>
    async Task EndRunner(CancellationToken ct)
    {
        if (RunnerPid() is not { } pid) return;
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
                return RunnerPid() != null;
        }
    }

    /// <summary>Starts it when it is not running. Null when it runs, else why not.</summary>
    public async Task<string?> StartAsync(CancellationToken ct = default)
    {
        switch (Kind)
        {
            case LoginKind.Launchd:
                if (await RunningAsync(ct)) return null;
                return await Bootstrap(await Uid(ct), ct);
            case LoginKind.SystemdUser:
                if (RunnerPid() != null) return null;       // the service's own, or one an autostart entry started: never a second
                var r = await Ctl(ct, "start", UnitName);
                return r.Ok ? null : Last(r);
            default:
                if (RunnerPid() == null) _detach(Command(_root));
                return null;
        }
    }

    /// <summary>Stops it until the next log-in or Start.</summary>
    public async Task StopAsync(CancellationToken ct = default)
    {
        switch (Kind)
        {
            case LoginKind.Launchd: await Bootout(await Uid(ct), ct); break;
            case LoginKind.SystemdUser:
                // the service stopped: a runner still there is one an autostart entry started
                if ((await Ctl(ct, "stop", UnitName)).Ok) await EndRunner(ct);
                break;
            default: await EndRunner(ct); break;
        }
    }

    /// <summary>Stops it and removes its file; on Linux the other kind's runner and file as well, were they ever made.</summary>
    public async Task UninstallAsync(CancellationToken ct = default)
    {
        if (Kind == LoginKind.SystemdUser)
        {
            if ((await Ctl(ct, "disable", "--now", UnitName)).Ok) await EndRunner(ct);
        }
        else await StopAsync(ct);
        if (File.Exists(FilePath)) File.Delete(FilePath);
        if (Kind == LoginKind.Launchd) return;
        foreach (var other in new[] { UnitPath(_config), DesktopPath(_config), Path.Combine(_config, "systemd", "user", "default.target.wants", UnitName) })
            if (File.Exists(other) || new FileInfo(other).LinkTarget != null) File.Delete(other);
        if (Kind == LoginKind.SystemdUser) await Ctl(ct, "daemon-reload");
    }

    static string? CommandOf(int pid)
    {
        try { return File.ReadAllText($"/proc/{pid}/cmdline").Replace('\0', ' ').Trim(); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>Started through sh with nohup, in the background: it is not a child the Card Manager's exit takes along.</summary>
    static void Detach(IReadOnlyList<string> cmd)
    {
        var psi = new ProcessStartInfo("/bin/sh") { UseShellExecute = false, CreateNoWindow = true };
        foreach (var a in new[] { "-c", "nohup \"$@\" >/dev/null 2>&1 &", "sh" }.Concat(cmd)) psi.ArgumentList.Add(a);
        using var p = Process.Start(psi);
        p?.WaitForExit(5000);
    }
}
