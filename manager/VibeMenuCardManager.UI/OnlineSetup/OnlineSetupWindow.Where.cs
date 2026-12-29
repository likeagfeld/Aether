// Aether Card Manager, GPL-3.0-or-later.
// Set up Aether Online, step 1: which computer, and what its installer needs to know.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed partial class OnlineSetupWindow
{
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
    Control _netlinkField = null!;
    /// <summary>The old "your own netlink folder" choice: gone on Windows (Aether's own tunnel instead), kept elsewhere.</summary>
    public bool NetlinkFieldVisible => _netlinkField.IsVisible;
    Control _pythonField = null!;
    public bool PythonFieldVisible => _pythonField.IsVisible;
    public bool RootFieldVisible => _rootField.IsVisible;
    public readonly TextBlock FirewallNote = new()
    {
        TextWrapping = TextWrapping.Wrap,
        Text = "When the helper first starts, Windows Firewall may ask about Python. Allow it on private networks, so your Saturn's tunnel and the companion page can reach it.",
    };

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

    void WhereProblem(string text)
    {
        WhereError.Text = text;
        WhereError.IsVisible = true;
        Show(Page.Where);
    }

    /// <summary>Tests: whether a field's problem line is shown, and its text.</summary>
    public bool FieldProblemShown(string key) => _fieldErrors.TryGetValue(key, out var e) && e.IsVisible;
    public string FieldProblemText(string key) => _fieldErrors.TryGetValue(key, out var e) ? e.Text ?? "" : "";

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
}
