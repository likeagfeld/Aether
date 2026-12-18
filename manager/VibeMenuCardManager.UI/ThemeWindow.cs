// Aether Card Manager, GPL-3.0-or-later.
// "Make a theme from a picture…": an image becomes a menu theme (Core.Art.ThemeMaker: BG.BIN + THEME.INI), previewed
// as the menu draws it -- the 320 x 224 background as BG.BIN holds it (255 colours, RGB555), a list panel in the panel
// colour at its opacity, text, highlight and cursor in theirs. Add stages it for /aether/THEMES/<name>/ (written at
// Save changes; an existing theme is never written over), and can make it the menu's theme.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed class ThemeWindow : Window
{
    readonly IReadOnlyCollection<string> _taken;
    readonly Func<Task<RgbaImage?>>? _pick;
    RgbaImage? _picture;
    byte[]? _bg;
    public readonly TextBox NameBox = new() { PlaceholderText = "Theme name (folder name, 31 characters at most)", Width = 280 };
    public readonly TextBox AuthorBox = new() { PlaceholderText = "Your name (optional)", Width = 280 };
    public readonly TextBox TextBox_ = new() { Width = 90 }, TextHiBox = new() { Width = 90 }, PanelBox = new() { Width = 90 }, CursorBox = new() { Width = 90 };
    public readonly Slider AlphaSlider = new() { Minimum = 0, Maximum = 100, Width = 200, Value = 55 };
    public readonly CheckBox UseNow = new() { Content = "Make it the menu's theme", IsChecked = true };
    public readonly Canvas Preview = new() { Width = 640, Height = 448, ClipToBounds = true };
    public readonly TextBlock Hint = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button AddButton = new() { Content = "Add theme (written on Save changes)", Classes = { "primary" }, IsEnabled = false };

    /// <summary>The theme to stage, and whether to make it the menu's theme (null: cancelled).</summary>
    public (StagedTheme Theme, bool UseNow)? Result { get; private set; }

    public ThemeWindow(IReadOnlyCollection<string> takenNames, Func<Task<RgbaImage?>>? pickImage)
    {
        _taken = takenNames; _pick = pickImage;
        Title = "Make a theme from a picture";
        Width = 1040; Height = 640; MinWidth = 900; MinHeight = 560;
        AppTheme.ApplyToWindow(this);
        var c = new ThemeColors();
        (TextBox_.Text, TextHiBox.Text, PanelBox.Text, CursorBox.Text) = (c.Text, c.TextHi, c.Panel, c.Cursor);
        var pick = new Button { Content = "Choose a picture…" };
        var fromPic = new Button { Content = "Colours from the picture" };
        var cancel = new Button { Content = "Cancel" };
        pick.Click += async (_, _) => { if (_pick != null && await _pick() is RgbaImage img) SetPicture(img); };
        fromPic.Click += (_, _) => { if (_picture != null) SetColors(ThemeMaker.FromPicture(_picture)); };
        cancel.Click += (_, _) => Close();
        AddButton.Click += (_, _) => { if (Commit() != null) Close(); };
        foreach (var b in new[] { NameBox, TextBox_, TextHiBox, PanelBox, CursorBox })
            b.PropertyChanged += (_, e) => { if (e.Property == TextBox.TextProperty) Refresh(); };
        AlphaSlider.PropertyChanged += (_, e) => { if (e.Property == Avalonia.Controls.Primitives.RangeBase.ValueProperty) Refresh(); };
        static Control Row(string l, Control c) => new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children =
            { new TextBlock { Text = l, Width = 120, VerticalAlignment = VerticalAlignment.Center }, c } };
        var side = new StackPanel { Spacing = 8, Width = 330, Children =
        {
            pick, Row("Name", NameBox), Row("Author", AuthorBox),
            Row("Text", TextBox_), Row("Highlight", TextHiBox), Row("Panel", PanelBox), Row("Cursor", CursorBox),
            Row("Panel opacity", AlphaSlider), fromPic, UseNow, Hint,
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { cancel, AddButton } },
        } };
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*"), Margin = new Thickness(16), ColumnSpacing = 16 };
        var frame = new Border { Child = Preview, BorderThickness = new Thickness(1), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"), VerticalAlignment = VerticalAlignment.Top };
        Grid.SetColumn(side, 1);
        grid.Children.Add(frame); grid.Children.Add(side);
        Content = grid;
        Refresh();
    }

    public void SetPicture(RgbaImage img)
    {
        _picture = img;
        _bg = ThemeMaker.EncodeBg(img, MainWindow.BuildDate(DateTime.Now));
        Refresh();
    }

    public void SetColors(ThemeColors c)
    {
        (TextBox_.Text, TextHiBox.Text, PanelBox.Text, CursorBox.Text) = (c.Text, c.TextHi, c.Panel, c.Cursor);
        AlphaSlider.Value = c.PanelAlpha;
        Refresh();
    }

    ThemeColors Colors => new((TextBox_.Text ?? "").Trim().TrimStart('#'), (TextHiBox.Text ?? "").Trim().TrimStart('#'),
                              (PanelBox.Text ?? "").Trim().TrimStart('#'), (CursorBox.Text ?? "").Trim().TrimStart('#'), (int)Math.Round(AlphaSlider.Value));

    string? Problem()
    {
        string name = ThemeMaker.CleanName(NameBox.Text ?? "");
        if (_bg == null) return "Choose a picture.";
        if (name == "") return "Give the theme a name.";
        if (_taken.Contains(name, StringComparer.OrdinalIgnoreCase)) return $"A theme called {name} is already on the card: pick another name.";
        try { ThemeMaker.ThemeIni(name, "", Colors); }
        catch (ArgumentException e) { return char.ToUpperInvariant(e.Message[0]) + e.Message[1..] + "."; }
        return null;
    }

    static IBrush Brush(string hex, double alpha = 1) =>
        hex.Length == 6 && hex.All(Uri.IsHexDigit)
            ? new SolidColorBrush(Color.FromArgb((byte)(alpha * 255), Convert.ToByte(hex[..2], 16), Convert.ToByte(hex[2..4], 16), Convert.ToByte(hex[4..], 16)))
            : Brushes.Magenta;

    void Refresh()
    {
        Preview.Children.Clear();
        if (_bg != null)
        {
            var img = ThemeMaker.DecodeBg(_bg);
            var wb = new WriteableBitmap(new PixelSize(img.W, img.H), new Vector(96, 96), PixelFormat.Rgba8888, AlphaFormat.Unpremul);
            using (var fb = wb.Lock()) System.Runtime.InteropServices.Marshal.Copy(img.Rgba, 0, fb.Address, img.Rgba.Length);
            Preview.Children.Add(new Image { Source = wb, Width = 640, Height = 448, Stretch = Stretch.Fill });
        }
        else Preview.Children.Add(new TextBlock { Text = "Choose a picture to see the theme", Margin = new Thickness(200, 210, 0, 0), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
        var c = Colors;
        var panel = new Border { Width = 360, Height = 336, Background = Brush(c.Panel, c.PanelAlpha / 100.0), CornerRadius = new CornerRadius(6) };
        Canvas.SetLeft(panel, 24); Canvas.SetTop(panel, 56);
        Preview.Children.Add(panel);
        string[] rows = ["Panzer Dragoon Saga", "Radiant Silvergun", "Guardian Heroes", "NiGHTS into Dreams", "Policenauts"];
        for (int i = 0; i < rows.Length; i++)
        {
            if (i == 1)
            {
                var cur = new Border { Width = 344, Height = 30, Background = Brush(c.Cursor, 0.85), CornerRadius = new CornerRadius(4) };
                Canvas.SetLeft(cur, 32); Canvas.SetTop(cur, 70 + 38 * i);
                Preview.Children.Add(cur);
            }
            var t = new TextBlock { Text = rows[i], FontSize = 18, Foreground = Brush(i == 1 ? c.TextHi : c.Text) };
            Canvas.SetLeft(t, 44); Canvas.SetTop(t, 73 + 38 * i);
            Preview.Children.Add(t);
        }
        string? why = Problem();
        AddButton.IsEnabled = why == null;
        Hint.Text = why ?? $"Saved as /aether/THEMES/{ThemeMaker.CleanName(NameBox.Text ?? "")}/ (THEME.INI and BG.BIN, {ThemeMaker.FileSize:N0} bytes).";
        Hint[!TextBlock.ForegroundProperty] = AppTheme.Dyn(why == null ? "Muted" : "Warn");
    }

    public (StagedTheme Theme, bool UseNow)? Commit()
    {
        Refresh();
        if (Problem() != null || _bg == null) return null;
        string name = ThemeMaker.CleanName(NameBox.Text ?? "");
        string ini = ThemeMaker.ThemeIni(name, (AuthorBox.Text ?? "").Trim(), Colors);
        return Result = (new StagedTheme(name, System.Text.Encoding.ASCII.GetBytes(ini), _bg), UseNow.IsChecked == true);
    }
}
