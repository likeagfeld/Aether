// Aether Card Manager, GPL-3.0-or-later.
// The main window: moving games between the online folders and adding them from this PC; all staged until Save changes.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using Avalonia.VisualTree;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests answer "Move to…" without the dialog (null = cancelled).</summary>
    public Func<MainWindow, IReadOnlyList<BucketTarget>, Task<BucketTarget?>>? MoveToPrompt;
    /// <summary>Tests answer the Gather wizard without showing it: the items as chosen, null = cancelled.</summary>
    public Func<MainWindow, IReadOnlyList<GatherItem>, Task<IReadOnlyList<GatherItem>?>>? GatherPrompt;
    /// <summary>Tests answer "Add games…" without the file picker.</summary>
    public Func<MainWindow, Task<IReadOnlyList<string>?>>? AddGamesPrompt;
    /// <summary>Tests answer a yes/no question (a plain disc dropped on Aether Online).</summary>
    public Func<MainWindow, string, string, Task<bool>>? YesNoPrompt;

    /// <summary>A row's path after the staged bucket moves.</summary>
    string PlannedPath(GameRow r) => Load == null ? r.Path : OnlineBuckets.Planned(r.Path, Load.BucketMoves);

    // ---------------- staging ----------------

    void AfterBucketChange(string status)
    {
        RefreshGameList();
        ShowDetails(SelectedGame);
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
        Status.Text = status;
    }

    IEnumerable<GameRow> SelectedRows() => (GameList.SelectedItems?.Cast<object>() ?? []).Select(i => i switch
    {
        GameRow r => r, DiscSetListRow d => d.Lead, _ => null,
    }).OfType<GameRow>().Distinct();

    /// <summary>Stages moves of `rows` into `target` (one Ctrl+Z). A game that is in the target already, or whose staged
    /// move already takes it there, is left. A move of a game staged before is replaced, so the last choice wins.</summary>
    public void StageMove(IEnumerable<GameRow> rows, BucketTarget target) => StageMove(rows, _ => target, stage: true);

    /// <summary>Each row to its own target (one Ctrl+Z for the lot when `stage`).</summary>
    public void StageMove(IEnumerable<GameRow> rows, Func<GameRow, BucketTarget> targetOf, bool stage)
    {
        if (Load is not { Problem: null }) return;
        var list = rows.Where(r => !r.Removed && OnlineBuckets.FolderOf(targetOf(r)) != null).ToList();
        if (list.Count == 0) { Status.Text = "Select the games to move first."; return; }
        if (stage) Stage();
        var taken = new HashSet<string>(Load.BucketMoves.Select(m => m.To), StringComparer.OrdinalIgnoreCase);
        taken.UnionWith(Load.PendingAdds.Select(a => a.To));
        int n = 0;
        var labels = new HashSet<string>();
        foreach (var r in list)
        {
            var target = targetOf(r);
            string folder = OnlineBuckets.FolderOf(target)!;
            labels.Add(OnlineBuckets.Label(target));
            var mv = OnlineBuckets.MoveFor(r.Path, r.OwnFolder, folder);
            // an earlier staged move of the same game goes: it moves once, from where it is on the card
            Load.BucketMoves.RemoveAll(m => m.From == mv.From);
            taken.RemoveWhere(t => !Load.BucketMoves.Any(m => m.To == t) && !Load.PendingAdds.Any(a => a.To == t));
            string currentParent = mv.Folder ? (mv.From.LastIndexOf('/') is int i and >= 0 ? mv.From[..i] : "") : (r.Folder);
            if (string.Equals(currentParent, folder, StringComparison.OrdinalIgnoreCase)) continue;   // there already
            string parent = mv.To.LastIndexOf('/') is int k and >= 0 ? mv.To[..k] : "";
            string name = OnlineBuckets.FreeName(Load.Root, parent, mv.To[(parent.Length == 0 ? 0 : parent.Length + 1)..], taken);
            var staged = mv with { To = parent == "" ? name : parent + "/" + name };
            Load.BucketMoves.Add(staged);
            taken.Add(staged.To);
            n++;
        }
        string where = string.Join(", ", labels);
        AfterBucketChange(n > 0 ? $"Staged: {n} game(s) move to {where} at Save changes (nothing is moved before then)." : $"Already in {where}.");
    }

    static readonly BucketTarget[] AllTargets = [BucketTarget.Japan, BucketTarget.Usa, BucketTarget.AetherOnline, BucketTarget.Homebrew, BucketTarget.Root];

    /// <summary>Put in Classic Online by hand: its region's folder (a disc with no retail code: USA, its own choice).</summary>
    static BucketTarget ClassicRegionOf(Core.Disc.SystemId? sid) =>
        OnlineBuckets.Region(sid) == BucketTarget.Japan ? BucketTarget.Japan : BucketTarget.Usa;

    static BucketTarget ClassicRegion(GameRow r) => ClassicRegionOf(r.Sid);

    public async Task MoveSelectedTo()
    {
        var rows = SelectedRows().ToList();
        if (rows.Count == 0) { Status.Text = "Select the games to move first."; return; }
        var choice = await (MoveToPrompt ?? DefaultMoveToDialog)(this, AllTargets);
        if (choice is BucketTarget t and not BucketTarget.Leave) StageMove(rows, t);
    }

    /// <summary>CHECK's "Move to its bucket": each selected game to where its own disc says.</summary>
    public void MoveSelectedToOwnBucket()
    {
        var rows = SelectedRows().Where(r => KindOf(r) != OnlineKind.None).ToList();
        if (rows.Count == 0) { Status.Text = "Select the games to move first."; return; }
        StageMove(rows, r => OnlineBuckets.TargetFor(KindOf(r), r.Sid), stage: true);
    }

    /// <summary>Remove: a staged add is dropped; a game in a bucket goes back to the card root (a move, staged).</summary>
    public void RemoveSelectedFromBucket()
    {
        if (Load is not { Problem: null }) return;
        var adds = (GameList.SelectedItems?.Cast<object>() ?? []).OfType<PendingAddRow>().ToList();
        var discs = (GameList.SelectedItems?.Cast<object>() ?? []).OfType<PendingOnlineRow>().ToList();
        var rows = SelectedRows().Where(r => OnlineBuckets.BucketOf(PlannedPath(r)) != OnlineKind.None).ToList();
        if (adds.Count == 0 && rows.Count == 0 && discs.Count == 0) { Status.Text = "Select the games to take out of the bucket first."; return; }
        Stage();
        foreach (var a in adds) Load.PendingAdds.Remove(a.Add);
        foreach (var d in discs) Load.PendingOnlineDiscs.Remove(d.Disc);
        // a game only staged into the bucket: its move is dropped; one on the card in the bucket: moved to the root
        var staged = rows.Where(r => PlannedPath(r) != r.Path && OnlineBuckets.BucketOf(r.Path) == OnlineKind.None).ToList();
        if (staged.Count > 0)
        {
            foreach (var r in staged) Load.BucketMoves.RemoveAll(m => m.From == r.Path || (m.Folder && (r.Path.StartsWith(m.From + "/", StringComparison.Ordinal))));
        }
        var onCard = rows.Except(staged).ToList();
        if (onCard.Count > 0) StageMove(onCard, _ => BucketTarget.Root, stage: false);
        else AfterBucketChange($"Removed {adds.Count + discs.Count + staged.Count} staged change(s).");
    }

    public void LeaveSelectedHere()
    {
        var rows = SelectedRows().ToList();
        if (rows.Count == 0) return;
        foreach (var r in rows) LeaveSet().Add(r.Path);
        SaveLeaveSet();
        AfterBucketChange($"Left {rows.Count} game(s) where they are (kept in this PC's settings for this card).");
    }

    /// <summary>Stages copies of images from the PC (.cue/.iso, or folders searched for them) into `bucket` (None: where
    /// each disc's header puts it). A plain disc dropped on Aether Online is offered "Make an Aether Online disc" when a
    /// listed patch is for it, else Classic Online instead.</summary>
    public async Task StageAdds(IEnumerable<string> paths, OnlineKind bucket)
    {
        if (Load is not { Problem: null }) { Status.Text = "Open an Aether card first."; return; }
        var images = new List<string>();
        foreach (var p in paths)
        {
            if (Directory.Exists(p))
            {
                var all = Directory.EnumerateFiles(p, "*", SearchOption.AllDirectories).ToList();
                var cues = all.Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)).ToList();
                var named = cues.SelectMany(c => OnlineBuckets.AddFiles(c).Skip(1)).ToHashSet(StringComparer.OrdinalIgnoreCase);
                images.AddRange(cues);
                images.AddRange(all.Where(f => f.EndsWith(".iso", StringComparison.OrdinalIgnoreCase) && !named.Contains(f)));
            }
            else images.Add(p);
        }
        var taken = new HashSet<string>(Load.BucketMoves.Select(m => m.To), StringComparer.OrdinalIgnoreCase);
        taken.UnionWith(Load.PendingAdds.Select(a => a.To));
        var adds = new List<PendingAdd>();
        var refused = new List<string>();
        bool askedAether = false, toClassic = false;
        foreach (var img in images)
        {
            var kind = await Task.Run(() => OnlineBuckets.Detect(img));
            BucketTarget? target = null;
            if (bucket == OnlineKind.AetherOnline && kind != OnlineKind.AetherOnline)
            {
                if (!askedAether)
                {
                    askedAether = true;
                    bool patch = false;
                    try { patch = (await Task.Run(() => Core.Online.OnlinePatcher.Find(OnlineList, Path.GetDirectoryName(img)!))).Count > 0; }
                    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                    if (patch && await Ask2("Make an Aether Online disc?", $"{Path.GetFileName(img)} is not an Aether Online disc, but an Aether Online patch is for it. Make an Aether Online disc from it now?"))
                    { await MakeOnlineDiscs(Path.GetDirectoryName(img)); return; }
                    toClassic = await Ask2($"Put it in {OnlineBuckets.ClassicFolder}?", $"Aether Online holds only Aether Online discs. Put the other disc(s) in {OnlineBuckets.ClassicFolder} instead?");
                }
                if (!toClassic) { refused.Add($"{Path.GetFileName(img)}: not an Aether Online disc"); continue; }
            }
            else if (bucket == OnlineKind.AetherOnline) target = BucketTarget.AetherOnline;
            else if (bucket == OnlineKind.Homebrew) target = BucketTarget.Homebrew;
            else if (bucket == OnlineKind.Classic)
            {
                Core.Disc.SystemId? sid = null;
                try { sid = Core.Disc.SystemIdReader.ReadImage(img); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                target = ClassicRegionOf(sid);
            }
            if (OnlineBuckets.MakeAdd(Load.Root, img, target, taken, out var why) is PendingAdd a) adds.Add(a);
            else refused.Add(why ?? img);
        }
        if (adds.Count > 0)
        {
            Stage();
            Load.PendingAdds.AddRange(adds);
        }
        AfterBucketChange((adds.Count > 0 ? $"Staged: {adds.Count} disc image(s) copied onto the card at Save changes ({string.Join(", ", adds.Take(3).Select(a => "/" + a.To))}{(adds.Count > 3 ? ", ..." : "")})." : "Nothing was added.")
                          + (refused.Count > 0 ? " Not added: " + string.Join("; ", refused.Take(4)) : ""));
    }

    Task<bool> Ask2(string title, string text) => (YesNoPrompt ?? DefaultYesNo)(this, title, text);

    async Task<bool> DefaultYesNo(MainWindow owner, string title, string text) => await CardWriteGuardStyleAsk(owner, title, text);

    static async Task<bool> CardWriteGuardStyleAsk(Window owner, string title, string text)
    {
        bool result = false;
        var w = new Window { Title = title, Width = 480, SizeToContent = SizeToContent.Height, CanResize = false };
        var yes = new Button { Content = "Yes" };
        var no = new Button { Content = "No", IsDefault = true };
        yes.Click += (_, _) => { result = true; w.Close(); };
        no.Click += (_, _) => w.Close();
        w.Content = new StackPanel { Margin = new Thickness(16), Spacing = 12, Children =
        {
            new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { no, yes } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return result;
    }

    public async Task AddGames()
    {
        if (Load is not { Problem: null }) { Status.Text = "Open an Aether card first."; return; }
        IReadOnlyList<string>? picked;
        if (AddGamesPrompt != null) picked = await AddGamesPrompt(this);
        else
        {
            var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
            {
                Title = "Disc images to add (.cue or .iso)", AllowMultiple = true,
                FileTypeFilter = [new FilePickerFileType("Disc images") { Patterns = ["*.cue", "*.iso"] }],
            });
            picked = [.. files.Select(f => f.TryGetLocalPath()).OfType<string>()];
        }
        if (picked is { Count: > 0 }) await StageAdds(picked, BucketOfView(_activeView));
    }

    /// <summary>The Gather wizard: the card's online discs outside the buckets and the user's own "!_NET..." folders,
    /// each with its destination (editable); confirming stages the moves (one Ctrl+Z); Save changes writes them.</summary>
    public async Task GatherFromMyFolders()
    {
        if (Load is not { Problem: null } load) { Status.Text = "Open an Aether card first."; return; }
        if (OnlineScanTaskForTests != null) await OnlineScanTaskForTests;
        Status.Text = "Reading the card's online discs...";
        var staged = load.BucketMoves.Select(m => m.From).ToHashSet(StringComparer.Ordinal);
        var discs = load.Rows.Where(r => !r.Removed && !staged.Any(s => r.Path == s || r.Path.StartsWith(s + "/", StringComparison.Ordinal)))
                        .Select(r => new OnlineBuckets.Disc(r.Path, KindOf(r), r.Sid)).ToList();
        var leave = LeaveSet();
        var items = (await Task.Run(() => OnlineBuckets.Gather(load.Root, discs))).Where(i => !leave.Contains(i.From)).ToList();
        if (items.Count == 0) { Status.Text = "Nothing to gather: every online disc is in its bucket already."; return; }
        var chosen = await (GatherPrompt ?? DefaultGatherDialog)(this, items);
        if (chosen == null) { Status.Text = "Gather: cancelled, nothing staged."; return; }
        var go = chosen.Where(i => i.Target != BucketTarget.Leave).ToList();
        if (go.Count == 0) { Status.Text = "Gather: everything left where it is."; return; }
        Stage();
        var taken = new HashSet<string>(load.BucketMoves.Select(m => m.To), StringComparer.OrdinalIgnoreCase);
        taken.UnionWith(load.PendingAdds.Select(a => a.To));
        foreach (var i in go)
        {
            string parent = OnlineBuckets.FolderOf(i.Target)!;
            string name = OnlineBuckets.FreeName(load.Root, parent, i.Name, taken);
            string to = parent == "" ? name : parent + "/" + name;
            taken.Add(to);
            load.BucketMoves.Add(new BucketMove(i.From, to, i.Folder));
        }
        AfterBucketChange($"Staged: {go.Count} item(s) move into the buckets at Save changes ({chosen.Count - go.Count} left where they are). Nothing has moved yet.");
    }

    async Task<IReadOnlyList<GatherItem>?> DefaultGatherDialog(MainWindow owner, IReadOnlyList<GatherItem> items)
    {
        var w = new GatherWindow(items);
        await w.ShowDialog(owner);
        return w.Result;
    }

    async Task<BucketTarget?> DefaultMoveToDialog(MainWindow owner, IReadOnlyList<BucketTarget> targets)
    {
        BucketTarget? result = null;
        var w = new Window { Title = "Move to", Width = 360, SizeToContent = SizeToContent.Height, CanResize = false };
        var panel = new StackPanel { Margin = new Thickness(16), Spacing = 6 };
        panel.Children.Add(new TextBlock { Text = "Move the selected games to:", Margin = new Thickness(0, 0, 0, 6) });
        foreach (var t in targets)
        {
            var b = new Button { Content = OnlineBuckets.Label(t), HorizontalAlignment = HorizontalAlignment.Stretch };
            b.Click += (_, _) => { result = t; w.Close(); };
            panel.Children.Add(b);
        }
        var cancel = new Button { Content = "Cancel", IsDefault = true, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 8, 0, 0) };
        cancel.Click += (_, _) => w.Close();
        panel.Children.Add(cancel);
        w.Content = panel;
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return result;
    }

    /// <summary>The row menu's move items.</summary>
    IEnumerable<Control> BucketMenuItems()
    {
        MenuItem Item(string text, Func<Task> act) { var m = new MenuItem { Header = text }; m.Click += async (_, _) => await act(); return m; }
        yield return new Separator();
        yield return Item("Move to Aether Online", () => { StageMove(SelectedRows(), BucketTarget.AetherOnline); return Task.CompletedTask; });
        yield return Item($"Move to {OnlineBuckets.ClassicFolder} (by its region)", () =>
        {
            StageMove(SelectedRows(), ClassicRegion, stage: true);
            return Task.CompletedTask;
        });
        yield return Item("Move to the library root", () => { StageMove(SelectedRows(), BucketTarget.Root); return Task.CompletedTask; });
        yield return Item("Move to…", MoveSelectedTo);
    }

    // ---------------- drag and drop ----------------

    static readonly DataFormat<string> RowsFormat = DataFormat.CreateInProcessFormat<string>("aether-card-rows");
    Point? _dragStart;
    PointerPressedEventArgs? _dragPress;

    void OnRowPointerPressed(object? sender, PointerPressedEventArgs e)
    {
        _dragStart = null;
        _dragPress = null;
        if (!e.GetCurrentPoint(GameList).Properties.IsLeftButtonPressed) return;
        // only a press on a game's own row starts a drag (never in the rename box, a chevron or a folder row)
        bool onGame = false;
        for (var v = e.Source as Visual; v != null && v != GameList; v = v.GetVisualParent())
        {
            if (v is TextBox) return;
            if (v is ListBoxItem { DataContext: GameRow or DiscSetListRow }) { onGame = true; break; }
        }
        if (!onGame) return;
        _dragStart = e.GetPosition(GameList);
        _dragPress = e;
    }

    async void OnRowPointerMoved(object? sender, PointerEventArgs e)
    {
        if (_dragStart is not Point start || _dragPress is not { } press || !e.GetCurrentPoint(GameList).Properties.IsLeftButtonPressed) return;
        var p = e.GetPosition(GameList);
        if (Math.Abs(p.X - start.X) + Math.Abs(p.Y - start.Y) < 12) return;
        _dragStart = null;
        _dragPress = null;
        var rows = SelectedRows().ToList();
        if (rows.Count == 0) return;
        var data = new DataTransfer();
        data.Add(DataTransferItem.Create(RowsFormat, string.Join("\n", rows.Select(r => r.Path))));
        try { await DragDrop.DoDragDropAsync(press, data, DragDropEffects.Move); }
        catch (Exception ex) when (ex is InvalidOperationException or NotSupportedException) { }
    }

    /// <summary>The bucket under the pointer in the sidebar (None when not over a bucket row).</summary>
    OnlineKind DropBucketAt(DragEventArgs e)
    {
        for (var v = e.Source as Visual; v != null; v = v.GetVisualParent())
            if (v is ListBoxItem { DataContext: NavViewItem item }) return BucketOfView(item.Kind);
        return OnlineKind.None;
    }

    void OnDragOver(DragEventArgs e, OnlineKind bucket)
    {
        bool files = e.DataTransfer.Contains(DataFormat.File), rows = e.DataTransfer.Contains(RowsFormat);
        e.DragEffects = bucket != OnlineKind.None && (files || rows) ? (rows ? DragDropEffects.Move : DragDropEffects.Copy) : DragDropEffects.None;
        e.Handled = true;
    }

    async Task OnDrop(DragEventArgs e, OnlineKind bucket)
    {
        e.Handled = true;
        if (bucket == OnlineKind.None || Load is not { Problem: null }) return;
        if (e.DataTransfer.TryGetValue(RowsFormat) is string rowText)
        {
            var paths = rowText.Split('\n').ToHashSet(StringComparer.Ordinal);
            await DropRows(Load.Rows.Where(r => paths.Contains(r.Path)).ToList(), bucket);
        }
        else if (e.DataTransfer.TryGetFiles() is { } items)
            await StageAdds([.. items.Select(i => i.TryGetLocalPath()).OfType<string>()], bucket);
    }

    /// <summary>Rows dropped on a bucket: Aether Online as such; Classic Online into each disc's own subfolder.</summary>
    public Task DropRows(IReadOnlyList<GameRow> rows, OnlineKind bucket)
    {
        if (bucket == OnlineKind.AetherOnline) StageMove(rows, BucketTarget.AetherOnline);
        else if (bucket == OnlineKind.Homebrew) StageMove(rows, BucketTarget.Homebrew);
        else StageMove(rows, ClassicRegion, stage: true);
        return Task.CompletedTask;
    }
}
