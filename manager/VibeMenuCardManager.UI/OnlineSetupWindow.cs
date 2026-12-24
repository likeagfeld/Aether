// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online": the helper on the user's DreamPi, Windows PC, Mac or Linux PC, in four steps and in the Make
// Aether Online discs window's own look (panes, cards, caps headers, one primary action at a time).
//   1 Where: four choice cards (DreamPi, Windows PC, Mac, Linux), the one matching this computer picked first.
//     DreamPi: address, SSH port, username, password. This computer's OS: online/service's installer here, with what it
//     lets you choose (the install folder, the Python, the NetLink tunnel folder), each checked with a clear message.
//     Another Mac or Linux PC: the same installer over SSH. Another Windows PC: the steps to run there (the installer
//     saved to a folder, a one-line command to copy).
//   2 Preview: connect (SSH: the host key's fingerprint confirmed the first time, remembered per host on this PC; a
//     changed key refused). The installer's dry run, in plain words. Nothing is installed yet.
//   3 Install: the installer, its steps ticked as they go; then "Aether Online is ready" and the companion page's link.
//   4 Test: the helper running, dial code 7926 in place (or the helper listening), the companion page answering, the
//     matchmaker reachable; each failure with what to do about it.
//   Manage: status, Test connection, Update helper, Uninstall, View recent log, and whether the helper follows R11's
//   switchboard (the service's default: checked every 15 minutes, swapped only between games).
// The setup's state (ready, needs attention, not set up) is kept in the UI settings for the main window's sidebar badge.
// Passwords are for this window only: never saved or logged, their bytes zeroed when the window closes
// (Core.Online.Setup.Secret); the boxes are emptied as soon as they are read.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Shapes;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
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

public sealed class OnlineSetupWindow : Window
{
    public enum Page { Where, Preview, Install, Test, Manage }
    public enum Platform { DreamPi, Windows, Mac, Linux }

    readonly OnlineSetupDeps _d;
    ISetupTarget? _target;
    DreamPiSetup? _remote;
    SetupPlan? _plan;
    bool _manageAfterConnect;
    bool _connected;
    bool _pythonLooked;

    // 1 Where: the platform cards
    readonly Dictionary<Platform, Button> _cards = [];
    public Platform Selected { get; private set; }
    public IReadOnlyDictionary<Platform, Button> PlatformCards => _cards;
    readonly UniformGrid _cardGrid = new() { Columns = 4 };
    public readonly TextBlock DetailTitle = new() { FontSize = 15, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock DetailText = new() { TextWrapping = TextWrapping.Wrap, FontSize = 12.5 };
    // SSH (DreamPi, and a Mac or Linux PC that is not this one)
    public readonly TextBox Address = new() { PlaceholderText = "192.168.1.50 or dreampi.local" };
    public readonly TextBox SshPort = new() { Text = "22" };
    public readonly TextBox User = new() { Text = "pi" };
    public readonly TextBox Password = new() { PasswordChar = '•', PlaceholderText = "its password" };
    public readonly TextBox RemoteNetlinkDir = new() { PlaceholderText = "optional: ~/netlink/tunnel" };
    readonly Control _remoteNetlinkField;
    readonly StackPanel _sshFields = new() { Spacing = 12 };
    // this computer
    public readonly TextBox InstallRoot = new();
    public readonly TextBox PythonPath = new() { PlaceholderText = "looking for Python…" };
    public readonly TextBlock PythonStatus = new() { TextWrapping = TextWrapping.Wrap, FontSize = 11.5 };
    public readonly Button PythonLink = new() { Content = "Get Python from python.org", IsVisible = false };
    public readonly TextBox NetlinkDir = new() { PlaceholderText = "optional: the folder holding netlink.py" };
    public readonly TextBox SudoPassword = new() { PasswordChar = '•', PlaceholderText = "your password, for sudo" };
    readonly Dictionary<string, TextBlock> _fieldErrors = [];
    readonly StackPanel _localFields = new() { Spacing = 12 };
    readonly Control _rootField, _sudoField;
    readonly TextBlock _macRoot = new() { TextWrapping = TextWrapping.Wrap, FontSize = 12 };
    // another Windows PC
    readonly StackPanel _windowsSteps = new() { Spacing = 12 };
    public readonly TextBox OneLiner = new() { IsReadOnly = true, TextWrapping = TextWrapping.Wrap };
    public readonly Button CopyButton = new() { Content = "Copy" };
    public readonly Button SaveKitButton = new() { Content = "Save the installer…" };
    public readonly TextBlock SavedKit = new() { TextWrapping = TextWrapping.Wrap, FontSize = 12, IsVisible = false };
    public readonly Button ConnectButton = new() { Content = "Continue", Classes = { "primary" } };
    public readonly Button ManageButton = new() { Content = "Manage an existing install" };
    public readonly TextBlock WhereError = new() { TextWrapping = TextWrapping.Wrap, IsVisible = false };
    readonly StackPanel _whereButtons;

    // 2 Preview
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

    // 3 Install
    public readonly TextBlock InstallTitle = new() { Text = "Installing", FontSize = 20, FontWeight = FontWeight.Bold };
    public readonly StackPanel StepList = new() { Spacing = 8 };
    public readonly Border ReadyCard = new() { IsVisible = false };
    public readonly Button PageLink = new() { IsVisible = false };
    public readonly Button GoTestButton = new() { Content = "Test connection", Classes = { "primary" } };
    readonly Dictionary<string, (TextBlock Icon, TextBlock Title, TextBlock Detail)> _stepRows = [];

    // 4 Test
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
    Control _netlinkField = null!;
    /// <summary>The old "your own netlink folder" choice: gone on Windows (Aether's own tunnel instead), kept elsewhere.</summary>
    public bool NetlinkFieldVisible => _netlinkField.IsVisible;
    bool OwnTunnelHere => _d.Tunnel != null;
    /// <summary>Windows with the own tunnel's one-folder setup: no Python, folder or netlink fields at all.</summary>
    bool OwnSetupHere => OwnTunnelHere && _d.Tunnel!.NewSetup != null;
    bool _ownTarget;
    Control _pythonField = null!;
    public bool PythonFieldVisible => _pythonField.IsVisible;
    public bool RootFieldVisible => _rootField.IsVisible;

    // after an own-tunnel install: the modem's COM port, found and confirmed, before Test
    public readonly Border PortStep = new() { IsVisible = false };
    public readonly ComboBox PortStepCombo = new() { MinWidth = 140 };
    public readonly TextBlock PortStepNote = new() { TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock FirewallNote = new()
    {
        TextWrapping = TextWrapping.Wrap,
        Text = "When the helper first starts, Windows Firewall may ask about Python. Allow it on private networks, so your Saturn's tunnel and the companion page can reach it.",
    };
    public readonly Button ConfirmPortButton = new() { Content = "Use this port", Classes = { "primary" } };
    public readonly Button DetectPortButton = new() { Content = "Look again" };

    public readonly TextBlock Busy = new() { VerticalAlignment = VerticalAlignment.Center, FontSize = 12, TextWrapping = TextWrapping.Wrap };
    readonly Dictionary<Page, Control> _pages = [];
    readonly Dictionary<Page, (Border Item, TextBlock Mark)> _rail = [];
    public Page Current { get; private set; } = Page.Where;

    public OnlineSetupWindow(OnlineSetupDeps deps)
    {
        _d = deps;
        Title = "Set up Aether Online";
        Width = 980; Height = 720; MinWidth = 800; MinHeight = 600;
        AppTheme.ApplyToWindow(this);
        var s = deps.Settings;
        if (s != null)
        {
            if (!string.IsNullOrWhiteSpace(s.OnlineSetupHost)) Address.Text = s.OnlineSetupHost;
            if (s.OnlineSetupPort is int p) SshPort.Text = p.ToString(System.Globalization.CultureInfo.InvariantCulture);
            if (!string.IsNullOrWhiteSpace(s.OnlineSetupUser)) User.Text = s.OnlineSetupUser;
            if (!string.IsNullOrWhiteSpace(s.OnlineSetupNetlinkDir)) NetlinkDir.Text = s.OnlineSetupNetlinkDir;
            if (!string.IsNullOrWhiteSpace(s.OnlineSetupPython)) PythonPath.Text = s.OnlineSetupPython;
        }
        InstallRoot.Text = s?.OnlineSetupRoot is { Length: > 0 } r ? r : LocalOptions.DefaultRoot(deps.ThisOs);
        _macRoot.Text = "The helper goes in " + System.IO.Path.Combine(LocalOptions.DefaultRoot(LocalOs.Mac), "aether-sbhelper") + " (a Mac's launch agent runs from your home folder).";
        _macRoot.Bind(TextBlock.ForegroundProperty, "Muted");

        foreach (var b in new[] { ConnectButton, InstallButton, TrustButton, GoTestButton, TestButton, ManageTestButton }) { b.Padding = new Thickness(18, 9); b.FontWeight = FontWeight.Bold; }
        ConnectButton.Click += async (_, _) => await Start(manage: false);
        ManageButton.Click += async (_, _) => await Start(manage: true);
        TrustButton.Click += async (_, _) => await Trust();
        InstallButton.Click += async (_, _) => await Install();
        GoTestButton.Click += async (_, _) => await GoTest();
        ManageTestButton.Click += async (_, _) => await GoTest();
        TunnelInstallButton.Click += async (_, _) => await InstallTunnel();
        TunnelStartButton.Click += async (_, _) => await StartTunnel();
        TunnelStopButton.Click += async (_, _) => await StopTunnel();
        TunnelCopyButton.Click += async (_, _) => await CopyTunnelLog();
        TunnelSaveButton.Click += async (_, _) => await SaveTunnelLog();
        TunnelLog.AddHandler(PointerWheelChangedEvent, (_, e) => { if (e.Delta.Y > 0) TunnelFollow.IsChecked = false; }, Avalonia.Interactivity.RoutingStrategies.Tunnel | Avalonia.Interactivity.RoutingStrategies.Bubble, handledEventsToo: true);
        TunnelFollow.IsCheckedChanged += (_, _) => { if (TunnelFollow.IsChecked == true) ScrollTunnelLogToEnd(); };
        bool tunStartsAtLogin = deps.Tunnel is { StartsAtLogin: true };
        if (deps.Tunnel is { } tun)
        {
            _ownCtl = tun.Shared == null;
            _ctl = tun.Shared ?? new OnlineHelperController(tun, deps.Settings, SaveSettings);
            _ctl.Changed += OnTunnelEvent;
            _ctl.Line += OnTunnelLine;
        }
        Closed += (_, _) =>
        {
            if (_ctl == null) return;
            _ctl.Changed -= OnTunnelEvent;
            _ctl.Line -= OnTunnelLine;
            if (_ownCtl && !tunStartsAtLogin) _ = _ctl.StopAsync();                  // a shared one keeps running, and so does a log-in item
        };
        TestButton.Click += async (_, _) => await Test();
        PageLink.Click += (_, _) => { if (_target?.PageUrl is { } u) Open(u); };
        PythonLink.Click += (_, _) => Open(PythonFinder.DownloadUrl);
        RefreshButton.Click += async (_, _) => await RefreshStatus();
        UpdateButton.Click += async (_, _) => await Update();
        LogButton.Click += async (_, _) => await ShowLog();
        UninstallButton.Click += async (_, _) => await Uninstall();
        CopyButton.Click += async (_, _) => await CopyOneLiner();
        SaveKitButton.Click += async (_, _) => await SaveKit();
        Password.KeyDown += async (_, e) => { if (e.Key == Key.Enter) { e.Handled = true; await Start(manage: false); } };
        foreach (var link in new[] { PageLink, PythonLink })
        {
            link.Background = Brushes.Transparent; link.BorderThickness = new Thickness(0); link.Padding = new Thickness(0);
            link.Bind(Button.ForegroundProperty, "Link");
        }
        foreach (var t in new[] { WhereError }) t.Bind(TextBlock.ForegroundProperty, "Warn");
        foreach (var t in new[] { DetailText, PreviewNote, TrustText, ProblemText, ManageNote, Busy, PythonStatus, SavedKit }) t.Bind(TextBlock.ForegroundProperty, "Muted");
        LogText.IsVisible = false;
        OneLiner.FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace");
        OneLiner.Text = "powershell -NoProfile -ExecutionPolicy Bypass -File .\\install.ps1 -NetlinkDir \"C:\\netlink\\tunnel\"";

        _remoteNetlinkField = Field("NetLink tunnel folder on that computer", RemoteNetlinkDir, "Its netlink_config.ini gets dial code 7926. Leave empty to add it yourself later.", "remote-netlink");
        _rootField = Field("Install folder", Browse(InstallRoot, "Where the helper goes", folder: true), "The helper goes in a folder named aether-sbhelper inside it.", "root");
        _sudoField = Field("Password", SudoPassword, "For sudo; used for this session only, never saved.", "sudo");
        _planCard = Card(PlanList);
        _whereButtons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { ConnectButton, ManageButton } };
        Content = Layout();
        Show(Page.Where);
        Choose(deps.ThisOs switch { LocalOs.Windows => Platform.Windows, LocalOs.Mac => Platform.Mac, _ => Platform.Linux });
        Closed += (_, _) => { Password.Text = ""; SudoPassword.Text = ""; _target?.Dispose(); _target = null; };
    }

    void Open(string url)
    {
        if (_d.OpenUrl != null) { _d.OpenUrl(url); return; }
        try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url) { UseShellExecute = true }); } catch (Exception) { }
    }

    static TextBox Mono() => new()
    {
        IsReadOnly = true, AcceptsReturn = true, TextWrapping = TextWrapping.NoWrap, FontSize = 11.5, MaxHeight = 260, MinHeight = 120,
        FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace"),
    };

    // ---------------------------------------------------------------- the look

    static TextBlock Caps(string t) => new() { Text = t, FontSize = 10.5, FontWeight = FontWeight.Bold, LetterSpacing = 1.2, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    /// <summary>What the helper's service does about updates (aether_service.py: CHECK_S 900, swaps only while idle).</summary>
    public static string UpdateText(string source) => source switch
    {
        "r11" => "This helper takes its updates from another source, not from Aether. It checks every 15 minutes and updates only between games.",
        "aether" => "This helper takes its updates from an earlier Aether release, not the current one. It checks every 15 minutes and updates only between games.",
        _ => "The helper updates itself: it checks every 15 minutes and switches to a new version only between games, never during a call or a game.",
    };

    /// <summary>Where the running service takes its updates from, as the Manage page says it.</summary>
    public static string SourceText(string source) => source switch
    {
        "r11" => "Another source (set by hand)",
        "aether" => "An earlier Aether release (set by hand)",
        _ => "Aether",
    };

    static TextBlock Muted(string t, double size = 12.5) => new() { Text = t, TextWrapping = TextWrapping.Wrap, FontSize = size, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    static Border Card(Control child, bool accent = false) => new()
    {
        CornerRadius = new CornerRadius(10), Padding = new Thickness(16, 14), BorderThickness = new Thickness(1), Child = child,
        [!Border.BorderBrushProperty] = AppTheme.Dyn(accent ? "Acc" : "Line"),
    };

    Control Field(string label, Control box, string? hint, string key)
    {
        var err = new TextBlock { TextWrapping = TextWrapping.Wrap, FontSize = 11.5, IsVisible = false, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") };
        _fieldErrors[key] = err;
        var s = new StackPanel { Spacing = 4, Children = { new TextBlock { Text = label, FontWeight = FontWeight.SemiBold, FontSize = 12.5 }, box } };
        if (hint != null) s.Children.Add(Muted(hint, 11.5));
        s.Children.Add(err);
        return s;
    }

    Control Browse(TextBox box, string title, bool folder)
    {
        var b = new Button { Content = "Browse…", VerticalAlignment = VerticalAlignment.Stretch };
        b.Click += async (_, _) =>
        {
            if (await PickPath(title, folder) is string p) box.Text = p;
            if (box == PythonPath) await LookForPython();
        };
        var g = new Grid { ColumnDefinitions = new ColumnDefinitions("*,8,Auto") };
        g.Children.Add(box);
        Grid.SetColumn(b, 2);
        g.Children.Add(b);
        return g;
    }

    async Task<string?> PickPath(string title, bool folder)
    {
        if (_d.Pick != null) return await _d.Pick(title, folder);
        if (folder)
        {
            var f = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = title });
            return f.Count > 0 ? f[0].TryGetLocalPath() : null;
        }
        var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions { Title = title, AllowMultiple = false });
        return files.Count > 0 ? files[0].TryGetLocalPath() : null;
    }

    /// <summary>A platform's little picture: drawn, in the theme's accent, on a pill tile.</summary>
    static Control Glyph(Platform p)
    {
        Control inner = p switch
        {
            Platform.Windows => new Avalonia.Controls.Shapes.Path { Data = Geometry.Parse("M0,0 h9 v9 h-9 z M11,0 h9 v9 h-9 z M0,11 h9 v9 h-9 z M11,11 h9 v9 h-9 z"), Width = 20, Height = 20, Stretch = Stretch.Uniform, [!Shape.FillProperty] = AppTheme.Dyn("Acc2") },
            Platform.Mac => new Avalonia.Controls.Shapes.Path { Data = Geometry.Parse("M3,2 h18 a1,1 0 0 1 1,1 v11 h-20 v-11 a1,1 0 0 1 1,-1 z M0,15 h24 l-2,3 h-20 z"), Width = 24, Height = 18, Stretch = Stretch.Uniform, StrokeThickness = 1.6, [!Shape.StrokeProperty] = AppTheme.Dyn("Acc2") },
            Platform.Linux => new TextBlock { Text = ">_", FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace"), FontSize = 17, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2") },
            _ => new TextBlock { Text = "π", FontSize = 22, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2") },
        };
        inner.HorizontalAlignment = HorizontalAlignment.Center;
        inner.VerticalAlignment = VerticalAlignment.Center;
        return new Border { Width = 46, Height = 46, CornerRadius = new CornerRadius(12), Child = inner, [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg") };
    }

    Button PlatformCard(Platform p, string title, string sub)
    {
        bool here = p != Platform.DreamPi && p == FromOs(_d.ThisOs);
        var tag = new Border
        {
            CornerRadius = new CornerRadius(9), Padding = new Thickness(7, 1), HorizontalAlignment = HorizontalAlignment.Left, IsVisible = here || p == Platform.DreamPi,
            [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"),
            Child = new TextBlock { Text = here ? "This computer" : "Recommended", FontSize = 10.5, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(here ? "Green" : "Gold") },
        };
        var b = new Button
        {
            HorizontalAlignment = HorizontalAlignment.Stretch, VerticalAlignment = VerticalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Stretch,
            VerticalContentAlignment = VerticalAlignment.Top, Padding = new Thickness(14, 14), Margin = new Thickness(0, 0, 10, 10), CornerRadius = new CornerRadius(12),
            Content = new StackPanel { Spacing = 8, Children =
            {
                Glyph(p),
                new TextBlock { Text = title, FontSize = 15, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap },
                new TextBlock { Text = sub, FontSize = 11.5, TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
                tag,
            } },
        };
        Avalonia.Automation.AutomationProperties.SetName(b, title);
        b.Click += (_, _) => Choose(p);
        b.KeyDown += (_, e) =>
        {
            int i = (int)p, n = _cards.Count, cols = Math.Max(1, _cardGrid.Columns);
            int j = e.Key switch { Key.Right => i + 1, Key.Left => i - 1, Key.Down => i + cols, Key.Up => i - cols, _ => -1 };
            if (e.Key is Key.Right or Key.Left or Key.Down or Key.Up && j >= 0 && j < n)
            {
                e.Handled = true;
                Choose((Platform)j);
                _cards[(Platform)j].Focus(NavigationMethod.Directional);
            }
        };
        _cards[p] = b;
        return b;
    }

    static Platform FromOs(LocalOs os) => os switch { LocalOs.Windows => Platform.Windows, LocalOs.Mac => Platform.Mac, _ => Platform.Linux };

    Control Layout()
    {
        var head = new DockPanel { Margin = new Thickness(22, 18, 22, 14) };
        if (_d.Logo != null) head.Children.Add(new Image { Source = _d.Logo, Width = 48, Height = 29, VerticalAlignment = VerticalAlignment.Center,
                                                           Margin = new Thickness(0, 0, 14, 0) }.Also(i => DockPanel.SetDock(i, Dock.Left)));
        head.Children.Add(new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 3, Children =
        {
            new TextBlock { Text = "Set up Aether Online", FontSize = 20, FontWeight = FontWeight.Bold },
            Muted("The helper that lets your Saturn play online. You see every change before it is made.", 13),
        } });

        var rail = new StackPanel { Spacing = 4, Margin = new Thickness(10, 16, 10, 10) };
        rail.Children.Add(Caps("SET UP").Also(c => c.Margin = new Thickness(8, 0, 0, 6)));
        foreach (var (page, n, title) in new[] { (Page.Where, "1", "Where"), (Page.Preview, "2", "Preview"), (Page.Install, "3", "Install"), (Page.Test, "4", "Test") })
            rail.Children.Add(RailItem(page, n, title));
        rail.Children.Add(Caps("AFTERWARDS").Also(c => c.Margin = new Thickness(8, 16, 0, 6)));
        rail.Children.Add(RailItem(Page.Manage, "⚙", "Manage"));

        _pages[Page.Where] = WherePage();
        _pages[Page.Preview] = PreviewPage();
        _pages[Page.Install] = InstallPage();
        _pages[Page.Test] = TestPage();
        _pages[Page.Manage] = ManagePage();
        var host = new Grid();
        foreach (var p in _pages.Values) host.Children.Add(p);
        var right = new ScrollViewer { HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
                                       Content = new Border { Padding = new Thickness(24, 20), Child = host } };

        var body = new Grid { ColumnDefinitions = new ColumnDefinitions("180,*"), Margin = new Thickness(14, 0, 14, 0) };
        var leftPane = new Border { Classes = { "pane" }, Margin = new Thickness(0, 0, 5, 0), Child = rail };
        var rightPane = new Border { Classes = { "pane" }, Margin = new Thickness(5, 0, 0, 0), Child = right };
        Grid.SetColumn(rightPane, 1);
        body.Children.Add(leftPane); body.Children.Add(rightPane);

        var close = new Button { Content = "Close", IsCancel = true };
        close.Click += (_, _) => Close();
        var foot = new DockPanel { Margin = new Thickness(22, 12) };
        DockPanel.SetDock(close, Dock.Right);
        foot.Children.Add(close);
        foot.Children.Add(Busy);
        var root = new DockPanel();
        DockPanel.SetDock(head, Dock.Top); DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(head); root.Children.Add(foot); root.Children.Add(body);
        return root;
    }

    Control RailItem(Page page, string n, string title)
    {
        var mark = new TextBlock { Text = n, FontSize = 12, FontWeight = FontWeight.Bold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        var bubble = new Border { Width = 26, Height = 26, CornerRadius = new CornerRadius(13), Child = mark, [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg") };
        var item = new Border
        {
            CornerRadius = new CornerRadius(8), Padding = new Thickness(8, 8), BorderThickness = new Thickness(3, 0, 0, 0), BorderBrush = Brushes.Transparent,
            Child = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { bubble, new TextBlock { Text = title, FontWeight = FontWeight.SemiBold, VerticalAlignment = VerticalAlignment.Center } } },
        };
        _rail[page] = (item, mark);
        return item;
    }

    Control WherePage()
    {
        _cardGrid.Children.Add(PlatformCard(Platform.DreamPi, "DreamPi", "The Pi that answers your Saturn's modem. Set up over SSH from here."));
        _cardGrid.Children.Add(PlatformCard(Platform.Windows, "Windows PC", "A PC running netlink.py (the NetLink tunnel)."));
        _cardGrid.Children.Add(PlatformCard(Platform.Mac, "Mac", "A Mac running netlink.py (the NetLink tunnel)."));
        _cardGrid.Children.Add(PlatformCard(Platform.Linux, "Linux", "A Linux PC running netlink.py (the NetLink tunnel)."));
        _cardGrid.SizeChanged += (_, e) => _cardGrid.Columns = e.NewSize.Width >= 640 ? 4 : 2;

        // SSH form
        var row = new Grid { ColumnDefinitions = new ColumnDefinitions("*,12,110") };
        row.Children.Add(Field("Address", Address, null, "address"));
        var portField = Field("SSH port", SshPort, null, "port");
        Grid.SetColumn(portField, 2);
        row.Children.Add(portField);
        var creds = new Grid { ColumnDefinitions = new ColumnDefinitions("*,12,*") };
        creds.Children.Add(Field("Username", User, null, "user"));
        var pw = Field("Password", Password, "Used for this session only: never saved.", "password");
        Grid.SetColumn(pw, 2);
        creds.Children.Add(pw);
        _sshFields.Children.Add(row);
        _sshFields.Children.Add(creds);
        _sshFields.Children.Add(_remoteNetlinkField);

        // this computer
        var py = new StackPanel { Spacing = 4, Children = { Browse(PythonPath, "Python 3 for the helper", folder: false), PythonStatus, PythonLink } };
        _localFields.Children.Add(_rootField);
        _localFields.Children.Add(_macRoot);
        _localFields.Children.Add(_pythonField = Field("Python", py, null, "python"));
        _localFields.Children.Add(_netlinkField = Field("NetLink tunnel folder", Browse(NetlinkDir, "The folder holding netlink.py", folder: true),
            "Its netlink_config.ini gets dial code 7926. The modem's serial port stays netlink.py's own setting ([Serial Port] in that file).", "netlink"));
        _localFields.Children.Add(_sudoField);

        // another Windows PC
        var copyRow = new Grid { ColumnDefinitions = new ColumnDefinitions("*,8,Auto") };
        copyRow.Children.Add(OneLiner);
        Grid.SetColumn(CopyButton, 2);
        copyRow.Children.Add(CopyButton);
        _windowsSteps.Children.Add(Step("1", "Save the installer and take it to that PC", new StackPanel { Spacing = 6, Children = { SaveKitButton, SavedKit } }));
        _windowsSteps.Children.Add(Step("2", "Install Python 3 there from python.org (tick \"Add python.exe to PATH\")", null));
        _windowsSteps.Children.Add(Step("3", "Open PowerShell in the saved aether-kit folder and run this (change the folder to where netlink.py is)", copyRow));
        _windowsSteps.Children.Add(Step("4", "If Windows asks, allow Python on private networks. That's it: the helper starts each time you log on.", null));

        var detail = Card(new StackPanel { Spacing = 14, Children = { new StackPanel { Spacing = 3, Children = { DetailTitle, DetailText } }, _sshFields, _localFields, _windowsSteps } }, accent: true);
        return new StackPanel { Spacing = 16, Children =
        {
            new TextBlock { Text = "Where should the helper run?", FontSize = 20, FontWeight = FontWeight.Bold },
            Muted("One helper per household answers dial code 7926 for every Saturn in it. A DreamPi is the usual place.", 13),
            _cardGrid, detail, _whereButtons, WhereError,
        } };
    }

    static Control Step(string n, string text, Control? extra)
    {
        var s = new StackPanel { Spacing = 8, Children = { new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, FontWeight = FontWeight.SemiBold } } };
        if (extra != null) s.Children.Add(extra);
        return new DockPanel { Children =
        {
            new Border { Width = 26, Height = 26, CornerRadius = new CornerRadius(13), Margin = new Thickness(0, 0, 12, 0), VerticalAlignment = VerticalAlignment.Top,
                         [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"),
                         Child = new TextBlock { Text = n, FontWeight = FontWeight.Bold, FontSize = 12, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
                                                 [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2") } }.Also(b => DockPanel.SetDock(b, Dock.Left)),
            s,
        } };
    }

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
        ConfirmPortButton.Click += (_, _) => ConfirmPort();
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

    // ---------------------------------------------------------------- navigation

    public void Show(Page page)
    {
        Current = page;
        foreach (var (p, c) in _pages) c.IsVisible = p == page;
        int at = (int)page;
        foreach (var (p, (item, mark)) in _rail)
        {
            bool on = p == page, done = p != Page.Manage && page != Page.Manage && (int)p < at;
            item.Bind(Border.BackgroundProperty, on ? "Selection" : "Clear");
            item.Bind(Border.BorderBrushProperty, on ? "Acc" : "Clear");
            item.Opacity = p == Page.Manage && !_connected && !on ? 0.55 : 1;
            mark.Text = done ? "✓" : p switch { Page.Where => "1", Page.Preview => "2", Page.Install => "3", Page.Test => "4", _ => "⚙" };
            mark.Bind(TextBlock.ForegroundProperty, done ? "Green" : on ? "Acc2" : "Text");
        }
    }

    /// <summary>Is this platform this computer (installed here) or another one (over SSH, or the Windows steps)?</summary>
    bool IsHere(Platform p) => p != Platform.DreamPi && p == FromOs(_d.ThisOs);

    public void Choose(Platform p)
    {
        Selected = p;
        foreach (var (q, b) in _cards)
        {
            bool on = q == p;
            b.Bind(Button.BorderBrushProperty, on ? "Acc" : "Line");
            b.BorderThickness = new Thickness(on ? 2 : 1);
            b.Bind(Button.BackgroundProperty, on ? "Selection" : "ButtonBg");
            if (on) b.Bind(Visual.EffectProperty, "PrimaryEffect"); else b.ClearValue(Visual.EffectProperty);
        }
        bool here = IsHere(p), windowsElsewhere = p == Platform.Windows && !here;
        _sshFields.IsVisible = !here && !windowsElsewhere;
        _remoteNetlinkField.IsVisible = p is Platform.Mac or Platform.Linux && !here;
        _localFields.IsVisible = here;
        _windowsSteps.IsVisible = windowsElsewhere;
        _whereButtons.IsVisible = !windowsElsewhere;
        _rootField.IsVisible = here && LocalOptions.RootChoosable(_d.ThisOs) && !OwnSetupHere;
        _pythonField.IsVisible = !OwnSetupHere;
        _macRoot.IsVisible = here && _d.ThisOs == LocalOs.Mac && !OwnSetupHere;
        _sudoField.IsVisible = here && _d.ThisOs == LocalOs.Linux && !OwnSetupHere;
        _netlinkField.IsVisible = !OwnTunnelHere;
        (DetailTitle.Text, DetailText.Text) = p switch
        {
            Platform.DreamPi => ("Connect to your DreamPi", "Over SSH, from this PC. The helper runs beside DreamPi; DreamPi's own files are not changed except its dial-code list, which is backed up first."),
            _ when here => ("Install on " + p switch { Platform.Windows => "this Windows PC", Platform.Mac => "this Mac", _ => "this Linux PC" },
                            p switch
                            {
                                Platform.Windows => OwnSetupHere && here ? "Everything in one folder: the Card Manager's own Python, eaudunord's NetLink tunnel and the Aether Online helper. No logon task, and nothing of yours changes; start and stop it from the Online helper pill at the top of the Card Manager." : OwnTunnelHere && here ? "The helper as a task that starts when you log on, and Aether's own copy of the NetLink tunnel (eaudunord's netlink.py) in its own folder. A tunnel of your own is never touched." : "The helper as a task that starts when you log on, beside netlink.py (the NetLink tunnel).",
                                _ when OwnSetupHere => "Everything in one folder: the Card Manager's own Python, eaudunord's NetLink tunnel and the Aether Online helper. It starts when you log in, nothing of yours changes and your password is never asked for; stop and start it from the Online helper pill at the top of the Card Manager.",
                                Platform.Mac => "The helper as a launch agent that starts when you log in, beside netlink.py (the NetLink tunnel).",
                                _ => "The helper as a systemd service, beside netlink.py (the NetLink tunnel). The installer runs with sudo.",
                            }),
            Platform.Windows => ("Set up another Windows PC", "Windows has no SSH login by default, so the installer is run on that PC itself. Four steps:"),
            Platform.Mac => ("Install on another Mac, over SSH", "Turn on Remote Login on that Mac first (System Settings > General > Sharing). The helper runs as the user you log in as."),
            _ => ("Install on another Linux PC, over SSH", "The installer runs there with sudo, with the password you type here."),
        };
        if (p == Platform.DreamPi && string.IsNullOrWhiteSpace(User.Text)) User.Text = "pi";
        ConnectButton.Content = here ? "Preview" : "Connect and preview";
        ManageButton.Content = here ? "Manage" : "Manage an existing install";
        WhereError.IsVisible = false;
        foreach (var e in _fieldErrors.Values) e.IsVisible = false;
        if (here && !_pythonLooked && !OwnSetupHere) { _pythonLooked = true; _ = LookForPython(); }
    }

    public async Task LookForPython()
    {
        _pythonLooked = true;
        PythonStatus.Text = "Looking for Python…";
        var c = await _d.FindPython(string.IsNullOrWhiteSpace(PythonPath.Text) ? null : PythonPath.Text);
        if (c.Ok) PythonPath.Text = c.Path;
        PythonPath.PlaceholderText = c.Ok ? "" : "choose python" + (_d.ThisOs == LocalOs.Windows ? ".exe" : "3");
        PythonStatus.Text = c.Ok ? "✓ " + c.Message : c.Message;
        PythonStatus.Bind(TextBlock.ForegroundProperty, c.Ok ? "Green" : "Warn");
        PythonLink.IsVisible = !c.Ok;
        PythonFound = c;
    }

    public PythonCheck? PythonFound { get; private set; }

    void SetBusy(string? text)
    {
        Busy.Text = text ?? "";
        foreach (var b in new[] { ConnectButton, ManageButton, TrustButton, TestButton, GoTestButton, ManageTestButton, RefreshButton, UpdateButton, LogButton, UninstallButton })
            b.IsEnabled = text == null;
        if (text != null) InstallButton.IsEnabled = false;
    }

    void WhereProblem(string text)
    {
        WhereError.Text = text;
        WhereError.IsVisible = true;
        Show(Page.Where);
    }

    /// <summary>Tests: whether a field's problem line is shown, and its text.</summary>
    public bool FieldProblemShown(string key) => _fieldErrors.TryGetValue(key, out var e) && e.IsVisible;
    public string FieldProblemText(string key) => _fieldErrors.TryGetValue(key, out var e) ? e.Text ?? "" : "";

    void SaveSettings(UiSettings s) => (_d.SaveSettings ?? (x => x.Save()))(s);

    bool FieldProblem(string key, string text)
    {
        Control? at = null;
        if (key == "python" && PythonFound is { Ok: false }) at = PythonStatus;      // it says so already, just above
        else if (_fieldErrors.TryGetValue(key, out var e)) { e.Text = text; e.IsVisible = true; at = e; }
        _firstProblem ??= at;
        WhereError.Text = "Fix what is marked above, then continue.";
        WhereError.IsVisible = true;
        Show(Page.Where);
        return false;
    }

    Control? _firstProblem;

    void Problem(string title, string text)
    {
        ProblemTitle.Text = title;
        ProblemText.Text = text;
        ProblemCard.IsVisible = true;
    }

    void SetState(string? state)
    {
        if (_d.Settings is { } s && s.OnlineSetupState != state) { s.OnlineSetupState = state; SaveSettings(s); }
        _d.StateChanged?.Invoke(state);
    }

    // ---------------------------------------------------------------- the other Windows PC

    public async Task CopyOneLiner()
    {
        string t = OneLiner.Text ?? "";
        if (_d.CopyText != null) await _d.CopyText(t);
        else if (Clipboard is { } cb) await Avalonia.Input.Platform.ClipboardExtensions.SetTextAsync(cb, t);
        CopyButton.Content = "Copied";
    }

    public async Task SaveKit()
    {
        if (await PickPath("Where to save the installer", folder: true) is not string dir) return;
        string to = System.IO.Path.Combine(dir, "aether-kit");
        try
        {
            _d.Kit.WritePc(to);
            SavedKit.Text = "Saved in " + to + ". Copy that folder to the other PC (a USB stick or a shared folder).";
            SavedKit.IsVisible = true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { SavedKit.Text = "Could not save there: " + e.Message; SavedKit.IsVisible = true; }
    }

    // ---------------------------------------------------------------- 1 and 2: connect, trust, preview

    /// <summary>Continue (or Manage): this computer with its checked choices, or SSH to a DreamPi, Mac or Linux PC.</summary>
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
        // Aether's own tunnel runs in its own venv: a Python that cannot make one is refused before anything is installed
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

    // ---------------------------------------------------------------- 3: install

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

    public async Task<bool> Install()
    {
        if (_target == null || _plan is not { Refused: null }) return false;
        bool ok = await RunSteps(p => _target.InstallAsync(p), "Installing on " + _target.Name + "…", "Installing on " + _target.Name);
        if (_ownTarget)
        {
            _ctl?.Refresh();
            if (ok) ShowPortStep();
            return ok;
        }
        // the older per-Python installer: Aether's own NetLink tunnel beside the helper
        if (ok && TunnelCard.IsVisible) ok = await InstallTunnel();
        return ok;
    }

    // ---------------------------------------------------------------- 4: test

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

    // ---------------------------------------------------------------- Manage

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

    // ---------------------------------------------------------------- after install: the modem's COM port

    void ShowPortStep()
    {
        PortStep.IsVisible = true;
        GoTestButton.IsEnabled = false;
        DetectPort();
    }

    /// <summary>Looks for the modem (it answers AT, then AT+FCLASS=8) and picks its port; else lists the ports.</summary>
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

    /// <summary>Use this port: remembered for Start, and Test can go on.</summary>
    public void ConfirmPort()
    {
        if (PortStepCombo.SelectedItem is not string com) { PortStepNote.Text = "Choose the modem's port first."; return; }
        if (_d.Settings is { } s) { s.OnlineTunnelCom = com; SaveSettings(s); }
        _d.Tunnel?.PortChosen?.Invoke(com);
        _ = _ctl?.AdoptAsync();
        var ports = _d.Tunnel?.Ports() ?? [];
        TunnelPorts.ItemsSource = ports;
        TunnelPorts.SelectedItem = com;
        PortStepNote.Text = $"The tunnel will use {com}.";
        GoTestButton.IsEnabled = true;
        GoTestButton.Focus();
    }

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
        return await RunSteps(p => _target.InstallAsync(p), "Updating the helper on " + _target.Name + "…", "Updating the helper on " + _target.Name);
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

/// <summary>The small status dot beside "Running" (a theme color by name).</summary>
public sealed class StatusDot : Border
{
    public StatusDot() { Width = 10; Height = 10; CornerRadius = new CornerRadius(5); VerticalAlignment = VerticalAlignment.Center; this.Bind(BackgroundProperty, "Placeholder"); }
    public void Fill(string color) => this.Bind(BackgroundProperty, color);
}
