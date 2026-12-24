// Aether Card Manager, GPL-3.0-or-later.
// "Menu settings…": the console menu's own Settings (SETTINGS.INI) on the PC, with exactly the menu's keys, values and
// defaults (Core.Formats.MenuSettings, a port of menu/src/settings.c). The button map stays a permutation, as on the
// console: giving an action a button another action has swaps the two. Done stages the settings (one Ctrl+Z); Save
// changes writes them with the menu's own merge, keeping every other line of the file.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed class SettingsWindow : Window
{
    public MenuSettings Value { get; private set; }
    /// <summary>The settings when Done was pressed with a change (null: cancelled or unchanged).</summary>
    public MenuSettings? Result { get; private set; }
    readonly MenuSettings _start;
    readonly StackPanel _panel = new() { Spacing = 6, Margin = new Thickness(16) };
    readonly IReadOnlyList<string> _themes, _genres;

    public const string SavesOtherTip = "Aether is launched from another menu on this card. Off: games use the saves now in the console";
    readonly bool _otherMenu;

    /// <param name="otherMenu">the card launches Aether from another menu: the Per-game saves switch is that mode's
    /// own choice (off until turned on), and the main-menu choice is left as it is.</param>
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

    /// <summary>The Per-game saves switch (tests).</summary>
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
        Section("Look and sound");
        var themes = _themes.Contains(v.Theme, StringComparer.OrdinalIgnoreCase) ? _themes : [.. _themes, v.Theme];
        Row("Theme", Pick(themes, themes.ToList().FindIndex(t => string.Equals(t, v.Theme, StringComparison.OrdinalIgnoreCase)), i => Value = Value with { Theme = themes[i] }));
        Row("Music", Switch(v.Music, b => Value = Value with { Music = b }));
        Row("Music volume", Pick([.. Enumerable.Range(1, 10).Select(n => n.ToString(System.Globalization.CultureInfo.InvariantCulture))], v.MusicVol - 1,
                                 i => Value = Value with { MusicVol = i + 1 }), "10 is the full level; each step down is 3 dB quieter");
        if (MainWindow.MusicSettingsRow() is { } music) Row(VibeMenuCardManager.Core.Music.MusicText.Title, music);   // the music file itself
        Row("Sound effects", Switch(v.Sfx, b => Value = Value with { Sfx = b }));
        Row("Clock", Pick(["12 hour", "24 hour"], v.Clock24 ? 1 : 0, i => Value = Value with { Clock24 = i == 1 }));
        Row("Animations", Pick(["Full", "Reduced", "Off"], v.Anim, i => Value = Value with { Anim = i }));
        Row("Screen margin (overscan)", Pick(["Off", "8 px", "16 px", "24 px"], v.Overscan, i => Value = Value with { Overscan = i }),
            "The margin the menu keeps clear of the screen's edge; 8 px is the layout as designed");
        Row("Screensaver", Pick(["Off", "1 minute", "3 minutes", "5 minutes"], Array.IndexOf(MenuSettings.SaverMinutes, v.SaverMin) is int si and >= 0 ? si : 3,
                                i => Value = Value with { SaverMin = MenuSettings.SaverMinutes[i] }));

        Section("Game list");
        Row("Sort", Pick(["A-Z", "Genre", "Region", "Year"], v.Sort, i => Value = Value with { Sort = i }));
        var genres = new List<string> { "All genres" };
        genres.AddRange(_genres);
        if (v.FilterGenre != "" && !_genres.Contains(v.FilterGenre)) genres.Add(v.FilterGenre);
        Row("Genre filter", Pick(genres, v.FilterGenre == "" ? 0 : genres.IndexOf(v.FilterGenre), i => Value = Value with { FilterGenre = i == 0 ? "" : genres[i] }));
        var regions = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 };
        for (int b = 0; b < 5; b++)
        {
            int bit = 1 << b;
            var cb = new CheckBox { Content = "JTUEB"[b].ToString(), IsChecked = (v.FilterRegion & bit) != 0 };
            cb.IsCheckedChanged += (_, _) => Value = Value with { FilterRegion = cb.IsChecked == true ? Value.FilterRegion | bit : Value.FilterRegion & ~bit };
            regions.Children.Add(cb);
        }
        Row("Region filter", regions, "None ticked: every region. Several: any of them");
        Row("Start on the last game played", Switch(v.Reselect, b => Value = Value with { Reselect = b }));

        Section("Launching games");
        Row("Loader", Pick(["Auto", "CWX", "JHL"], v.Loader, i => Value = Value with { Loader = i }), "Auto uses the game's compatibility hint, else CWX; a game's own choice wins");
        Row("In-game reset", Switch(v.Igr, b => Value = Value with { Igr = b }), "A+B+C+Start inside a game goes back to Aether, where the loader supports it");
        if (_otherMenu) Row("Per-game saves", SavesSwitch = Switch(v.SavesOther, b => Value = Value with { SavesOther = b }), SavesOtherTip);
        else Row("Per-game saves", SavesSwitch = Switch(v.Saves, b => Value = Value with { Saves = b }));
        Row("A slot's first use", Pick(["Move", "Share"], v.SavesFirst == 1 ? 0 : 1, i => Value = Value with { SavesFirst = i == 0 ? 1 : 2 }),
            "Share: the slot starts with a copy of the general saves. Move: it takes them");
        Row("Cheats", Switch(v.Cheats, b => Value = Value with { Cheats = b }));
        Row("Firmware check", Switch(v.FwCheck, b => Value = Value with { FwCheck = b }), "Warn when the Satiator firmware is older than the oldest one Aether was tested on");

        Section("Buttons");
        _panel.Children.Add(new TextBlock { Text = "Each action has its own button; giving one a button another has swaps the two. Start, the D-pad and A+B+C+Start are fixed.",
                                            TextWrapping = TextWrapping.Wrap, FontSize = 11.5, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
        var buttons = MenuSettings.Buttons.Select(c => c.ToString()).ToList();
        for (int a = 0; a < MenuSettings.PadKeys.Length; a++)
        {
            int act = a;
            Row(MenuSettings.PadLabels[a], Pick(buttons, MenuSettings.Buttons.IndexOf(v.Pad[a]), i =>
            {
                if (Value.Pad[act] == MenuSettings.Buttons[i]) return;
                Value = Value.Assign(act, MenuSettings.Buttons[i]);
                Avalonia.Threading.Dispatcher.UIThread.Post(Build);     // the swapped action's box shows its new button
            }));
        }
    }
}
