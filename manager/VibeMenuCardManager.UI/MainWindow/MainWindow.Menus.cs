// Aether Card Manager, GPL-3.0-or-later.
// The main window: its menus, and the light or dark theme.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    Menu BuildMenu() => new() { Items = { FileMenu(), _editMenu, ViewMenu(), HelpMenu() } };

    MenuItem FileMenu() => new()
    {
        Header = "_File",
        Items =
        {
            Entry("Open card…", async () => await PickCard()),
            Entry("Refresh", () => OpenCard(CardPath.Text ?? "")),
            Entry("Export report…", async () => await ExportReport()),
            new Separator(),
            Entry("Open backups folder", OpenBackupsFolder),
            Entry("Restore from backup…", async () => await ShowRestoreWindow()),
            new Separator(),
            Entry("Menu settings…", async () => await EditMenuSettings()),
            Entry("Convert disc images…", async () => await new ConvertWindow(_settings).ShowDialog(this)),
            Entry("Make Aether Online discs from my images…", async () => await MakeOnlineDiscs()),
            Entry(LiteMenuItem, async () => await ShowLite()),
            Entry("Set up Aether Online…", async () => await ShowOnlineSetup()),
            Entry(AdapterMenuItem, async () => await ShowAdapter()),
            Entry("Make a theme from a picture…", async () => await MakeTheme()),
            Entry("Export covers…", async () => await ExportCovers()),
            Entry("Import covers…", async () => await ImportCovers()),
            Entry("Saves on the card…", async () => await ShowSaves()),
            Entry("Import saves from Kai / Rings…", async () => await ShowImport()),
            Entry(OlderImportMenuItem, async () => await ImportOlderSettings()),
            new Separator(),
            Entry("Exit", Close),
        },
    };

    MenuItem ViewMenu() => new()
    {
        Header = "_View",
        Items =
        {
            Entry("Expand all", () => SetAllCollapsed(false)),
            Entry("Collapse all", () => SetAllCollapsed(true)),
            new Separator(),
            new MenuItem { Header = "_Theme", Items = { _lightThemeItem, _darkThemeItem } },
        },
    };

    MenuItem HelpMenu() => new()
    {
        Header = "_Help",
        Items =
        {
            Entry("Check for updates…", async () => await CheckForUpdates(manual: true)),
            _autoUpdateItem,
            new Separator(),
            Entry("Send feedback…", async () => await new FeedbackWindow(AetherBuildForReport(), context: FeedbackContextFor()).ShowDialog(this)),
            Entry("About", async () => await new AboutWindow().ShowDialog(this)),
        },
    };

    static MenuItem Entry(string text, Action action) => new() { Header = text, Command = new RelayCommand(action) };
    static MenuItem Entry(string text, Func<Task> action) => new() { Header = text, Command = new RelayCommand(() => _ = action()) };

    void FillEditMenu()
    {
        _editMenu.Items.Add(_undoItem);
        _editMenu.Items.Add(_redoItem);
        _editMenu.Items.Add(new Separator());
        _editMenu.Items.Add(_batchRenameItem);
        _batchRenameItem.Click += async (_, _) => await BatchRenameSelected();
        _editMenu.SubmenuOpened += (_, _) => { RefreshUndoRedoMenu(); _batchRenameItem.IsEnabled = BatchRenameButton.IsEnabled; };
        _undoItem.Click += (_, _) => UndoLast();
        _redoItem.Click += (_, _) => RedoLast();
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.Z, KeyModifiers.Control), Command = new RelayCommand(UndoLast) });
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.Y, KeyModifiers.Control), Command = new RelayCommand(RedoLast) });
    }

    readonly MenuItem _lightThemeItem = new() { Header = "_Light", ToggleType = MenuItemToggleType.Radio, GroupName = "theme" };
    readonly MenuItem _darkThemeItem = new() { Header = "_Dark", ToggleType = MenuItemToggleType.Radio, GroupName = "theme" };
    public readonly Button ThemeToggleButton = new()
    {
        Width = 30, Height = 30, Padding = new Thickness(0), VerticalAlignment = VerticalAlignment.Center,
        HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center,
        Content = new Panel
        {
            Width = 14, Height = 14,
            Children =
            {
                new Avalonia.Controls.Shapes.Ellipse { Width = 14, Height = 14, StrokeThickness = 1.6, [!Avalonia.Controls.Shapes.Shape.StrokeProperty] = AppTheme.Dyn("Text") },
                new Avalonia.Controls.Shapes.Path { Data = Geometry.Parse("M 7,0 A 7,7 0 0 0 7,14 Z"), [!Avalonia.Controls.Shapes.Shape.FillProperty] = AppTheme.Dyn("Text") },
            },
        },
    };

    void WireThemeControls()
    {
        _lightThemeItem.Click += (_, _) => SetTheme(ThemeKind.Light);
        _darkThemeItem.Click += (_, _) => SetTheme(ThemeKind.Dark);
        ThemeToggleButton.Click += (_, _) => SetTheme(AppTheme.Kind == ThemeKind.Light ? ThemeKind.Dark : ThemeKind.Light);
        RefreshThemeControls();
    }

    /// <summary>Changes the theme of every open window and remembers it.</summary>
    public void SetTheme(ThemeKind kind)
    {
        AppTheme.Use(kind);
        _settings.Theme = kind.ToString();
        _settings.Save();
        RefreshThemeControls();
    }

    void RefreshThemeControls()
    {
        _lightThemeItem.IsChecked = AppTheme.Kind == ThemeKind.Light;
        _darkThemeItem.IsChecked = AppTheme.Kind == ThemeKind.Dark;
        ToolTip.SetTip(ThemeToggleButton, AppTheme.Kind == ThemeKind.Light ? "Switch to the Dark theme" : "Switch to the Light theme");
    }
}
