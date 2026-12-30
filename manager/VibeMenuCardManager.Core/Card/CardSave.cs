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
    readonly List<string> _replacedAside = [];          // the old folders of updated online discs, deleted when the save is done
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
            WriteGeneralList();
            WriteEditsAndRebuild();
            WriteDiagnosticsDisc();
            WriteOnlineIndex();
            WriteOnlineManifest();
            RemoveJournalAndOldDiscs();
            UpdateLobbies();
            return _report;
        }
        catch (OperationCanceledException e)
        {
            string notUndone = Undo();
            if (notUndone == "") throw;
            throw new ApplyStoppedException("Save changes was cancelled." + notUndone, e);
        }
        catch (Exception e)
        {
            throw new ApplyStoppedException($"Save changes stopped ({e.Message}); every staged edit before the rebuild was undone." + Undo(), e);
        }
    }

    /// <summary>Undoes the save. Returns what to tell the player when something could not be undone, else "".</summary>
    string Undo()
    {
        Rollback();
        DropJournal();
        return _report.Stranded.Count > 0 ? $" Could NOT undo: {string.Join("; ", _report.Stranded)}" : "";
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

    /// <summary>Called before a file is written: if the save fails, `host` gets `before` back, or goes when that is null.</summary>
    void UndoFile(string host, byte[]? before) => _undo.Add(() =>
    {
        if (File.Exists(host + ".NEW")) File.Delete(host + ".NEW");   // the console would finish it as a write that was cut off
        if (before == null) { if (File.Exists(host)) File.Delete(host); }
        else if (!File.Exists(host) || !File.ReadAllBytes(host).AsSpan().SequenceEqual(before)) File.WriteAllBytes(host, before);
    });

    /// <summary>Makes a folder and those above it. If the save fails, the ones that were not there go again.</summary>
    void MakeFolder(string sdPath)
    {
        string path = sdPath.TrimStart('/');
        var missing = new List<string>();
        for (string d = path; d != "" && fs.Absent("/" + d); d = d.LastIndexOf('/') is int i and >= 0 ? d[..i] : "") missing.Insert(0, d);
        foreach (var d in missing)
        {
            fs.MkDir("/" + d);
            string host = fs.Host("/" + d);
            _undo.Add(() =>
            {
                if (Directory.Exists(host) && !Directory.EnumerateFileSystemEntries(host).Any()) Directory.Delete(host);
            });
        }
    }

    /// <summary>The file as it is now, from FILE.NEW when a write that was cut off left only that; null: neither is there.</summary>
    static byte[]? Now(string host) => File.Exists(host) ? File.ReadAllBytes(host) : File.Exists(host + ".NEW") ? File.ReadAllBytes(host + ".NEW") : null;

    void WriteTracked(string sdPath, byte[] data)
    {
        meter?.Item(sdPath.TrimStart('/'));
        string host = fs.Host(sdPath);
        UndoFile(host, Now(host));
        fs.WriteReplace(sdPath, data);
    }

    void Rollback()
    {
        for (int i = _undo.Count - 1; i >= 0; i--)
            try
            {
                fs.Verify();                           // another card may be in the reader by now
                if (!Directory.Exists(fs.Root)) throw new IOException("the card is not there any more");
                _undo[i]();
            }
            catch (Exception e) { if (!_report.Stranded.Contains(e.Message)) _report.Stranded.Add(e.Message); }
    }

    /// <summary>Deletes this save's journal once every move is undone; while one could not be, it stays for the next
    /// save.</summary>
    void DropJournal()
    {
        if (!_journalOurs || _report.Stranded.Count > 0) return;
        try { fs.Delete("/" + DiscSetOrganizer.Journal); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { _report.Stranded.Add($"the note of the unfinished organize could not be removed ({e.Message})"); }
    }

    static bool HasFolderArt(string dir) =>
        Directory.EnumerateFiles(dir).Any(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()));

    // a plan's own record of an image's new path comes before its folder moves
    string Map(string p) { foreach (var pl in _plans) p = pl.Images.TryGetValue(p, out var q) ? q : pl.Remap(p); return Updated(p); }
    // an updated online disc keeps the old one's title, favorite and place in Recently played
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
