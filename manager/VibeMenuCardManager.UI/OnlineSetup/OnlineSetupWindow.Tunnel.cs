// Aether Card Manager, GPL-3.0-or-later.
// Set up Aether Online: the NetLink tunnel on this computer: install, start, stop, log.
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed partial class OnlineSetupWindow
{
    // Manage: Aether's own NetLink tunnel (Windows)
    public Border TunnelCard { get; private set; } = null!;
    public readonly ComboBox TunnelPorts = new() { MinWidth = 120 };
    public readonly Button TunnelInstallButton = new() { Content = "Install / update tunnel" };
    public readonly Button TunnelStartButton = new() { Content = "Start", Classes = { "primary" } };
    public readonly Button TunnelStopButton = new() { Content = "Stop", IsEnabled = false };
    public readonly Button TunnelCopyButton = new() { Content = "Copy log" };
    public readonly Button TunnelSaveButton = new() { Content = "Save log…" };
    public readonly TextBox TunnelLog = Mono();
    public readonly TextBlock TunnelNote = new() { TextWrapping = TextWrapping.Wrap };
    public readonly StatusDot TunnelDot = new();
    public readonly TextBlock TunnelState = new() { Text = "Stopped", FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap };
    /// <summary>The log follows new lines; scrolling up pauses it, ticking it again resumes.</summary>
    public readonly CheckBox TunnelFollow = new() { Content = "Follow new lines", IsChecked = true };
    OnlineHelperController? _ctl;
    bool _ownCtl;
    /// <summary>The tunnel's one owner (shared with the top bar when the main window passed it).</summary>
    public OnlineHelperController? TunnelController => _ctl;
    bool OwnTunnelHere => _d.Tunnel != null;
    /// <summary>Windows with the own tunnel's one-folder setup: no Python, folder or netlink fields at all.</summary>
    bool OwnSetupHere => OwnTunnelHere && _d.Tunnel!.NewSetup != null;
    bool _ownTarget;

    // ---------------------------------------------------------------- Manage: the own NetLink tunnel

    void ShowTunnelCard()
    {
        TunnelCard.IsVisible = _d.Tunnel != null && (_target is LocalSetup || _ownTarget);
        if (!TunnelCard.IsVisible) return;
        var keep = (_ctl is { Running: true } ? _ctl.Com : null) ?? TunnelPorts.SelectedItem as string ?? _d.Settings?.OnlineTunnelCom;
        var ports = _d.Tunnel!.Ports();
        TunnelPorts.ItemsSource = ports;
        TunnelPorts.SelectedItem = ports.FirstOrDefault(p => string.Equals(p, keep, StringComparison.OrdinalIgnoreCase)) ?? ports.FirstOrDefault();
        ShowTunnelLog();
    }

    public async Task<bool> InstallTunnel()
    {
        if (_d.Tunnel is not { } t) return false;
        if (_ctl is { Running: true }) { TunnelNote.Text = "Stop the tunnel first."; return false; }
        if (_ownTarget && _target != null)
        {
            var own = _target;
            bool ok = await RunSteps(p => own.InstallAsync(p), "Repairing Aether Online on " + own.Name + "…", "Repairing Aether Online on " + own.Name);
            _ctl?.Refresh();
            TunnelNote.Text = ok ? "Aether Online was installed again." : "The repair stopped: see the steps above.";
            return ok;
        }
        if (PythonFound?.Path is not { } py) { TunnelNote.Text = "Python 3 was not found: install it, or choose python.exe."; return false; }
        SetBusy("Downloading the NetLink tunnel and setting up its own Python packages…");
        try
        {
            var got = await t.Install(py, CancellationToken.None);
            TunnelNote.Text = global::VibeMenuCardManager.Core.About.AppLog.Say("The NetLink tunnel is installed.", "The NetLink tunnel is installed (eaudunord/Netlink at " + got.Commit[..7] + ").");
            _ctl?.Refresh();
            return true;
        }
        catch (Exception e) when (e is TunnelSetupException or HttpRequestException or InvalidDataException or IOException or UnauthorizedAccessException or TaskCanceledException or System.Text.Json.JsonException)
        {
            TunnelNote.Text = "The tunnel was not installed: " + e.Message;
            return false;
        }
        finally { SetBusy(null); }
    }

    /// <summary>Start: the helper, then the tunnel once the helper answers; both run or neither does.</summary>
    public async Task<bool> StartTunnel()
    {
        if (_ctl == null) return false;
        if (_ctl.Running) return true;
        if (!_ctl.Installed) { TunnelNote.Text = "Install the tunnel first."; return false; }
        if (TunnelPorts.SelectedItem is not string com) { TunnelNote.Text = "Choose the modem's COM port."; return false; }
        TunnelNote.Text = "";
        TunnelStartButton.IsEnabled = false;
        bool ok = await _ctl.StartAsync(com);
        if (!ok && _ctl.State is HelperState.Busy or HelperState.Failed && _ctl.Supervisor?.Failure == null) TunnelNote.Text = _ctl.Reason ?? "";
        ShowTunnelLog();
        return ok;
    }

    public async Task StopTunnel()
    {
        if (_ctl == null) return;
        await _ctl.StopAsync();
        TunnelNote.Text = "";
        ShowTunnelLog();
    }

    string TunnelLogText() => string.Join(Environment.NewLine, _ctl?.Lines() ?? []);

    public async Task CopyTunnelLog()
    {
        if (_d.CopyText != null) await _d.CopyText(TunnelLogText());
    }

    /// <summary>Save log…: the log so far to a file the user picks (for a bug report); false when cancelled or failed.</summary>
    public async Task<bool> SaveTunnelLog()
    {
        var name = "aether-netlink-" + DateTime.Now.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture) + ".log";
        string? path = _d.SaveAs != null ? await _d.SaveAs(name) : await SaveWithPicker(name);
        if (string.IsNullOrWhiteSpace(path)) return false;
        try { await File.WriteAllTextAsync(path, TunnelLogText() + Environment.NewLine); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { TunnelNote.Text = "The log was not saved: " + e.Message; return false; }
        TunnelNote.Text = "The log was saved to " + path + ".";
        return true;
    }

    async Task<string?> SaveWithPicker(string name)
    {
        var f = await StorageProvider.SaveFilePickerAsync(new FilePickerSaveOptions { Title = "Save the tunnel's log", SuggestedFileName = name, DefaultExtension = "log" });
        return f?.TryGetLocalPath();
    }

    void OnTunnelEvent() => Dispatcher.UIThread.Post(ShowTunnelLog);
    void OnTunnelLine(string _) => Dispatcher.UIThread.Post(ShowTunnelLog);

    void ShowTunnelLog()
    {
        if (_ctl == null) return;
        int keep = TunnelLog.CaretIndex;
        TunnelLog.Text = string.Join("\n", _ctl.Lines());
        if (TunnelFollow.IsChecked == true) ScrollTunnelLogToEnd();
        else TunnelLog.CaretIndex = Math.Min(keep, TunnelLog.Text.Length);
        if (!_ctl.Running && _ctl.Supervisor?.Failure is { } f) TunnelNote.Text = f;
        TunnelButtons();
    }

    void ScrollTunnelLogToEnd() => TunnelLog.CaretIndex = TunnelLog.Text?.Length ?? 0;

    void SetTunnelState(string text, string color)
    {
        TunnelState.Text = text;
        TunnelDot.Fill(color);
        TunnelState.Bind(TextBlock.ForegroundProperty, color == "Placeholder" ? "Text" : color);
    }

    void TunnelButtons()
    {
        bool on = _ctl is { Running: true };
        TunnelStartButton.IsEnabled = !on && _ctl?.State != HelperState.Starting;
        TunnelStopButton.IsEnabled = on;
        TunnelInstallButton.IsEnabled = !on;
        if (on) SetTunnelState("Running: helper ✓ tunnel ✓ (" + _ctl!.Com + ")", "Green");
        else if (_ctl?.State == HelperState.Starting) SetTunnelState("Starting: the helper, then the tunnel…", "Placeholder");
        else if (_ctl?.State == HelperState.Busy) SetTunnelState($"Waiting: {_ctl.Com} is in use by another program", "Warn");
        else if (_ctl?.Supervisor?.Failure is { } f) SetTunnelState("Stopped: " + f, "Warn");
        else if (_ctl?.State == HelperState.Failed && _ctl.Reason != null) SetTunnelState(_d.Tunnel?.ExplainPort != null ? "Stopped: " + _ctl.Reason.Split('\n')[0] : "Stopped: " + _ctl.Com + " is not on this PC", "Warn");
        else SetTunnelState("Stopped", "Placeholder");
    }
}
