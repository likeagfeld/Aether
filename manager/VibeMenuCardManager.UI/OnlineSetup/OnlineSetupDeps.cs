// Aether Card Manager, GPL-3.0-or-later.
// What the online setup window needs from outside; the tests put their own in.
using Avalonia.Media.Imaging;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

/// <summary>What the setup window needs from the app (the tests give it a fake DreamPi and fake pickers).</summary>
public sealed class OnlineSetupDeps
{
    public required Func<RemoteKind, DreamPiSetup> NewRemote { get; init; }
    public required Func<LocalOptions, LocalSetup> NewLocal { get; init; }
    public Func<string?, Task<PythonCheck>> FindPython { get; init; } = _ => Task.FromResult(new PythonCheck(null, "Python was not looked for."));
    public LocalOs ThisOs { get; init; } = LocalSetup.ThisOs;
    public Func<string, string, Task<bool>> Ask { get; init; } = (_, _) => Task.FromResult(true);
    public Action<string>? OpenUrl { get; init; }
    public Func<string, Task>? CopyText { get; init; }
    /// <summary>A picker: (title, folder?) -> the chosen path, or null.</summary>
    public Func<string, bool, Task<string?>>? Pick { get; init; }
    public UiSettings? Settings { get; init; }
    /// <summary>Saves Settings (default: UiSettings.Save, to the per-user file); tests pass their own.</summary>
    public Action<UiSettings>? SaveSettings { get; init; }
    public Bitmap? Logo { get; init; }
    public SetupKit Kit { get; init; } = new();
    /// <summary>The setup's state changed: "ready", "attention", or null (not set up).</summary>
    public Action<string?>? StateChanged { get; init; }
    /// <summary>Aether's own NetLink tunnel (Windows): Manage's tunnel card; null hides it.</summary>
    public OwnTunnelDeps? Tunnel { get; init; }
    /// <summary>A save picker: suggested file name -> the chosen path, or null (cancelled).</summary>
    public Func<string, Task<string?>>? SaveAs { get; init; }
}

/// <summary>Aether's own copy of eaudunord's NetLink tunnel, in its own folder (Core/Online/Setup/OwnTunnel.cs).</summary>
public sealed class OwnTunnelDeps
{
    public required string Root { get; init; }
    /// <summary>(the user's python) -> downloads the latest tunnel (checked), writes our netlink_config.ini and makes
    /// the tunnel's own venv with that python (its packages installed there, never into that python).</summary>
    public required Func<string, CancellationToken, Task<TunnelDownload>> Install { get; init; }
    /// <summary>(python) -> null when it can make a venv, else why not; checked before anything is installed.</summary>
    public Func<string, Task<string?>>? CheckVenv { get; init; }
    public required Func<IReadOnlyList<string>> Ports { get; init; }
    public required Func<string, PortState> CheckPort { get; init; }
    /// <summary>(COM port) -> the supervisor that runs the helper (when not up already) and the tunnel, both with the
    /// tunnel's venv python.</summary>
    public required Func<string, IHelperRun> NewSupervisor { get; init; }
    /// <summary>A Mac or Linux: why a port cannot be used, in that system's words (UnixPorts.Explain); null: ComPorts'.</summary>
    public Func<string, PortState, string>? ExplainPort { get; init; }
    /// <summary>A Mac or Linux: the modem port the log-in item runs on right now ("" when none is chosen yet), or null
    /// when it does not run. Null on Windows, where nothing runs without the Card Manager.</summary>
    public Func<Task<string?>>? RunningPort { get; init; }
    /// <summary>A Mac or Linux: the port was chosen (written where the log-in item's runner reads it).</summary>
    public Action<string>? PortChosen { get; init; }
    /// <summary>A Mac or Linux: it starts when the player logs in and keeps running when the Card Manager closes.</summary>
    public bool StartsAtLogin { get; init; }
    /// <summary>The one controller the main window's top bar also drives; null: this window makes (and stops) its own.</summary>
    public OnlineHelperController? Shared { get; init; }
    /// <summary>"This computer" on Windows: everything in one folder with the Card Manager's own Python (OwnTunnelSetup);
    /// null keeps the older per-Python installer.</summary>
    public Func<Task<ISetupTarget>>? NewSetup { get; init; }
    /// <summary>The COM port a voice modem answers on (ComPorts.DetectModem), or null.</summary>
    public Func<string?>? DetectModem { get; init; }
    /// <summary>Something already answers on the helper's port 20011 (an earlier install's helper, say): Start refuses.</summary>
    public Func<bool>? HelperPortInUse { get; init; }
}
