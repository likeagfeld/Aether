// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on this Mac or Linux PC: the same one folder as on Windows (OwnTunnelSetup), in the player's
// own account: its own Python (StandalonePython, checked before it is unpacked or run), eaudunord's latest tunnel
// (checked), the tunnel's settings with dial code 7926, the tunnel's packages in a venv of that Python, the Aether
// Online helper, and the runner (aether_run.py) that one log-in item starts (LoginItem). Unlike on Windows it starts
// when the player logs in, with or without the Card Manager open. Nothing here uses sudo or the player's Python.
// An earlier set-up made by online/service/install.sh is removed first by that install's own uninstall.sh on a Mac;
// on Linux that was a system service, removing it needs a password, and the player is told the one command.
namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>An earlier install.sh set-up: `Root` holds its aether-sbhelper folder.</summary>
public sealed record EarlierUnixInstall(string Root, bool NeedsPassword)
{
    public const string SystemUnits = "/etc/systemd/system";

    /// <summary>The first of `roots` that holds aether-sbhelper; else the first root when only its service (Linux) or
    /// its launch agent (a Mac) is left; else null.</summary>
    public static EarlierUnixInstall? Find(LocalOs os, IReadOnlyList<string> roots, string systemUnits = SystemUnits)
    {
        bool password = os == LocalOs.Linux;
        foreach (var r in roots)
            if (Directory.Exists(Path.Combine(r, "aether-sbhelper"))) return new(r, password);
        if (roots.Count == 0) return null;
        bool left = os == LocalOs.Linux ? File.Exists(Path.Combine(systemUnits, "aether-sbhelper.service"))
                                        : File.Exists(Path.Combine(roots[0], "Library", "LaunchAgents", "net.aether.sbhelper.plist"));
        return left ? new(roots[0], password) : null;
    }
}

public sealed class UnixOwnSetup : ISetupTarget
{
    readonly ILocalRunner _run;
    readonly HttpClient _http;
    readonly SetupKit _kit;
    readonly string _root;
    readonly LocalOs _os;
    readonly StandalonePython.Pin _pin;
    readonly LoginItem _login;
    readonly EarlierUnixInstall? _earlier;
    readonly Func<Task> _stop;
    readonly Func<int, bool> _listening;
    readonly Func<string, CancellationToken, Task<bool>> _probe;
    readonly Action<string, string>? _link;
    readonly Func<string?> _modem;

    /// <param name="earlier">An earlier install.sh set-up (EarlierUnixInstall.Find); null when none.</param>
    /// <param name="stopRunning">Stops what the Card Manager started (before files are replaced or deleted).</param>
    /// <param name="link">Tests on Windows: takes the place of making a symbolic link.</param>
    /// <param name="modemProblem">Why this account cannot use the chosen modem port (UnixPorts.Explain), or null.</param>
    public UnixOwnSetup(ILocalRunner run, HttpClient http, SetupKit kit, string root, LocalOs os, StandalonePython.Pin pin, LoginItem login,
                        EarlierUnixInstall? earlier, Func<Task> stopRunning, Func<int, bool>? listening = null,
                        Func<string, CancellationToken, Task<bool>>? probe = null, Action<string, string>? link = null, Func<string?>? modemProblem = null)
    {
        _run = run; _http = http; _kit = kit; _root = root; _os = os; _pin = pin; _login = login; _earlier = earlier; _stop = stopRunning;
        _listening = listening ?? LocalSetup.Listening;
        _probe = probe ?? ((_, _) => Task.FromResult(false));
        _link = link;
        _modem = modemProblem ?? (() => null);
    }

    public string Name => _os == LocalOs.Mac ? "this Mac" : "this Linux PC";
    public string? PageUrl => null;
    public string Root => _root;
    public void Dispose() => _http.Dispose();

    string EarlierDir => Path.Combine(_earlier!.Root, "aether-sbhelper");
    string EarlierScript => Path.Combine(_root, "earlier", "uninstall.sh");

    /// <summary>Linux, an earlier system service: the one command, for the player to run.</summary>
    string EarlierCommand => $"sudo env AETHER_HOME=\"{_earlier!.Root}\" bash \"{EarlierScript}\"";

    string EarlierRefusal =>
        "An earlier Aether helper runs on this computer as a system service. Removing it needs your password, which the Card Manager never asks for. " +
        "Run this once in a terminal, then click Preview again:\n\n" + EarlierCommand;

    List<(string Id, string Title)> Plan()
    {
        var steps = new List<(string, string)> { ("python", $"Download Python {_pin.Version} (checked) into {StandalonePython.Dir(_root)}") };
        if (_earlier != null) steps.Add(("earlier", $"Remove the earlier Aether helper (its {(_os == LocalOs.Mac ? "launch agent" : "service")} and {EarlierDir}; a NetLink settings file it changed gets its own settings back)"));
        steps.Add(("tunnel", "Download eaudunord's NetLink tunnel (the latest, checked) into " + OwnTunnel.TunnelDir(_root)));
        steps.Add(("config", "Add dial code 7926 to the tunnel's own settings (settings already there are kept)"));
        steps.Add(("packages", "Install the tunnel's packages (" + string.Join(", ", OwnTunnel.Packages) + ") into its own Python"));
        steps.Add(("helper", "Copy the Aether Online helper into " + OwnTunnel.HelperDir(_root)));
        steps.Add(("login", $"Start it when you log in ({LoginItem.Words(_login.Kind)}), and start it now"));
        return steps;
    }

    void WriteEarlierKit()
    {
        var dir = Path.GetDirectoryName(EarlierScript)!;
        Directory.CreateDirectory(dir);
        foreach (var name in new[] { "uninstall.sh", "aether_service.py" })
            File.WriteAllBytes(Path.Combine(dir, name), _kit.File(SetupKit.PcFiles[name]));
    }

    public Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
    {
        var p = new SetupPlan();
        if (_earlier is { NeedsPassword: true })
        {
            WriteEarlierKit();
            p.Refused = EarlierRefusal;
            return Task.FromResult(p);
        }
        foreach (var (_, t) in Plan()) p.Steps.Add(t + ".");
        p.Steps.Add($"Nothing else on {Name} changes: no change to any Python or NetLink tunnel of your own, and your password is never asked for. You can stop and start it from the Card Manager.");
        return Task.FromResult(p);
    }

    public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
    {
        if (_earlier is { NeedsPassword: true })
        {
            WriteEarlierKit();
            progress.Report(new SetupStep("earlier", "Remove the earlier Aether helper", StepState.Failed, EarlierRefusal));
            return false;
        }
        var plan = Plan();
        foreach (var (id, t) in plan) progress.Report(new SetupStep(id, t, StepState.Waiting));
        await _stop();
        foreach (var (id, title) in plan)
        {
            progress.Report(new SetupStep(id, title, StepState.Running));
            string? failed;
            try { failed = await Step(id, ct); }
            catch (Exception e) when (e is TunnelSetupException or HttpRequestException or InvalidDataException or IOException or UnauthorizedAccessException
                                         or TaskCanceledException or System.Text.Json.JsonException or System.ComponentModel.Win32Exception)
            {
                failed = e.Message;
            }
            if (failed != null) { progress.Report(new SetupStep(id, title, StepState.Failed, failed)); return false; }
            progress.Report(new SetupStep(id, title, StepState.Done));
        }
        return true;
    }

    string? _upstreamConfig;

    async Task<string?> Step(string id, CancellationToken ct)
    {
        switch (id)
        {
            case "python":
                await StandalonePython.InstallAsync(_http, _root, _pin, ct, _link);
                return null;
            case "earlier":
                var r = await RemoveEarlierAsync(ct);
                return r.Ok ? null : global::VibeMenuCardManager.Core.About.AppLog.Say("The earlier Aether helper could not be removed. Nothing else was changed.", "the earlier helper's uninstall.sh stopped: " + (r.Error + r.Output).Trim());
            case "tunnel":
                _upstreamConfig = (await OwnTunnel.InstallFilesAsync(_http, _root, ct)).UpstreamConfig;
                return null;
            case "config":
                OwnTunnel.WriteConfigIfNew(_root, _upstreamConfig ?? "");
                return null;
            case "packages":
                await OwnTunnel.PrepareVenvAsync(_run, StandalonePython.Exe(_root), _root, ct);
                return null;
            case "helper":
                OwnTunnel.WriteHelper(_kit, _root);
                var runner = Path.Combine(OwnTunnel.HelperDir(_root), "aether_run.py");
                File.WriteAllBytes(runner + ".tmp", _kit.File(SetupKit.Runner));
                File.Move(runner + ".tmp", runner, overwrite: true);
                return null;
            case "login":
                return await _login.InstallAsync(ct);
        }
        return "unknown step " + id;
    }

    /// <summary>A Mac: the earlier install's own uninstall.sh (from this build's kit), run as the player with our Python.</summary>
    async Task<CommandResult> RemoveEarlierAsync(CancellationToken ct)
    {
        WriteEarlierKit();
        try
        {
            return await _run.RunAsync("bash", [EarlierScript], null, ct,
                new Dictionary<string, string> { ["AETHER_HOME"] = _earlier!.Root, ["AETHER_PYTHON"] = StandalonePython.Exe(_root) });
        }
        finally { try { Directory.Delete(Path.GetDirectoryName(EarlierScript)!, true); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    bool Installed => File.Exists(StandalonePython.Exe(_root)) && File.Exists(Path.Combine(OwnTunnel.TunnelDir(_root), "tunnel.py"))
                      && File.Exists(Path.Combine(OwnTunnel.HelperDir(_root), "aether_service.py"))
                      && File.Exists(Path.Combine(OwnTunnel.HelperDir(_root), "aether_run.py")) && File.Exists(OwnTunnel.VenvPython(_root));

    public Task<SetupStatus> StatusAsync(CancellationToken ct = default)
    {
        if (!Installed) return Task.FromResult(new SetupStatus { Installed = false, Error = "Aether Online is not installed in " + _root + "." });
        bool up = _listening(SetupChecks.HelperPort);
        return Task.FromResult(new SetupStatus { Installed = true, Running = up, RoutesOk = true, State = up ? "running" : "stopped",
                                                    Source = LocalSetup.UpdateSource(OwnTunnel.HelperDir(_root)) });
    }

    public async Task<List<SetupCheck>> TestAsync(CancellationToken ct = default)
    {
        var st = await StatusAsync(ct);
        bool login = _login.Written;
        var list = new List<SetupCheck>
        {
            st.Installed ? new("Aether Online is installed", true, _root)
                         : new("Aether Online is installed", false, "some of its files are missing", "Click Repair / Reinstall."),
            login ? new("It starts when you log in", true, LoginItem.Words(_login.Kind))
                  : new("It starts when you log in", false, "its log-in item is missing", "Click Repair / Reinstall."),
            st.Running ? new("The helper is running", true, "it answers on port " + SetupChecks.HelperPort)
                       : new("The helper is running", false, "it is not started", "Press Start (or the Online helper pill at the top of the Card Manager)."),
        };
        string mm = _kit.MatchmakerUrl();
        bool reach = await _probe(mm, ct);
        list.Add(SetupChecks.Matchmaker(reach, mm, reach ? "" : "no answer from this computer"));
        if (_modem() is { } why) list.Add(new("This account may use the modem", false, why));
        return list;
    }

    public async Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default)
    {
        try
        {
            await _stop();
            if (!await _login.UninstallAsync(ct)) return (false, LoginItem.StillRuns + " Nothing was removed.");
            await OwnTunnel.UninstallAsync(null, _root);
            return (true, $"Removed {_root} and the log-in item.");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException) { return (false, e.Message); }
    }

    public Task<string> LogAsync(CancellationToken ct = default)
    {
        var log = OwnTunnel.LogPath(_root);
        if (!File.Exists(log)) return Task.FromResult("No log yet: " + log);
        using var f = new FileStream(log, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        using var rd = new StreamReader(f);
        return Task.FromResult(string.Join('\n', rd.ReadToEnd().Split('\n').TakeLast(81)).Trim());
    }
}
