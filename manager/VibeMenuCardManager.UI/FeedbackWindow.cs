// Aether Card Manager, GPL-3.0-or-later.
// Help > Send feedback: a form that opens a filled-in GitHub issue in the browser. Nothing is sent from here.
using System.Runtime.InteropServices;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input.Platform;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

/// <summary>What the form can fill in from the open card. `Detected` is the console's own DIAG.TXT, or null.</summary>
public sealed record FeedbackContext(string CardText, IReadOnlyList<(string Name, string Details)> Games, ConsoleSetup? Detected = null)
{
    public static readonly FeedbackContext None = new("", []);
}

public sealed class FeedbackWindow : Window
{
    public readonly ComboBox KindBox = new() { ItemsSource = FeedbackForms.All.Select(f => f.Name).ToList(), SelectedIndex = 0, HorizontalAlignment = HorizontalAlignment.Stretch };
    public readonly TextBlock Problem = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn"), TextWrapping = TextWrapping.Wrap };
    public readonly Button OpenButton = new() { Content = "Open on GitHub", IsDefault = true, FontWeight = FontWeight.Bold, Classes = { "primary" } };
    public readonly Expander SetupSection = new() { Header = "Your setup", HorizontalAlignment = HorizontalAlignment.Stretch, Margin = new Thickness(0, 10, 0, 0) };
    public readonly string AetherVersion, CardManagerVersion, Os;
    readonly FeedbackContext _context;
    readonly StackPanel _fields = new() { Spacing = 6 };
    readonly StackPanel _setup = new() { Spacing = 6 };
    readonly TextBlock _intro = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), TextWrapping = TextWrapping.Wrap };
    readonly Dictionary<string, Control> _inputs = [];
    readonly Dictionary<string, Control> _rows = [];
    readonly Dictionary<string, TextBlock> _hints = [];
    /// <summary>"Detected by Aether on ..." at the top of "Your setup"; hidden without DIAG.TXT.</summary>
    public readonly TextBlock DetectedNote = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2"), TextWrapping = TextWrapping.Wrap, IsVisible = false, Margin = new Thickness(0, 4, 0, 0) };
    bool _building, _prefilled;

    /// <summary>The hint shown under a field; "" when there is none.</summary>
    public string Hint(string id) => _hints.TryGetValue(id, out var t) && t.IsVisible ? t.Text ?? "" : "";

    /// <summary>Tests: the last link opened. OpenUrlForTests takes it in place of the browser.</summary>
    public string? LastUrl { get; private set; }
    public Action<string>? OpenUrlForTests;

    public FeedbackKind Kind
    {
        get => FeedbackForms.All[Math.Max(0, KindBox.SelectedIndex)].Kind;
        set => KindBox.SelectedIndex = Array.FindIndex(FeedbackForms.All, f => f.Kind == value);
    }

    /// <summary>The input control of a field.</summary>
    public Control Input(string id) => _inputs[id];

    public bool IsShown(string id) => _rows.TryGetValue(id, out var r) && r.IsVisible;

    /// <summary>Fills a field: a text, an option, or the ticked options as "A; B".</summary>
    public void Set(string id, string value)
    {
        switch (_inputs[id])
        {
            case ComboBox c: c.SelectedItem = value == "" ? null : value; break;
            case TextBox t: t.Text = value; break;
            case Panel p:
                var on = value.Split("; ", StringSplitOptions.RemoveEmptyEntries).ToHashSet();
                foreach (var cb in p.Children.OfType<CheckBox>()) cb.IsChecked = on.Contains(cb.Content as string ?? "");
                break;
        }
        UpdateVisibility();
    }

    string Value(string id) => _inputs.GetValueOrDefault(id) switch
    {
        TextBox t => t.Text ?? "",
        ComboBox c => c.SelectedItem as string ?? "",
        Panel p => string.Join("; ", p.Children.OfType<CheckBox>().Where(cb => cb.IsChecked == true).Select(cb => cb.Content as string)),
        _ => "",
    };

    /// <param name="aetherVersion">The open card's Aether build; null reports the bundled one.</param>
    /// <param name="context">The open card and its games; null when no card is open.</param>
    public FeedbackWindow(string? aetherVersion = null, FeedbackKind kind = FeedbackKind.Bug, FeedbackContext? context = null)
    {
        _context = context ?? FeedbackContext.None;
        AetherVersion = aetherVersion ?? Core.Card.AetherBuild.Bundled(Path.Combine(AppContext.BaseDirectory, "release", "autoboot.iso"));
        CardManagerVersion = Credits.Version;
        Os = $"{RuntimeInformation.OSDescription} ({RuntimeInformation.OSArchitecture})";
        Title = "Send feedback";
        Width = 600; Height = 780; MinWidth = 480; MinHeight = 520;
        AppTheme.ApplyToWindow(this);

        var form = new StackPanel { Spacing = 6, Margin = new Thickness(18, 16, 18, 8) };
        form.Children.Add(new TextBlock { Text = "Send feedback", FontSize = 18, FontWeight = FontWeight.Bold });
        form.Children.Add(new TextBlock { Text = "This opens a new issue on GitHub with your answers filled in. Nothing is sent until you submit it there.",
                                          [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 6) });
        form.Children.Add(new TextBlock { Text = "What is it? *", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 12 });
        form.Children.Add(KindBox);
        form.Children.Add(_intro);
        form.Children.Add(_fields);
        ShowDetectedNote();
        SetupSection.Content = new StackPanel { Children = { DetectedNote, _setup } };
        form.Children.Add(SetupSection);
        form.Children.Add(BuildVersions());
        form.Children.Add(Problem);

        var cancel = new Button { Content = "Cancel", IsCancel = true };
        cancel.Click += (_, _) => Close();
        OpenButton.Click += (_, _) => Submit();
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right,
                                       Margin = new Thickness(18, 8, 18, 16), Children = { cancel, OpenButton } };
        DockPanel.SetDock(buttons, Dock.Bottom);
        Content = new DockPanel { Children = { buttons, new ScrollViewer { Content = form } } };

        KindBox.SelectionChanged += (_, _) => BuildFields();
        Kind = kind;
        BuildFields();
    }

    void ShowDetectedNote()
    {
        if (_context.Detected is not { } detected) return;
        DetectedNote.Text = (detected.WrittenOn is DateTime on ? $"Detected by Aether on {on:yyyy-MM-dd HH:mm}" : "Detected by Aether")
                            + " — check and correct anything below."
                            + (detected.IsNewerFormat ? " (Made by a newer Aether: some of what it found may not be shown here.)" : "");
        DetectedNote.IsVisible = true;
    }

    /// <summary>The versions that go into every report.</summary>
    Grid BuildVersions()
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("150,*"), RowDefinitions = new RowDefinitions("Auto,Auto,Auto"), RowSpacing = 2, Margin = new Thickness(0, 10, 0, 0) };
        int row = 0;
        foreach (var (label, value) in new[] { ("Aether", AetherVersion), ("Card Manager", CardManagerVersion), ("Operating system", Os) })
        {
            var labelText = new TextBlock { Text = label, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 12 };
            var valueText = new TextBlock { Text = value, FontSize = 12, TextWrapping = TextWrapping.Wrap };
            Grid.SetRow(labelText, row); Grid.SetRow(valueText, row); Grid.SetColumn(valueText, 1);
            grid.Children.Add(labelText); grid.Children.Add(valueText);
            row++;
        }
        return grid;
    }

    Control MakeInput(FeedbackField field)
    {
        if (field.Checks) return MakeCheckBoxes(field);
        if (field.Id == "game") return MakeGameBox(field);
        if (field.Choices != null)
        {
            var choice = new ComboBox { ItemsSource = field.Choices, PlaceholderText = field.Placeholder == "" ? "Choose" : field.Placeholder, HorizontalAlignment = HorizontalAlignment.Stretch };
            choice.SelectionChanged += (_, _) => UpdateVisibility();
            return choice;
        }
        return new TextBox { PlaceholderText = field.Placeholder, AcceptsReturn = field.Multi, TextWrapping = TextWrapping.Wrap,
                             MinHeight = field.Multi ? 64 : 0, MaxHeight = field.Multi ? 160 : double.PositiveInfinity };
    }

    WrapPanel MakeCheckBoxes(FeedbackField field)
    {
        var panel = new WrapPanel();
        foreach (var choice in field.Choices!)
        {
            var box = new CheckBox { Content = choice, Margin = new Thickness(0, 0, 12, 2) };
            box.IsCheckedChanged += (_, _) => UpdateVisibility();
            panel.Children.Add(box);
        }
        return panel;
    }

    /// <summary>The open card's games; picking one fills in its details.</summary>
    ComboBox MakeGameBox(FeedbackField field)
    {
        var games = _context.Games;
        var box = new ComboBox { ItemsSource = games.Select(x => x.Name).ToList(), PlaceholderText = games.Count > 0 ? field.Placeholder : "Open a card to pick one of its games",
                                 HorizontalAlignment = HorizontalAlignment.Stretch, IsEnabled = games.Count > 0 };
        box.SelectionChanged += (_, _) =>
        {
            if (_building || _inputs.GetValueOrDefault("game-details") is not TextBox details) return;
            details.Text = box.SelectedIndex >= 0 ? games[box.SelectedIndex].Details : "";
        };
        return box;
    }

    /// <summary>Builds the chosen type's fields; answers already given carry over by id.</summary>
    void BuildFields()
    {
        var kept = _inputs.Keys.ToDictionary(k => k, Value);
        var form = FeedbackForms.For(Kind);
        _building = true;
        _intro.Text = form.Intro;
        _fields.Children.Clear(); _setup.Children.Clear();
        _inputs.Clear(); _rows.Clear();
        Problem.Text = "";
        string group = "";
        foreach (var field in form.All)
        {
            if (field.Group != "" && field.Group != group)
            {
                group = field.Group;
                _setup.Children.Add(new TextBlock { Text = group.ToUpperInvariant(), FontSize = 10.5, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"),
                                                    LetterSpacing = 1.2, Margin = new Thickness(0, 12, 0, 0) });
            }
            (field.Group == "" ? _fields : _setup).Children.Add(BuildRow(field));
        }
        foreach (var (id, value) in kept) if (value != "" && _inputs.ContainsKey(id)) Set(id, value);
        FillInFromCard();
        // a bug or UX report needs some of these fields
        SetupSection.IsExpanded = Kind != FeedbackKind.Feature;
        _building = false;
        UpdateVisibility();
    }

    /// <summary>A field's label, help, input and hint.</summary>
    StackPanel BuildRow(FeedbackField field)
    {
        var input = MakeInput(field);
        var row = new StackPanel { Spacing = 2 };
        row.Children.Add(new TextBlock { Text = field.Label + (field.Required ? " *" : ""), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 12, Margin = new Thickness(0, 6, 0, 0) });
        if (field.Help != "") row.Children.Add(new TextBlock { Text = field.Help, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, Opacity = 0.85, TextWrapping = TextWrapping.Wrap });
        row.Children.Add(input);
        var hint = new TextBlock { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, TextWrapping = TextWrapping.Wrap, IsVisible = false };
        row.Children.Add(hint);
        _hints[field.Id] = hint;
        _inputs[field.Id] = input;
        _rows[field.Id] = row;
        return row;
    }

    void FillInFromCard()
    {
        if (_inputs.GetValueOrDefault("card") is TextBox card && (card.Text ?? "") == "") card.Text = _context.CardText;
        // Fill in DIAG.TXT's answers once and only into empty fields, so that the player's own edits stay.
        if (!_prefilled && _context.Detected is { } detected)
        {
            _prefilled = true;
            foreach (var (id, value) in DetectedSetup.Values(detected))
                if (_inputs.ContainsKey(id) && Value(id) == "") Set(id, value);
        }
        foreach (var id in new[] { "port1", "port2" })
        {
            var port = id == "port1" ? _context.Detected?.Port1 : _context.Detected?.Port2;
            if (_hints.TryGetValue(id, out var hint) && port is { IsMultitap: false, Devices: ["PAD"] or ["pad"] })
            {
                hint.Text = "Detected: Control Pad " + DetectedSetup.PadHint;
                hint.IsVisible = true;
            }
        }
    }

    void UpdateVisibility()
    {
        if (_building) return;
        foreach (var field in FeedbackForms.For(Kind).All)
            if (_rows.TryGetValue(field.Id, out var row)) row.IsVisible = FeedbackForms.Shown(field, Value);
    }

    public FeedbackReport Report() => new(Kind, _inputs.Keys.ToDictionary(k => k, Value), AetherVersion, CardManagerVersion, Os,
                                          _context.Detected is { } detected ? DetectedSetup.RawText(detected) : "");

    /// <summary>Opens the filled-in issue and closes, or names the required fields that are empty.</summary>
    public bool Submit()
    {
        var report = Report();
        var missing = report.Missing();
        if (missing.Count > 0) { Problem.Text = "Please fill in: " + string.Join(", ", missing) + "."; SetupSection.IsExpanded = true; return false; }
        var (url, truncated) = FeedbackUrl.Build(report);
        LastUrl = url;
        (OpenUrlForTests ?? AboutWindow.OpenUrl)(url);
        if (truncated)
        {
            // the clipboard gets the whole text, for when the link had to be cut
            _ = Clipboard?.SetTextAsync(report.Body());
            Problem.Text = "The report was long, so the issue page has the first part. The full report is on the clipboard: paste it there.";
            return true;
        }
        Close();
        return true;
    }
}
