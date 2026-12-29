// Aether Card Manager, GPL-3.0-or-later.
// The main window: folders and disc sets in the library list: folding, depth, keys.
using Avalonia.Input;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>A game's indent level in the "All games" view's recursive folder tree (its real folder depth);
    /// unused (0) in every flat view. Keyed by the live GameRow instance, which OpenCard/Refresh recreate but a
    /// resort/re-filter within the same Load does not -- cleared and rebuilt every RefreshGameList.</summary>
    readonly Dictionary<GameRow, int> _gameDepth = new();

    static bool Under(string rowFolder, string treeFolder) => treeFolder == "" || rowFolder == treeFolder || rowFolder.StartsWith(treeFolder + "/", StringComparison.Ordinal);

    /// <summary>A folder shown in the library list (navigation fix round, extended by the consolidation round with
    /// Depth): its own art, its recursive game count (the same number the old tree showed), and how many levels
    /// deep it sits in the "All games" view's recursive walk (0 elsewhere -- flat views never nest folders).</summary>
    public sealed record FolderListRow(FolderRow Folder, int Count, int Depth = 0);

    /// <summary>A multi-disc set's own row in the "Disc sets" views: its discs follow it at depth 1 unless its Key
    /// is in _collapsed. Lead is the disc that launches (the set's first non-alternate slot).</summary>
    public sealed record DiscSetListRow(SetView Set, string Key)
    {
        public GameRow Lead => Set.Slots.First(s => !s.Alt).Row;
    }

    /// <summary>_collapsed's key for a set: a leading NUL, which no folder path has, and its first disc's path.</summary>
    static string SetKey(SetView v) => "\0set:" + v.Slots[0].Row.Path;

    /// <summary>Expand/collapse state (still used by the "All games" view's own recursive walk):
    /// a folder's own path in here means it is drawn collapsed. Survives Refresh/File&gt;Refresh of the *same* root
    /// (OpenCard only clears it for a different one).</summary>
    readonly HashSet<string> _collapsed = [];
    string? _collapsedRoot;

    /// <summary>Expand all/Collapse all (View menu): only meaningful for the "All games" view's own recursive walk --
    /// harmless, a no-op in effect, when another (flat) view happens to be showing.</summary>
    void SetAllCollapsed(bool collapsed)
    {
        _collapsed.Clear();
        if (collapsed && Load != null)
        {
            foreach (var f in Load.Folders.Skip(1)) _collapsed.Add(f.Path);   // index 0 is the root ("")
            foreach (var v in DiscSetList) _collapsed.Add(SetKey(v));
        }
        var keepGame = GameList.SelectedItem as GameRow;   // a game row itself (a set row is kept by its key)
        string? keepFolder = CollapseKey(GameList.SelectedItem);
        RefreshGameList();
        if (keepGame != null) GameList.SelectedItem = keepGame;
        else if (keepFolder != null) SelectCollapsible(keepFolder);
    }

    /// <summary>Toggles one folder row's chevron (click, double-click, or Right/Left on it); keeps the current
    /// selection, since rebuilding the list replaces every FolderListRow object (GameRow instances are stable).</summary>
    void ToggleCollapsed(string path)
    {
        if (!_collapsed.Remove(path)) _collapsed.Add(path);
        var keepGame = GameList.SelectedItem as GameRow;   // a game row itself (a set row is kept by its key)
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

    /// <summary>The _collapsed key of a row that expands: a folder's path, a disc set's SetKey; null for a game.</summary>
    static string? CollapseKey(object? item) => item switch { FolderListRow f => f.Folder.Path, DiscSetListRow d => d.Key, _ => null };

    void SelectCollapsible(string key)
    {
        var item = _view.FirstOrDefault(i => CollapseKey(i) == key);
        if (item != null) GameList.SelectedItem = item;
    }

    int DepthOf(object item) => item switch { FolderListRow f => f.Depth, GameRow r => _gameDepth.GetValueOrDefault(r, 0), _ => 0 };

    /// <summary>Left/Right arrow keys on the library list (coordinator round, repointed at the unified list by the
    /// consolidation round): Right expands a collapsed folder, else moves into its first child; Left collapses an
    /// expanded folder, else moves to the nearest preceding row at a shallower depth (its real parent, by position,
    /// not a stored field). e.Handled stops the ListBox's own default handling (which otherwise also tries to scroll
    /// horizontally on Left/Right).</summary>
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

    /// <summary>"All games": the real directory structure (same walk the old folder tree used), as one interleaved
    /// list of FolderListRow/GameRow -- a collapsed folder's own subfolders and direct games are simply left out of
    /// the list, not hidden some other way, so Up/Down/Home never land on one. A single-game folder is still one row
    /// labeled by the folder's own name, acting as that game (2026-11-23, Satiator Rings' model, item 9) -- never a
    /// separate folder row plus a game leaf. _gameDepth is populated here for every game this produces, read by
    /// BuildGameRowView for indentation and by OnLibraryKeyDown for Left/Right.</summary>
    List<object> BuildLibraryTree(Dictionary<string, GameRecord> db)
    {
        var result = new List<object>();
        if (Load == null) return result;
        var rows = Load.Rows.Where(r => !r.Removed).ToList();
        var childrenOf = new Dictionary<int, List<int>>();
        for (int i = 0; i < Load.Folders.Count; i++)
        {
            var f = Load.Folders[i];
            // UI-only hidden-folder filter (navigation fix round): LibraryIndex.IsHiddenName already keeps dot-
            // folders, "System Volume Information", aether (and the old vibemenu), satiator-rings and satiator-saves out of the scan
            // entirely; this adds any other root-level "satiator-*" folder on top, belt and braces.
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

    /// <summary>"Disc sets" (every set) and "Disc sets to review" (NeedsReview only): each set's own row, then its
    /// discs in disc order at depth 1 unless it is collapsed. The sets follow the sort: by name for Title, else by
    /// their lead discs' order under the same sort (SortGames); a set's discs always go in disc order.</summary>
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
