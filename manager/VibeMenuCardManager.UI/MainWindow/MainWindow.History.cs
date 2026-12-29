// Aether Card Manager, GPL-3.0-or-later.
// The main window: undo and redo of the staged edits.
using Avalonia.Controls;
using Avalonia.Input;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Undo and redo of staged edits. Opening a card empties it: no step may reach over to another card.</summary>
    public readonly Core.Card.EditHistory History = new();

    /// <summary>Call this at the start of every staging action, before anything changes: it keeps the state for undo.</summary>
    void Stage()
    {
        if (Load != null) History.Push(Load);
    }

    /// <summary>The same for RestoreWindow, so that Ctrl+Z also takes back a staged restore.</summary>
    public void StageForUndo() => Stage();

    readonly MenuItem _undoItem = new() { Header = "Undo", IsEnabled = false, InputGesture = new KeyGesture(Key.Z, KeyModifiers.Control) };
    readonly MenuItem _redoItem = new() { Header = "Redo", IsEnabled = false, InputGesture = new KeyGesture(Key.Y, KeyModifiers.Control) };
    readonly MenuItem _editMenu = new() { Header = "_Edit" };

    void RefreshUndoRedoMenu()
    {
        _undoItem.IsEnabled = History.CanUndo;
        _redoItem.IsEnabled = History.CanRedo;
    }

    public void UndoLast()
    {
        if (Load == null || !History.Undo(Load)) return;
        AfterHistoryChange("Undid the last change.");
    }

    public void RedoLast()
    {
        if (Load == null || !History.Redo(Load)) return;
        AfterHistoryChange("Redid the change.");
    }

    void AfterHistoryChange(string status)
    {
        SweepOnlineWork();
        _coverCache.Clear();
        _folderArtCache.Clear();
        RefreshGameList();
        ShowDetails(SelectedGame);
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
        Status.Text = status;
    }
}
