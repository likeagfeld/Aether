// Aether Card Manager, GPL-3.0-or-later.
// The main window: what the UI tests reach.
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public void ToggleFolderCollapsedForTests(string path) => ToggleCollapsed(path);
    public void SetAllFoldersCollapsedForTests(bool collapsed) => SetAllCollapsed(collapsed);
    public bool IsFolderCollapsedForTests(string path) => _collapsed.Contains(path);
    /// <summary>Runs the list's Left and Right key handler without a real key event.</summary>
    public void SimulateFolderListKeyForTests(Key k) => OnLibraryKeyDown(GameList, new KeyEventArgs { RoutedEvent = InputElement.KeyDownEvent, Key = k });

    public double GameListColumnWidthForTests(int index) => _colWidths[index];
    public void ResizeGameListColumnForTests(int index, double width) { _colWidths[index] = width; BuildGameListHeader(); RefreshGameList(); }
    public void RefreshGameListForTests() => RefreshGameList();
    /// <summary>The list's rows in the order they are shown.</summary>
    public List<object> LibraryItemsForTests => _view;
    public void ToggleFavoriteForTests() => ToggleFavorite();
    public void SimulateFolderListDoubleTapForTests() { if (CollapseKey(GameList.SelectedItem) is string k) ToggleCollapsed(k); }
    public bool IsDiscSetCollapsedForTests(SetView v) => _collapsed.Contains(SetKey(v));
    public void ClickColumnHeaderForTests(string header) =>
        _headerButtons[Array.FindIndex(Columns, c => c.Header == header)].RaiseEvent(new Avalonia.Interactivity.RoutedEventArgs(Button.ClickEvent));
    public string SortColumnForTests => _sortCol;
    public int GameDepthForTests(GameRow r) => _gameDepth.GetValueOrDefault(r, 0);
    public List<string> HeaderTextsForTests => [.. _headerButtons.Select(b => b.Content as string ?? "")];
    public bool SortDescendingForTests => _sortDesc;
    /// <summary>Picks a view, as a click on its row does.</summary>
    public void SelectViewForTests(LibraryView kind)
    {
        var item = (ViewsList.ItemsSource as IEnumerable<object>)?.OfType<NavViewItem>().FirstOrDefault(v => v.Kind == kind);
        if (item != null) ViewsList.SelectedItem = item;
    }

    public void ResetEditsForTests() => ResetEdits();
}
