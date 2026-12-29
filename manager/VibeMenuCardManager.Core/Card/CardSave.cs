// Aether Card Manager, GPL-3.0-or-later.
// Save changes: every staged edit written to the card as one transaction. A failure or a cancel undoes, newest first, all it wrote.
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

sealed partial class CardSave(CardFs fs, CardLoad load, uint date, Action<string>? progress, CancellationToken token,
                              CoverPackData? coverPack, ProgressMeter? meter, Online.OnlineGames? onlineGames,
                              Func<byte[]?>? diagnostics, Func<Online.RoomProgram, byte[]?>? roomFile)
{
    readonly ApplyReport _report = new();
    readonly List<Action> _undo = [];
    readonly List<MovePlan> _plans = [];
    readonly List<string> _replacedAside = [];          // updated online discs' old folders, deleted once the save is done
    bool _journalOurs;

    public ApplyReport Run()
    {
        FinishCutOffRoomUpdate();
        try
        {
            MoveDiscSets();
            CopyAddedGames();
            WriteOnlineDiscs();
            WriteBucketArt();
            meter?.Step("Writing covers and settings");
            WriteSetCovers();
            WriteGameCovers();
            WriteFolderCovers();
            WriteRestoredFiles();
            WriteCheats();
            WriteFavoritesAndRecent();
            WritePerGameOptions();
            WriteThemes();
            WriteSettings();
            WriteEditsAndRebuild();
            WriteDiagnosticsDisc();
            WriteOnlineIndex();
            WriteOnlineManifest();
            RemoveJournalAndOldDiscs();
            UpdateLobbies();
            return _report;
        }
        catch (OperationCanceledException)
        {
            Rollback();
            DropJournal();
            throw;
        }
        catch (Exception e)
        {
            Rollback();
            DropJournal();
            throw new ApplyStoppedException($"Save changes stopped ({e.Message}); every staged edit before the rebuild was undone." +
                (_report.Stranded.Count > 0 ? $" Could NOT undo: {string.Join("; ", _report.Stranded)}" : ""), e);
        }
    }

    void CheckCardAndCancel()
    {
        token.ThrowIfCancellationRequested();
        fs.Verify();
    }

    void Say(string step)
    {
        _report.Steps.Add(step);
        progress?.Invoke(step);
    }

    /// <summary>On a failure `host` gets `before` back; null: it was not there, and goes.</summary>
    void UndoFile(string host, byte[]? before) => _undo.Add(() =>
    {
        try { if (before != null) File.WriteAllBytes(host, before); else File.Delete(host); }
        catch (IOException) { }
    });

    void WriteTracked(string sdPath, byte[] data)
    {
        meter?.Item(sdPath.TrimStart('/'));
        string host = fs.Host(sdPath);
        byte[]? prev = File.Exists(host) ? File.ReadAllBytes(host) : null;
        fs.WriteReplace(sdPath, data);
        UndoFile(host, prev);
    }

    void Rollback()
    {
        for (int i = _undo.Count - 1; i >= 0; i--)
            try { _undo[i](); } catch (Exception e) { _report.Stranded.Add(e.Message); }
    }

    /// <summary>This save's journal goes once every move is back; it stays (for the next save) when one could not be.</summary>
    void DropJournal()
    {
        if (!_journalOurs || _report.Stranded.Count > 0) return;
        try { File.Delete(fs.Host("/" + DiscSetOrganizer.Journal)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { _report.Stranded.Add($"the note of the unfinished organize could not be removed ({e.Message})"); }
    }

    static bool HasFolderArt(string dir) =>
        Directory.EnumerateFiles(dir).Any(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()));

    // a plan's own record of where an image goes wins (a renamed disc's .cue: its old file is set aside as .cue.bak)
    string Map(string p) { foreach (var pl in _plans) p = pl.Images.TryGetValue(p, out var q) ? q : pl.Remap(p); return Updated(p); }
    // an updated online disc takes the place of the one it replaces: its title, favourite and place in Recently played
    string Updated(string p)
    {
        foreach (var d in load.PendingOnlineDiscs)
            if (d.Replaces?.Trim('/') is { Length: > 0 } was && p.StartsWith(was, StringComparison.OrdinalIgnoreCase))
            {
                if (p.Length == was.Length) return d.To;
                if (p[was.Length] == '/' && p.IndexOf('/', was.Length + 1) < 0 && p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase))
                    return d.To + "/" + Path.GetFileName(d.To) + ".cue";
            }
        return p;
    }
}
