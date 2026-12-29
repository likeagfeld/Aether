// Aether Card Manager, GPL-3.0-or-later.
// The main window: folders and disc sets in the library list: folding, depth, keys.
using Avalonia.Input;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>How deep each game is indented in "All games"; 0 in the flat views. Built again with every
    /// RefreshGameList.</summary>
    readonly Dictionary<GameRow, int> _gameDepth = new();

    static bool Under(string rowFolder, string treeFolder) => treeFolder == "" || rowFolder == treeFolder || rowFolder.StartsWith(treeFolder + "/", StringComparison.Ordinal);

    /// <summary>A folder's row, with the number of games in it and below it. Depth is 0 outside "All games".</summary>
    public sealed record FolderListRow(FolderRow Folder, int Count, int Depth = 0);

    /// <summary>A disc set's row; its discs follow one level deeper unless it is folded. Lead is the disc that starts.</summary>
    public sealed record DiscSetListRow(SetView Set, string Key)
    {
        public GameRow Lead => Set.Slots.First(s => !s.Alt).Row;
    }

    /// <summary>The key of a set in _collapsed. It starts with a NUL, which no folder path does.</summary>
    static string SetKey(SetView v) => "\0set:" + v.Slots[0].Row.Path;

    /// <summary>The keys of the folded rows. Kept over a refresh, emptied when another card is opened.</summary>
    readonly HashSet<string> _collapsed = [];
    string? _collapsedRoot;

    /// <summary>Folds or unfolds every folder; without effect in the flat views.</summary>
    void SetAllCollapsed(bool collapsed)
    {
        _collapsed.Clear();
        if (collapsed && Load != null)
        {
            foreach (var f in Load.Folders.Skip(1)) _collapsed.Add(f.Path);   // index 0 is the root
            foreach (var v in DiscSetList) _collapsed.Add(SetKey(v));
        }
        var keepGame = GameList.SelectedItem as GameRow;   // a set's row is found again by its key
        string? keepFolder = CollapseKey(GameList.SelectedItem);
        RefreshGameList();
        if (keepGame != null) GameList.SelectedItem = keepGame;
        else if (keepFolder != null) SelectCollapsible(keepFolder);
    }

    /// <summary>Folds or unfolds one row and keeps the selection: the list is built again with new folder rows.</summary>
    void ToggleCollapsed(string path)
    {
        if (!_collapsed.Remove(path)) _collapsed.Add(path);
        var keepGame = GameList.SelectedItem as GameRow;   // a set's row is found again by its key
        string? keepFolder = CollapseKey(GameList.SelectedItem);
        RefreshGameList();
        if (keepGame != null) GameList.SelectedItem = keepGame;
        else if (keepFolder != null) SelectCollapsible(keepFolder);
    }

    void SelectFolderRow(string path)
    {
        var item = _view.OfType<FolderListRow>().FirstOrDefault(f => f.Folder.Path == path);
        if (item != null) GameList.SelectedItem = item;
    }

    /// <summary>The key of a row that folds; null for a game.</summary>
    static string? CollapseKey(object? item) => item switch { FolderListRow f => f.Folder.Path, DiscSetListRow d => d.Key, _ => null };

    void SelectCollapsible(string key)
    {
        var item = _view.FirstOrDefault(i => CollapseKey(i) == key);
        if (item != null) GameList.SelectedItem = item;
    }

    int DepthOf(object item) => item switch { FolderListRow f => f.Depth, GameRow r => _gameDepth.GetValueOrDefault(r, 0), _ => 0 };

    /// <summary>Left and Right in the list. Right unfolds, or goes to the first child; Left folds, or goes to the row above
    /// that is less deep. Handled must be set, or the list scrolls sideways too.</summary>
    void OnLibraryKeyDown(object? sender, KeyEventArgs e)
    {
        if (GameList.SelectedItem is not object item) return;
        int depth = DepthOf(item);
        if (e.Key == Key.Right)
        {
            e.Handled = true;
            if (CollapseKey(item) is string k && _collapsed.Contains(k)) ToggleCollapsed(k);
            else
            {
                int i = _view.IndexOf(item);
                if (i >= 0 && i + 1 < _view.Count && DepthOf(_view[i + 1]) > depth) GameList.SelectedItem = _view[i + 1];
            }
        }
        else if (e.Key == Key.Left)
        {
            e.Handled = true;
            if (CollapseKey(item) is string k2 && !_collapsed.Contains(k2)) ToggleCollapsed(k2);
            else
            {
                int i = _view.IndexOf(item);
                for (int j = i - 1; j >= 0; j--)
                    if (DepthOf(_view[j]) < depth) { GameList.SelectedItem = _view[j]; break; }
            }
        }
    }

    string? _selectedFolderPath;

    /// <summary>The card's folders and games as one list, without what is inside a folded folder. A folder with a single
    /// game is one row that stands for the game, as in Satiator Rings.</summary>
    List<object> BuildLibraryTree(Dictionary<string, GameRecord> db)
    {
        var result = new List<object>();
        if (Load == null) return result;
        var rows = Load.Rows.Where(r => !r.Removed).ToList();
        var childrenOf = new Dictionary<int, List<int>>();
        for (int i = 0; i < Load.Folders.Count; i++)
        {
            var f = Load.Folders[i];
            // a root folder called satiator-... belongs to the device; LibraryIndex.IsHiddenName only knows two of them
            if (f.Parent == 0 && f.Name.StartsWith("satiator-", StringComparison.OrdinalIgnoreCase)) continue;
            if (!childrenOf.TryGetValue(f.Parent, out var list)) childrenOf[f.Parent] = list = [];
            list.Add(i);
        }
        foreach (var list in childrenOf.Values) list.Sort((a, b) => string.CompareOrdinal(Load.Folders[a].Name, Load.Folders[b].Name));
        var gamesByFolder = rows.GroupBy(r => r.Folder).ToDictionary(g => g.Key, g => SortGames(g, db));

        void Walk(int idx, string path, int depth)
        {
            if (childrenOf.TryGetValue(idx, out var kids))
                foreach (var ci in kids)
                {
                    var f = Load.Folders[ci];
                    var direct = gamesByFolder.GetValueOrDefault(f.Path);
                    if (!childrenOf.ContainsKey(ci) && direct is [{ OwnFolder: true } only])
                    {
                        _gameDepth[only] = depth;
                        result.Add(only);
                        continue;
                    }
                    int n = rows.Count(r => Under(r.Folder, f.Path));
                    result.Add(new FolderListRow(f, n, depth));
                    if (!_collapsed.Contains(f.Path)) Walk(ci, f.Path, depth + 1);
                }
            if (gamesByFolder.TryGetValue(path, out var games))
                foreach (var g in games) { _gameDepth[g] = depth; result.Add(g); }
        }
        Walk(0, "", 0);
        return result;
    }

    /// <summary>Each set's row, then its discs in disc order. The sets follow the list's sort: by name for Title, else by
    /// their first disc.</summary>
    List<object> BuildDiscSetTree(Dictionary<string, GameRecord> db)
    {
        var sets = DiscSetList.Where(v => _activeView == LibraryView.DiscSets || v.NeedsReview).ToList();
        IEnumerable<SetView> ordered;
        if (_sortCol == "title")
            ordered = _sortDesc ? sets.OrderByDescending(v => v.Name, StringComparer.OrdinalIgnoreCase) : sets.OrderBy(v => v.Name, StringComparer.OrdinalIgnoreCase);
        else
        {
            var byLead = sets.ToDictionary(v => v.Slots.First(s => !s.Alt).Row);
            ordered = SortGames(byLead.Keys, db).Select(r => byLead[r]);
        }
        var o = new List<object>();
        foreach (var v in ordered)
        {
            var row = new DiscSetListRow(v, SetKey(v));
            o.Add(row);
            if (_collapsed.Contains(row.Key)) continue;
            foreach (var s in v.Slots) { _gameDepth[s.Row] = 1; o.Add(s.Row); }
        }
        return o;
    }
}
