// Aether Card Manager, GPL-3.0-or-later.
// The main window: the online helper: its bar, its setup window, and the card that offers it.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests and screenshots answer the Set up Aether Online window (null: shown as a dialog).</summary>
    public Func<MainWindow, OnlineSetupWindow, Task>? OnlineSetupPrompt;
    /// <summary>Tests: the setup window's platform (null: this computer's).</summary>
    public Core.Online.Setup.LocalOs? OnlineSetupOsForTests;

    static async Task<bool> ProbeUrl(string url, CancellationToken ct)
    {
        try
        {
            using var http = new System.Net.Http.HttpClient { Timeout = TimeSpan.FromSeconds(6) };
            using var r = await http.GetAsync(url, ct);
            return true;                                    // any answer: the server is there
        }
        catch (Exception e) when (e is System.Net.Http.HttpRequestException or TaskCanceledException) { return false; }
    }

    static string? LanAddress()
    {
        foreach (var ni in System.Net.NetworkInformation.NetworkInterface.GetAllNetworkInterfaces())
        {
            if (ni.OperationalStatus != System.Net.NetworkInformation.OperationalStatus.Up) continue;
            foreach (var a in ni.GetIPProperties().UnicastAddresses)
            {
                var b = a.Address.GetAddressBytes();
                if (b.Length == 4 && (b[0] == 10 || b[0] == 192 && b[1] == 168 || b[0] == 172 && b[1] is >= 16 and <= 31)) return a.Address.ToString();
            }
        }
        return null;
    }

    /// <summary>The Set up Aether Online window: SSH.NET to a DreamPi, Mac or Linux PC (host keys remembered in the app's
    /// data folder), or online/service's installer on this computer; Python found on the PATH; pages probed with a GET.</summary>
    public OnlineSetupWindow NewOnlineSetupWindow(Func<string, string, Task<bool>>? askOverride = null)
    {
        var os = OnlineSetupOsForTests ?? Core.Online.Setup.LocalSetup.ThisOs;
        var run = new Core.Online.Setup.ProcessRunner();
        OnlineSetupWindow? w = null;
        return w = new OnlineSetupWindow(new OnlineSetupDeps
        {
            NewRemote = kind => new Core.Online.Setup.DreamPiSetup(new SshNetConnector(), new Core.Online.Setup.KnownHosts(Core.Online.Setup.KnownHosts.DefaultPath()),
                                                                   probePage: ProbeUrl, kind: kind),
            NewLocal = o => new Core.Online.Setup.LocalSetup(run, o, probePage: ProbeUrl, lanAddress: LanAddress),
            FindPython = p => Core.Online.Setup.PythonFinder.FindAsync(run, os, p),
            ThisOs = os,
            Settings = _settings,
            Logo = AppLogoBitmap.Value,
            StateChanged = _ => { RefreshViewsList(); RefreshOnlineWelcome(); },
            Tunnel = os == Core.Online.Setup.LocalOs.Windows ? OwnTunnelDeps(OnlineBar?.Controller) : UnixTunnelDeps(os, OnlineBar?.Controller),
            Ask = askOverride ?? ((title, text) => (Ask ?? CardWriteGuard.Dialog)(w!, title, text)),
        });
    }

    // ---------------- the top bar's Online helper pill (OnlineHelperBar) ----------------

    /// <summary>The Online helper pill and its gear, next to Save changes.</summary>
    public OnlineHelperBar OnlineBar { get; private set; } = null!;

    OnlineHelperBar MakeOnlineBar()
    {
        var os = OnlineSetupOsForTests ?? Core.Online.Setup.LocalSetup.ThisOs;
        var ctl = new OnlineHelperController(os == Core.Online.Setup.LocalOs.Windows ? OwnTunnelDeps(null) : UnixTunnelDeps(os, null), _settings);
        return new OnlineHelperBar(new OnlineHelperBarDeps
        {
            Controller = ctl,
            Os = os,
            Settings = _settings,
            OpenSetup = ShowOnlineSetup,
            Ask = (title, text) => (Ask ?? CardWriteGuard.Dialog)(this, title, text),
            // Windows: installing again keeps the checked Python and fetches eaudunord's latest tunnel and this build's helper
            Update = () => InSetupWindow(async w => await w.Update()),
            Repair = () => InSetupWindow(async w => await w.Update()),
            Uninstall = () => InSetupWindow(async w => await w.Uninstall()),
            HelperStatus = async () =>
            {
                var root = _settings.OnlineSetupRoot ?? Core.Online.Setup.LocalOptions.DefaultRoot(os);
                using var local = new Core.Online.Setup.LocalSetup(new Core.Online.Setup.ProcessRunner(), new Core.Online.Setup.LocalOptions(os, root, _settings.OnlineSetupPython, null));
                var st = await local.StatusAsync();
                return st.Installed ? st : null;
            },
        });
    }

    /// <summary>Tests: the bar drives this controller (fake processes and ports) instead of the real tunnel.</summary>
    public void UseOnlineHelperForTests(OnlineHelperController ctl) { OnlineBar.Use(ctl); RefreshViewsList(); RefreshOnlineWelcome(); }

    /// <summary>Opens Set up Aether Online at Manage for this computer and runs `act` there (the bar already asked
    /// for any confirmation, so the window does not ask again); the window stays open to show the result.</summary>
    async Task InSetupWindow(Func<OnlineSetupWindow, Task> act)
    {
        var w = NewOnlineSetupWindow(askOverride: (_, _) => Task.FromResult(true));
        w.Show(this);
        await w.Start(manage: true);
        await act(w);
        RefreshViewsList();
        RefreshOnlineWelcome();
    }

    /// <summary>Aether's own copy of eaudunord's NetLink tunnel on this Windows PC, in %LOCALAPPDATA%\aether-netlink.</summary>
    OwnTunnelDeps OwnTunnelDeps(OnlineHelperController? shared)
    {
        var root = Core.Online.Setup.OwnTunnel.DefaultRoot;
        var ports = new Core.Online.Setup.ComPorts();
        return new OwnTunnelDeps
        {
            Root = root,
            Install = async (python, ct) =>
            {
                using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
                var got = await Core.Online.Setup.OwnTunnel.InstallFilesAsync(http, root, ct);
                Core.Online.Setup.OwnTunnel.WriteConfigIfNew(root, got.UpstreamConfig);
                await Core.Online.Setup.OwnTunnel.PrepareVenvAsync(new Core.Online.Setup.ProcessRunner(), python, root, ct);
                return got;
            },
            CheckVenv = python => Core.Online.Setup.OwnTunnel.CheckVenvSupportAsync(new Core.Online.Setup.ProcessRunner(), python),
            Ports = ports.Names,
            CheckPort = ports.Check,
            NewSupervisor = com => new Core.Online.Setup.TunnelSupervisor(new Core.Online.Setup.ProcessLauncher(),
                Core.Online.Setup.OwnTunnel.StartSpecs(root, com), Core.Online.Setup.OwnTunnel.LogPath(root)),
            HelperPortInUse = () => Core.Online.Setup.LocalSetup.Listening(Core.Online.Setup.SetupChecks.HelperPort),
            DetectModem = ports.DetectModem,
            NewSetup = async () =>
            {
                var run = new Core.Online.Setup.ProcessRunner();
                var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                var roots = new[] { _settings.OnlineSetupRoot, local }.Where(r => !string.IsNullOrWhiteSpace(r)).Select(r => r!).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
                var legacy = await Core.Online.Setup.LegacyHelper.FindAsync(run, roots);
                return new Core.Online.Setup.OwnTunnelSetup(run, new HttpClient { Timeout = TimeSpan.FromMinutes(5) }, new Core.Online.Setup.SetupKit(), root,
                    Core.Online.Setup.BundledPython.For(System.Runtime.InteropServices.RuntimeInformation.OSArchitecture), legacy,
                    () => OnlineBar?.Controller?.StopAsync() ?? Task.CompletedTask, probe: ProbeUrl);
            },
            Shared = shared,
        };
    }

    /// <summary>Aether's own folder on this Mac or Linux PC (the same one folder as on Windows, in the app-data folder
    /// of this account), run by a log-in item instead of by the Card Manager.</summary>
    OwnTunnelDeps UnixTunnelDeps(Core.Online.Setup.LocalOs os, OnlineHelperController? shared)
    {
        var root = Core.Online.Setup.OwnTunnel.DefaultRoot;
        var ports = new Core.Online.Setup.UnixPorts(os);
        var run = new Core.Online.Setup.ProcessRunner();
        Task<Core.Online.Setup.LoginItem> Item() => Core.Online.Setup.LoginItem.HereAsync(run, os, root);
        return new OwnTunnelDeps
        {
            Root = root,
            Install = (_, _) => throw new NotSupportedException(),          // the one-folder set-up (NewSetup) is the only one here
            Ports = ports.Names,
            CheckPort = ports.Check,
            ExplainPort = ports.Explain,
            DetectModem = ports.DetectModem,
            StartsAtLogin = true,
            PortChosen = com => Core.Online.Setup.LoginRun.WritePort(root, com),
            NewSupervisor = com => new Core.Online.Setup.LoginRun(Task.Run(Item).GetAwaiter().GetResult(), root, com),
            RunningPort = async () =>
            {
                var item = await Task.Run(Item);
                return item.Written && await item.RunningAsync() ? Core.Online.Setup.LoginRun.ChosenPort(root) ?? _settings.OnlineTunnelCom ?? "" : null;
            },
            NewSetup = async () =>
            {
                var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                var roots = new[] { _settings.OnlineSetupRoot, home }.Where(r => !string.IsNullOrWhiteSpace(r)).Select(r => r!).Distinct().ToList();
                return new Core.Online.Setup.UnixOwnSetup(run, new HttpClient { Timeout = TimeSpan.FromMinutes(5) }, new Core.Online.Setup.SetupKit(), root, os,
                    Core.Online.Setup.StandalonePython.For(os, System.Runtime.InteropServices.RuntimeInformation.OSArchitecture), await Task.Run(Item),
                    Core.Online.Setup.EarlierUnixInstall.Find(os, roots), () => OnlineBar?.Controller?.StopAsync() ?? Task.CompletedTask, probe: ProbeUrl,
                    modemProblem: () => ports.Problem(Core.Online.Setup.LoginRun.ChosenPort(root)));
            },
            Shared = shared,
        };
    }

    /// <summary>File > Set up Aether Online…, the sidebar's entry, the Aether Online bucket's button and the welcome card.</summary>
    public async Task ShowOnlineSetup()
    {
        if (_onlineSetupOpen) return;
        if (!_settings.OnlineWelcomeDismissed) { _settings.OnlineWelcomeDismissed = true; _settings.Save(); }
        _onlineSetupOpen = true;
        try { await (OnlineSetupPrompt ?? (async (o, w) => await w.ShowDialog(o)))(this, NewOnlineSetupWindow()); }
        finally { _onlineSetupOpen = false; }
        RefreshViewsList();
        RefreshOnlineWelcome();
    }

    /// <summary>The sidebar badge's words for the setup's state.</summary>
    public static (string Text, string Color) OnlineSetupBadge(string? state) => state switch
    {
        "ready" => ("Ready", "Green"),
        "attention" => ("Needs attention", "Warn"),
        _ => ("Not set up", "Muted"),
    };

    /// <summary>The setup's state for the sidebar and the welcome card: this PC's own tunnel as it is now when it is installed
    /// (running: ready; failed or its port busy: attention; stopped: the setup window's last word, else ready), else what the
    /// setup window last found (a DreamPi or another computer is not checked from here).</summary>
    public string? OnlineSetupState => OnlineBar?.Controller is { Installed: true } c
        ? c.State switch
        {
            HelperState.Running => "ready",
            HelperState.Failed or HelperState.Busy => "attention",
            _ => _settings.OnlineSetupState ?? "ready",
        }
        : _settings.OnlineSetupState;
    bool _onlineSetupOpen;

    // ---------------- the one-time welcome card ("Play online?") ----------------

    public readonly Border OnlineWelcomeCard = new() { CornerRadius = new CornerRadius(12), Padding = new Thickness(12), Margin = new Thickness(8, 8, 8, 0), BorderThickness = new Thickness(1) };
    public readonly Button OnlineWelcomeSetupButton = new() { Content = "Set up Aether Online", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center };
    public readonly Button OnlineWelcomeDismissButton = new() { Content = "Not now" };

    Control BuildOnlineWelcome()
    {
        OnlineWelcomeCard.Bind(Border.BorderBrushProperty, "Acc");
        OnlineWelcomeCard.Bind(Border.BackgroundProperty, "Selection");
        OnlineWelcomeDismissButton.Background = Brushes.Transparent;
        OnlineWelcomeDismissButton.BorderThickness = new Thickness(0);
        OnlineWelcomeDismissButton.HorizontalAlignment = HorizontalAlignment.Center;
        OnlineWelcomeDismissButton.Bind(Button.ForegroundProperty, "Muted");
        OnlineWelcomeSetupButton.FontWeight = FontWeight.Bold;
        OnlineWelcomeSetupButton.Click += async (_, _) => await ShowOnlineSetup();
        OnlineWelcomeDismissButton.Click += (_, _) => { _settings.OnlineWelcomeDismissed = true; _settings.Save(); RefreshOnlineWelcome(); };
        var head = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        if (AetherOnlineLogo.Value is { } logo) head.Children.Add(new Image { Source = logo, Width = 26, Height = 26, VerticalAlignment = VerticalAlignment.Center });
        head.Children.Add(new TextBlock { Text = "Play online?", FontSize = 14, FontWeight = FontWeight.Bold, VerticalAlignment = VerticalAlignment.Center });
        OnlineWelcomeCard.Child = new StackPanel { Spacing = 8, Children =
        {
            head,
            new TextBlock { Text = "Your Saturn can play Aether Online games with friends. Set up the helper on your DreamPi or this computer in a few clicks.",
                            TextWrapping = TextWrapping.Wrap, FontSize = 11.5, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            OnlineWelcomeSetupButton, OnlineWelcomeDismissButton,
        } };
        RefreshOnlineWelcome();
        return OnlineWelcomeCard;
    }

    void RefreshOnlineWelcome() => OnlineWelcomeCard.IsVisible = !_settings.OnlineWelcomeDismissed && OnlineSetupState == null;

    /// <summary>The setup's own row in the sidebar, after the online buckets (and alone under ONLINE with no card open).</summary>
    NavViewItem OnlineSetupItem() =>
        new("◎", "Set up Aether Online", LibraryView.OnlineSetup, 0, false) { Logo = AetherOnlineLogo.Value, Badge = OnlineSetupBadge(OnlineSetupState).Text };
}
