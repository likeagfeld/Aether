// Aether Card Manager, GPL-3.0-or-later.
// "Edit disc set" (the user-approved disc-set mockup, section 2): which image is which disc, which of two versions of a
// disc launches, the game's name, "Organize files on the card" with its folder name, and one cover for the set. Each
// slot shows what its disc's header says; a mismatch warns and never blocks. The bottom shows the card now and after
// the organize (DiscSetOrganizer.Plan, read-only). Apply only stages: nothing reaches the card before Save changes.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed class DiscSetWindow : Window
{
    sealed class Slot(GameRow row, int disc, bool alt)
    {
        public readonly GameRow Row = row;
        public int Disc = disc;
        public bool Alt = alt;
    }

    readonly CardLoad _load;
    readonly string _root;
    readonly Func<Task<RgbaImage?>>? _pickCover;
    readonly List<Slot> _slots;
    readonly HashSet<string> _startPaths;

    public readonly TextBox NameBox = new() { MinWidth = 300 };
    public readonly StackPanel SlotsPanel = new() { Spacing = 8 };
    public readonly StackPanel CandidatesPanel = new() { Spacing = 6 };
    public readonly TextBox PickSearch = new() { PlaceholderText = "Pick an image from the card…" };
    public readonly StackPanel PickResults = new() { Spacing = 4 };
    public readonly TextBlock WarningsText = new() { TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock NowTree = new() { FontFamily = new FontFamily("Cascadia Mono,Consolas,monospace"), FontSize = 12 };
    public readonly TextBlock AfterTree = new() { FontFamily = new FontFamily("Cascadia Mono,Consolas,monospace"), FontSize = 12 };
    public readonly ToggleSwitch OrganizeSwitch = new() { OnContent = "", OffContent = "" };
    public readonly TextBox FolderBox = new() { MinWidth = 260, PlaceholderText = "Folder name follows the game name; you can edit it" };
    public readonly Button CoverButton = new() { Content = "Set cover…" };
    public readonly TextBlock CoverNote = new() { VerticalAlignment = VerticalAlignment.Center };
    public readonly Button ApplyButton = new() { Content = "Apply (written on Save changes)", Classes = { "primary" }, IsDefault = true };
    public readonly Button CancelButton = new() { Content = "Cancel" };
    public readonly TextBlock ApplyHint = new() { VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap };
    RgbaImage? _cover;

    /// <summary>The staged set when Apply was pressed (null: cancelled).</summary>
    public DiscSetEdit? Result { get; private set; }
    /// <summary>The current plan's preview (tests read it): the set's folder and each image's path after the organize.</summary>
    public MovePlan? Plan { get; private set; }

    public DiscSetWindow(CardLoad load, DiscSetEdit start, Func<Task<RgbaImage?>>? pickCover = null)
    {
        _load = load; _root = load.Root; _pickCover = pickCover;
        var byPath = load.Rows.Where(r => !r.Removed).ToDictionary(r => r.Path, StringComparer.Ordinal);
        _slots = [.. start.Members.Where(m => byPath.ContainsKey(m.Path)).Select(m => new Slot(byPath[m.Path], m.Disc, m.Alt))];
        _startPaths = [.. _slots.Select(s => s.Row.Path)];
        NameBox.Text = start.Name;
        OrganizeSwitch.IsChecked = start.Organize;
        FolderBox.Text = start.Folder;
        _cover = start.Cover;

        Title = "Edit disc set";
        Width = 1080; Height = 760; MinWidth = 820; MinHeight = 560;
        AppTheme.ApplyToWindow(this);
        Content = Layout();
        // the Text property itself, not TextChanged (raised later, on the dispatcher): the preview and the Apply gate
        // follow every change at once
        NameBox.PropertyChanged += (_, e) => { if (e.Property == TextBox.TextProperty) Refresh(); };
        FolderBox.PropertyChanged += (_, e) => { if (e.Property == TextBox.TextProperty) Refresh(); };
        OrganizeSwitch.IsCheckedChanged += (_, _) => Refresh();
        PickSearch.PropertyChanged += (_, e) => { if (e.Property == TextBox.TextProperty) RefreshPick(); };
        CoverButton.Click += async (_, _) => { if (_pickCover != null && await _pickCover() is RgbaImage img) { _cover = img; Refresh(); } };
        ApplyButton.Click += (_, _) => { if (Commit() != null) Close(); };
        CancelButton.Click += (_, _) => Close();
        Refresh();
    }

    // ---------- the model operations (the buttons call these; tests call them directly) ----------

    public int SlotCount => _slots.Count;
    public (string Path, int Disc, bool Alt) SlotAt(int i) => (_slots[i].Row.Path, _slots[i].Disc, _slots[i].Alt);

    /// <summary>Puts slot i on disc number n (1-9); it launches for n when no other image there does.</summary>
    public void SetDisc(int i, int n)
    {
        if (n is < 1 or > 9 || _slots[i].Disc == n) return;
        var s = _slots[i];
        s.Disc = n;
        s.Alt = _slots.Any(o => o != s && o.Disc == n && !o.Alt);
        FixLeads();
        Refresh();
    }

    /// <summary>Slot i is the image that launches for its disc number; the others with that number become alternates.</summary>
    public void SetLaunch(int i)
    {
        foreach (var o in _slots.Where(o => o.Disc == _slots[i].Disc)) o.Alt = o != _slots[i];
        Refresh();
    }

    /// <summary>Slot i becomes an alternate of disc n.</summary>
    public void MarkAlternate(int i, int n)
    {
        if (n is < 1 or > 9) return;
        _slots[i].Disc = n;
        _slots[i].Alt = _slots.Any(o => o != _slots[i] && o.Disc == n);
        FixLeads();
        Refresh();
    }

    public void Remove(int i)
    {
        _slots.RemoveAt(i);
        FixLeads();
        Refresh();
    }

    /// <summary>An image of the card added as the next disc (its header's number when that one is free).</summary>
    public void Add(GameRow row)
    {
        if (_slots.Any(s => s.Row == row)) return;
        int n = row.DiscTotal > 1 && row.Disc is >= 1 and <= 9 && !_slots.Any(s => s.Disc == row.Disc) ? row.Disc
              : Math.Min(9, (_slots.Count == 0 ? 0 : _slots.Max(s => s.Disc)) + 1);
        _slots.Add(new Slot(row, n, _slots.Any(s => s.Disc == n)));
        Refresh();
    }

    public void SetCoverForTests(RgbaImage? img) { _cover = img; Refresh(); }

    /// <summary>Every disc number has exactly one image that launches.</summary>
    void FixLeads()
    {
        foreach (var g in _slots.GroupBy(s => s.Disc))
            if (!g.Any(s => !s.Alt)) g.First().Alt = false;
            else foreach (var extra in g.Where(s => !s.Alt).Skip(1)) extra.Alt = true;
    }

    List<SetSlot> Current => [.. _slots.OrderBy(s => s.Disc).ThenBy(s => s.Alt).Select(s => new SetSlot(s.Row, s.Disc, s.Alt))];

    DiscSetEdit Draft() => new()
    {
        Name = DiscSetOverrides.CleanName(NameBox.Text ?? ""),
        Members = [.. Current.Select(s => new DiscSetMember(s.Row.Path, s.Disc, s.Alt))],
        Organize = OrganizeSwitch.IsChecked == true,
        Folder = DiscSetOrganizer.CleanFolderName(FolderBox.Text ?? ""),
        Cover = _cover,
    };

    /// <summary>Apply: the staged set, or null (with ApplyHint saying why) when it is not one yet.</summary>
    public DiscSetEdit? Commit()
    {
        Refresh();
        if (!ApplyButton.IsEnabled) return null;
        return Result = Draft();
    }

    // ---------- the view ----------

    Control Layout()
    {
        var header = new DockPanel { Margin = new Thickness(20, 16) };
        var nameRow = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, VerticalAlignment = VerticalAlignment.Center,
            Children = { new TextBlock { Text = "Game", VerticalAlignment = VerticalAlignment.Center, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") }, NameBox } };
        DockPanel.SetDock(nameRow, Dock.Right);
        header.Children.Add(nameRow);
        header.Children.Add(new StackPanel { Children =
        {
            new TextBlock { Text = "Edit disc set", FontSize = 18, FontWeight = FontWeight.Bold },
            new TextBlock { Text = "Pick the disc number for each image, and which version of a disc launches", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
        } });

        var addRow = new WrapPanel { Margin = new Thickness(0, 4, 0, 0) };
        var side = new StackPanel { Spacing = 6, Margin = new Thickness(16), Children =
        {
            new TextBlock { Text = "FROM YOUR CARD", FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            new TextBlock { Text = "Images that might belong here", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            CandidatesPanel, PickSearch, PickResults,
            new Border { CornerRadius = new CornerRadius(8), Padding = new Thickness(10), Margin = new Thickness(0, 10, 0, 0),
                         [!Border.BackgroundProperty] = AppTheme.Dyn("ButtonBg"),
                         Child = new TextBlock { TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn"),
                             Text = "If a disc's header disagrees with the slot you put it in, you'll see a warning. You can still save; you have the final say." } },
        } };
        var body = new Grid { ColumnDefinitions = new ColumnDefinitions("*,320") };
        var left = new ScrollViewer { Content = new StackPanel { Margin = new Thickness(20, 16), Spacing = 8, Children = { SlotsPanel, WarningsText } } };
        var right = new ScrollViewer { Content = side };
        Grid.SetColumn(right, 1);
        body.Children.Add(left); body.Children.Add(right);

        Control Tree(string title, TextBlock t) => new StackPanel { Spacing = 6, Children =
        {
            new TextBlock { Text = title, FontWeight = FontWeight.Bold },
            new Border { CornerRadius = new CornerRadius(8), Padding = new Thickness(10, 8), BorderThickness = new Thickness(1),
                         [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"), Child = new ScrollViewer { Content = t, MaxHeight = 150,
                             HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Auto } },
        } };
        var plan = new Grid { ColumnDefinitions = new ColumnDefinitions("*,40,*"), Margin = new Thickness(20, 12) };
        var arrow = new TextBlock { Text = "→", FontSize = 22, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        var after = Tree("After \"Organize on card\" (files moved, not copied)", AfterTree);
        Grid.SetColumn(arrow, 1); Grid.SetColumn(after, 2);
        plan.Children.Add(Tree("On your card now", NowTree)); plan.Children.Add(arrow); plan.Children.Add(after);

        var footer = new DockPanel { Margin = new Thickness(20, 12) };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { CancelButton, ApplyButton } };
        DockPanel.SetDock(buttons, Dock.Right);
        footer.Children.Add(buttons);
        footer.Children.Add(new WrapPanel { Children =
        {
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Margin = new Thickness(0, 0, 12, 4), Children =
                { OrganizeSwitch, new TextBlock { Text = "Organize files on the card", FontWeight = FontWeight.SemiBold, VerticalAlignment = VerticalAlignment.Center } } },
            FolderBox.Also(f => f.Margin = new Thickness(0, 0, 12, 4)),
            CoverButton.Also(b => b.Margin = new Thickness(0, 0, 8, 4)), CoverNote,
            ApplyHint.Also(h => h.Margin = new Thickness(12, 0, 0, 0)),
        } });

        Border Rule() => new() { Height = 1, [!Border.BackgroundProperty] = AppTheme.Dyn("Line") };
        var root = new DockPanel();
        foreach (var (c, d) in new (Control, Dock)[] { (header, Dock.Top), (Rule(), Dock.Top), (footer, Dock.Bottom), (Rule(), Dock.Bottom), (plan, Dock.Bottom), (Rule(), Dock.Bottom) })
        {
            DockPanel.SetDock(c, d);
            root.Children.Add(c);
        }
        root.Children.Add(body);
        return root;
    }

    static Border Pill(string text, string fg) => new()
    {
        CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2), Margin = new Thickness(0, 0, 0, 3), [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"),
        Child = new TextBlock { Text = text, FontSize = 11, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(fg) },
    };

    Control SlotView(int i, Slot s)
    {
        var number = new ComboBox { ItemsSource = Enumerable.Range(1, 9).Select(n => n.ToString(System.Globalization.CultureInfo.InvariantCulture)).ToList(),
                                    SelectedIndex = s.Disc - 1, Width = 64, VerticalAlignment = VerticalAlignment.Center };
        ToolTip.SetTip(number, "Disc number");
        number.SelectionChanged += (_, _) => { if (number.SelectedIndex >= 0 && number.SelectedIndex + 1 != s.Disc) SetDisc(_slots.IndexOf(s), number.SelectedIndex + 1); };
        var info = new StackPanel { Spacing = 2, Children =
        {
            new TextBlock { Text = (s.Alt ? "Alternate · " : "") + s.Row.FileName, FontWeight = FontWeight.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis },
            new TextBlock { Text = s.Row.Folder == "" ? "/" : s.Row.Folder + "/", FontSize = 11.5, TextTrimming = TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
        } };
        if (_slots.Count(o => o.Disc == s.Disc) > 1)
        {
            var launch = new RadioButton { Content = "Launch this one", IsChecked = !s.Alt, GroupName = $"disc{s.Disc}" };
            launch.IsCheckedChanged += (_, _) => { if (launch.IsChecked == true && s.Alt) SetLaunch(_slots.IndexOf(s)); };
            info.Children.Add(launch);
        }
        var (htext, ok) = DiscSetViews.HeaderCheck(s.Row, s.Disc);
        var checks = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { Pill((ok ? "✓ " : "⚠ ") + htext, ok ? "Green" : "Warn") } };
        if (s.Alt) checks.Children.Add(Pill($"Alternate of Disc {s.Disc}", "Acc"));
        var remove = new Button { Content = "Remove", VerticalAlignment = VerticalAlignment.Center };
        remove.Click += (_, _) => Remove(_slots.IndexOf(s));
        var g = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*,Auto,Auto"), ColumnSpacing = 12 };
        Grid.SetColumn(info, 1); Grid.SetColumn(checks, 2); Grid.SetColumn(remove, 3);
        g.Children.Add(number); g.Children.Add(info); g.Children.Add(checks); g.Children.Add(remove);
        return new Border
        {
            Child = g, Padding = new Thickness(12, 10), CornerRadius = new CornerRadius(10), BorderThickness = new Thickness(1),
            Margin = new Thickness(s.Alt ? 46 : 0, 0, 0, 0), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"),
        };
    }

    Control RowButton(GameRow r)
    {
        var b = new Button { HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Left,
                             Content = new TextBlock { Text = "+ " + r.Path, TextTrimming = TextTrimming.CharacterEllipsis } };
        ToolTip.SetTip(b, r.Path);
        b.Click += (_, _) => Add(r);
        return b;
    }

    void RefreshPick()
    {
        PickResults.Children.Clear();
        string q = (PickSearch.Text ?? "").Trim();
        if (q == "") return;
        foreach (var r in _load.Rows.Where(r => !r.Removed && !_slots.Any(s => s.Row == r) && r.Path.Contains(q, StringComparison.OrdinalIgnoreCase)).Take(12))
            PickResults.Children.Add(RowButton(r));
    }

    static string TreeOf(IEnumerable<string> paths)
    {
        var sb = new System.Text.StringBuilder();
        foreach (var g in paths.GroupBy(p => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "").OrderBy(g => g.Key, StringComparer.Ordinal))
        {
            sb.Append('/').Append(g.Key).Append(g.Key == "" ? "" : "/").Append('\n');
            foreach (var p in g) sb.Append("   ").Append(p[(p.LastIndexOf('/') + 1)..]).Append('\n');
        }
        return sb.ToString().TrimEnd('\n');
    }

    void Refresh()
    {
        SlotsPanel.Children.Clear();
        var ordered = _slots.OrderBy(s => s.Disc).ThenBy(s => s.Alt).ToList();
        foreach (var s in ordered) SlotsPanel.Children.Add(SlotView(_slots.IndexOf(s), s));
        if (_slots.Count == 0) SlotsPanel.Children.Add(new TextBlock { Text = "No images in this set yet: add them from the card.", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });

        var paths = _slots.Select(s => s.Row.Path).ToHashSet(StringComparer.Ordinal);
        CandidatesPanel.Children.Clear();
        var cands = DiscSetViews.Candidates(_load, paths);
        if (cands.Count == 0) CandidatesPanel.Children.Add(new TextBlock { Text = "No other images on your card look like part of this set.", TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
        foreach (var r in cands.Take(12)) CandidatesPanel.Children.Add(RowButton(r));
        RefreshPick();

        var warnings = DiscSetViews.Warnings(Current, user: true);
        WarningsText.Text = string.Join("\n", warnings.Select(w => "⚠ " + w));
        WarningsText.Bind(TextBlock.ForegroundProperty, "Warn");

        var draft = Draft();
        NowTree.Text = TreeOf(_slots.Select(s => s.Row.Path));
        bool organize = draft.Organize;
        FolderBox.IsEnabled = organize;
        FolderBox.PlaceholderText = draft.Name != "" ? draft.Name : "Folder name";
        Plan = null;
        string? planError = null;
        if (organize && _slots.Select(s => s.Disc).Distinct().Count() >= 2)
        {
            try
            {
                Plan = DiscSetOrganizer.Plan(_root, draft);
                AfterTree.Text = Plan.Ok ? TreeOf(_slots.Select(s => Plan.Images.GetValueOrDefault(s.Row.Path, s.Row.Path)))
                                         : string.Join("\n", Plan.Errors.Select(e => "✕ " + e));
                if (!Plan.Ok) planError = Plan.Errors[0];
                else if (Plan.Steps.Count == 0) AfterTree.Text += "\n(already organized: nothing moves)";
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                AfterTree.Text = planError = $"the card could not be read: {e.Message}";
            }
        }
        else AfterTree.Text = organize ? "(a set needs at least two disc numbers)" : "(not organized: the files stay where they are)";

        // a cover needs a folder of the set's own for every disc: organized, or each disc in its own folder already
        bool coverOk = organize || _slots.All(s => s.Row.OwnFolder);
        CoverButton.IsEnabled = coverOk && _pickCover != null;
        ToolTip.SetTip(CoverButton, coverOk ? "One cover for the set: BOX.TGA in each disc's folder" : "Organize the set first: some discs share a folder with other games");
        CoverNote.Text = _cover != null ? $"Cover chosen ({_cover.W}×{_cover.H})" : "";

        string? why = draft.Name == "" ? "Give the game a name."
                    : _slots.Select(s => s.Disc).Distinct().Count() < 2 ? "A disc set needs at least two disc numbers."
                    : planError != null ? "Organize: " + planError
                    : _load.DiscSets.Any(e => !e.Split && string.Equals(e.Name, draft.Name, StringComparison.OrdinalIgnoreCase) && !e.Members.Any(m => _startPaths.Contains(m.Path)))
                        ? $"Another disc set is already called \"{draft.Name}\"."
                    : null;
        ApplyButton.IsEnabled = why == null;
        ApplyHint.Text = why ?? "";
        ApplyHint.Bind(TextBlock.ForegroundProperty, "Warn");
    }
}
