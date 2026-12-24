// Aether Card Manager, GPL-3.0-or-later.
// On a Mac or Linux the same object drives the log-in item instead (LoginRun): Start and Stop there start and stop
// what runs at log-in, and a Card Manager that opens while it runs takes it up (AdoptAsync).
// The one owner of Aether's own NetLink tunnel on this Windows PC (the helper and eaudunord's tunnel, run together by
// a TunnelSupervisor): the main window's top bar and Set up Aether Online > Manage both drive this one object, so there
// is never a second copy fighting over the modem's COM port. Start refuses a port another program holds (the user's
// own netlink.py is never stopped); the chosen port is remembered.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public enum HelperState { NotSetUp, Stopped, Starting, Running, Busy, Failed }

public sealed class OnlineHelperController
{
    readonly OwnTunnelDeps _t;
    readonly UiSettings? _settings;
    readonly Action<UiSettings> _save;
    IHelperRun? _sup;
    HelperState _state;

    public OnlineHelperController(OwnTunnelDeps tunnel, UiSettings? settings = null, Action<UiSettings>? save = null)
    {
        _t = tunnel; _settings = settings; _save = save ?? (s => s.Save());
        _state = Installed ? HelperState.Stopped : HelperState.NotSetUp;
    }

    /// <summary>The state changed (raised on whatever thread changed it: post to the UI thread).</summary>
    public event Action? Changed;
    /// <summary>A log line from the helper or the tunnel, tagged [helper] / [tunnel] / [aether].</summary>
    public event Action<string>? Line;

    public OwnTunnelDeps Deps => _t;
    public string Root => _t.Root;
    public HelperState State => _state;
    public string? Com { get; private set; }
    /// <summary>Why it is Busy or Failed, in plain words.</summary>
    public string? Reason { get; private set; }
    public bool Installed => File.Exists(Path.Combine(OwnTunnel.TunnelDir(_t.Root), "tunnel.py"));
    public bool Running => _sup is { Running: true };
    public IHelperRun? Supervisor => _sup;
    public IReadOnlyList<string> Lines() => _sup?.Lines() ?? [];
    public IReadOnlyList<string> Ports() => _t.Ports();
    public string? RememberedCom => _settings?.OnlineTunnelCom;

    /// <summary>Both parts, e.g. "helper ✓ tunnel ✓".</summary>
    public string PartsText => Running ? "helper ✓ tunnel ✓" : "helper — tunnel —";

    void Set(HelperState s, string? reason = null)
    {
        _state = s; Reason = reason;
        Changed?.Invoke();
    }

    /// <summary>Re-reads the state after an install or uninstall.</summary>
    public void Refresh()
    {
        if (Running) return;
        Set(Installed ? HelperState.Stopped : HelperState.NotSetUp);
    }

    /// <summary>Starts the helper, then the tunnel on `com`; both run or neither does. False (with Reason) when the
    /// tunnel is not installed, the port is held by another program or missing, or a part failed to start.</summary>
    public async Task<bool> StartAsync(string com)
    {
        if (Running) return true;
        if (!Installed) { Set(HelperState.NotSetUp, "Install the tunnel first."); return false; }
        if (_t.HelperPortInUse?.Invoke() == true)
        {
            Com = com;
            Set(HelperState.Failed, global::VibeMenuCardManager.Core.About.AppLog.Say($"Another program is in the helper's way (an earlier Aether helper, perhaps). Open Set up Aether Online and click Install to update it, or close that program.", $"Another program already answers on port {SetupChecks.HelperPort} (an earlier Aether helper, perhaps). Open Set up Aether Online and click Install to update it, or close that program."));
            return false;
        }
        var port = _t.CheckPort(com);
        if (port != PortState.Free)
        {
            Com = com;
            Set(port == PortState.Busy ? HelperState.Busy : HelperState.Failed, _t.ExplainPort?.Invoke(com, port) ?? ComPorts.Explain(com, port));
            return false;
        }
        if (_settings is { } s) { s.OnlineTunnelCom = com; _save(s); }
        return await RunAsync(com);
    }

    /// <summary>A Mac or Linux: the log-in item already runs the helper and the tunnel (it started them at log-in, or
    /// an earlier Card Manager did): taken up as it is, nothing restarted. False when it does not run.</summary>
    public async Task<bool> AdoptAsync()
    {
        if (Running || _state == HelperState.Starting || _t.RunningPort == null || !Installed) return Running;
        if (await _t.RunningPort() is not { } port) return false;
        return await RunAsync(port);
    }

    async Task<bool> RunAsync(string com)
    {
        var sup = _t.NewSupervisor(com);
        _sup = sup;
        Com = com;
        sup.Line += l =>
        {
            Line?.Invoke(l);
            if (ReferenceEquals(_sup, sup) && !sup.Running && _state is HelperState.Running && sup.Failure != null) Set(HelperState.Failed, sup.Failure);
        };
        Set(HelperState.Starting);
        bool ok = await sup.StartAsync();
        if (!ReferenceEquals(_sup, sup)) return ok;
        if (ok && sup.Running) Set(HelperState.Running);
        else Set(HelperState.Failed, sup.Failure ?? "The helper or the tunnel did not start. See the log.");
        return ok && sup.Running;
    }

    public async Task StopAsync()
    {
        if (_sup == null) return;
        await _sup.StopAsync();
        Set(Installed ? HelperState.Stopped : HelperState.NotSetUp);
    }

    /// <summary>Stops, then starts again on `com` (the COM port changed while running).</summary>
    public async Task<bool> RestartOnAsync(string com)
    {
        await StopAsync();
        return await StartAsync(com);
    }

    /// <summary>Stops both, then deletes Aether's own tunnel folder (never a user's own).</summary>
    public async Task UninstallAsync()
    {
        await OwnTunnel.UninstallAsync(_sup, _t.Root);
        Set(HelperState.NotSetUp);
    }
}
