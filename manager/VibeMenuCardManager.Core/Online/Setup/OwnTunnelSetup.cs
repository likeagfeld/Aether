// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online" on this Windows PC: everything in one folder, %LOCALAPPDATA%\aether-netlink (OwnTunnel):
// its own Python (BundledPython), eaudunord's latest tunnel (checked), the tunnel's settings with dial code 7926, the
// tunnel's packages in a venv of that Python, and the Aether Online helper. No logon task and no install.ps1: the
// Card Manager starts and stops the helper and the tunnel together. An earlier install (the "Aether sbhelper" logon
// task, %LOCALAPPDATA%\aether-sbhelper and the dial code it added to the user's own netlink_config.ini) is removed
// first by that install's own uninstall.ps1, which puts the user's file back as it was.
using System.Net.NetworkInformation;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>The earlier Windows install: install.ps1's logon task "Aether sbhelper" and its aether-sbhelper folder.</summary>
public static class LegacyHelper
{
    public const string Task = "Aether sbhelper";

    /// <summary>The root (the folder holding aether-sbhelper) of an earlier install, or null: the first candidate
    /// root that has the folder, else the first candidate when only the logon task is left.</summary>
    public static async Task<string?> FindAsync(ILocalRunner run, IReadOnlyList<string> roots, CancellationToken ct = default)
    {
        foreach (var r in roots)
            if (Directory.Exists(Path.Combine(r, "aether-sbhelper"))) return r;
        var q = await run.RunAsync("schtasks", ["/Query", "/TN", Task], null, ct);
        return q.Ok && roots.Count > 0 ? roots[0] : null;
    }

    /// <summary>Runs that install's own uninstall.ps1 (from this build's kit): stops and unregisters the task, stops
    /// its helper, removes its dial code from the user's netlink_config.ini and deletes its folder.</summary>
    public static async Task<CommandResult> RemoveAsync(ILocalRunner run, SetupKit kit, string root, CancellationToken ct = default)
    {
        var dir = Path.Combine(Path.GetTempPath(), "aether-kit-" + Guid.NewGuid().ToString("N")[..8]);
        kit.WritePc(dir);
        try
        {
            return await run.RunAsync("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", Path.Combine(dir, "uninstall.ps1")], null, ct,
                                      new Dictionary<string, string> { ["AETHER_HOME"] = root });
        }
        finally { try { Directory.Delete(dir, true); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }
}

public sealed class OwnTunnelSetup : ISetupTarget
{
    readonly ILocalRunner _run;
    readonly HttpClient _http;
    readonly SetupKit _kit;
    readonly string _root;
    readonly BundledPython.Pin _pin;
    readonly string? _legacy;
    readonly Func<Task> _stop;
    readonly Func<int, bool> _listening;
    readonly Func<string, CancellationToken, Task<bool>> _probe;

    /// <param name="legacyRoot">An earlier install's root (LegacyHelper.FindAsync), removed first; null when none.</param>
    /// <param name="stopRunning">Stops the helper and tunnel the Card Manager runs (before files are replaced or deleted).</param>
    public OwnTunnelSetup(ILocalRunner run, HttpClient http, SetupKit kit, string root, BundledPython.Pin pin, string? legacyRoot,
                          Func<Task> stopRunning, Func<int, bool>? listening = null, Func<string, CancellationToken, Task<bool>>? probe = null)
    {
        _run = run; _http = http; _kit = kit; _root = root; _pin = pin; _legacy = legacyRoot; _stop = stopRunning;
        _listening = listening ?? LocalSetup.Listening;
        _probe = probe ?? ((_, _) => Task.FromResult(false));
    }

    public string Name => "this Windows PC";
    public string? PageUrl => null;
    public string Root => _root;
    public void Dispose() => _http.Dispose();

    string PyName => "Python " + _pin.Version;

    List<(string Id, string Title)> Plan()
    {
        var steps = new List<(string, string)>();
        if (_legacy != null) steps.Add(("legacy", "Remove the earlier Aether Online install (your NetLink settings are put back as they were)"));
        steps.Add(("python", $"Download {PyName} (python.org's own package, checked) into {BundledPython.Dir(_root)}"));
        steps.Add(("tunnel", "Download eaudunord's NetLink tunnel (the latest, checked) into " + OwnTunnel.TunnelDir(_root)));
        steps.Add(("config", "Add dial code 7926 to the tunnel's own settings (settings already there are kept)"));
        steps.Add(("packages", "Install what the tunnel needs into its own Python"));
        steps.Add(("helper", "Copy the Aether Online helper into " + OwnTunnel.HelperDir(_root)));
        return steps;
    }

    public Task<SetupPlan> PreviewAsync(CancellationToken ct = default)
    {
        var p = new SetupPlan();
        foreach (var (_, t) in Plan()) p.Steps.Add(t + ".");
        p.Steps.Add("Nothing else on this PC changes: no logon task, no change to any Python or NetLink tunnel of your own. You start and stop it from the Card Manager.");
        return Task.FromResult(p);
    }

    public async Task<bool> InstallAsync(IProgress<SetupStep> progress, CancellationToken ct = default)
    {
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
            case "legacy":
                var r = await LegacyHelper.RemoveAsync(_run, _kit, _legacy!, ct);
                return r.Ok ? null : "the earlier install could not be removed: " + (r.Error + r.Output).Trim();
            case "python":
                await BundledPython.InstallAsync(_http, _root, _pin, ct);
                return null;
            case "tunnel":
                _upstreamConfig = (await OwnTunnel.InstallFilesAsync(_http, _root, ct)).UpstreamConfig;
                return null;
            case "config":
                OwnTunnel.WriteConfigIfNew(_root, _upstreamConfig ?? "");
                return null;
            case "packages":
                await OwnTunnel.PrepareVenvAsync(_run, BundledPython.Exe(_root), _root, ct);
                return null;
            case "helper":
                OwnTunnel.WriteHelper(_kit, _root);
                return null;
        }
        return "unknown step " + id;
    }

    bool Installed => File.Exists(BundledPython.Exe(_root)) && File.Exists(Path.Combine(OwnTunnel.TunnelDir(_root), "tunnel.py"))
                      && File.Exists(Path.Combine(OwnTunnel.HelperDir(_root), "aether_service.py")) && File.Exists(OwnTunnel.VenvPython(_root));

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
        var list = new List<SetupCheck>
        {
            st.Installed ? new("Aether Online is installed", true, _root)
                         : new("Aether Online is installed", false, "some of its files are missing", "Click Repair / Reinstall."),
            st.Running ? new("The helper is running", true, "it answers on port " + SetupChecks.HelperPort)
                       : new("The helper is running", false, "it is not started", "Press Start (or the Online helper pill at the top of the Card Manager)."),
        };
        string mm = _kit.MatchmakerUrl();
        bool reach = await _probe(mm, ct);
        list.Add(SetupChecks.Matchmaker(reach, mm, reach ? "" : "no answer from this PC"));
        return list;
    }

    public async Task<(bool Ok, string Text)> UninstallAsync(CancellationToken ct = default)
    {
        try
        {
            await _stop();
            await OwnTunnel.UninstallAsync(null, _root);
            if (_legacy != null)
            {
                var r = await LegacyHelper.RemoveAsync(_run, _kit, _legacy, ct);
                if (!r.Ok) return (false, "the earlier install could not be removed: " + (r.Error + r.Output).Trim());
            }
            return (true, "Removed " + _root + ".");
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
