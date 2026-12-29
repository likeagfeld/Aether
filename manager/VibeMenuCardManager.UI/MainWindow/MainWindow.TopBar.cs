// Aether Card Manager, GPL-3.0-or-later.
// The main window's toolbar: the open card, the search box and the buttons.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    Control BuildTopBar()
    {
        var cardChip = BuildCardChip();
        SetToolbarTips();
        var searchArea = BuildSearchArea();
        var buttons = BuildToolbarButtons();
        DockPanel.SetDock(cardChip, Dock.Left);
        DockPanel.SetDock(buttons, Dock.Right);
        return new DockPanel { Margin = new Thickness(8, 6), Children = { cardChip, buttons, searchArea } };
    }

    /// <summary>The box with the open card's name and the list of drives.</summary>
    Border BuildCardChip()
    {
        // The dot is green only when a card is open and was read.
        _cardDot = new Border { Width = 10, Height = 10, CornerRadius = new CornerRadius(5), [!Border.BackgroundProperty] = AppTheme.Dyn("Placeholder"),
                                VerticalAlignment = VerticalAlignment.Center };
        var cardChipLabels = new StackPanel { Children = { CardChipLabel, CardChipSubtitle } };
        // Styled here and not in the shared style: only these two look like this.
        DrivePicker.Background = Brushes.Transparent; DrivePicker.BorderThickness = new Thickness(0);
        DrivePicker.Bind(TextBlock.ForegroundProperty, "Muted"); DrivePicker.MinWidth = 0; DrivePicker.Padding = new Thickness(6, 0);
        DrivePicker.HorizontalContentAlignment = HorizontalAlignment.Left;
        // A long volume label must not push the search box out of the toolbar.
        DrivePicker.MaxWidth = 150;
        DrivePicker.ItemTemplate = new Avalonia.Controls.Templates.FuncDataTemplate<object>((item, _) =>
            new TextBlock { Text = item?.ToString(), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), MaxWidth = 150,
                            TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis });
        RefreshDrives.Content = "⟳"; RefreshDrives.Width = 28; RefreshDrives.Padding = new Thickness(0);
        return new Border
        {
            // a small margin, so that this box does not make the whole top row taller
            Classes = { "pane" }, Padding = new Thickness(10, 3), VerticalAlignment = VerticalAlignment.Center,
            Child = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, VerticalAlignment = VerticalAlignment.Center,
                                     Children = { _cardDot, cardChipLabels, DrivePicker, RefreshDrives } },
        };
    }

    void SetToolbarTips()
    {
        ToolTip.SetTip(RefreshDrives, "Refresh the drive list");
        ToolTip.SetTip(ListModeButton, "Show the games as a list");
        ToolTip.SetTip(CoversModeButton, "Show the games as a wall of covers");
        ToolTip.SetTip(SaveChangesButton, "No unsaved changes");
        // these two are often disabled, and their tooltips say why
        ToolTip.SetShowOnDisabled(PrepareCardButton, true);
        ToolTip.SetShowOnDisabled(SaveChangesButton, true);
    }

    /// <summary>The search box. It grows with the window up to 420 px, beside the card's controls.</summary>
    Grid BuildSearchArea()
    {
        // The "Ctrl F" hint only lies over the box: a click must reach the box under it.
        var searchHint = new Border
        {
            [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), CornerRadius = new CornerRadius(5), Padding = new Thickness(6, 1),
            Margin = new Thickness(0, 0, 6, 0), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center,
            IsHitTestVisible = false,
            Child = new TextBlock { Text = "Ctrl F", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, FontWeight = FontWeight.SemiBold },
        };
        var searchBoxArea = new Grid { MinWidth = 140, HorizontalAlignment = HorizontalAlignment.Stretch, Margin = new Thickness(10, 0, 10, 0),
                                       VerticalAlignment = VerticalAlignment.Center, Children = { SearchBox, searchHint } };
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.F, KeyModifiers.Control), Command = new RelayCommand(() => SearchBox.Focus()) });
        return new Grid { ColumnDefinitions = { new ColumnDefinition(1, GridUnitType.Star) { MaxWidth = 430 }, new ColumnDefinition(0.0001, GridUnitType.Star) }, Children = { searchBoxArea } };
    }

    StackPanel BuildToolbarButtons()
    {
        PrepareCardButton.Click += async (_, _) => await PrepareCard();
        ListModeButton.CornerRadius = new CornerRadius(8, 0, 0, 8);
        CoversModeButton.CornerRadius = new CornerRadius(0, 8, 8, 0);
        ListModeButton.Padding = CoversModeButton.Padding = new Thickness(10, 5);
        ListModeButton.Click += (_, _) => SetCoversMode(false);
        CoversModeButton.Click += (_, _) => SetCoversMode(true);
        var viewModeToggle = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 1, VerticalAlignment = VerticalAlignment.Center,
                                              Children = { ListModeButton, CoversModeButton } };
        return new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, VerticalAlignment = VerticalAlignment.Center,
                                Children = { ThemeToggleButton, viewModeToggle, PrepareCardButton, SaveChangesButton, OnlineBar } };
    }

    void WireToolbar()
    {
        DrivePicker.SelectionChanged += (_, _) => OnDrivePicked();
        RefreshDrives.Click += (_, _) => RefreshDriveList();
        SearchBox.TextChanged += (_, _) => RefreshGameList();
        SaveChangesButton.Click += async (_, _) => await SaveChanges();
        LobbyBox.IsCheckedChanged += (_, _) => LobbyTicked();
        BatchRenameButton.Click += async (_, _) => await BatchRenameSelected();
    }
}
