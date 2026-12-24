// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on a DreamPi: the same sequence that was run by hand, through SSH, with nothing new installed
// by the app itself. Connect (the host key confirmed by the user the first time, remembered per host on this PC; a
// changed key is refused), then Preview: the kit (install.sh, uninstall.sh, aether_service.py, sbhelper.py) copied to
// ~/aether-kit, CR stripped from the scripts, `bash install.sh --dry-run` run and its plan shown in plain words --
// nothing installed and no sudo. Install: `sudo -S bash install.sh` with the password on stdin, then checks (the helper
// running, its file the one this build carries, the dial code in place). Manage: status, Update (install.sh again),
// Uninstall (uninstall.sh), the recent log. The password lives in a Secret for the session and is zeroed on Dispose.
using System.Globalization;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum ConnectKind { Connected, NeedsTrust, KeyChanged, AuthFailed, Unreachable }

public sealed record ConnectOutcome(ConnectKind Kind, string Message, string? Fingerprint = null, string? Known = null);

public enum StepState { Waiting, Running, Done, Failed, Skipped }

public sealed record SetupStep(string Id, string Title, StepState State, string Detail = "");

public sealed record SetupCheck(string Title, bool Ok, string Detail, string Hint = "");

/// <summary>What the SSH target is: a DreamPi (online/dreampi), or a Linux PC or a Mac (online/service's install.sh).</summary>
public enum RemoteKind { DreamPi, Linux, Mac }

public sealed class SetupStatus
{
    public bool Installed { get; init; }
    public bool Running { get; init; }
    public bool Shared { get; init; }
    public int? HelperVersion { get; init; }
    public string? State { get; init; }
    public string? Room { get; init; }
    public bool? RoutesOk { get; init; }
    public DateTimeOffset? RoutesChecked { get; init; }
    public DateTimeOffset? RoutesRestored { get; init; }
    public DateTimeOffset? UpdateChecked { get; init; }
    public string? UpdateResult { get; init; }
    /// <summary>Where the helper's updates come from: "channel" (the branch online/channel.json on Aether's main names,
    /// aether_service.py's DEFAULT_SOURCE), or "r11" / "aether" when an update_source file says so.</summary>
    public string Source { get; init; } = DefaultSource;
    public const string DefaultSource = "channel";
    public string? PageUrl { get; init; }
    public string? Error { get; init; }

    /// <summary>The sidebar's badge: null (not set up), "ready", or "attention" (installed, but stopped or the route gone).</summary>
    public string? Badge => !Installed ? null : Running && RoutesOk != false ? "ready" : "attention";

    public string RoutesText => RoutesOk switch
    {
        null => "Not checked yet",
        false => "7926 goes to another server",
        true when RoutesRestored is { } t => "Dial codes OK, put back at " + Local(t),
        _ => "Dial codes OK",
    };

    public static string Local(DateTimeOffset t) => t.ToLocalTime().ToString("d MMM yyyy, HH:mm", CultureInfo.InvariantCulture);

    static DateTimeOffset? Time(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number
            ? DateTimeOffset.FromUnixTimeMilliseconds((long)(v.GetDouble() * 1000)) : null;

    static string? Str(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;

    /// <summary>From `aether_service.py status` (JSON) and whether the helper's service is active.</summary>
    public static SetupStatus Parse(string json, bool running, bool shared, string? host)
    {
        try
        {
            using var d = JsonDocument.Parse(json);
            var r = d.RootElement;
            var helper = r.TryGetProperty("helper", out var h) ? h : default;
            var svc = r.TryGetProperty("service", out var s) ? s : default;
            var routes = r.TryGetProperty("routes", out var ro) ? ro : default;
            int? version = r.TryGetProperty("helper_version", out var v) && v.ValueKind == JsonValueKind.Number ? v.GetInt32() : null;
            if (version == null && helper.ValueKind == JsonValueKind.Object && helper.TryGetProperty("version", out var hv) && hv.ValueKind == JsonValueKind.Number)
                version = hv.GetInt32();
            string? page = null;
            if (svc.ValueKind == JsonValueKind.Object && svc.TryGetProperty("args", out var args) && args.ValueKind == JsonValueKind.Array && host != null)
            {
                var a = args.EnumerateArray().Select(x => x.GetString() ?? "").ToList();
                int i = a.IndexOf("--web-port");
                if (i >= 0 && i + 1 < a.Count && int.TryParse(a[i + 1], out int port) && port > 0) page = $"http://{host}:{port}/";
            }
            return new SetupStatus
            {
                Installed = true, Running = running, Shared = shared, HelperVersion = version, State = Str(helper, "state"),
                Room = Str(svc, "room"),
                RoutesOk = routes.ValueKind == JsonValueKind.Object && routes.TryGetProperty("ok", out var ok) ? ok.ValueKind == JsonValueKind.True : null,
                RoutesChecked = Time(routes, "last_check"), RoutesRestored = Time(routes, "last_restore"),
                UpdateChecked = Time(svc, "last_check"), UpdateResult = Str(svc, "result"),
                Source = Str(r, "source") ?? DefaultSource, PageUrl = page,
            };
        }
        catch (JsonException)
        {
            return new SetupStatus { Installed = false, Running = running, Shared = shared, Error = "Aether Online is not installed here." };
        }
    }
}

/// <summary>Preview, Install, Test, Status, Update, Uninstall and the log, for one place the helper runs.</summary>
public interface ISetupTarget : IDisposable
{
    string Name { get; }
    Task<SetupPlan> PreviewAsync(CancellationToken ct = default);
    /// <summary>The installer, its steps reported as they go; false when a step failed (its Detail says why).</summary>
    Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default);
    Task<List<SetupCheck>> TestAsync(CancellationToken ct = default);
    Task<SetupStatus> StatusAsync(CancellationToken ct = default);
    Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default);
    Task<string> LogAsync(CancellationToken ct = default);
    /// <summary>The companion page's address, once known (the installer's output, else the helper's own arguments).</summary>
    string? PageUrl { get; }
}

public sealed class DreamPiSetup : ISetupTarget
{
    public const string KitDir = "aether-kit";
    const string Kit = "~/" + KitDir;
    const string Sudo = "sudo -S -p '' ";
    /// <summary>The settings file netlink.py reads (install.sh's own rule: /boot's copy first).</summary>
    const string Config = "$( [ -f /boot/netlink_config.ini ] && echo /boot/netlink_config.ini || echo ~/dreampi/netlink_config.ini )";

    readonly ISshConnector _ssh;
    readonly KnownHosts _known;
    readonly SetupKit _kit;
    readonly Func<string, CancellationToken, Task<bool>> _probe;
    ISshSession? _session;
    Secret? _password;
    SshTarget? _target;
    string? _pending;           // the fingerprint the user is asked to confirm
    SetupPlan? _plan;

    public DreamPiSetup(ISshConnector ssh, KnownHosts known, SetupKit? kit = null, Func<string, CancellationToken, Task<bool>>? probePage = null,
                        RemoteKind kind = RemoteKind.DreamPi)
    {
        _ssh = ssh; _known = known; _kit = kit ?? new SetupKit(); Kind = kind;
        _probe = probePage ?? ((_, _) => Task.FromResult(false));
    }

    public RemoteKind Kind { get; }
    /// <summary>A Linux PC or a Mac: the folder holding netlink.py there (its netlink_config.ini gets dial code 7926).</summary>
    public string? NetlinkDir { get; set; }
    string Machine => Kind switch { RemoteKind.Mac => "Mac", RemoteKind.Linux => "Linux PC", _ => "DreamPi" };
    public string Name => _target?.ToString() ?? Machine;
    public SshTarget? Target => _target;
    public bool Connected => _session != null;
    public string? PageUrl { get; private set; }
    public bool Shared => _plan?.Shared ?? false;
    /// <summary>A host key waits for the user to confirm it (TrustAsync).</summary>
    public bool AwaitingTrust => _pending != null;

    /// <summary>Connects. The first time a host is seen its key is not trusted: NeedsTrust with the fingerprint, and no
    /// password has been sent; TrustAsync remembers it and connects. A host whose key changed is refused.</summary>
    public async Task<ConnectOutcome> ConnectAsync(SshTarget target, Secret password, CancellationToken ct = default)
    {
        CloseSession();
        _password?.Dispose();
        _target = target;
        _password = password;
        return await Open(_known.Get(target), ct);
    }

    public async Task<ConnectOutcome> TrustAsync(CancellationToken ct = default)
    {
        if (_target == null || _pending == null) throw new InvalidOperationException("nothing to trust");
        _known.Remember(_target, _pending);
        return await Open(_pending, ct);
    }

    async Task<ConnectOutcome> Open(string? trusted, CancellationToken ct)
    {
        var t = _target!;
        string? seen = null;
        try
        {
            _session = await _ssh.ConnectAsync(t, _password!, fp => { seen = fp; return trusted != null && fp == trusted; }, ct);
            _pending = null;
            return new ConnectOutcome(ConnectKind.Connected, $"Connected to {t} as {t.User}.", seen);
        }
        catch (SshHostKeyRejectedException e)
        {
            if (trusted == null)
            {
                _pending = e.Fingerprint;
                return new ConnectOutcome(ConnectKind.NeedsTrust,
                    $"This is the first time this PC connects to {t}. Check that the fingerprint below is your {Machine}'s, then confirm. It is remembered on this PC.",
                    e.Fingerprint);
            }
            return new ConnectOutcome(ConnectKind.KeyChanged,
                $"{t} is not the computer this PC trusted before. Nothing was sent. If you re-imaged your {Machine}, remove {t.Key} from {_known.Path} and connect again.",
                e.Fingerprint, trusted);
        }
        catch (SshAuthFailedException)
        {
            return new ConnectOutcome(ConnectKind.AuthFailed, $"{t} refused that username or password.");
        }
        catch (SshUnreachableException e)
        {
            return new ConnectOutcome(ConnectKind.Unreachable, $"Could not reach {t}: {e.Message} Check that the {Machine} is on, and the address and SSH port.");
        }
    }

    ISshSession S => _session ?? throw new InvalidOperationException("not connected");

    async Task<CommandResult> Run(string cmd, CancellationToken ct) => await S.RunAsync(cmd, null, ct);

    async Task<CommandResult> RunSudo(string cmd, CancellationToken ct)
    {
        var line = _password!.Line();
        try { return await S.RunAsync(Sudo + cmd, line, ct); }
        finally { Array.Clear(line); }
    }

    /// <summary>An installer step: through sudo (password on stdin) on a DreamPi and Linux; as the user on a Mac (its
    /// installer refuses root: the helper is a launch agent of that user).</summary>
    Task<CommandResult> RunAdmin(string cmd, CancellationToken ct) => Kind == RemoteKind.Mac ? Run(cmd, ct) : RunSudo(cmd, ct);

    static bool SudoRefused(CommandResult r) => !r.Ok &&
        (r.Error.Contains("incorrect password", StringComparison.OrdinalIgnoreCase) || r.Error.Contains("Sorry, try again", StringComparison.Ordinal) ||
         r.Error.Contains("not in the sudoers", StringComparison.Ordinal) || r.Error.Contains("no password was provided", StringComparison.Ordinal));

    /// <summary>A shell word: single-quoted, any ' inside closed and reopened.</summary>
    public static string Quote(string s) => "'" + s.Replace("'", "'\\''") + "'";

    string NetlinkArg => Kind != RemoteKind.DreamPi && !string.IsNullOrWhiteSpace(NetlinkDir) ? " --netlink-dir " + Quote(NetlinkDir.Trim()) : "";

    /// <summary>The settings file the dial code goes in: DreamPi's (install.sh's own rule), else the tunnel folder's.</summary>
    string? ConfigPath => Kind == RemoteKind.DreamPi ? Config
        : string.IsNullOrWhiteSpace(NetlinkDir) ? null : Quote(NetlinkDir.Trim().TrimEnd('/') + "/netlink_config.ini");

    /// <summary>The kit into ~/aether-kit (only there), LF line ends.</summary>
    async Task<CommandResult> CopyKit(CancellationToken ct)
    {
        var mk = await Run($"mkdir -p {Kit}", ct);
        if (!mk.Ok) return mk;
        var files = Kind == RemoteKind.DreamPi ? _kit.DreamPi() : _kit.PcShell();
        foreach (var (name, data) in files) await S.UploadAsync($"{KitDir}/{name}", data, ct);
        return await Run($"sed -i{(Kind == RemoteKind.Mac ? " ''" : "")} 's/\\r$//' {Kit}/*.sh", ct);
    }

    string DryRun => Kind == RemoteKind.DreamPi
        ? $"cd {Kit} && AETHER_USER=$(id -un) bash install.sh --dry-run"
        : $"cd {Kit} && bash install.sh{NetlinkArg} --dry-run";

    public async Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
    {
        var copy = await CopyKit(ct);
        if (!copy.Ok) return new SetupPlan { Refused = "Could not copy the installer to ~/aether-kit: " + First(copy.Error, copy.Output), Raw = copy.Error };
        var r = await Run(DryRun, ct);
        var plan = SetupPlan.Explain(r.Output, r.Error);
        if (!r.Ok && plan.Refused == null) plan.Refused = "The installer's preview stopped: " + First(r.Error, r.Output);
        _plan = plan;
        if (plan.PageUrl != null) PageUrl = plan.PageUrl;
        return plan;
    }

    static string First(params string[] texts) =>
        texts.Select(t => t.Trim()).FirstOrDefault(t => t.Length > 0)?.Split('\n').Last().Trim() ?? "no output";

    public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default) =>
        await RunInstall(progress, ct);

    /// <summary>Whether the helper's service is up: systemd on a DreamPi and Linux, launchd on a Mac.</summary>
    string RunningCommand(bool shared) => Kind == RemoteKind.Mac
        ? "launchctl list net.aether.sbhelper >/dev/null 2>&1 && echo active || echo inactive"
        : $"systemctl is-active {(shared ? "sbhelper" : "aether-sbhelper")}";

    async Task<bool> RunInstall(IProgress<SetupStep> progress, CancellationToken ct)
    {
        bool shared = Shared;
        bool pi = Kind == RemoteKind.DreamPi;
        var steps = new List<(string Id, string Title)>
        {
            ("copy", pi ? "Copy the installer to the DreamPi" : "Copy the installer to " + Name),
            ("install", "Run the installer"),
            ("helper", shared ? "The helper is running" : "The helper is running"),
            ("file", "The helper is this version"),
        };
        if (ConfigPath != null) steps.Add(("routes", "Dial code 7926 is in place"));
        if (pi) steps.Add(("watch", "The dial codes are checked every 15 minutes"));
        foreach (var (id, title) in steps) progress.Report(new SetupStep(id, title, StepState.Waiting));
        string T(string id) => steps.First(s => s.Id == id).Title;
        bool Fail(string id, string why) { progress.Report(new SetupStep(id, T(id), StepState.Failed, why)); return false; }
        void Ok(string id, string detail = "") => progress.Report(new SetupStep(id, T(id), StepState.Done, detail));
        void Go(string id) => progress.Report(new SetupStep(id, T(id), StepState.Running));

        Go("copy");
        var c = await CopyKit(ct);
        if (!c.Ok) return Fail("copy", First(c.Error, c.Output));
        Ok("copy", "~/aether-kit");

        Go("install");
        var r = await RunAdmin($"bash {Kit}/install.sh{NetlinkArg}", ct);
        if (SudoRefused(r)) return Fail("install", "sudo refused the password: nothing was changed.");
        var after = SetupPlan.Explain(r.Output, r.Error);
        if (after.Refused != null) return Fail("install", after.Refused);
        if (!r.Ok) return Fail("install", First(r.Error, r.Output));
        if (after.PageUrl != null) PageUrl = after.PageUrl;
        Ok("install");

        Go("helper");
        var a = await Run(RunningCommand(shared), ct);
        if (a.Output.Trim() != "active")
            return Fail("helper", global::VibeMenuCardManager.Core.About.AppLog.Say("The helper is not running. See View recent log.", $"{(Kind == RemoteKind.Mac ? "net.aether.sbhelper" : shared ? "sbhelper" : "aether-sbhelper")} is {First(a.Output, a.Error)}"));
        Ok("helper", "running");

        if (shared) progress.Report(new SetupStep("file", T("file"), StepState.Skipped, "Not checked: the helper already on this DreamPi is used"));
        else
        {
            Go("file");
            var m = await Run(Kind == RemoteKind.Mac ? "md5 -r ~/aether-sbhelper/sbhelper.py" : "md5sum ~/aether-sbhelper/sbhelper.py", ct);
            string want = _kit.HelperMd5();
            if (!m.Output.TrimStart().StartsWith(want, StringComparison.Ordinal))
                return Fail("file", global::VibeMenuCardManager.Core.About.AppLog.Say($"The helper there is not the one this Card Manager installs. Click Install again.", $"~/aether-sbhelper/sbhelper.py is not the helper this Card Manager carries (md5 {First(m.Output, m.Error).Split(' ')[0]}, expected {want})."));
            Ok("file", "as installed");
        }

        if (ConfigPath != null)
        {
            Go("routes");
            var rt = await Run($"python3 ~/aether-sbhelper/aether_service.py ensure-routes {ConfigPath} --dry-run", ct);
            var rp = SetupPlan.Explain(rt.Output, rt.Error);
            if (!rt.Ok || !rp.RoutesInPlace) return Fail("routes", rp.Refused ?? First(rt.Output, rt.Error));
            Ok("routes");
        }

        if (pi)
        {
            Go("watch");
            var w = await Run("systemctl is-active aether-routes.timer", ct);
            if (w.Output.Trim() != "active") return Fail("watch", "the 15-minute check is " + First(w.Output, w.Error));
            Ok("watch");
        }
        return true;
    }

    /// <summary>Is something listening on the helper's port (no connection is made: the dial code's handler is
    /// transparent, so a connection would look like a call).</summary>
    string ListenCommand => Kind == RemoteKind.Mac
        ? $"lsof -nP -iTCP:{SetupChecks.HelperPort} -sTCP:LISTEN >/dev/null 2>&1 && echo listening || echo none"
        : $"ss -Htln 'sport = :{SetupChecks.HelperPort}' | grep -q . && echo listening || echo none";

    /// <summary>"Test connection": the helper running, the dial code (or the listener on a PC without a tunnel folder),
    /// the companion page answering from this PC, and the matchmaker reachable from the helper's machine. Each
    /// failure carries a fix hint.</summary>
    public async Task<List<SetupCheck>> TestAsync(CancellationToken ct = default)
    {
        var st = await StatusAsync(ct);
        var list = new List<SetupCheck> { SetupChecks.Helper(st.Running, st.Running ? (st.Shared ? "the helper already on this DreamPi is running" : "the helper's service is running") : null, Kind) };
        if (ConfigPath != null)
        {
            var rt = await Run($"python3 ~/aether-sbhelper/aether_service.py ensure-routes {ConfigPath} --dry-run", ct);
            var rp = SetupPlan.Explain(rt.Output, rt.Error);
            bool ok = rt.Ok && rp.RoutesInPlace;
            list.Add(SetupChecks.Route(ok, ok ? "netlink_config.ini sends 7926 to the helper" : rp.Refused ?? First(rt.Output, rt.Error), Kind == RemoteKind.DreamPi));
        }
        else
        {
            var l = await Run(ListenCommand, ct);
            list.Add(SetupChecks.Listener(l.Output.Trim() == "listening"));
        }
        string? page = PageUrl ?? st.PageUrl;
        list.Add(await SetupChecks.Page(page, _probe, ct));
        var mm = await Run(SetupChecks.ReachCommand(_kit.MatchmakerUrl()), ct);
        list.Add(SetupChecks.Matchmaker(mm.Ok, _kit.MatchmakerUrl(), First(mm.Output, mm.Error)));
        return list;
    }

    public async Task<SetupStatus> StatusAsync(CancellationToken ct = default)
    {
        string running = Kind == RemoteKind.Mac
            ? "echo \"aether=$(launchctl list net.aether.sbhelper >/dev/null 2>&1 && echo active || echo inactive)\"; echo r11=inactive"
            : "echo \"aether=$(systemctl is-active aether-sbhelper)\"; echo \"r11=$(systemctl is-active sbhelper)\"";
        var r = await Run("python3 ~/aether-sbhelper/aether_service.py status 2>/dev/null; echo; " + running, ct);
        var lines = r.Output.Split('\n').Select(l => l.Trim()).ToList();
        string json = lines.FirstOrDefault(l => l.StartsWith('{')) ?? "";
        bool ours = lines.Contains("aether=active"), theirs = lines.Contains("r11=active");
        var st = SetupStatus.Parse(json, ours || theirs, !ours && theirs, _target?.Host);
        if (st.PageUrl != null) PageUrl ??= st.PageUrl;
        return st;
    }

    /// <summary>Update: the installer this build carries, run again (it updates the helper and changes nothing else).</summary>
    public async Task<bool> UpdateAsync(IProgress<SetupStep> progress, CancellationToken ct = default) => await RunInstall(progress, ct);

    public async Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default)
    {
        var c = await CopyKit(ct);
        if (!c.Ok) return (false, First(c.Error, c.Output));
        var r = await RunAdmin($"bash {Kit}/uninstall.sh", ct);
        if (SudoRefused(r)) return (false, "sudo refused the password: nothing was changed.");
        return (r.Ok, (r.Output + "\n" + r.Error).Trim());
    }

    /// <summary>The helper's last 50 log lines (journalctl, with sudo when this user may not read the system journal;
    /// the service's own log on a Mac).</summary>
    public async Task<string> LogAsync(CancellationToken ct = default)
    {
        if (Kind == RemoteKind.Mac)
        {
            var m = await Run("tail -n 50 ~/aether-sbhelper/aether_service.log", ct);
            return (m.Output.Trim().Length > 0 ? m.Output : m.Error).Trim();
        }
        string unit = Shared ? "sbhelper" : "aether-sbhelper";
        string cmd = $"journalctl -u {unit} -n 50 --no-pager";
        var r = await Run(cmd, ct);
        if (!r.Ok || r.Output.Contains("not seeing messages", StringComparison.Ordinal) || r.Output.Contains("No journal files", StringComparison.Ordinal))
            r = await RunSudo(cmd, ct);
        return (r.Output.Trim().Length > 0 ? r.Output : r.Error).Trim();
    }

    void CloseSession()
    {
        _session?.Dispose();
        _session = null;
    }

    public void Dispose()
    {
        CloseSession();
        _password?.Dispose();
        _password = null;
    }
}

/// <summary>The Test connection checks, each with a plain fix hint when it fails.</summary>
public static class SetupChecks
{
    public const int HelperPort = 20011;

    public static SetupCheck Helper(bool ok, string? detail, RemoteKind? kind) => ok
        ? new("The helper is running", true, detail ?? "it says it is up")
        : new("The helper is running", false, detail ?? "the helper's service is not running",
              kind switch
              {
                  RemoteKind.DreamPi or RemoteKind.Linux => "Click Update helper to install it again, or View recent log to see why it stopped.",
                  RemoteKind.Mac => "Log in to that Mac once, or click Update helper.",
                  _ => "Click Update helper to install it again; on Windows, sign out and in again to start the task.",
              });

    public static SetupCheck Route(bool ok, string detail, bool dreampi) => ok
        ? new("Dial code 7926 is in place", true, detail)
        : new("Dial code 7926 is in place", false, detail,
              dreampi ? "Click Update helper: it puts the dial code back (and the 15-minute check keeps it there)."
                      : "Click Update helper with the NetLink tunnel folder filled in, then restart netlink.py.");

    public static SetupCheck Listener(bool ok) => ok
        ? new("The helper is listening", true, $"something answers on port {HelperPort} on that machine")
        : new("The helper is listening", false, $"nothing listens on port {HelperPort}",
              "Click Update helper. If another program uses that port, close it first.");

    public static async Task<SetupCheck> Page(string? url, Func<string, CancellationToken, Task<bool>> probe, CancellationToken ct)
    {
        if (url == null)
            return new("The companion page answers", false, "its address is not known yet",
                       "Run Install or Update helper once, then test again.");
        bool up = await probe(url, ct);
        return up ? new("The companion page answers", true, url)
                  : new("The companion page answers", false, url + " did not answer from this PC",
                        "The page is served on the home network only: check this PC is on the same network, and allow Python through that machine's firewall.");
    }

    public static SetupCheck Matchmaker(bool ok, string url, string why) => ok
        ? new("The matchmaker is reachable", true, "The matchmaking server answered")
        : new("The matchmaker is reachable", false, $"The matchmaking server did not answer ({why})",
              "Check that machine's internet connection. If it is fine, the matchmaker may be down for a moment: try again later.");

    /// <summary>A shell command that exits 0 when `url` answers at all (any HTTP status), from the helper's machine.</summary>
    public static string ReachCommand(string url) =>
        "python3 -c 'import sys, urllib.request, urllib.error\ntry:\n    urllib.request.urlopen(sys.argv[1], timeout=8)\n" +
        "except urllib.error.HTTPError:\n    pass\nexcept Exception as e:\n    print(e)\n    sys.exit(1)' " + DreamPiSetup.Quote(url);
}
