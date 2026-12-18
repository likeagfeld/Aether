// Aether Card Manager, GPL-3.0-or-later.
// "Convert disc images…": CHD (with the user's own chdman) and CloneCD (.ccd/.img) to CUE/BIN in a folder the user
// picks, never over a file (Core.Disc.DiscConvert). CDI and MDS/MDF are named with the tools that can convert them.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.UI;

public sealed class ConvertWindow : Window
{
    readonly UiSettings _settings;
    public readonly List<string> Files = [];
    public readonly ListBox FileList = new() { Height = 160 };
    public readonly TextBox OutBox = new() { PlaceholderText = "The folder the CUE/BIN files go to" };
    public readonly TextBox ChdmanBox = new() { PlaceholderText = "chdman (from MAME), if it is not on the PATH" };
    public readonly TextBlock ChdmanState = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button ConvertButton = new() { Content = "Convert", Classes = { "primary" } };
    public readonly Button CancelButton = new() { Content = "Cancel", IsVisible = false };
    public readonly TextBlock Progress = new() { TextWrapping = TextWrapping.Wrap };
    public readonly StackPanel Results = new() { Spacing = 2 };
    public List<ConvertResult> Done { get; } = [];
    CancellationTokenSource? _cts;
    bool _closeAfter;

    public ConvertWindow(UiSettings settings)
    {
        _settings = settings;
        Title = "Convert disc images";
        Width = 720; Height = 620; MinWidth = 560; MinHeight = 460;
        AppTheme.ApplyToWindow(this);
        ChdmanBox.Text = settings.ChdmanPath ?? "";
        ChdmanBox.PropertyChanged += (_, e) => { if (e.Property == TextBox.TextProperty) RefreshChdman(); };
        var add = new Button { Content = "Add images…" };
        var clear = new Button { Content = "Clear" };
        var outBrowse = new Button { Content = "Browse…" };
        var chdBrowse = new Button { Content = "Browse…" };
        add.Click += async (_, _) =>
        {
            var picked = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
            {
                Title = "Disc images to convert", AllowMultiple = true,
                FileTypeFilter = [new FilePickerFileType("Disc images") { Patterns = ["*.chd", "*.ccd", "*.img", "*.cdi", "*.mds", "*.mdf"] }],
            });
            foreach (var f in picked) if (f.TryGetLocalPath() is string p) AddFile(p);
        };
        clear.Click += (_, _) => { Files.Clear(); RefreshList(); };
        outBrowse.Click += async (_, _) =>
        {
            var d = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = "Put the converted images in" });
            if (d.Count > 0 && d[0].TryGetLocalPath() is string p) OutBox.Text = p;
        };
        chdBrowse.Click += async (_, _) =>
        {
            var f = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions { Title = "Where is chdman?" });
            if (f.Count > 0 && f[0].TryGetLocalPath() is string p) ChdmanBox.Text = p;
        };
        ConvertButton.Click += async (_, _) => await Run();
        CancelButton.Click += (_, _) => _cts?.Cancel();
        Closing += (_, e) => { if (_cts != null) { e.Cancel = true; _closeAfter = true; _cts.Cancel(); } };
        static Control Line(string label, Control box, Button b)
        {
            var g = new Grid { ColumnDefinitions = new ColumnDefinitions("110,*,Auto"), ColumnSpacing = 8 };
            var l = new TextBlock { Text = label, VerticalAlignment = VerticalAlignment.Center };
            Grid.SetColumn(box, 1); Grid.SetColumn(b, 2);
            g.Children.Add(l); g.Children.Add(box); g.Children.Add(b);
            return g;
        }
        Content = new ScrollViewer { Content = new StackPanel { Margin = new Thickness(16), Spacing = 8, Children =
        {
            new TextBlock { Text = "Convert disc images to CUE/BIN", FontSize = 18, FontWeight = FontWeight.Bold },
            new TextBlock { TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"),
                Text = "The Satiator plays CUE/BIN and ISO. CHD converts with chdman (part of MAME, not included: install it or point to it below). " +
                       "CloneCD (.ccd + .img) converts here. DiscJuggler (.cdi) and Alcohol (.mds/.mdf) need another tool first. " +
                       "The originals are left as they are, and nothing is ever written over." },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { add, clear } },
            FileList,
            Line("Output folder", OutBox, outBrowse),
            Line("chdman", ChdmanBox, chdBrowse),
            ChdmanState,
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { ConvertButton, CancelButton } },
            Progress, Results,
        } } };
        RefreshChdman();
        RefreshList();
    }

    public void AddFile(string p)
    {
        // an .img beside its .ccd is the same image: listed once, by the .ccd
        if (p.EndsWith(".img", StringComparison.OrdinalIgnoreCase) && File.Exists(Path.ChangeExtension(p, ".ccd"))) p = Path.ChangeExtension(p, ".ccd");
        if (!Files.Contains(p, StringComparer.OrdinalIgnoreCase)) Files.Add(p);
        RefreshList();
    }

    void RefreshList() => FileList.ItemsSource = Files.Select(f => $"{Path.GetFileName(f)}   ({DiscConvert.KindOf(f) switch
    {
        ConvertKind.Chd => "CHD, with chdman", ConvertKind.Ccd => "CloneCD", ConvertKind.Cdi => "DiscJuggler: needs another tool",
        ConvertKind.Mds => "Alcohol: needs another tool", _ => "not a format this converts",
    }})").ToList();

    string? Chdman => DiscConvert.FindChdman(ChdmanBox.Text);

    void RefreshChdman()
    {
        var c = Chdman;
        ChdmanState.Text = c != null ? $"chdman: {c}" : "chdman was not found: CHD images can't be converted until it is installed or chosen above.";
        ChdmanState[!TextBlock.ForegroundProperty] = AppTheme.Dyn(c != null ? "Muted" : "Warn");
    }

    public async Task Run()
    {
        string outDir = (OutBox.Text ?? "").Trim();
        if (Files.Count == 0) { Progress.Text = "Add the images to convert first."; return; }
        if (outDir == "") { Progress.Text = "Choose the output folder first."; return; }
        if (Chdman is string c && c != _settings.ChdmanPath && c == ChdmanBox.Text) { _settings.ChdmanPath = c; _settings.Save(); }
        _cts = new CancellationTokenSource();
        ConvertButton.IsEnabled = false;
        CancelButton.IsVisible = true;
        Results.Children.Clear();
        Done.Clear();
        var meter = new ProgressMeter(p => Avalonia.Threading.Dispatcher.UIThread.Post(() => Progress.Text = p.Text));
        string? chd = Chdman;
        var token = _cts.Token;
        try
        {
            foreach (var f in Files.ToList())
            {
                if (token.IsCancellationRequested) break;
                var r = await Task.Run(() => DiscConvert.Convert(f, outDir, chd, meter, token));
                Done.Add(r);
                Results.Children.Add(new TextBlock { TextWrapping = TextWrapping.Wrap,
                    Text = $"{(r.Ok ? "✓" : "✕")} {Path.GetFileName(f)}: {r.Message}" + (r.Ok ? $" ({string.Join(", ", r.Written.Select(Path.GetFileName))})" : ""),
                    [!TextBlock.ForegroundProperty] = AppTheme.Dyn(r.Ok ? "Text" : "Warn") });
            }
            Progress.Text = $"{Done.Count(r => r.Ok)} of {Files.Count} converted into {outDir}.";
        }
        finally
        {
            _cts.Dispose();
            _cts = null;
            ConvertButton.IsEnabled = true;
            CancelButton.IsVisible = false;
            if (_closeAfter) Close();
        }
    }
}
