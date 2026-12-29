// Aether Card Manager, GPL-3.0-or-later.
// The main window: what the UI tests reach.
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // ---- library-tree expand/collapse test hooks (coordinator round, repointed at the unified list by the
    // consolidation round) ----
    public void ToggleFolderCollapsedForTests(string path) => ToggleCollapsed(path);
    public void SetAllFoldersCollapsedForTests(bool collapsed) => SetAllCollapsed(collapsed);
    public bool IsFolderCollapsedForTests(string path) => _collapsed.Contains(path);
    /// <summary>Runs the library list's own Left/Right key handler directly (no synthetic routed-event plumbing):
    /// the same code the real KeyDown subscription calls.</summary>
    public void SimulateFolderListKeyForTests(Key k) => OnLibraryKeyDown(GameList, new KeyEventArgs { RoutedEvent = InputElement.KeyDownEvent, Key = k });

    // ---- resizable-columns test hooks ----
    public double GameListColumnWidthForTests(int index) => _colWidths[index];
    public void ResizeGameListColumnForTests(int index, double width) { _colWidths[index] = width; BuildGameListHeader(); RefreshGameList(); }
    public void RefreshGameListForTests() => RefreshGameList();
    /// <summary>The one library list's current contents (consolidation round): FolderListRow/GameRow, in the exact
    /// order GameList shows them -- for tests to inspect structure and indentation without reaching into _view
    /// directly (same convention as every other *ForTests accessor here).</summary>
    public List<object> LibraryItemsForTests => _view;
    /// <summary>The same logic a folder row's own DoubleTapped handler runs, without fighting Avalonia's
    /// gesture-recognizer event construction in a test.</summary>
    public void ToggleFavoriteForTests() => ToggleFavorite();
    public void SimulateFolderListDoubleTapForTests() { if (CollapseKey(GameList.SelectedItem) is string k) ToggleCollapsed(k); }
    public bool IsDiscSetCollapsedForTests(SetView v) => _collapsed.Contains(SetKey(v));
    public void ClickColumnHeaderForTests(string header) =>
        _headerButtons[Array.FindIndex(Columns, c => c.Header == header)].RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
    public string SortColumnForTests => _sortCol;
    public int GameDepthForTests(GameRow r) => _gameDepth.GetValueOrDefault(r, 0);
    public List<string> HeaderTextsForTests => [.. _headerButtons.Select(b => b.Content as string ?? "")];
    public bool SortDescendingForTests => _sortDesc;
    /// <summary>Picks a view by name (consolidation round test hook): the real UI click is ViewsList.SelectedItem =
    /// the matching NavViewItem, which this mirrors without needing to find and click the real row.</summary>
    public void SelectViewForTests(LibraryView kind)
    {
        var item = (ViewsList.ItemsSource as IEnumerable<object>)?.OfType<NavViewItem>().FirstOrDefault(v => v.Kind == kind);
        if (item != null) ViewsList.SelectedItem = item;
    }

    /// <summary>Runs the same "Reset edits" the inspector's own button does, on the selected game.</summary>
    public void ResetEditsForTests() => ResetEdits();
}
