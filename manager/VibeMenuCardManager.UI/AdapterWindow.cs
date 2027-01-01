// Aether Card Manager, GPL-3.0-or-later.
// The WiFi adapter window: puts our firmware on a BlueRetro adapter over Bluetooth and puts BlueRetro back. It draws what the
// session says and passes on what the player presses; all the work is in Core.Adapter.AdapterSession.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.UI;

public sealed class AdapterWindow : Window
{
    enum Goal { None, Aether, BlueRetro }

    public readonly Button WantAether = Choice("Put Aether on my adapter", "Play online over WiFi.", "primary");
    public readonly Button WantBlueRetro = Choice("Put BlueRetro back", "Use the adapter for Bluetooth controllers again.", null);
    public readonly Button StartOver = new() { Content = "Start over" };
    readonly StackPanel _start;
    Goal _goal;
    bool _asked;
    string? _wishFor;   // the adapter the first question's "Put BlueRetro back" is for; null: the first one that is found, "": it was answered

    static Button Choice(string title, string text, string? look) => new Button
    {
        HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Left, Padding = new Thickness(20, 16),
        Content = new StackPanel { Spacing = 3, Children =
        {
            new TextBlock { Text = title, FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap },
            new TextBlock { Text = text, FontSize = 13, TextWrapping = TextWrapping.Wrap },
        } },
    }.Also(b => { if (look != null) b.Classes.Add(look); });

    public readonly TextBlock Line = new() { FontSize = 22, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock Next = new() { FontSize = 14, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock Wrong = new() { TextWrapping = TextWrapping.Wrap, IsVisible = false };
    public readonly TextBox WifiName = new() { PlaceholderText = "WiFi name (2.4 GHz)", MaxLength = 32 };
    public readonly TextBox WifiPassword = new() { PlaceholderText = "WiFi password", MaxLength = 63, PasswordChar = '•' };
    public readonly CheckBox ShowPassword = new() { Content = "Show password" };
    public readonly Button Main = new() { Classes = { "primary" }, FontSize = 18, FontWeight = FontWeight.Bold, Padding = new Thickness(28, 12), MinWidth = 220,
                                          HorizontalContentAlignment = HorizontalAlignment.Center };
    public readonly Button Back = new() { Content = "Put BlueRetro back" };
    public readonly Button Page = new() { Content = "Open its page" };
    public readonly Button Look = new() { Content = "Look again" };
    public readonly ProgressBar Bar = new() { Minimum = 0, Maximum = 1, Height = 10, CornerRadius = new CornerRadius(5) };
    public readonly TextBlock Percent = new() { FontSize = 13, HorizontalAlignment = HorizontalAlignment.Right };
    public readonly StackPanel Choices = new() { Spacing = 8 };
    public readonly Expander More = new() { Header = "More", HorizontalAlignment = HorizontalAlignment.Stretch };
    /// <summary>The way out by switching the Saturn on and off. It can be selected and copied.</summary>
    public readonly SelectableTextBlock Rescue = new() { FontSize = 14, TextWrapping = TextWrapping.Wrap };
    readonly Border _rescue = new() { BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(6), Padding = new Thickness(12, 9) };
    readonly TextBlock _details = new() { TextWrapping = TextWrapping.Wrap };
    readonly Border _dot = new() { Width = 14, Height = 14, CornerRadius = new CornerRadius(7), VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 9, 12, 0) };
    readonly StackPanel _wifi;
    readonly AdapterSession _session;
    readonly CancellationTokenSource _stop = new();
    Task _run = Task.CompletedTask;
    bool _sure;
    AdapterView _view;

    /// <summary>False in the middle of an install: closing then takes a second press.</summary>
    public bool MayClose => _view.Step is not (AdapterStep.Sending or AdapterStep.Starting or AdapterStep.Loading or AdapterStep.GoingBack);

    public AdapterWindow(AdapterSession session)
    {
        _session = session;
        _view = session.View;
        Title = Core.Adapter.DoorFile.ShippedFor() is { Length: > 0 } whose ? $"Setup WiFi Adapter: {whose}" : "Setup WiFi Adapter";
        Width = 560; Height = 560; MinWidth = 560; MinHeight = 520;
        AppTheme.ApplyToWindow(this);
        Next.Bind(TextBlock.ForegroundProperty, "Muted");
        Percent.Bind(TextBlock.ForegroundProperty, "Muted");
        _details.Bind(TextBlock.ForegroundProperty, "Muted");
        Wrong.Bind(TextBlock.ForegroundProperty, "Warn");
        More.Content = _details;
        _rescue.Child = Rescue;
        _rescue.Bind(Border.BorderBrushProperty, "Muted");
        _wifi = new StackPanel { Spacing = 8, Children = { WifiName, WifiPassword, ShowPassword } };
        ShowPassword.IsCheckedChanged += (_, _) => WifiPassword.PasswordChar = ShowPassword.IsChecked == true ? '\0' : '•';
        _start = new StackPanel { Spacing = 12, Children = { WantAether, WantBlueRetro } };
        WantAether.Click += (_, _) => Want(Goal.Aether);
        WantBlueRetro.Click += (_, _) => Want(Goal.BlueRetro);
        StartOver.Click += (_, _) => { _session.Forget(); Want(Goal.None); };
        Main.Click += (_, _) => Press();
        Back.Click += (_, _) => PressBack();
        Look.Click += (_, _) => _session.Again();
        Page.Click += (_, _) => { if (_view.Page is { } p) AboutWindow.OpenUrl(p); };

        var foot = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(28, 0, 28, 20), Children = { Page, Look, Back, StartOver } };
        DockPanel.SetDock(foot, Dock.Bottom);
        var head = new DockPanel { Children = { _dot.Also(d => DockPanel.SetDock(d, Dock.Left)), Line } };
        Content = new DockPanel
        {
            Children =
            {
                foot,
                new ScrollViewer
                {
                    HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled,
                    Content = new StackPanel
                    {
                        Margin = new Thickness(28, 26, 28, 16), Spacing = 14,
                        Children = { head, Next, _start, Choices, _wifi, Wrong, Main, new StackPanel { Spacing = 4, Children = { Bar, Percent } }, _rescue, More },
                    },
                },
            },
        };
        Draw(_view);
        session.Changed += OnChanged;
        Opened += (_, _) => _run = Task.Run(() => _session.Run(_stop.Token));
        Closing += (_, e) =>
        {
            if (MayClose || _sure) return;
            e.Cancel = true;
            _sure = true;       // a second press closes it: the adapter goes on or stays with BlueRetro, whichever it has
            Say("The adapter is still being set up. Close again to stop anyway.");
        };
        Closed += (_, _) => { session.Changed -= OnChanged; _stop.Cancel(); };
    }

    /// <summary>Done when the search has stopped after closing.</summary>
    public Task Finished => _run;

    void OnChanged(AdapterView v) => Dispatcher.UIThread.Post(() => Draw(v));

    void Say(string? text) { Wrong.Text = text ?? ""; Wrong.IsVisible = text != null; }

    void Press()
    {
        if (!_view.AskWifi) { _session.Again(); return; }
        string name = (WifiName.Text ?? "").Trim(), password = WifiPassword.Text ?? "";
        Say(HomeWifi.Problem(name, password));
        if (Wrong.IsVisible) return;
        Main.IsEnabled = false;     // until the session says what comes next
        _session.Install(new(name, password), _view);
    }

    void PressBack()
    {
        Back.IsEnabled = false;
        _session.GoBack(_view);
    }

    void Want(Goal g)
    {
        _goal = g;
        _wishFor = _view.CanGoBack ? _view.Host : null;
        _asked = false;
        Say(null);
        Draw(_view);
    }

    /// <summary>What the session found, as an answer to what the player wants.</summary>
    AdapterView Said(AdapterView v)
    {
        if (_goal == Goal.None && MayClose)
            return new(AdapterStep.Searching, "What do you want to do?", v.Step switch
            {
                AdapterStep.NoBluetooth => v.Line + " " + v.Next,
                AdapterStep.Ready or AdapterStep.Refused or AdapterStep.Installed or AdapterStep.Choose => v.Line,
                _ => "Switch the Saturn on with the adapter in it.",
            }, WayHome: v.Step == AdapterStep.Searching ? v.WayHome : "");
        if (_goal != Goal.BlueRetro) return v;
        if (v.Step is AdapterStep.Ready or AdapterStep.Refused || v.Step == AdapterStep.Installed && !v.CanGoBack) _wishFor ??= "";
        if (v.Step is AdapterStep.Ready or AdapterStep.Refused)
            return new(v.Step, "This adapter already has BlueRetro.", "There is nothing to put back.", Details: v.Details);
        if (v.Step == AdapterStep.Installed && !v.CanGoBack)
            return new(AdapterStep.Failed, "BlueRetro isn't on this adapter any more.", "Aether was put on it with a cable. BlueRetro goes back the same way: see the install guide.", Page: v.Page, Details: v.Details);
        if (v.CanGoBack && !_asked && (_wishFor ??= v.Host) == v.Host) { _asked = true; _session.GoBack(v); }
        return v;
    }

    void Draw(AdapterView v)
    {
        if (v.Step != _view.Step) { Say(null); _sure = false; if (v.Step == AdapterStep.GoingBack) _asked = false; }
        _view = v;
        v = Said(v);
        _start.IsVisible = _goal == Goal.None && MayClose;
        StartOver.IsVisible = _goal != Goal.None && MayClose;
        Line.Text = v.Line;
        Next.Text = v.Next;
        Next.IsVisible = v.Next != "";
        _wifi.IsVisible = v.AskWifi;
        Main.Content = v.Button;
        Look.IsVisible = v.Step == AdapterStep.Installed && v.Button != null;       // nothing is left to do: no big button
        Main.IsVisible = v.Button != null && !Look.IsVisible;
        Main.IsEnabled = true;
        Back.IsVisible = v.CanGoBack;
        Back.IsEnabled = true;
        Page.IsVisible = v.Page != null;
        Bar.IsVisible = v.Progress != null || v.Step is AdapterStep.Starting or AdapterStep.Loading or AdapterStep.GoingBack;
        Bar.IsIndeterminate = v.Progress == null;
        Bar.Value = v.Progress ?? 0;
        Percent.IsVisible = v.Progress != null;
        Percent.Text = v.Progress is { } p ? $"{(int)(p * 100)} %" : "";
        _details.Text = v.Details;
        Rescue.Text = v.WayHome;
        _rescue.IsVisible = v.WayHome != "";
        More.IsVisible = v.Details != "";
        _dot.Bind(Border.BackgroundProperty, v.Step switch
        {
            AdapterStep.Ready or AdapterStep.Installed or AdapterStep.Back => "Acc2",
            AdapterStep.Refused or AdapterStep.Failed or AdapterStep.NoBluetooth => "Warn",
            _ => "Acc",
        });
        var shown = v.Choices ?? [];
        Choices.IsVisible = shown.Count > 0;
        if (!shown.SequenceEqual(Choices.Children.Select(c => (AdapterChoice)c.Tag!)))
        {
            Choices.Children.Clear();
            foreach (var c in shown)
            {
                var b = new Button { Content = c.Text, Tag = c, HorizontalAlignment = HorizontalAlignment.Stretch, Padding = new Thickness(14, 10) };
                b.Click += (_, _) => _session.Choose(c.Id);
                Choices.Children.Add(b);
            }
        }
    }
}
