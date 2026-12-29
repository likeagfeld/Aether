// Aether Card Manager, GPL-3.0-or-later.
// What the online setup window needs from outside; the tests put their own in.
using Avalonia.Media.Imaging;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

/// <summary>What the setup window needs from the app.</summary>
public sealed class OnlineSetupDeps
{
    public required Func<RemoteKind, DreamPiSetup> NewRemote { get; init; }
    public required Func<LocalOptions, LocalSetup> NewLocal { get; init; }
    public Func<string?, Task<PythonCheck>> FindPython { get; init; } = _ => Task.FromResult(new PythonCheck(null, "Python was not looked for."));
    public LocalOs ThisOs { get; init; } = LocalSetup.ThisOs;
    public Func<string, string, Task<bool>> Ask { get; init; } = (_, _) => Task.FromResult(true);
    public Action<string>? OpenUrl { get; init; }
    public Func<string, Task>? CopyText { get; init; }
    /// <summary>Picks a file or folder: (title, folder?) to the path; null when cancelled.</summary>
    public Func<string, bool, Task<string?>>? Pick { get; init; }
    public UiSettings? Settings { get; init; }
    /// <summary>Saves the settings; null means UiSettings.Save.</summary>
    public Action<UiSettings>? SaveSettings { get; init; }
    public Bitmap? Logo { get; init; }
    public SetupKit Kit { get; init; } = new();
    /// <summary>Called when the setup's state changes: "ready", "attention", or null (not set up).</summary>
    public Action<string?>? StateChanged { get; init; }
    /// <summary>The tunnel on this PC; null hides its card in Manage.</summary>
    public OwnTunnelDeps? Tunnel { get; init; }
    /// <summary>Asks where to save: suggested name to the path; null when cancelled.</summary>
    public Func<string, Task<string?>>? SaveAs { get; init; }
}

/// <summary>The tunnel on this PC, in a folder of its own (Core/Online/Setup/OwnTunnel.cs).</summary>
public sealed class OwnTunnelDeps
{
    public required string Root { get; init; }
    /// <summary>Downloads and checks the tunnel, writes its settings, and gives it a venv made with this Python. Its
    /// packages go there, never into the player's Python.</summary>
    public required Func<string, CancellationToken, Task<TunnelDownload>> Install { get; init; }
    /// <summary>Null when this Python can make a venv, else why not; asked before anything is installed.</summary>
    public Func<string, Task<string?>>? CheckVenv { get; init; }
    public required Func<IReadOnlyList<string>> Ports { get; init; }
    public required Func<string, PortState> CheckPort { get; init; }
    /// <summary>Makes the supervisor that runs the helper and the tunnel on this port.</summary>
    public required Func<string, IHelperRun> NewSupervisor { get; init; }
    /// <summary>Why a port cannot be used, in the words for a Mac or Linux; null uses ComPorts'.</summary>
    public Func<string, PortState, string>? ExplainPort { get; init; }
    /// <summary>The port a Mac's or Linux PC's log-in item runs on, "" when none is chosen yet, null when it does not
    /// run.</summary>
    public Func<Task<string?>>? RunningPort { get; init; }
    /// <summary>Writes the chosen port where the log-in item reads it (Mac, Linux).</summary>
    public Action<string>? PortChosen { get; init; }
    /// <summary>True when it starts at log-in and goes on after the Card Manager closes (Mac, Linux).</summary>
    public bool StartsAtLogin { get; init; }
    /// <summary>The controller shared with the top bar; null makes one for this window, which also stops it.</summary>
    public OnlineHelperController? Shared { get; init; }
    /// <summary>The set-up of this computer in one folder with its own Python (OwnTunnelSetup); null uses the installer
    /// that needs the player's Python.</summary>
    public Func<Task<ISetupTarget>>? NewSetup { get; init; }
    /// <summary>The port a voice modem answers on, or null.</summary>
    public Func<string?>? DetectModem { get; init; }
    /// <summary>True when something already answers on the helper's port 20011; Start then refuses.</summary>
    public Func<bool>? HelperPortInUse { get; init; }
}
