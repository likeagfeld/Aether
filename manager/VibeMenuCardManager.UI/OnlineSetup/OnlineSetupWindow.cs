// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online": the helper on a DreamPi or a computer, in four steps (Where, Preview, Install, Test), and Manage.
// Passwords live only in this window: never saved or logged, their bytes zeroed when it closes (Setup/Secret).
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Shapes;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed partial class OnlineSetupWindow : Window
{
    public enum Page { Where, Preview, Install, Test, Manage }
    public enum Platform { DreamPi, Windows, Mac, Linux }

    readonly OnlineSetupDeps _d;
    ISetupTarget? _target;
    DreamPiSetup? _remote;
    SetupPlan? _plan;
    bool _manageAfterConnect;
    bool _connected;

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

    void SetBusy(string? text)
    {
        Busy.Text = text ?? "";
        foreach (var b in new[] { ConnectButton, ManageButton, TrustButton, TestButton, GoTestButton, ManageTestButton, RefreshButton, UpdateButton, LogButton, UninstallButton })
            b.IsEnabled = text == null;
        if (text != null) InstallButton.IsEnabled = false;
    }

    void SaveSettings(UiSettings s) => (_d.SaveSettings ?? (x => x.Save()))(s);

    void SetState(string? state)
    {
        if (_d.Settings is { } s && s.OnlineSetupState != state) { s.OnlineSetupState = state; SaveSettings(s); }
        _d.StateChanged?.Invoke(state);
    }
}
