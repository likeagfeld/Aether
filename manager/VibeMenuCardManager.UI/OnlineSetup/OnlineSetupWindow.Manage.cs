// Aether Card Manager, GPL-3.0-or-later.
// Set up Aether Online, step 4 and Manage: the tests, the helper's state, its update, log and removal, and the modem's port.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed partial class OnlineSetupWindow
{
    // step 4, Test
    public readonly Button TestButton = new() { Content = "Run the test", Classes = { "primary" } };
    public readonly StackPanel TestList = new() { Spacing = 10 };
    public readonly Border TestSummary = new() { IsVisible = false };
    public readonly TextBlock TestSummaryTitle = new() { FontSize = 16, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    readonly TextBlock _testSummaryIcon = new() { FontSize = 22, FontWeight = FontWeight.Bold, Width = 30, VerticalAlignment = VerticalAlignment.Center };
    public List<SetupCheck> LastChecks { get; private set; } = [];

    // Manage
    public readonly TextBlock ManageTitle = new() { FontSize = 20, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock HelperValue = new() { TextWrapping = TextWrapping.Wrap }, VersionValue = new(), RoomValue = new() { TextWrapping = TextWrapping.Wrap },
                              RoutesValue = new() { TextWrapping = TextWrapping.Wrap }, UpdateValue = new() { TextWrapping = TextWrapping.Wrap }, SourceValue = new() { TextWrapping = TextWrapping.Wrap };
    public readonly StatusDot HelperDot = new();
    public readonly ToggleSwitch UpdateToggle = new() { IsChecked = true, IsEnabled = false, OnContent = "", OffContent = "" };
    public readonly TextBlock UpdateTitle = new() { Text = "Updated from Aether automatically", FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock UpdateNote = new() { TextWrapping = TextWrapping.Wrap, FontSize = 12 };
    public readonly Button ManageTestButton = new() { Content = "Test connection", Classes = { "primary" } };
    public readonly Button RefreshButton = new() { Content = "Refresh" };
    public readonly Button UpdateButton = new() { Content = "Update helper" };
    public readonly Button LogButton = new() { Content = "View recent log" };
    public readonly Button UninstallButton = new() { Content = "Uninstall…" };
    public readonly TextBox LogText = Mono();
    public readonly TextBlock ManageNote = new() { TextWrapping = TextWrapping.Wrap, IsVisible = false };

    // the modem's COM port, confirmed after an install and before Test
    public readonly Border PortStep = new() { IsVisible = false };
    public readonly ComboBox PortStepCombo = new() { MinWidth = 140 };
    public readonly TextBlock PortStepNote = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button ConfirmPortButton = new() { Content = "Use this port", Classes = { "primary" } };
    public readonly Button DetectPortButton = new() { Content = "Look again" };

    /// <summary>When the helper takes an update; must say what online/service/aether_service.py does.</summary>
    public static string UpdateText(string source) => source switch
    {
        "r11" => "This helper takes its updates from another source, not from Aether. It checks every 15 minutes and updates only between games.",
        "aether" => "This helper takes its updates from an earlier Aether release, not the current one. It checks every 15 minutes and updates only between games.",
        _ => "The helper updates itself: it checks every 15 minutes and switches to a new version only between games, never during a call or a game.",
    };

    /// <summary>Where the helper takes its updates from, in words.</summary>
    public static string SourceText(string source) => source switch
    {
        "r11" => "Another source (set by hand)",
        "aether" => "An earlier Aether release (set by hand)",
        _ => "Aether",
    };

    Control TestPage()
    {
        TestSummary.Child = Card(new DockPanel { Children = { _testSummaryIcon.Also(t => DockPanel.SetDock(t, Dock.Left)), TestSummaryTitle } });
        return new StackPanel { Spacing = 16, Children =
        {
            new TextBlock { Text = "Test connection", FontSize = 20, FontWeight = FontWeight.Bold },
            Muted("Checks the helper is running, the dial code is in place, the companion page answers and the matchmaker can be reached. Nothing is changed.", 13),
            TestButton, TestSummary, TestList,
        } };
    }

    Control ManagePage()
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("160,*"), RowDefinitions = new RowDefinitions("Auto,Auto,Auto,Auto,Auto,Auto"), RowSpacing = 10 };
        void Row(int r, string label, Control value)
        {
            var l = new TextBlock { Text = label, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
            Grid.SetRow(l, r); Grid.SetRow(value, r); Grid.SetColumn(value, 1);
            grid.Children.Add(l); grid.Children.Add(value);
        }
        Row(0, "Helper", new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { HelperDot, HelperValue } });
        Row(1, "Version", VersionValue);
        Row(2, "Room", RoomValue);
        Row(3, "Dial codes", RoutesValue);
        Row(4, "Last update check", UpdateValue);
        Row(5, "Updates from", SourceValue);
        var r11 = Card(new DockPanel { Children =
        {
            UpdateToggle.Also(t => DockPanel.SetDock(t, Dock.Right)),
            new StackPanel { Spacing = 2, Children =
            {
                UpdateTitle,
                UpdateNote.Also(n => n.Bind(TextBlock.ForegroundProperty, "Muted")),
            } },
        } });
        UpdateNote.Text = UpdateText(SetupStatus.DefaultSource);
        ToolTip.SetTip(UpdateToggle, "The helper keeps itself up to date");
        var actions = new WrapPanel { Children = { ManageTestButton, RefreshButton, UpdateButton, LogButton, UninstallButton } };
        foreach (Control c in actions.Children) c.Margin = new Thickness(0, 0, 10, 8);
        TunnelStartButton.Padding = TunnelStopButton.Padding = new Thickness(18, 9);
        TunnelStartButton.FontWeight = FontWeight.Bold;
        TunnelNote.Bind(TextBlock.ForegroundProperty, "Muted");
        TunnelDot.Fill("Placeholder");
        var tunnelButtons = new WrapPanel { Children = { TunnelPorts, TunnelStartButton, TunnelStopButton, TunnelInstallButton } };
        foreach (Control c in tunnelButtons.Children) c.Margin = new Thickness(0, 0, 10, 8);
        var logBar = new WrapPanel { Children = { TunnelFollow, TunnelCopyButton, TunnelSaveButton } };
        foreach (Control c in logBar.Children) c.Margin = new Thickness(0, 0, 10, 0);
        TunnelLog.MinHeight = 160;
        TunnelLog.PlaceholderText = "The tunnel's log appears here when it runs.";
        TunnelCard = Card(new StackPanel { Spacing = 10, Children =
        {
            new TextBlock { Text = "NetLink tunnel (Aether's own copy)", FontWeight = FontWeight.SemiBold },
            Muted("eaudunord's netlink.py in its own folder, " + (_d.Tunnel?.Root ?? "") + ". A NetLink tunnel of your own is never changed or stopped: close it before Start.", 12),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { TunnelDot, TunnelState } },
            tunnelButtons, TunnelNote, logBar, TunnelLog,
        } });
        TunnelCard.IsVisible = false;
        return new StackPanel { Spacing = 16, Children = { ManageTitle, Card(grid), r11, TunnelCard, actions, ManageNote, LogText } };
    }

    public async Task GoTest()
    {
        Show(Page.Test);
        await Test();
    }

    public async Task Test()
    {
        if (_target == null) return;
        TestList.Children.Clear();
        TestSummary.IsVisible = false;
        SetBusy("Testing…");
        List<SetupCheck> checks;
        try { checks = await _target.TestAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { checks = [new SetupCheck("Connection", false, e.Message, "Check the computer is on and reachable, then try again.")]; }
        finally { SetBusy(null); }
        LastChecks = checks;
        foreach (var c in checks)
        {
            var text = new StackPanel { Spacing = 3, Children =
            {
                new TextBlock { Text = c.Title, FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap },
                new TextBlock { Text = c.Detail, FontSize = 12, TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            } };
            if (!c.Ok && c.Hint.Length > 0)
                text.Children.Add(new TextBlock { TextWrapping = TextWrapping.Wrap, FontSize = 12.5, Margin = new Thickness(0, 4, 0, 0),
                                                  Inlines = [new Avalonia.Controls.Documents.Run("How to fix it: ") { FontWeight = FontWeight.SemiBold }, new Avalonia.Controls.Documents.Run(c.Hint)] });
            var icon = new Border
            {
                Width = 28, Height = 28, CornerRadius = new CornerRadius(14), Margin = new Thickness(0, 0, 12, 0), VerticalAlignment = VerticalAlignment.Top,
                [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"),
                Child = new TextBlock { Text = c.Ok ? "✓" : "!", FontWeight = FontWeight.Bold, FontSize = 14, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
                                        [!TextBlock.ForegroundProperty] = AppTheme.Dyn(c.Ok ? "Green" : "Warn") },
            };
            var card = Card(new DockPanel { Children = { icon.Also(i => DockPanel.SetDock(i, Dock.Left)), text } });
            if (!c.Ok) card.Bind(Border.BorderBrushProperty, "Warn");
            TestList.Children.Add(card);
        }
        int bad = checks.Count(c => !c.Ok);
        TestSummaryTitle.Text = bad == 0 ? "All good: your Saturn can go online" : bad == 1 ? "One thing needs attention" : $"{bad} things need attention";
        _testSummaryIcon.Text = bad == 0 ? "✓" : "!";
        _testSummaryIcon.Bind(TextBlock.ForegroundProperty, bad == 0 ? "Green" : "Warn");
        TestSummary.IsVisible = true;
        TestButton.Content = "Run the test again";
        SetState(bad == 0 ? "ready" : "attention");
    }

    public async Task RefreshStatus()
    {
        if (_target == null) { ManageTitle.Text = "Connect first"; ManageNote.Text = "Choose where the helper runs and click Manage."; ManageNote.IsVisible = true; return; }
        ManageTitle.Text = "Aether Online on " + _target.Name;
        SetBusy("Reading the status…");
        SetupStatus st;
        bool failed = false;
        try { st = await _target.StatusAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { st = new SetupStatus { Error = "The connection failed: " + e.Message }; failed = true; }
        finally { SetBusy(null); }
        HelperValue.Text = !st.Installed ? "Not installed" : st.Running ? (st.Shared ? "Running (the helper already on this DreamPi)" : "Running") : "Stopped";
        HelperDot.Fill(st.Running ? "Green" : "Warn");
        VersionValue.Text = st.HelperVersion is int v ? v.ToString(System.Globalization.CultureInfo.InvariantCulture) : "—";
        RoomValue.Text = st.Room is { } r ? (r == "-1" ? "The lobby everyone meets in" : r) : "—";
        RoutesValue.Text = st.Installed ? st.RoutesText : "—";
        UpdateValue.Text = st.UpdateChecked is { } t ? SetupStatus.Local(t) + (st.UpdateResult is { } res ? $" ({Plain(res)})" : "") : "Not yet";
        SourceValue.Text = SourceText(st.Source);
        UpdateToggle.IsChecked = st.Source == SetupStatus.DefaultSource;
        UpdateNote.Text = UpdateText(st.Source);
        ManageNote.Text = st.Error ?? "";
        ManageNote.IsVisible = st.Error != null;
        if (!failed) SetState(st.Badge);
    }

    void ShowPortStep()
    {
        PortStep.IsVisible = true;
        GoTestButton.IsEnabled = false;
        DetectPort();
    }

    /// <summary>Looks for the modem and picks its port; lists the ports when there is none.</summary>
    public void DetectPort()
    {
        if (_d.Tunnel is not { } t) return;
        var ports = t.Ports();
        PortStepCombo.ItemsSource = ports;
        var found = t.DetectModem?.Invoke();
        if (found != null)
        {
            PortStepCombo.SelectedItem = found;
            PortStepNote.Text = $"Found a modem on {found}. Check it is the NetLink's, then click Use this port.";
        }
        else
        {
            PortStepCombo.SelectedItem = ports.FirstOrDefault(p => string.Equals(p, _d.Settings?.OnlineTunnelCom, StringComparison.OrdinalIgnoreCase)) ?? ports.FirstOrDefault();
            PortStepNote.Text = ports.Count == 0
                ? "No serial port was found. Plug in the modem, then click Look again."
                : _d.ThisOs == LocalOs.Windows ? "No modem answered. Choose its port (Device Manager lists it under Ports), or plug it in and click Look again."
                                               : "Choose the modem's port, or plug it in and click Look again.";
        }
    }

    /// <summary>Keeps the chosen port, starts the helper on it and lets Test go on. On a Mac or Linux PC the log-in item
    /// runs it, and the window takes that over.</summary>
    public async Task ConfirmPort()
    {
        if (PortStepCombo.SelectedItem is not string com) { PortStepNote.Text = "Choose the modem's port first."; return; }
        if (_d.Settings is { } s) { s.OnlineTunnelCom = com; SaveSettings(s); }
        _d.Tunnel?.PortChosen?.Invoke(com);
        var ports = _d.Tunnel?.Ports() ?? [];
        TunnelPorts.ItemsSource = ports;
        TunnelPorts.SelectedItem = com;
        PortStepNote.Text = $"The tunnel will use {com}.";
        if (_ctl is { } ctl && !await StartOn(ctl, com)) { PortStepNote.Text = ctl.Reason ?? "The helper did not start."; return; }
        GoTestButton.IsEnabled = true;
        GoTestButton.Focus();
    }

    async Task<bool> StartOn(OnlineHelperController ctl, string com)
    {
        if (_d.Tunnel?.RunningPort != null) { await ctl.AdoptAsync(); return true; }
        ConfirmPortButton.IsEnabled = GoTestButton.IsEnabled = false;
        SetBusy("Starting the helper…");
        try { return ctl.Running && ctl.Com != com ? await ctl.RestartOnAsync(com) : await ctl.StartAsync(com); }
        finally { SetBusy(null); ConfirmPortButton.IsEnabled = true; }
    }

    static string Plain(string result) => result switch
    {
        "current" => "up to date",
        "swapped" => "updated",
        "busy" => "waiting for a game to end",
        "no manifest" => "could not reach GitHub",
        "refused before" => "a release that failed before was skipped",
        _ => result,
    };

    public async Task<bool> Update()
    {
        if (_target == null) return false;
        if (_target is DreamPiSetup remote)
        {
            if (_plan == null) _plan = await remote.PreviewAsync();
            if (_plan.Refused != null) { Problem("Nothing will be installed", _plan.Refused); Show(Page.Preview); return false; }
            return await RunSteps(p => remote.UpdateAsync(p), "Updating the helper on " + remote.Name + "…", "Updating the helper on " + remote.Name);
        }
        _plan ??= new SetupPlan();
        var com = RunningHere;
        bool ok = await RunSteps(p => _target.InstallAsync(p), "Updating the helper on " + _target.Name + "…", "Updating the helper on " + _target.Name);
        await StartAgain(com);
        return ok;
    }

    public async Task<bool> Uninstall()
    {
        if (_target == null) return false;
        if (!await _d.Ask("Uninstall Aether Online?", $"This removes the helper, its services and Aether's dial codes from {_target.Name} (the settings file is backed up first). Anything that is not Aether's is left as it is."))
            return false;
        SetBusy("Uninstalling…");
        (bool ok, string text) r;
        try
        {
            r = await _target.UninstallAsync();
            if (r.ok && TunnelCard.IsVisible && _d.Tunnel is { } t)
            {
                if (_ctl != null) await _ctl.UninstallAsync();
                else await OwnTunnel.UninstallAsync(null, t.Root);
                ShowTunnelLog();
                TunnelLog.Text = "";
            }
        }
        catch (Exception e) when (e is not OutOfMemoryException) { r = (false, e.Message); }
        finally { SetBusy(null); }
        LogText.Text = r.text;
        LogText.IsVisible = r.text.Length > 0;
        if (r.ok) await RefreshStatus();
        ManageNote.IsVisible = true;
        ManageNote.Text = r.ok ? "Aether Online was removed from " + _target.Name + "." : "Uninstall did not finish: " + r.text;
        if (r.ok) SetState(null);
        return r.ok;
    }

    public async Task ShowLog()
    {
        if (_target == null) return;
        SetBusy("Reading the log…");
        try { LogText.Text = await _target.LogAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { LogText.Text = e.Message; }
        finally { SetBusy(null); }
        LogText.IsVisible = true;
    }
}
