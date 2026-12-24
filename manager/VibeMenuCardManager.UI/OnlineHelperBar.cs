// Aether Card Manager, GPL-3.0-or-later.
// The top bar's "Online helper" pill and its gear popup, on every screen next to Save changes. On Windows the pill
// drives Aether's own NetLink tunnel through the one OnlineHelperController (the same one Set up Aether Online >
// Manage uses): one click starts or stops the helper and the tunnel together; a COM port another program holds is
// refused ("COM3 busy"), never taken. The gear holds the COM port (remembered), "Start when the Card Manager opens"
// (off by default), Show log, Check for updates, Repair and Uninstall (both confirmed), and both parts' status.
// Changing the port while running asks first. On a Mac or Linux PC it shows the installed helper's status only (no
// COM port or tunnel there); clicking it opens Manage.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed class OnlineHelperBarDeps
{
    /// <summary>Windows: the tunnel's one controller; null on a Mac or Linux PC.</summary>
    public OnlineHelperController? Controller { get; init; }
    public LocalOs Os { get; init; } = LocalSetup.ThisOs;
    public required UiSettings Settings { get; init; }
    public Action<UiSettings>? SaveSettings { get; init; }
    /// <summary>Opens Set up Aether Online (the wizard, or Manage when installed).</summary>
    public required Func<Task> OpenSetup { get; init; }
    /// <summary>(title, text) -> yes.</summary>
    public required Func<string, string, Task<bool>> Ask { get; init; }
    /// <summary>Check for updates: the helper's update, and eaudunord's latest tunnel.</summary>
    public Func<Task>? Update { get; init; }
    /// <summary>Repair / Reinstall (asked first by the bar).</summary>
    public Func<Task>? Repair { get; init; }
    /// <summary>Uninstall (asked first by the bar).</summary>
    public Func<Task>? Uninstall { get; init; }
    /// <summary>Mac/Linux: the installed helper's status (null: not set up).</summary>
    public Func<Task<SetupStatus?>>? HelperStatus { get; init; }
    public Func<string, Task>? CopyText { get; init; }
    public Func<string, Task<string?>>? SaveAs { get; init; }
    /// <summary>Shows a window (the log); default Show().</summary>
    public Func<Window, Task>? ShowWindow { get; init; }
}

public sealed class OnlineHelperBar : StackPanel
{
    readonly OnlineHelperBarDeps _d;
    OnlineHelperController? _ctl;
    SetupStatus? _remote;
    bool _settingPort;

    public readonly Button Pill = new() { Padding = new Thickness(10, 5), CornerRadius = new CornerRadius(14) };
    public readonly StatusDot PillDot = new();
    public readonly TextBlock PillText = new() { VerticalAlignment = VerticalAlignment.Center };
    public readonly Button Gear = new() { Content = "⚙", Padding = new Thickness(8, 5), CornerRadius = new CornerRadius(14) };
    /// <summary>The dot's colour key (Placeholder, Gold, Green, Warn).</summary>
    public string PillColor { get; private set; } = "Placeholder";

    // the gear popup
    public readonly StackPanel Popup = new() { Spacing = 10, Width = 300, Margin = new Thickness(4) };
    public readonly ComboBox PortCombo = new() { MinWidth = 140 };
    public readonly Button RefreshPortsButton = new() { Content = "↻" };
    public readonly StackPanel PortRow = new() { Orientation = Orientation.Horizontal, Spacing = 8 };
    public readonly CheckBox AutoStartCheck = new() { Content = "Start when the Card Manager opens" };
    public readonly Button ShowLogButton = new() { Content = "Show log" };
    public readonly Button UpdateButton = new() { Content = "Check for updates" };
    public readonly Button RepairButton = new() { Content = "Repair / Reinstall…" };
    public readonly Button UninstallButton = new() { Content = "Uninstall…" };
    public readonly TextBlock PartsStatus = new() { TextWrapping = TextWrapping.Wrap, FontSize = 12 };

    public OnlineHelperController? Controller => _ctl;

    public OnlineHelperBar(OnlineHelperBarDeps deps)
    {
        _d = deps;
        Orientation = Orientation.Horizontal;
        Spacing = 4;
        VerticalAlignment = VerticalAlignment.Center;
        Pill.Content = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children = { PillDot, PillText } };
        Pill.Click += async (_, _) => await ClickPill();
        ToolTip.SetTip(Gear, "Online helper settings");
        Children.Add(Pill);
        Children.Add(Gear);

        PortRow.Children.Add(new TextBlock { Text = deps.Os == LocalOs.Windows ? "Modem's COM port" : "Modem's port", VerticalAlignment = VerticalAlignment.Center, FontSize = 12 });
        PortRow.Children.Add(PortCombo);
        PortRow.Children.Add(RefreshPortsButton);
        ToolTip.SetTip(RefreshPortsButton, "Look for serial ports again");
        RefreshPortsButton.Click += (_, _) => FillPorts();
        PortCombo.SelectionChanged += (_, _) =>
        {
            if (_settingPort || PortCombo.SelectedItem is not string com) return;
            _ = ChoosePortAsync(com);
        };
        AutoStartCheck.IsChecked = deps.Settings.OnlineAutoStart;
        AutoStartCheck.IsCheckedChanged += (_, _) => { _d.Settings.OnlineAutoStart = AutoStartCheck.IsChecked == true; Save(); };
        ShowLogButton.Click += async (_, _) => await ShowLog();
        UpdateButton.Click += async (_, _) => await CheckForUpdates();
        RepairButton.Click += async (_, _) => await RepairAsync();
        UninstallButton.Click += async (_, _) => await UninstallAsync();
        var actions = new WrapPanel { Children = { ShowLogButton, UpdateButton, RepairButton, UninstallButton } };
        foreach (Control c in actions.Children) c.Margin = new Thickness(0, 0, 6, 6);
        Popup.Children.Add(new TextBlock { Text = "Aether Online helper", FontWeight = FontWeight.SemiBold });
        Popup.Children.Add(PartsStatus);
        Popup.Children.Add(PortRow);
        Popup.Children.Add(AutoStartCheck);
        Popup.Children.Add(actions);
        Gear.Flyout = new Flyout { Content = Popup, Placement = PlacementMode.BottomEdgeAlignedRight };
        Gear.Click += async (_, _) => { FillPorts(); await RefreshAsync(); };

        Use(deps.Controller);
    }

    /// <summary>Points the bar at a controller (the main window's one; tests swap in their own).</summary>
    public void Use(OnlineHelperController? ctl)
    {
        if (_ctl != null) _ctl.Changed -= OnChanged;
        _ctl = ctl;
        if (_ctl != null) _ctl.Changed += OnChanged;
        PortRow.IsVisible = _ctl != null;
        AutoStartCheck.IsVisible = _ctl != null && !_ctl.Deps.StartsAtLogin;      // a log-in item starts by itself
        FillPorts();
        Render();
    }

    void OnChanged() => Dispatcher.UIThread.Post(Render);

    /// <summary>After each Render (the helper's state changed): the main window's setup badge follows it.</summary>
    public event Action? Rendered;

    void Save() => (_d.SaveSettings ?? (s => s.Save()))(_d.Settings);

    void FillPorts()
    {
        if (_ctl == null) return;
        var keep = (_ctl.Running ? _ctl.Com : null) ?? PortCombo.SelectedItem as string ?? _d.Settings.OnlineTunnelCom;
        var ports = _ctl.Ports();
        _settingPort = true;
        try
        {
            PortCombo.ItemsSource = ports;
            PortCombo.SelectedItem = ports.FirstOrDefault(p => string.Equals(p, keep, StringComparison.OrdinalIgnoreCase)) ?? ports.FirstOrDefault();
        }
        finally { _settingPort = false; }
    }

    /// <summary>Paints the pill and the status line from the current state.</summary>
    public void Render()
    {
        string text, color, tip;
        if (_ctl != null)
        {
            (text, color, tip) = _ctl.State switch
            {
                HelperState.NotSetUp => ("Set up Aether Online", "Placeholder", "Install Aether Online on this PC"),
                HelperState.Starting => ("Online helper: Starting…", "Gold", "Starting the helper, then the tunnel"),
                HelperState.Running when _ctl.Com is not { Length: > 0 } => ("Online helper: Running · no modem port", "Gold", "Choose the modem's port under ⚙"),
                HelperState.Running => ("Online helper: Running · " + _ctl.Com, "Green", "Click to stop the helper and the tunnel"),
                HelperState.Busy => ("Online helper: " + _ctl.Com + " busy", "Warn", _ctl.Reason ?? ""),
                HelperState.Failed => ("Online helper: Stopped", "Warn", _ctl.Reason ?? "It stopped: see Show log"),
                _ => ("Online helper: Stopped", "Placeholder", "Click to start the helper and the tunnel"),
            };
            Pill.IsEnabled = _ctl.State != HelperState.Starting;
            PartsStatus.Text = _ctl.PartsText + (_ctl.Reason is { } why && !_ctl.Running ? "\n" + why : "");
        }
        else
        {
            (text, color, tip) = _remote switch
            {
                null => ("Set up Aether Online", "Placeholder", "Install Aether Online on this computer"),
                { Running: true } => ("Online helper: Running", "Green", "The helper service is running"),
                _ => ("Online helper: Stopped", "Placeholder", "The helper service is installed but not running: see Manage"),
            };
            Pill.IsEnabled = true;
            PartsStatus.Text = _remote is { Running: true } ? "helper ✓" : _remote == null ? "not set up" : "helper —";
        }
        PillText.Text = text;
        PillColor = color;
        Rendered?.Invoke();
        PillDot.Fill(color);
        ToolTip.SetTip(Pill, tip);
    }

    /// <summary>Mac/Linux: re-reads the installed helper's status. Windows: re-reads whether the tunnel is installed.</summary>
    public async Task RefreshAsync()
    {
        if (_ctl != null) { _ctl.Refresh(); Render(); return; }
        if (_d.HelperStatus != null)
        {
            try { var st = await _d.HelperStatus(); _remote = st is { Installed: true } ? st : null; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException) { _remote = null; }
        }
        Render();
    }

    /// <summary>The pill's click: set up when nothing is installed, else start or stop both (Windows) or open Manage.</summary>
    public async Task ClickPill()
    {
        if (_ctl == null || _ctl.State == HelperState.NotSetUp) { await _d.OpenSetup(); await RefreshAsync(); return; }
        if (_ctl.Running) { await _ctl.StopAsync(); Render(); return; }
        if (PortCombo.SelectedItem is not string com)
        {
            FillPorts();
            if (PortCombo.SelectedItem is not string again) { ToolTip.SetTip(Pill, "No serial port found: plug in the modem, then choose its port under ⚙."); return; }
            com = again;
        }
        await _ctl.StartAsync(com);
        Render();
    }

    /// <summary>The COM port chosen. While running it asks first and never switches silently; declined puts the
    /// running port back.</summary>
    public async Task ChoosePortAsync(string com)
    {
        if (_ctl == null) return;
        _settingPort = true;
        try { PortCombo.SelectedItem = com; }
        finally { _settingPort = false; }
        if (_ctl.Running && !string.Equals(_ctl.Com, com, StringComparison.OrdinalIgnoreCase))
        {
            if (!await _d.Ask($"Restart the tunnel on {com}?", $"The helper and the tunnel are running on {_ctl.Com}. They will stop, then start again on {com}."))
            {
                _settingPort = true;
                try { PortCombo.SelectedItem = _ctl.Com; }
                finally { _settingPort = false; }
                return;
            }
            await _ctl.RestartOnAsync(com);
            Render();
            return;
        }
        _d.Settings.OnlineTunnelCom = com;
        Save();
    }

    /// <summary>The main window opened: starts both when "Start when the Card Manager opens" is ticked (a busy port
    /// just shows on the pill; no dialog at start-up).</summary>
    public async Task OnOpenedAsync()
    {
        await RefreshAsync();
        if (_ctl != null && await _ctl.AdoptAsync()) { FillPorts(); Render(); return; }
        if (_ctl == null || _ctl.Deps.StartsAtLogin || !_d.Settings.OnlineAutoStart || !_ctl.Installed || _ctl.Running) return;
        FillPorts();
        var remembered = _ctl.Ports().FirstOrDefault(p => string.Equals(p, _d.Settings.OnlineTunnelCom, StringComparison.OrdinalIgnoreCase));
        if (remembered != null) { _settingPort = true; try { PortCombo.SelectedItem = remembered; } finally { _settingPort = false; } }
        if (PortCombo.SelectedItem is string com) await _ctl.StartAsync(com);
        Render();
    }

    HelperLogWindow? _log;

    /// <summary>Show log: the live log of both parts in its own small window, with Copy and Save.</summary>
    public async Task ShowLog()
    {
        if (_log is { IsVisible: true }) { _log.Activate(); return; }
        _log = new HelperLogWindow(_ctl, _d.CopyText, _d.SaveAs);
        if (_d.ShowWindow != null) await _d.ShowWindow(_log);
        else _log.Show();
    }

    public async Task CheckForUpdates()
    {
        if (_d.Update != null) await _d.Update();
        await RefreshAsync();
    }

    public async Task RepairAsync()
    {
        if (_d.Repair == null) return;
        if (!await _d.Ask("Repair Aether Online?", "This installs the helper again" + (_ctl != null ? " and downloads eaudunord's latest NetLink tunnel into Aether's own folder" : "") + ". Your own settings and any tunnel of your own are not touched.")) return;
        await _d.Repair();
        await RefreshAsync();
    }

    public async Task UninstallAsync()
    {
        if (_d.Uninstall == null) return;
        if (!await _d.Ask("Uninstall Aether Online?", "This stops and removes the helper" + (_ctl != null ? " and Aether's own NetLink tunnel folder" : "") + ". Anything that is not Aether's is left as it is.")) return;
        await _d.Uninstall();
        await RefreshAsync();
    }
}

/// <summary>The helper's and the tunnel's live log in a small window: monospace, follows new lines, Copy and Save.</summary>
public sealed class HelperLogWindow : Window
{
    readonly OnlineHelperController? _ctl;
    readonly Func<string, Task>? _copy;
    readonly Func<string, Task<string?>>? _saveAs;
    public readonly TextBox LogBox = new()
    {
        IsReadOnly = true, AcceptsReturn = true, TextWrapping = TextWrapping.NoWrap, FontSize = 11.5,
        FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace"),
    };
    public readonly Button CopyButton = new() { Content = "Copy log" };
    public readonly Button SaveButton = new() { Content = "Save log…" };

    public HelperLogWindow(OnlineHelperController? ctl, Func<string, Task>? copy, Func<string, Task<string?>>? saveAs)
    {
        _ctl = ctl; _copy = copy; _saveAs = saveAs;
        Title = "Online helper log";
        Width = 760; Height = 420; MinWidth = 420; MinHeight = 240;
        AppTheme.ApplyToWindow(this);
        CopyButton.Click += async (_, _) => await Copy();
        SaveButton.Click += async (_, _) => await SaveLog();
        var bar = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(0, 0, 0, 8), Children = { CopyButton, SaveButton } };
        DockPanel.SetDock(bar, Dock.Top);
        Content = new DockPanel { Margin = new Thickness(12), Children = { bar, LogBox } };
        if (_ctl != null) _ctl.Line += OnLine;
        Closed += (_, _) => { if (_ctl != null) _ctl.Line -= OnLine; };
        Refresh();
    }

    void OnLine(string _) => Dispatcher.UIThread.Post(Refresh);

    void Refresh()
    {
        LogBox.Text = string.Join("\n", _ctl?.Lines() ?? []);
        LogBox.CaretIndex = LogBox.Text.Length;
    }

    string Text() => string.Join(Environment.NewLine, _ctl?.Lines() ?? []);

    public async Task Copy()
    {
        if (_copy != null) await _copy(Text());
        else if (Clipboard is { } c) await Avalonia.Input.Platform.ClipboardExtensions.SetTextAsync(c, Text());
    }

    public async Task<bool> SaveLog()
    {
        var name = "aether-online-helper-" + DateTime.Now.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture) + ".log";
        string? path = _saveAs != null ? await _saveAs(name)
            : (await StorageProvider.SaveFilePickerAsync(new FilePickerSaveOptions { Title = "Save the helper's log", SuggestedFileName = name, DefaultExtension = "log" }))?.TryGetLocalPath();
        if (string.IsNullOrWhiteSpace(path)) return false;
        try { await File.WriteAllTextAsync(path, Text() + Environment.NewLine); return true; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }
}
