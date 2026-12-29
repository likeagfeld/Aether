// Aether Card Manager, GPL-3.0-or-later.
// The main window: the online folders (Aether Online, Classic Online, Homebrew) in the views, their bar and their counts.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>A staged add's own row in a bucket view (not on the card until Save changes).</summary>
    public sealed record PendingAddRow(PendingAdd Add);

    /// <summary>In the online buckets, a game is shown by its GAMES.DB title (its matched key: a patched disc keeps its
    /// retail code), unless the user renamed it; null elsewhere (the library's own rule applies).</summary>
    string? OnlineBucketTitle(GameRow row, Dictionary<string, Core.Formats.GameRecord> db)
    {
        if (!IsBucketView(_activeView) || row.TitleOverride != "" || row.Key == "") return null;
        if (Load?.UserEdits.GetValueOrDefault(row.Key) is { Title.Length: > 0 }) return null;
        if (db.TryGetValue(row.Key, out var rec) && rec.TitleEn != "") return rec.TitleEn;
        return EnsureBuiltInDb()?.Records.FirstOrDefault(r => r.Key == row.Key)?.TitleEn is { Length: > 0 } t ? t : null;
    }

    /// <summary>Tests: a row's title as the list shows it in the current view.</summary>
    public string ListTitleForTests(GameRow row) => OnlineBucketTitle(row, DbByKey()) ?? row.DisplayTitle(DbByKey(), Load?.UserEdits);

    public readonly Button BucketAddButton = new() { Content = "Add games…" };
    public readonly Button BucketMakeOnlineButton = new() { Content = "Make Aether Online discs…" };
    public readonly Button BucketSetupOnlineButton = new() { Content = "Set up Aether Online…" };
    public readonly Button BucketMoveButton = new() { Content = "Move to…" };
    public readonly Button BucketRemoveButton = new() { Content = "Remove" };
    public readonly Button BucketGatherButton = new() { Content = "Gather from my folders…" };
    public readonly Button BucketLeaveButton = new() { Content = "Leave it here" };
    readonly WrapPanel _bucketBar = new() { Margin = new Thickness(14, 0, 14, 8), IsVisible = false };
    readonly Border _onlineCard = new() { CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), IsVisible = false };
    readonly TextBlock _onlineCardTitle = new() { FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap };
    readonly TextBlock _onlineCardText = new() { FontSize = 11, TextWrapping = TextWrapping.Wrap };
    readonly Button _onlineCardMove = new() { Content = "Move to…" };

    static readonly Lazy<Bitmap?> ClassicLogo = new(() => LogoOf(OnlineKind.Classic));
    static readonly Lazy<Bitmap?> AetherOnlineLogo = new(() => LogoOf(OnlineKind.AetherOnline));
    static readonly Lazy<Bitmap?> HomebrewLogo = new(() => LogoOf(OnlineKind.Homebrew));
    static Bitmap? LogoOf(OnlineKind k)
    {
        try { using var s = new MemoryStream(OnlineBuckets.FolderArt(k)); return new Bitmap(s); }
        catch (Exception e) when (e is InvalidOperationException or IOException or ArgumentException or NotSupportedException) { return null; }
    }

    static bool IsBucketView(LibraryView v) => v is LibraryView.AetherBucket or LibraryView.ClassicBucket or LibraryView.HomebrewBucket or LibraryView.OutsideBucket;
    static OnlineKind BucketOfView(LibraryView v) => v switch
    {
        LibraryView.ClassicBucket => OnlineKind.Classic, LibraryView.AetherBucket => OnlineKind.AetherOnline, LibraryView.HomebrewBucket => OnlineKind.Homebrew,
        _ => OnlineKind.None,
    };

    // ---------------- "Leave it here" (per card, in the app's data, never on the card) ----------------

    static string LeavePath() => Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), "online-leave.json");
    /// <summary>Tests: a scratch file instead of the per-user one. Per async flow (each test its own), so parallel
    /// tests never share it.</summary>
    public static string? LeavePathOverrideForTests { get => LeaveOverride.Value; set => LeaveOverride.Value = value; }
    static readonly AsyncLocal<string?> LeaveOverride = new();
    HashSet<string>? _leave;

    string CardKey() => Load == null ? "" : (VolumeResolver.Resolve(Load.Root).Id ?? Load.Root);

    HashSet<string> LeaveSet()
    {
        if (_leave != null) return _leave;
        _leave = new HashSet<string>(StringComparer.Ordinal);
        try
        {
            string p = LeavePathOverrideForTests ?? LeavePath();
            if (File.Exists(p) && System.Text.Json.JsonSerializer.Deserialize<Dictionary<string, List<string>>>(File.ReadAllText(p)) is { } all
                && all.TryGetValue(CardKey(), out var mine))
                _leave.UnionWith(mine);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Text.Json.JsonException) { }
        return _leave;
    }

    void SaveLeaveSet()
    {
        try
        {
            string p = LeavePathOverrideForTests ?? LeavePath();
            var all = File.Exists(p) ? System.Text.Json.JsonSerializer.Deserialize<Dictionary<string, List<string>>>(File.ReadAllText(p)) ?? [] : [];
            all[CardKey()] = [.. LeaveSet().Order(StringComparer.Ordinal)];
            Directory.CreateDirectory(Path.GetDirectoryName(p)!);
            File.WriteAllText(p, System.Text.Json.JsonSerializer.Serialize(all));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Text.Json.JsonException) { }
    }

    /// <summary>Detected online discs that are not in their bucket (planned paths; "Leave it here" ones left out).</summary>
    List<GameRow> OutsideBucket()
    {
        if (Load == null) return [];
        var leave = LeaveSet();
        // an online disc in no bucket, or an Aether Online one outside Aether Online (a classic disc with no retail code is
        // at home in Classic Online or Online Homebrew alike)
        return [.. Load.Rows.Where(r => !r.Removed && KindOf(r) != OnlineKind.None && !leave.Contains(r.Path)
                                        && OnlineBuckets.BucketOf(PlannedPath(r)) is var b
                                        && (b == OnlineKind.None || (KindOf(r) == OnlineKind.AetherOnline) != (b == OnlineKind.AetherOnline)))];
    }

    int BucketCount(OnlineKind bucket) =>
        Load == null ? 0 : Load.Rows.Count(r => !r.Removed && OnlineBuckets.BucketOf(PlannedPath(r)) == bucket)
                           + Load.PendingAdds.Count(a => OnlineBuckets.BucketOf(a.To) == bucket)
                           + (bucket == OnlineKind.AetherOnline ? Load.PendingOnlineDiscs.Count : 0);

    /// <summary>The sidebar's bucket rows (LIBRARY, after Recently played) and CHECK's row.</summary>
    void AddBucketViews(List<object> items, bool check)
    {
        if (!check)
        {
            int updates = OnlineUpdateCount();
            items.Add(new NavViewItem("◎", "Aether Online", LibraryView.AetherBucket, BucketCount(OnlineKind.AetherOnline), false)
                { Logo = AetherOnlineLogo.Value, Badge = updates > 0 ? $"{updates} update{(updates == 1 ? "" : "s")}" : null, BadgeColor = updates > 0 ? "Warn" : null });
            items.Add(new NavViewItem("◎", OnlineBuckets.ClassicFolder, LibraryView.ClassicBucket, BucketCount(OnlineKind.Classic), false) { Logo = ClassicLogo.Value });
            items.Add(new NavViewItem("◎", "Online Homebrew", LibraryView.HomebrewBucket, BucketCount(OnlineKind.Homebrew), false) { Logo = HomebrewLogo.Value });
            items.Add(OnlineSetupItem());
        }
        else items.Add(new NavViewItem("⌂", "Outside their bucket", LibraryView.OutsideBucket, OutsideBucket().Count, true));
    }

    /// <summary>A bucket view's list: its games by planned path (staged moves in, staged moves out), then its staged
    /// adds; the CHECK view: the online discs outside their bucket.</summary>
    List<object> BuildBucketList(Dictionary<string, Core.Formats.GameRecord> db)
    {
        if (Load == null) return [];
        if (_activeView == LibraryView.OutsideBucket) return [.. SortGames(OutsideBucket(), db)];
        var bucket = BucketOfView(_activeView);
        var rows = Load.Rows.Where(r => !r.Removed && OnlineBuckets.BucketOf(PlannedPath(r)) == bucket).ToList();
        var adds = Load.PendingAdds.Where(a => OnlineBuckets.BucketOf(a.To) == bucket).ToList();
        if (bucket != OnlineKind.Classic)
        {
            var o = SortGames(rows, db).Cast<object>().ToList();
            o.AddRange(adds.Select(a => (object)new PendingAddRow(a)));
            if (bucket == OnlineKind.AetherOnline) o.AddRange(Load.PendingOnlineDiscs.Select(d => (object)new PendingOnlineRow(d)));
            return o;
        }
        // Classic Online: its subfolders (Japan, USA, then any other), each a folder row with its games
        // under it (collapsible as in All games)
        static string Sub(string planned) => planned.Split('/') is { Length: > 2 } p ? p[1] : "";
        var subs = rows.Select(r => Sub(PlannedPath(r))).Concat(adds.Select(a => Sub(a.To + "/x")))
                       .Distinct(StringComparer.OrdinalIgnoreCase)
                       .OrderBy(n => Array.FindIndex(SubOrder, x => string.Equals(x, n, StringComparison.OrdinalIgnoreCase)) is int i and >= 0 ? i : 9)
                       .ThenBy(n => n, StringComparer.OrdinalIgnoreCase).ToList();
        var list = new List<object>();
        foreach (var sub in subs)
        {
            var mine = rows.Where(r => string.Equals(Sub(PlannedPath(r)), sub, StringComparison.OrdinalIgnoreCase)).ToList();
            var myAdds = adds.Where(a => string.Equals(Sub(a.To + "/x"), sub, StringComparison.OrdinalIgnoreCase)).ToList();
            if (sub == "") { foreach (var g in SortGames(mine, db)) list.Add(g); list.AddRange(myAdds.Select(a => (object)new PendingAddRow(a))); continue; }
            string path = OnlineBuckets.ClassicFolder + "/" + sub;
            var folder = Load.Folders.FirstOrDefault(f => string.Equals(f.Path, path, StringComparison.OrdinalIgnoreCase)) ?? new FolderRow { Path = path, IsNew = true };
            list.Add(new FolderListRow(folder, mine.Count + myAdds.Count, 0));
            if (_collapsed.Contains(folder.Path)) continue;
            foreach (var g in SortGames(mine, db)) { _gameDepth[g] = 1; list.Add(g); }
            list.AddRange(myAdds.Select(a => (object)new PendingAddRow(a)));
        }
        return list;
    }

    static readonly string[] SubOrder = [OnlineBuckets.Japan, OnlineBuckets.Usa];

    void RefreshBucketBar()
    {
        bool on = IsBucketView(_activeView) && Load is { Problem: null };
        _bucketBar.IsVisible = on;
        BucketAddButton.IsVisible = BucketMakeOnlineButton.IsVisible = _activeView != LibraryView.OutsideBucket;
        BucketLeaveButton.IsVisible = _activeView == LibraryView.OutsideBucket;
        BucketGatherButton.IsVisible = _activeView != LibraryView.AetherBucket;
        BucketSetupOnlineButton.IsVisible = _activeView == LibraryView.AetherBucket;
        BucketMoveButton.Content = _activeView == LibraryView.OutsideBucket ? "Move to its bucket" : "Move to…";
    }

    string BucketTitle() => _activeView switch
    {
        LibraryView.AetherBucket => "Aether Online", LibraryView.ClassicBucket => OnlineBuckets.ClassicFolder, LibraryView.HomebrewBucket => "Online Homebrew",
        _ => "Online games outside their bucket",
    };

    string BucketSubtitle()
    {
        int games = _view.OfType<GameRow>().Count(), adds = _view.OfType<PendingAddRow>().Count();
        string s = $"{games} game{(games == 1 ? "" : "s")}" + (adds > 0 ? $" + {adds} to add" : "");
        return _activeView switch
        {
            LibraryView.AetherBucket => s + " · /" + OnlineBuckets.AetherFolder,
            LibraryView.ClassicBucket => s + " · /" + OnlineBuckets.ClassicFolder + " (Japan, USA)",
            LibraryView.HomebrewBucket => s + " · /" + OnlineBuckets.HomebrewFolder,
            _ => s + " · online discs in other folders",
        };
    }

    /// <summary>The bucket toolbar and the inspector's Online card (built once, from BuildLayout/BuildSidePanel).</summary>
    Control BuildBucketBar()
    {
        foreach (var b in new[] { BucketAddButton, BucketMakeOnlineButton, BucketSetupOnlineButton, BucketMoveButton, BucketRemoveButton, BucketGatherButton, BucketLeaveButton })
        {
            b.Margin = new Thickness(0, 0, 6, 4);
            _bucketBar.Children.Add(b);
        }
        BucketAddButton.Click += async (_, _) => await AddGames();
        BucketMakeOnlineButton.Click += async (_, _) => await MakeOnlineDiscs();
        BucketSetupOnlineButton.Click += async (_, _) => await ShowOnlineSetup();
        ToolTip.SetTip(BucketSetupOnlineButton, "Set up the helper your Saturn plays online through, on your DreamPi or a computer");
        BucketMoveButton.Click += async (_, _) =>
        {
            if (_activeView == LibraryView.OutsideBucket) MoveSelectedToOwnBucket(); else await MoveSelectedTo();
        };
        BucketRemoveButton.Click += (_, _) => RemoveSelectedFromBucket();
        BucketGatherButton.Click += async (_, _) => await GatherFromMyFolders();
        BucketLeaveButton.Click += (_, _) => LeaveSelectedHere();
        ToolTip.SetTip(BucketAddButton, "Copy disc images from this PC into this bucket (on Save changes); you can also drop them here");
        ToolTip.SetTip(BucketRemoveButton, "Take the selected games out of this bucket to the card root (nothing is deleted), or drop a staged add");
        ToolTip.SetTip(BucketGatherButton, "Bring your own NetLink folders and the online discs found elsewhere on the card into the buckets");
        ToolTip.SetTip(BucketLeaveButton, "Keep the selected games where they are and stop listing them here");
        DragDrop.SetAllowDrop(GameList, true);
        GameList.AddHandler(DragDrop.DragOverEvent, (_, e) => OnDragOver(e, BucketOfView(_activeView)));
        GameList.AddHandler(DragDrop.DropEvent, async (_, e) => await OnDrop(e, BucketOfView(_activeView)));
        DragDrop.SetAllowDrop(ViewsList, true);
        ViewsList.AddHandler(DragDrop.DragOverEvent, (_, e) => OnDragOver(e, DropBucketAt(e)));
        ViewsList.AddHandler(DragDrop.DropEvent, async (_, e) => await OnDrop(e, DropBucketAt(e)));
        GameList.AddHandler(PointerPressedEvent, OnRowPointerPressed, Avalonia.Interactivity.RoutingStrategies.Tunnel);
        GameList.AddHandler(PointerMovedEvent, OnRowPointerMoved, Avalonia.Interactivity.RoutingStrategies.Tunnel);
        return _bucketBar;
    }

    Control BuildOnlineCard()
    {
        _onlineCard.Bind(Border.BorderBrushProperty, "Line");
        _onlineCardText.Bind(TextBlock.ForegroundProperty, "Muted");
        _onlineCardMove.Click += async (_, _) => await MoveSelectedTo();
        _onlineCard.Child = new StackPanel { Spacing = 4, Children =
        {
            new TextBlock { Text = "ONLINE", FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            _onlineCardTitle, _onlineCardText, _onlineCardMove,
        } };
        return _onlineCard;
    }

    /// <summary>The inspector's Online card: shown for a game that is online (detected) or in a bucket.</summary>
    void ShowOnlineCard(GameRow? row)
    {
        if (row == null || Load == null) { _onlineCard.IsVisible = false; return; }
        var kind = KindOf(row);
        string planned = PlannedPath(row);
        var bucket = OnlineBuckets.BucketOf(planned);
        if (kind == OnlineKind.None && bucket == OnlineKind.None) { _onlineCard.IsVisible = false; return; }
        _onlineCard.IsVisible = true;
        _onlineCardTitle.Text = bucket switch
        {
            OnlineKind.Classic => "Bucket: " + OnlineBuckets.ClassicFolder, OnlineKind.AetherOnline => "Bucket: Aether Online", OnlineKind.Homebrew => "Bucket: Online Homebrew",
            _ => kind == OnlineKind.AetherOnline ? "Aether Online disc, outside its bucket" : "Classic online disc, outside its bucket",
        };
        string found = kind switch
        {
            OnlineKind.AetherOnline => "Found: an Aether Online disc",
            OnlineKind.Classic => "Found: a classic online disc",
            _ => "Placed by you (not detected as an online disc)",
        };
        _onlineCardText.Text = found + "\nPath: /" + planned + (planned != row.Path ? "  (moves at Save changes)" : "");
    }

    /// <summary>The Status column's online pills, in the bucket views.</summary>
    void AddBucketPills(GameRow row, WrapPanel panel)
    {
        if (!IsBucketView(_activeView)) return;
        var kind = KindOf(row);
        if (kind == OnlineKind.AetherOnline) panel.Children.Add(StatusPill("Aether Online", "Green"));
        else if (kind == OnlineKind.Classic) panel.Children.Add(StatusPill("Online disc", "Green"));
        else panel.Children.Add(StatusPill("Added by you", "Acc2"));
        if (PlannedPath(row) != row.Path) panel.Children.Add(StatusPill("Moves at save", "Acc2"));
    }

    Control BuildPendingAddRowView(PendingAddRow p, string? tip = null)
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions(ColSpec()), Margin = new Thickness(4, 3, 4, 3), MinWidth = ColSum() };
        var cover = NoCoverThumb(26, 36);
        var title = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children =
        {
            new TextBlock { Text = p.Add.Title, FontWeight = FontWeight.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") },
            new TextBlock { Text = "/" + p.Add.To, FontSize = 11.5, TextTrimming = TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
        } };
        ToolTip.SetTip(title, tip ?? $"{p.Add.Source}\ncopied to /{p.Add.To} at Save changes");
        var status = new WrapPanel { VerticalAlignment = VerticalAlignment.Center, Children = { StatusPill("Copies at save", "Acc2") } };
        if (p.Add.Kind == OnlineKind.Classic) status.Children.Add(StatusPill("Online disc", "Green"));
        if (p.Add.Kind == OnlineKind.AetherOnline) status.Children.Add(StatusPill("Aether Online", "Green"));
        Grid.SetColumn(cover, 0); Grid.SetColumn(title, 1); Grid.SetColumn(status, 5);
        grid.Children.Add(cover); grid.Children.Add(title); grid.Children.Add(status);
        return grid;
    }
}
