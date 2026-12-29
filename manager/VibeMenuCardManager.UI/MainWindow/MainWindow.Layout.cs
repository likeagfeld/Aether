// Aether Card Manager, GPL-3.0-or-later.
// The main window's frame: its icon, header and status line, and what goes where.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform;
using VibeMenuCardManager.Core.About;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>The window's icon; null when the build has none.</summary>
    static readonly Lazy<WindowIcon?> AppIcon = new(() =>
    {
        try { using var s = AssetLoader.Open(new Uri("avares://AetherCardManager/Assets/icon.ico")); return new WindowIcon(s); }
        catch (Exception e) when (e is FileNotFoundException or IOException) { return null; }
    });

    /// <summary>Tests: true when the icon was found in the program.</summary>
    public static bool IconLoaded => AppIcon.Value != null;

    /// <summary>The Aether mark in the row under the system's title bar.</summary>
    static readonly Lazy<Bitmap?> AppLogoBitmap = new(() =>
    {
        try { using var s = AssetLoader.Open(new Uri("avares://AetherCardManager/Assets/header_mark.png")); return new Bitmap(s); }
        catch (Exception e) when (e is FileNotFoundException or IOException or NotSupportedException or ArgumentException) { return null; }
    });

    /// <summary>Styles this window only; the other windows style themselves.</summary>
    void ApplyTheme()
    {
        AppTheme.ApplyToWindow(this);
        foreach (var list in new ListBox[] { ViewsList, GameList, CoversList }) AppTheme.ApplyToList(list);
    }

    Control BuildLayout()
    {
        var menu = BuildMenu();
        var topBar = BuildTopBar();
        FillEditMenu();
        WireToolbar();
        // The lobby tick box has a row of its own: in the bar it pushed other controls out of the window.
        LobbyBox.HorizontalAlignment = HorizontalAlignment.Right;
        LobbyBox.Margin = new Thickness(8, 0, 16, 4);
        var panes = BuildPanes();

        var root = new DockPanel();
        AddDocked(root, Dock.Top, BuildHeader());
        AddDocked(root, Dock.Top, menu);
        AddDocked(root, Dock.Bottom, BuildStatusBar());
        AddDocked(root, Dock.Top, topBar);
        AddDocked(root, Dock.Top, LobbyBox);
        AddDocked(root, Dock.Top, UpdateBanner);
        AddDocked(root, Dock.Top, NotSystemDrive);
        root.Children.Add(panes);
        return root;
    }

    /// <summary>The row with the mark, the program's name and its version.</summary>
    static Border BuildHeader() => new()
    {
        [!Border.BackgroundProperty] = AppTheme.Dyn("HeaderBarBg"), BorderThickness = new Thickness(0, 0, 0, 1), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"),
        Padding = new Thickness(14, 8),
        Child = new StackPanel
        {
            Orientation = Orientation.Horizontal, Spacing = 10,
            Children =
            {
                HeaderLogo(),
                new TextBlock { Text = $"{Credits.Product}", FontWeight = FontWeight.Bold, FontSize = 15, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2"), VerticalAlignment = VerticalAlignment.Center },
                new TextBlock { Text = Credits.Version, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center },
            },
        },
    };

    /// <summary>The Aether mark. It is drawn for a dark header, so the Light theme uses its shape filled with blue.</summary>
    static Control HeaderLogo()
    {
        if (AppLogoBitmap.Value is not Bitmap logo) return new Panel { IsVisible = false };
        return new Panel
        {
            Width = 44, Height = 26.5,
            Children =
            {
                new Image { Source = logo, [!IsVisibleProperty] = AppTheme.Dyn("IsDark") },
                new Border { [!Border.BackgroundProperty] = AppTheme.Dyn("Acc"), [!IsVisibleProperty] = AppTheme.Dyn("IsLight"),
                             OpacityMask = new ImageBrush(logo) { Stretch = Stretch.Uniform } },
            },
        };
    }

    Grid BuildStatusBar()
    {
        // The status line shares one row with the counts. It is cut off, not wrapped, so its tooltip carries the whole text.
        var bar = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*,Auto,Auto,Auto,Auto"), Margin = new Thickness(8, 4) };
        Status.TextWrapping = Avalonia.Media.TextWrapping.NoWrap;
        Status.TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis;
        Status.Margin = new Thickness(12, 0);
        Status.PropertyChanged += (_, e) => { if (e.Property == TextBlock.TextProperty) ToolTip.SetTip(Status, Status.Text); };
        WorkBar.Margin = new Thickness(8, 0, 4, 0);
        UnsavedText.Margin = Progress.Margin = new Thickness(12, 0, 0, 0);
        AddColumns(bar, CountsText, Status, UnsavedText, Progress, WorkBar, CancelButton);
        bar.Bind(Border.BackgroundProperty, "HeaderBg");
        return bar;
    }
}
