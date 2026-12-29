// Aether Card Manager, GPL-3.0-or-later.
// "Menu settings…": the console menu's settings, a row for each that has a section in contract/settings.json.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed class SettingsWindow : Window
{
    public MenuSettings Value { get; private set; }
    /// <summary>The changed settings when Done was pressed; null when cancelled or unchanged.</summary>
    public MenuSettings? Result { get; private set; }
    readonly MenuSettings _start;
    readonly StackPanel _panel = new() { Spacing = 6, Margin = new Thickness(16) };
    readonly IReadOnlyList<string> _themes, _genres;

    readonly bool _otherMenu;

    /// <param name="otherMenu">The card starts Aether from another menu: "Per-game saves" is then that mode's own setting,
    /// and the main-menu one stays as it is.</param>
    public SettingsWindow(MenuSettings start, IReadOnlyList<string> themes, IReadOnlyList<string> genres, bool otherMenu = false)
    {
        _otherMenu = otherMenu;
        _start = Value = start;
        _themes = themes; _genres = genres;
        Title = "Menu settings";
        Width = 620; Height = 720; MinWidth = 520; MinHeight = 480;
        AppTheme.ApplyToWindow(this);
        var done = new Button { Content = "Done (written on Save changes)", Classes = { "primary" } };
        var reset = new Button { Content = "Menu defaults" };
        var cancel = new Button { Content = "Cancel" };
        done.Click += (_, _) => { Done(); Close(); };
        reset.Click += (_, _) => { Value = new MenuSettings(); Build(); };
        cancel.Click += (_, _) => Close();
        var foot = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right,
                                    Margin = new Thickness(16, 8, 16, 12), Children = { reset, cancel, done } };
        var root = new DockPanel();
        DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(foot);
        root.Children.Add(new ScrollViewer { Content = _panel });
        Content = root;
        Build();
    }

    public void Set(MenuSettings s) { Value = s; Build(); }

    public void Done() { if (!Value.SameAs(_start)) Result = Value; }

    void Section(string t) => _panel.Children.Add(new TextBlock { Text = t.ToUpperInvariant(), FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1,
                                                                  Margin = new Thickness(0, 12, 0, 2), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });

    void Row(string label, Control c, string? tip = null)
    {
        var g = new Grid { ColumnDefinitions = new ColumnDefinitions("200,*") };
        var l = new TextBlock { Text = label, VerticalAlignment = VerticalAlignment.Center };
        if (tip != null) ToolTip.SetTip(l, tip);
        Grid.SetColumn(c, 1);
        c.HorizontalAlignment = HorizontalAlignment.Left;
        g.Children.Add(l); g.Children.Add(c);
        _panel.Children.Add(g);
    }

    ComboBox Pick(IReadOnlyList<string> items, int index, Action<int> set)
    {
        var c = new ComboBox { ItemsSource = items, SelectedIndex = Math.Clamp(index, 0, items.Count - 1), MinWidth = 160 };
        c.SelectionChanged += (_, _) => { if (c.SelectedIndex >= 0) set(c.SelectedIndex); };
        return c;
    }

    /// <summary>Tests: the "Per-game saves" switch.</summary>
    public ToggleSwitch? SavesSwitch { get; private set; }

    ToggleSwitch Switch(bool on, Action<bool> set)
    {
        var t = new ToggleSwitch { IsChecked = on, OnContent = "On", OffContent = "Off" };
        t.IsCheckedChanged += (_, _) => set(t.IsChecked == true);
        return t;
    }

    void Build()
    {
        _panel.Children.Clear();
        var v = Value;
        if (v.Note != null)
            _panel.Children.Add(new TextBlock { Text = v.Note, TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") });
        foreach (var (title, text) in MenuSettings.Sections)
        {
            Section(title);
            if (text != null)
                _panel.Children.Add(new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, FontSize = 11.5, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
            foreach (var d in MenuSettings.All.Where(d => d.Section == title)) SettingRow(d);
        }
    }

    void SettingRow(Setting d)
    {
        if (d.Key == "saves" && _otherMenu) d = MenuSettings.All.Single(o => o.Key == "saves_other");
        Control c = d.Kind switch
        {
            SettingKind.Text when d.Key == "theme" => ThemePick(d),
            SettingKind.Text when d.Key == "filter_genre" => GenrePick(d),
            SettingKind.Text => throw new NotSupportedException($"{d.Key}: a text needs a row of its own here"),
            SettingKind.Regions => RegionBoxes(d),
            SettingKind.Button => ButtonPick(d),
            SettingKind.Number => Pick([.. Enumerable.Range(d.Min, d.Max - d.Min + 1).Select(n => n.ToString(System.Globalization.CultureInfo.InvariantCulture))],
                                       d.Get(Value) - d.Min, i => Value = d.Set(Value, d.Min + i)),
            SettingKind.Switch when d.Choices == Setting.OffOn => Switch(d.Get(Value) != 0, on => Value = d.Set(Value, on ? 1 : 0)),
            _ => ChoicePick(d),
        };
        if (d.Key is "saves" or "saves_other") SavesSwitch = (ToggleSwitch)c;
        Row(d.Label, c, d.Tip);
        if (d.Key == "music_vol" && MainWindow.MusicSettingsRow() is { } music) Row(VibeMenuCardManager.Core.Music.MusicText.Title, music);   // the music file itself
    }

    ComboBox ChoicePick(Setting d)
    {
        var offered = d.Choices.Where(c => c.Label != null).ToList();
        int now = offered.FindIndex(c => c.Number == d.Get(Value));
        if (now < 0) now = offered.FindIndex(c => c.Number == d.Default);
        return Pick([.. offered.Select(c => c.Label!)], now, i => Value = d.Set(Value, offered[i].Number));
    }

    /// <summary>The themes on the card, and the one in the settings when it is not among them.</summary>
    ComboBox ThemePick(Setting d)
    {
        string now = d.GetText(Value);
        var themes = _themes.Contains(now, StringComparer.OrdinalIgnoreCase) ? _themes : [.. _themes, now];
        return Pick(themes, themes.ToList().FindIndex(t => string.Equals(t, now, StringComparison.OrdinalIgnoreCase)), i => Value = d.SetText(Value, themes[i]));
    }

    ComboBox GenrePick(Setting d)
    {
        string now = d.GetText(Value);
        var genres = new List<string> { "All genres" };
        genres.AddRange(_genres);
        if (now != "" && !_genres.Contains(now)) genres.Add(now);
        return Pick(genres, now == "" ? 0 : genres.IndexOf(now), i => Value = d.SetText(Value, i == 0 ? "" : genres[i]));
    }

    StackPanel RegionBoxes(Setting d)
    {
        var regions = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 };
        for (int b = 0; b < 5; b++)
        {
            int bit = 1 << b;
            var cb = new CheckBox { Content = "JTUEB"[b].ToString(), IsChecked = (d.Get(Value) & bit) != 0 };
            cb.IsCheckedChanged += (_, _) => Value = d.Set(Value, cb.IsChecked == true ? d.Get(Value) | bit : d.Get(Value) & ~bit);
            regions.Children.Add(cb);
        }
        return regions;
    }

    ComboBox ButtonPick(Setting d)
    {
        int action = MenuSettings.All.Where(o => o.Kind == SettingKind.Button).ToList().IndexOf(d);
        return Pick([.. MenuSettings.Buttons.Select(c => c.ToString())], d.Get(Value), i =>
        {
            if (d.Get(Value) == i) return;
            Value = Value.Assign(action, MenuSettings.Buttons[i]);
            Avalonia.Threading.Dispatcher.UIThread.Post(Build);     // giving a button to one action swaps it with another's: show that one's new button too
        });
    }
}
