// Aether Card Manager, GPL-3.0-or-later.
// Every line a player sees about updating the online games already on a card (RoomUpdates): here, so the wording
// changes in one place and no code. Short and plain: nothing of how it is done.
namespace VibeMenuCardManager.Core.Online;

public static class RoomUpdateText
{
    /// <summary>The tick box beside Save changes (on by default; shown only when a disc can take the update).</summary>
    public static string TickOne { get; set; } = "Update the lobby on 1 disc";
    /// <summary>{0}: how many discs.</summary>
    public static string TickMany { get; set; } = "Update the lobby on {0} discs";
    public static string TickTip { get; set; } = "Save changes also puts the newest lobby into the online games on this card. Your game images are not needed.";
    /// <summary>In Save changes' list of what it will do.</summary>
    public static string PlanLobbyOne { get; set; } = "update the lobby on 1 online disc";
    public static string PlanLobbyMany { get; set; } = "update the lobby on {0} online discs";
    /// <summary>After the games named in that line, when there are more than are named. {0}: how many more.</summary>
    public static string PlanMore { get; set; } = "and {0} more";
    /// <summary>How many games that line names before "and N more".</summary>
    public const int PlanNames = 8;
    /// <summary>{0}: the game; {1}: which one; {2}: of how many.</summary>
    public static string ProgressLine { get; set; } = "Updating the lobby in {0} ({1} of {2})...";
    /// <summary>In Save changes' list of what it did.</summary>
    public static string DoneOne { get; set; } = "lobby updated on 1 disc";
    public static string DoneMany { get; set; } = "lobby updated on {0} discs";
    /// <summary>{0}: the game.</summary>
    public static string RefusedLine { get; set; } = "{0} could not be updated. Make it again from your game image.";
    /// <summary>The disc's file cannot be written now: nothing was written, the next save tries again. {0}: the game.</summary>
    public static string BlockedReadOnlyLine { get; set; } = "{0} was not updated: its disc file is read-only. Clear Read-only in the file's Properties, then save again.";
    public static string BlockedOpenLine { get; set; } = "{0} was not updated: its disc file is open in another program. Close that program, then save again.";
    /// <summary>The same for an update that was cut off earlier and still waits.</summary>
    public static string UnfinishedReadOnlyLine { get; set; } = "{0}'s update is not finished: its disc file is read-only. Clear Read-only in the file's Properties, then save again.";
    public static string UnfinishedOpenLine { get; set; } = "{0}'s update is not finished: its disc file is open in another program. Close that program, then save again.";
    /// <summary>No disc was tried because that update still waits.</summary>
    public static string Waits { get; set; } = "The lobby was not updated: an earlier update has to finish first.";
    /// <summary>True whether or not a disc was cut off part-way: the next save finishes that one and does the rest.</summary>
    public static string Stopped { get; set; } = "The lobby update stopped before it was done. Click Save changes again.";
    /// <summary>The card stopped responding in a lobby update: the line beside "Try again" and "Skip lobby updates".
    /// CardStopped when no disc was being written or the one that was has been put back to the old one; {0}: how many discs were updated before it stopped; in the
    /// Unfinished lines {0} is the game whose update did not finish.</summary>
    public static string CardStopped { get; set; } = "The card stopped responding. Your discs are unchanged. Check the card and try again.";
    public static string CardStoppedAfterOne { get; set; } = "The card stopped responding. The lobby was updated on 1 disc; your other discs are unchanged. Check the card and try again.";
    public static string CardStoppedAfterMany { get; set; } = "The card stopped responding. The lobby was updated on {0} discs; your other discs are unchanged. Check the card and try again.";
    public static string CardStoppedUnfinished { get; set; } = "The card stopped responding. {0}'s update did not finish, and {0} will not start until it does. Your other discs are unchanged. Check the card and try again.";
    public static string CardStoppedUnfinishedUnnamed { get; set; } = "The card stopped responding. An online game's update did not finish, and that game will not start until it does. Your other discs are unchanged. Check the card and try again.";
    public static string CardStoppedTitle { get; set; } = "The card stopped responding";
    public static string TryAgain { get; set; } = "Try again";
    public static string SkipLobby { get; set; } = "Skip lobby updates";
    /// <summary>After "Skip lobby updates".</summary>
    public static string Skipped { get; set; } = "Lobby updates are skipped until you close the Card Manager.";
    /// <summary>In Save changes' list of what it did, while lobby updates are skipped. {0}: the game.</summary>
    public static string StillUnfinishedLine { get; set; } = "{0}'s update is still not finished";
    public static string StillUnfinishedUnnamedLine { get; set; } = "an online game's update is still not finished";
    /// <summary>In Save changes' list of what it did: the disc of an update that did not finish is the old one again. {0}: the game.</summary>
    public static string PutBackLine { get; set; } = "{0} is as it was before its update";
    public static string PutBackUnnamedLine { get; set; } = "an online game is as it was before its update";
    /// <summary>In Save changes' list of what it will do, while lobby updates are skipped and an update waits. {0}: the game.</summary>
    public static string PlanPutBackLine { get; set; } = "put {0} back as it was before its update";
    /// <summary>Save changes is refused: games would be moved while that update waits. {0}: the game.</summary>
    public static string NoMovesLine { get; set; } = "{0}'s update is not finished: games cannot be moved or renamed until it is.";
    /// <summary>What is kept of an update that did not finish (/aether/ROOM.UPD) cannot be read: the question, its
    /// two answers, and the line after it was cleared.</summary>
    public static string RecordUnreadable { get; set; } = "A lobby update on this card did not finish, and its record cannot be read. Clear the record? If an online game is missing afterwards, make it again from your game image.";
    /// <summary>The same, where it cannot be asked (a card build, "make online discs").</summary>
    public static string RecordUnreadableElsewhere { get; set; } = "A lobby update on this card did not finish, and its record cannot be read. Open the card in the Card Manager to clear it.";
    public static string RecordUnreadableTitle { get; set; } = "Lobby update record";
    public static string ClearRecord { get; set; } = "Clear the record";
    public static string NotNow { get; set; } = "Not now";
    public static string RecordCleared { get; set; } = "Record cleared.";
    /// <summary>On opening a card whose update was cut off.</summary>
    public static string CutOff { get; set; } = "An online game's update did not finish. Save changes finishes it.";
    /// <summary>Save changes could not finish it (the card did not take the write).</summary>
    public static string CutOffFailed { get; set; } = "an online game's update could not be finished. Check the card and save again.";
    /// <summary>In Save changes' list of what it will do, and of what it did. {0}: the game.</summary>
    public static string PlanLine { get; set; } = "finish updating {0}";
    public static string FinishedLine { get; set; } = "{0} updated";
    public static string GoneLine { get; set; } = "an unfinished update was cleared ({0} is no longer on the card)";

    public static string Tick(int n) => n == 1 ? TickOne : string.Format(TickMany, n);
    public static string PlanLobby(int n) => n == 1 ? PlanLobbyOne : string.Format(PlanLobbyMany, n);
    /// <summary>The same with the games by name: "update the lobby on 3 online discs: A, B, C" (PlanNames of them, then "and N more").</summary>
    public static string PlanLobby(IReadOnlyList<string> games) =>
        PlanLobby(games.Count) + ": " + string.Join(", ", games.Take(PlanNames)) + (games.Count > PlanNames ? ", " + string.Format(PlanMore, games.Count - PlanNames) : "");
    public static string Progress(string game, int i, int n) => string.Format(ProgressLine, game, i, n);
    public static string Done(int n) => n == 1 ? DoneOne : string.Format(DoneMany, n);
    public static string Refused(string game) => string.Format(RefusedLine, game);
    public static string Blocked(string game, bool readOnly) => string.Format(readOnly ? BlockedReadOnlyLine : BlockedOpenLine, game);
    public static string Unfinished(string game, bool readOnly) => string.Format(readOnly ? UnfinishedReadOnlyLine : UnfinishedOpenLine, game);
    public static string Plan(string game) => string.Format(PlanLine, game);
    public static string Finished(string game) => string.Format(FinishedLine, game);
    public static string Gone(string game) => string.Format(GoneLine, game);
    public static string StillUnfinished(string? game) => game == null ? StillUnfinishedUnnamedLine : string.Format(StillUnfinishedLine, game);
    /// <summary>The line for a lobby update the card stopped responding in. updated: discs done before it stopped;
    /// unfinished: the game whose disc was being written ("": not known which), null when none was.</summary>
    public static string StoppedLine(int updated, string? unfinished) =>
        unfinished == null ? (updated == 0 ? CardStopped : updated == 1 ? CardStoppedAfterOne : string.Format(CardStoppedAfterMany, updated))
        : unfinished.Length == 0 ? CardStoppedUnfinishedUnnamed : string.Format(CardStoppedUnfinished, unfinished);
    public static string PlanPutBack(string game) => string.Format(PlanPutBackLine, game);
    public static string PutBack(string? game) => game == null ? PutBackUnnamedLine : string.Format(PutBackLine, game);
    public static string NoMoves(string game) => string.Format(NoMovesLine, game);

    /// <summary>A card folder ("AetherOnlineGames/Saturn Bomberman (Aether)") as the game's name for a line.</summary>
    public static string Name(string folder)
    {
        string n = folder.TrimEnd('/');
        n = n[(n.LastIndexOf('/') + 1)..];
        return n.EndsWith(" (Aether)", StringComparison.Ordinal) ? n[..^" (Aether)".Length] : n;
    }
}
