// Aether Card Manager, GPL-3.0-or-later.
// The main window: undo and redo of the staged edits.
using Avalonia.Controls;
using Avalonia.Input;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Undo/redo of staged edits: Ctrl+Z/Ctrl+Y, Edit menu, 20+ levels.
    /// Reset on every OpenCard() (no cross-card history).</summary>
    public readonly Core.Card.EditHistory History = new();

    /// <summary>Call at the top of a staging action, before it mutates anything: pushes the pre-change state.</summary>
    void Stage()
    {
        if (Load != null) History.Push(Load);
    }

    /// <summary>RestoreWindow's own entry point to the same undo stack every other staging action uses (Stage()
    /// above is private -- RestoreWindow is a separate class) -- so Ctrl+Z after "Stage restore" reverts it like
    /// any other edit, not a lingering half-undone restore.</summary>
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
