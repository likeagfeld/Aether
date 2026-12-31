// Aether Card Manager, GPL-3.0-or-later.
// Set up Aether Online, steps 2 and 3: connecting, the installer's dry run, and the installation.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed partial class OnlineSetupWindow
{
    // step 2, Preview
    public readonly TextBlock PreviewTitle = new() { FontSize = 20, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock PreviewNote = new() { TextWrapping = TextWrapping.Wrap };
    public readonly StackPanel PlanList = new() { Spacing = 10 };
    readonly Border _planCard;
    public readonly Border TrustCard = new() { IsVisible = false };
    public readonly TextBlock Fingerprint = new() { FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace"), FontSize = 13, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock TrustText = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button TrustButton = new() { Content = "Trust this computer", Classes = { "primary" } };
    public readonly Border ProblemCard = new() { IsVisible = false };
    public readonly TextBlock ProblemTitle = new() { FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock ProblemText = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button InstallButton = new() { Content = "Install", Classes = { "primary" }, IsEnabled = false, IsVisible = false };
    readonly Expander _details = new() { Header = "What the installer printed", IsVisible = false, HorizontalAlignment = HorizontalAlignment.Stretch };
    readonly TextBox _raw = Mono();

    // step 3, Install
    public readonly TextBlock InstallTitle = new() { Text = "Installing", FontSize = 20, FontWeight = FontWeight.Bold };
    public readonly StackPanel StepList = new() { Spacing = 8 };
    public readonly Border ReadyCard = new() { IsVisible = false };
    public readonly Button PageLink = new() { IsVisible = false };
    public readonly Button GoTestButton = new() { Content = "Test connection", Classes = { "primary" } };
    readonly Dictionary<string, (TextBlock Icon, TextBlock Title, TextBlock Detail)> _stepRows = [];

    Control PreviewPage()
    {
        TrustCard.Child = Card(new StackPanel { Spacing = 10, Children =
        {
            new TextBlock { Text = "Is this the right computer?", FontSize = 15, FontWeight = FontWeight.Bold },
            TrustText,
            new Border { CornerRadius = new CornerRadius(6), Padding = new Thickness(10, 8), Child = Fingerprint, [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg") },
            Muted("To check it there: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub (or the ecdsa / rsa key).", 11.5),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { TrustButton, new Button { Content = "Cancel" }.Also(b => b.Click += (_, _) => Show(Page.Where)) } },
        } }, accent: true);
        ProblemCard.Child = Card(new DockPanel { Children =
        {
            new TextBlock { Text = "!", FontSize = 18, FontWeight = FontWeight.Bold, Width = 26, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") }.Also(t => DockPanel.SetDock(t, Dock.Left)),
            new StackPanel { Spacing = 4, Children = { ProblemTitle, ProblemText } },
        } });
        _details.Content = _raw;
        var back = new Button { Content = "Back" };
        back.Click += (_, _) => Show(Page.Where);
        _planCard.IsVisible = false;
        return new StackPanel { Spacing = 16, Children =
        {
            PreviewTitle, PreviewNote, TrustCard, ProblemCard, _planCard, _details,
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { InstallButton, back } },
        } };
    }

    Control InstallPage()
    {
        PageLink.Content = new TextBlock { TextDecorations = TextDecorations.Underline, TextWrapping = TextWrapping.Wrap };
        ReadyCard.Child = Card(new StackPanel { Spacing = 12, Children =
        {
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children =
            {
                new TextBlock { Text = "✓", FontSize = 24, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Green") },
                new TextBlock { Text = "Aether Online is ready", FontSize = 19, FontWeight = FontWeight.Bold, VerticalAlignment = VerticalAlignment.Center },
            } },
            Muted("On the Saturn: Aether Online in the library. The companion page shows who is in your room and lets you swap discs from a phone or PC on your home network."),
            new WrapPanel { Children = { new TextBlock { Text = "Companion page:", FontWeight = FontWeight.SemiBold, Margin = new Thickness(0, 0, 8, 0) }, PageLink } },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { GoTestButton } },
        } }, accent: true);
        DetectPortButton.Click += (_, _) => DetectPort();
        ConfirmPortButton.Click += async (_, _) => await ConfirmPort();
        FirewallNote.Bind(TextBlock.ForegroundProperty, "Muted");
        PortStep.Child = Card(new StackPanel { Spacing = 10, Children =
        {
            new TextBlock { Text = "The modem's COM port", FontSize = 17, FontWeight = FontWeight.Bold },
            PortStepNote,
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { PortStepCombo, ConfirmPortButton, DetectPortButton } },
            FirewallNote,
        } }, accent: true);
        return new StackPanel { Spacing = 16, Children = { InstallTitle, Card(StepList), PortStep, ReadyCard } };
    }

    void Problem(string title, string text)
    {
        ProblemTitle.Text = title;
        ProblemText.Text = text;
        ProblemCard.IsVisible = true;
    }

    /// <summary>Goes on with the chosen computer: this one, or one over SSH.</summary>
    public async Task Start(bool manage)
    {
        WhereError.IsVisible = false;
        foreach (var e in _fieldErrors.Values) e.IsVisible = false;
        if (Selected == Platform.Windows && !IsHere(Selected)) return;
        _manageAfterConnect = manage;
        _target?.Dispose();
        _target = null; _remote = null; _plan = null; _connected = false;
        if (IsHere(Selected)) { await StartLocal(manage); return; }

        string host = (Address.Text ?? "").Trim(), user = (User.Text ?? "").Trim();
        if (host.Length == 0) { FieldProblem("address", Selected == Platform.DreamPi ? "Type the DreamPi's address (its IP, as your router lists it, or dreampi.local)." : "Type that computer's address (its IP, or its name on your network)."); return; }
        if (!int.TryParse(SshPort.Text, out int port) || port is < 1 or > 65535) { FieldProblem("port", "The SSH port is a number from 1 to 65535 (22 unless you changed it)."); return; }
        if (user.Length == 0) { FieldProblem("user", "Type the username you log in with" + (Selected == Platform.DreamPi ? " (pi, unless you changed it)." : ".")); return; }
        if (string.IsNullOrEmpty(Password.Text)) { FieldProblem("password", "Type the password. It is used for this session only and never saved."); return; }
        var secret = new Secret(Password.Text);
        Password.Text = "";
        if (_d.Settings is { } s)
        {
            s.OnlineSetupHost = host; s.OnlineSetupPort = port; s.OnlineSetupUser = user;
            SaveSettings(s);
        }
        _remote = _d.NewRemote(Selected switch { Platform.Mac => RemoteKind.Mac, Platform.Linux => RemoteKind.Linux, _ => RemoteKind.DreamPi });
        _remote.NetlinkDir = Selected == Platform.DreamPi ? null : RemoteNetlinkDir.Text;
        _target = _remote;
        PreviewTitle.Text = "Connecting to " + new SshTarget(host, port, user);
        PreviewNote.Text = "";
        _planCard.IsVisible = false; TrustCard.IsVisible = false; ProblemCard.IsVisible = false; _details.IsVisible = false;
        InstallButton.IsEnabled = InstallButton.IsVisible = false;
        Show(Page.Preview);
        SetBusy("Connecting…");
        ConnectOutcome o;
        try { o = await _remote.ConnectAsync(new SshTarget(host, port, user), secret); }
        finally { SetBusy(null); }
        await AfterConnect(o);
    }

    async Task StartLocal(bool manage)
    {
        if (OwnSetupHere)
        {
            _target = await _d.Tunnel!.NewSetup!();
            _ownTarget = true;
            _connected = true;
            ShowTunnelCard();
            if (manage) { Show(Page.Manage); await RefreshStatus(); }
            else await Preview();
            return;
        }
        _ownTarget = false;
        var os = _d.ThisOs;
        string root = (InstallRoot.Text ?? "").Trim();
        if (!LocalOptions.RootChoosable(os)) root = LocalOptions.DefaultRoot(os);
        if (PythonFound is not { Ok: true } || PythonFound.Path != PythonPath.Text) await LookForPython();
        var sudo = os == LocalOs.Linux && !manage ? new Secret(SudoPassword.Text) : null;
        var o = new LocalOptions(os, root, PythonFound?.Path, OwnTunnelHere ? null : NetlinkDir.Text?.Trim(), sudo);
        var problems = o.Validate();
        if (manage) { problems.Remove("sudo"); problems.Remove("python"); }
        // a Python that cannot make a venv is refused before anything is installed
        if (!manage && OwnTunnelHere && !problems.ContainsKey("python") && o.Python != null && _d.Tunnel!.CheckVenv is { } venv
            && await venv(o.Python) is { } noVenv)
            problems["python"] = noVenv;
        if (problems.Count > 0)
        {
            sudo?.Dispose();
            _firstProblem = null;
            foreach (var (k, v) in problems) FieldProblem(k, v);
            _firstProblem?.BringIntoView();
            return;
        }
        SudoPassword.Text = "";
        if (_d.Settings is { } s)
        {
            s.OnlineSetupRoot = LocalOptions.RootChoosable(os) ? root : null; s.OnlineSetupPython = o.Python;
            if (!OwnTunnelHere) s.OnlineSetupNetlinkDir = o.NetlinkDir;
            SaveSettings(s);
        }
        _target = _d.NewLocal(o);
        _connected = true;
        ShowTunnelCard();
        if (manage) { Show(Page.Manage); await RefreshStatus(); }
        else await Preview();
    }

    async Task AfterConnect(ConnectOutcome o)
    {
        switch (o.Kind)
        {
            case ConnectKind.Connected:
                _connected = true;
                if (_manageAfterConnect) { Show(Page.Manage); await RefreshStatus(); }
                else await Preview();
                break;
            case ConnectKind.NeedsTrust:
                PreviewTitle.Text = "Confirm it is the right computer";
                PreviewNote.Text = "Nothing has been sent to it yet, not even the password.";
                TrustText.Text = o.Message;
                Fingerprint.Text = o.Fingerprint;
                TrustCard.IsVisible = true;
                Show(Page.Preview);
                TrustButton.Focus();
                break;
            case ConnectKind.KeyChanged:
                PreviewTitle.Text = "Its identity changed";
                PreviewNote.Text = "";
                Problem("Not connected: the host key is not the one this PC trusted", o.Message + $"\n\nTrusted: {o.Known}\nNow:     {o.Fingerprint}");
                Show(Page.Preview);
                break;
            default:
                WhereProblem(o.Message + (o.Kind == ConnectKind.AuthFailed ? " Type the password again." : ""));
                break;
        }
    }

    public async Task Trust()
    {
        if (_remote is not { AwaitingTrust: true }) return;
        TrustCard.IsVisible = false;
        SetBusy("Connecting…");
        ConnectOutcome o;
        try { o = await _remote.TrustAsync(); }
        finally { SetBusy(null); }
        await AfterConnect(o);
    }

    public async Task Preview()
    {
        if (_target == null) return;
        bool remote = _target is DreamPiSetup;
        PreviewTitle.Text = "Here is what will happen on " + _target.Name;
        PreviewNote.Text = remote ? "Nothing has been changed yet: the installer was copied to ~/aether-kit there and only looked."
                                  : "Nothing has been changed yet: the installer only looked.";
        TrustCard.IsVisible = false; ProblemCard.IsVisible = false;
        InstallButton.IsEnabled = InstallButton.IsVisible = false;
        PlanList.Children.Clear();
        Show(Page.Preview);
        SetBusy("Looking at " + _target.Name + "…");
        try { _plan = await _target.PreviewAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { _plan = new SetupPlan { Refused = "The connection failed: " + e.Message }; }
        finally { SetBusy(null); }
        PlanList.Children.Add(Caps("WHAT THE INSTALLER WILL DO"));
        foreach (var step in _plan.Steps)
            PlanList.Children.Add(new DockPanel { Children =
            {
                new Border { Width = 7, Height = 7, CornerRadius = new CornerRadius(4), Margin = new Thickness(2, 7, 12, 0), VerticalAlignment = VerticalAlignment.Top,
                             [!Border.BackgroundProperty] = AppTheme.Dyn("Acc2") }.Also(t => DockPanel.SetDock(t, Dock.Left)),
                new TextBlock { Text = step, TextWrapping = TextWrapping.Wrap },
            } });
        _planCard.IsVisible = _plan.Steps.Count > 0;
        _raw.Text = _plan.Raw;
        _details.IsVisible = _plan.Raw.Length > 0;
        if (_plan.Refused != null)
        {
            Problem("Nothing will be installed", _plan.Refused);
            PreviewNote.Text = remote ? "Nothing was changed. Only the installer was copied to ~/aether-kit." : "Nothing was changed.";
        }
        InstallButton.IsEnabled = InstallButton.IsVisible = _plan.Refused == null;
        if (InstallButton.IsVisible) InstallButton.Focus();
    }

    void StepUpdate(SetupStep s)
    {
        if (!_stepRows.TryGetValue(s.Id, out var row))
        {
            row = (new TextBlock { Width = 24, FontWeight = FontWeight.Bold, FontSize = 15 }, new TextBlock { FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap },
                   new TextBlock { TextWrapping = TextWrapping.Wrap, FontSize = 12, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
            _stepRows[s.Id] = row;
            StepList.Children.Add(new DockPanel { Children = { row.Icon.Also(i => DockPanel.SetDock(i, Dock.Left)), new StackPanel { Spacing = 1, Children = { row.Title, row.Detail } } } });
        }
        row.Title.Text = s.Title;
        row.Detail.Text = s.Detail;
        row.Detail.IsVisible = s.Detail.Length > 0;
        (row.Icon.Text, string color) = s.State switch
        {
            StepState.Done => ("✓", "Green"),
            StepState.Failed => ("!", "Warn"),
            StepState.Running => ("›", "Acc2"),
            StepState.Skipped => ("–", "Muted"),
            _ => ("·", "Muted"),
        };
        row.Icon.Bind(TextBlock.ForegroundProperty, color);
        row.Title.Opacity = s.State == StepState.Waiting ? 0.6 : 1;
    }

    sealed class Now<T>(Action<T> f) : IProgress<T> { public void Report(T v) => f(v); }

    async Task<bool> RunSteps(Func<IProgress<SetupStep>, Task<bool>> run, string busy, string title)
    {
        StepList.Children.Clear();
        _stepRows.Clear();
        ReadyCard.IsVisible = false;
        PortStep.IsVisible = false;
        GoTestButton.IsEnabled = true;
        InstallTitle.Text = title;
        Show(Page.Install);
        SetBusy(busy);
        bool ok;
        try { ok = await run(new Now<SetupStep>(StepUpdate)); }
        catch (Exception e) when (e is not OutOfMemoryException)
        {
            StepUpdate(new SetupStep("error", "The connection failed", StepState.Failed, e.Message));
            ok = false;
        }
        finally { SetBusy(null); }
        if (ok)
        {
            ReadyCard.IsVisible = true;
            PageLink.IsVisible = _target?.PageUrl != null;
            if (PageLink.Content is TextBlock t) t.Text = _target?.PageUrl ?? "";
            GoTestButton.Focus();
        }
        SetState(ok ? "ready" : "attention");
        return ok;
    }

    /// <summary>The port the helper that this window installs is running on, or null.</summary>
    string? RunningHere => _ownTarget && _d.Tunnel?.RunningPort == null && _ctl is { Running: true } c ? c.Com : null;

    /// <summary>An install stops the helper to replace its files: one that was running is started again.</summary>
    async Task StartAgain(string? com)
    {
        if (com != null && _ctl is { } ctl) await StartOn(ctl, com);
    }

    public async Task<bool> Install()
    {
        if (_target == null || _plan is not { Refused: null }) return false;
        var com = RunningHere;
        bool ok = await RunSteps(p => _target.InstallAsync(p), "Installing on " + _target.Name + "…", "Installing on " + _target.Name);
        if (_ownTarget)
        {
            _ctl?.Refresh();
            if (ok) ShowPortStep();                                 // looks for the modem while nothing holds its port
            await StartAgain(com);
            return ok;
        }
        // the installer that uses the player's Python leaves the tunnel out: install it now
        if (ok && TunnelCard.IsVisible) ok = await InstallTunnel();
        return ok;
    }
}
